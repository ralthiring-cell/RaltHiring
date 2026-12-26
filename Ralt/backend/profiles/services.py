"""Business logic services for job seeker profiles, private resumes, and completion scoring."""

from __future__ import annotations

import hashlib
import logging
from typing import Any

from django.conf import settings
from django.core import signing
from django.db import transaction
from django.http import HttpRequest

from core.exceptions import NotFoundAppError, ValidationAppError
from core.models import EducationLevel, Location, Skill
from core.services import record_audit_log
from core.validators import sanitize_html, validate_image_upload, validate_resume_upload
from profiles.models import (
    CandidateSkill,
    Education,
    JobSeekerProfile,
    Resume,
    WorkExperience,
)
from profiles.tasks import parse_resume_task

logger = logging.getLogger("hirehub.profiles")

RESUME_SIGNING_SALT = "hirehub.private.resume.download.v1"
MAX_RESUMES_PER_PROFILE = 5


def run_virus_scan_hook(uploaded_file: Any) -> str:
    """Pluggable antivirus scan hook (integrate ClamAV daemon in production).

    Rejects the standard EICAR test signature safely for verification.
    """
    pos = uploaded_file.tell()
    sample = uploaded_file.read(1024 * 64)
    uploaded_file.seek(pos)
    if b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE" in sample:
        return Resume.ScanStatus.INFECTED
    return Resume.ScanStatus.CLEAN


def calculate_profile_completion(profile: JobSeekerProfile) -> int:
    """Compute weighted profile completion percentage (0..100) using fresh DB queries."""
    score = 0
    if profile.headline.strip():
        score += 15
    if profile.summary.strip():
        score += 15
    if profile.location_id:
        score += 10
    if profile.current_ctc_lpa is not None or profile.expected_ctc_lpa is not None:
        score += 5
    if profile.photo:
        score += 5
    if Resume.objects.filter(profile=profile).exists():
        score += 20
    if CandidateSkill.objects.filter(profile=profile).exists():
        score += 10
    if Education.objects.filter(profile=profile).exists():
        score += 10
    if WorkExperience.objects.filter(profile=profile).exists():
        score += 10
    score = min(100, score)
    if profile.profile_completion_pct != score:
        profile.profile_completion_pct = score
        profile.save(update_fields=["profile_completion_pct", "updated_at"])
    return score


def _sanitize_nested(value: Any) -> Any:
    """Recursively sanitize strings inside structured profile JSON sections."""
    if isinstance(value, str):
        return sanitize_html(value.strip())[:2000]
    if isinstance(value, list):
        return [_sanitize_nested(v) for v in value[:50]]
    if isinstance(value, dict):
        return {str(k)[:60]: _sanitize_nested(v) for k, v in list(value.items())[:30]}
    return value


@transaction.atomic
def update_profile(
    *,
    profile: JobSeekerProfile,
    data: dict[str, Any],
    request: HttpRequest | None = None,
) -> JobSeekerProfile:
    """Update allowed profile fields, sanitize rich text, and recompute completion %."""
    data = dict(data)
    if "location_id" in data:
        loc_id = data.pop("location_id")
        if loc_id is None:
            profile.location = None
        else:
            location = Location.objects.filter(pk=loc_id, is_active=True).first()
            if location is None:
                raise ValidationAppError(
                    "Invalid location selected.",
                    details=[{"field": "location_id", "message": "Location not found."}],
                )
            profile.location = location

    if "summary" in data and data["summary"] is not None:
        data["summary"] = sanitize_html(data["summary"])

    for json_field in (
        "it_skills",
        "projects",
        "accomplishments",
        "career_profile",
        "personal_details",
        "languages",
        "diversity_info",
    ):
        if json_field in data and data[json_field] is not None:
            data[json_field] = _sanitize_nested(data[json_field])

    for field, value in data.items():
        setattr(profile, field, value)

    profile.save()
    calculate_profile_completion(profile)
    record_audit_log(
        actor=profile.user,
        action="PROFILE_UPDATED",
        entity_type="JobSeekerProfile",
        entity_id=profile.id,
        request=request,
    )
    return profile


@transaction.atomic
def upload_profile_photo(*, profile: JobSeekerProfile, photo_file: Any) -> JobSeekerProfile:
    """Validate magic bytes & size before saving profile avatar."""
    validate_image_upload(photo_file)
    profile.photo = photo_file
    profile.save(update_fields=["photo", "updated_at"])
    calculate_profile_completion(profile)
    return profile


@transaction.atomic
def upload_resume(
    *,
    profile: JobSeekerProfile,
    title: str,
    uploaded_file: Any,
    is_default: bool = False,
    request: HttpRequest | None = None,
) -> Resume:
    """Store a validated PDF/DOCX resume in private storage and enqueue async parsing."""
    if Resume.objects.filter(profile=profile).count() >= MAX_RESUMES_PER_PROFILE:
        raise ValidationAppError(
            f"You can store at most {MAX_RESUMES_PER_PROFILE} resumes. Delete an older one first."
        )

    mime_type = validate_resume_upload(uploaded_file)
    scan_status = run_virus_scan_hook(uploaded_file)
    if scan_status == Resume.ScanStatus.INFECTED:
        raise ValidationAppError("Upload rejected by security scan.")

    uploaded_file.seek(0)
    digest = hashlib.sha256()
    for chunk in uploaded_file.chunks():
        digest.update(chunk)
    sha256_hash = digest.hexdigest()
    uploaded_file.seek(0)

    has_existing = Resume.objects.filter(profile=profile).exists()
    should_be_default = is_default or not has_existing
    if should_be_default:
        Resume.objects.filter(profile=profile, is_default=True).update(is_default=False)

    resume = Resume.objects.create(
        profile=profile,
        title=title.strip() or uploaded_file.name[:120],
        original_filename=uploaded_file.name[:255],
        file=uploaded_file,
        mime_type=mime_type,
        file_size_bytes=uploaded_file.size,
        sha256_hash=sha256_hash,
        is_default=should_be_default,
        virus_scan_status=scan_status,
        parse_status=Resume.ParseStatus.PENDING,
    )
    calculate_profile_completion(profile)
    record_audit_log(
        actor=profile.user,
        action="RESUME_UPLOADED",
        entity_type="Resume",
        entity_id=resume.id,
        description=f"mime={mime_type} size={uploaded_file.size}",
        request=request,
    )
    transaction.on_commit(lambda: parse_resume_task.delay(resume.id))
    return resume


@transaction.atomic
def set_default_resume(*, profile: JobSeekerProfile, resume_id: int) -> Resume:
    resume = Resume.objects.filter(profile=profile, pk=resume_id).first()
    if resume is None:
        raise NotFoundAppError("Resume not found.")
    Resume.objects.filter(profile=profile, is_default=True).exclude(pk=resume.pk).update(
        is_default=False
    )
    resume.is_default = True
    resume.save(update_fields=["is_default", "updated_at"])
    return resume


@transaction.atomic
def delete_resume(*, profile: JobSeekerProfile, resume_id: int) -> None:
    resume = Resume.objects.filter(profile=profile, pk=resume_id).first()
    if resume is None:
        raise NotFoundAppError("Resume not found.")
    was_default = resume.is_default
    resume.delete()
    if was_default:
        replacement = Resume.objects.filter(profile=profile).order_by("-created_at").first()
        if replacement:
            replacement.is_default = True
            replacement.save(update_fields=["is_default", "updated_at"])
    calculate_profile_completion(profile)


def generate_signed_resume_url(*, resume: Resume, requester_id: int) -> dict[str, Any]:
    """Mint a short-lived signed download URL (S3 presigned when enabled, else signed API URL)."""
    from core.storage import generate_presigned_private_url

    expiry_seconds = int(getattr(settings, "SIGNED_URL_EXPIRY_SECONDS", 300))
    s3_url = generate_presigned_private_url(resume.file, expires_seconds=expiry_seconds)
    if s3_url:
        return {
            "download_url": s3_url,
            "expires_in_seconds": expiry_seconds,
            "filename": resume.original_filename,
            "storage": "s3",
        }
    signer = signing.TimestampSigner(salt=RESUME_SIGNING_SALT)
    payload = signer.sign_object({"resume_id": resume.id, "uid": requester_id})
    return {
        "download_url": f"/api/v1/profiles/resumes/download/?token={payload}",
        "expires_in_seconds": expiry_seconds,
        "filename": resume.original_filename,
        "storage": "local",
    }


def resolve_signed_resume_token(token: str) -> Resume:
    """Verify cryptographic signature and expiry of a private resume download token."""
    expiry_seconds = int(getattr(settings, "SIGNED_URL_EXPIRY_SECONDS", 300))
    signer = signing.TimestampSigner(salt=RESUME_SIGNING_SALT)
    try:
        data = signer.unsign_object(token, max_age=expiry_seconds)
    except signing.SignatureExpired as exc:
        raise ValidationAppError("Download link has expired. Request a new link.") from exc
    except signing.BadSignature as exc:
        raise ValidationAppError("Invalid download token.") from exc

    resume = Resume.objects.filter(pk=data.get("resume_id")).first()
    if resume is None:
        raise NotFoundAppError("Resume not found.")
    return resume


# ---------------------------------------------------------------------------
# Skills, Education & Work Experience
# ---------------------------------------------------------------------------


@transaction.atomic
def upsert_candidate_skill(
    *,
    profile: JobSeekerProfile,
    skill_id: int,
    proficiency: str = CandidateSkill.Proficiency.INTERMEDIATE,
    years_used: Any = 0,
) -> CandidateSkill:
    skill = Skill.objects.filter(pk=skill_id, is_active=True).first()
    if skill is None:
        raise ValidationAppError(
            "Selected skill does not exist.",
            details=[{"field": "skill_id", "message": "Invalid skill."}],
        )
    entry, _ = CandidateSkill.objects.update_or_create(
        profile=profile,
        skill=skill,
        defaults={"proficiency": proficiency, "years_used": years_used},
    )
    calculate_profile_completion(profile)
    return entry


@transaction.atomic
def remove_candidate_skill(*, profile: JobSeekerProfile, entry_id: int) -> None:
    entry = CandidateSkill.objects.filter(profile=profile, pk=entry_id).first()
    if entry is None:
        raise NotFoundAppError("Skill entry not found.")
    entry.delete()
    calculate_profile_completion(profile)


@transaction.atomic
def create_education(*, profile: JobSeekerProfile, data: dict[str, Any]) -> Education:
    edu_level = EducationLevel.objects.filter(pk=data.pop("education_level_id"), is_active=True).first()
    if edu_level is None:
        raise ValidationAppError(
            "Invalid education level.",
            details=[{"field": "education_level_id", "message": "Education level not found."}],
        )
    entry = Education.objects.create(profile=profile, education_level=edu_level, **data)
    calculate_profile_completion(profile)
    return entry


@transaction.atomic
def update_education(*, profile: JobSeekerProfile, entry_id: int, data: dict[str, Any]) -> Education:
    entry = Education.objects.filter(profile=profile, pk=entry_id).first()
    if entry is None:
        raise NotFoundAppError("Education entry not found.")
    data = dict(data)
    if "education_level_id" in data:
        edu_level = EducationLevel.objects.filter(
            pk=data.pop("education_level_id"), is_active=True
        ).first()
        if edu_level is None:
            raise ValidationAppError("Invalid education level.")
        entry.education_level = edu_level
    for field, value in data.items():
        setattr(entry, field, value)
    if entry.end_year is not None and entry.end_year < entry.start_year:
        raise ValidationAppError(
            "End year cannot precede start year.",
            details=[{"field": "end_year", "message": "Must be >= start_year."}],
        )
    entry.save()
    return entry


@transaction.atomic
def delete_education(*, profile: JobSeekerProfile, entry_id: int) -> None:
    entry = Education.objects.filter(profile=profile, pk=entry_id).first()
    if entry is None:
        raise NotFoundAppError("Education entry not found.")
    entry.delete()
    calculate_profile_completion(profile)


@transaction.atomic
def create_experience(*, profile: JobSeekerProfile, data: dict[str, Any]) -> WorkExperience:
    data = dict(data)
    if data.get("description"):
        data["description"] = sanitize_html(data["description"])
    entry = WorkExperience.objects.create(profile=profile, **data)
    calculate_profile_completion(profile)
    return entry


@transaction.atomic
def update_experience(
    *, profile: JobSeekerProfile, entry_id: int, data: dict[str, Any]
) -> WorkExperience:
    entry = WorkExperience.objects.filter(profile=profile, pk=entry_id).first()
    if entry is None:
        raise NotFoundAppError("Work experience entry not found.")
    data = dict(data)
    if "description" in data and data["description"] is not None:
        data["description"] = sanitize_html(data["description"])
    for field, value in data.items():
        setattr(entry, field, value)
    if entry.end_date is not None and entry.end_date < entry.start_date:
        raise ValidationAppError(
            "End date cannot precede start date.",
            details=[{"field": "end_date", "message": "Must be >= start_date."}],
        )
    entry.save()
    return entry


@transaction.atomic
def delete_experience(*, profile: JobSeekerProfile, entry_id: int) -> None:
    entry = WorkExperience.objects.filter(profile=profile, pk=entry_id).first()
    if entry is None:
        raise NotFoundAppError("Work experience entry not found.")
    entry.delete()
    calculate_profile_completion(profile)
