"""Business logic services for job seeker profile, skills, education, experience, and resumes."""
import os
import uuid

from django.core.files.storage import default_storage
from django.db import transaction
from django.shortcuts import get_object_or_404

from core.sanitization import sanitize_plain_text
from core.utils import unique_slugify
from core.validators import sanitize_resume_filename, validate_resume_file
from jobs.models import Skill

from .models import Education, JobSeekerProfile, Resume, WorkExperience
from .selectors import calculate_profile_completion, get_or_create_seeker_profile


def refresh_profile_completion(profile: JobSeekerProfile) -> int:
    """Recalculate and persist profile_completion score."""
    return profile.recalculate_completion(save=True)


@transaction.atomic
def update_seeker_profile(*, user, validated_data: dict) -> JobSeekerProfile:
    """Update seeker user basic fields and profile attributes."""
    profile = get_or_create_seeker_profile(user)
    user_changed = False
    for attr in ("first_name", "last_name", "phone"):
        if attr in validated_data:
            setattr(user, attr, validated_data.pop(attr))
            if attr == "phone":
                user.mobile = user.phone
            user_changed = True
    if user_changed:
        if "first_name" in validated_data or "last_name" in validated_data or user.first_name or user.last_name:
            user.full_name = f"{user.first_name} {user.last_name}".strip()[:50]
        user.save()

    skill_names = validated_data.pop("skill_names", None)
    if "current_city" in validated_data and "location" not in validated_data:
        validated_data["location"] = validated_data["current_city"]
    elif "location" in validated_data and "current_city" not in validated_data:
        validated_data["current_city"] = validated_data["location"]

    profile_changed = False
    for attr, val in validated_data.items():
        setattr(profile, attr, val)
        profile_changed = True
    if profile_changed:
        profile.save()

    if skill_names is not None:
        sync_seeker_skills(profile=profile, skill_names=skill_names)
    else:
        refresh_profile_completion(profile)

    return get_or_create_seeker_profile(user)


@transaction.atomic
def sync_seeker_skills(*, profile: JobSeekerProfile, skill_names: list[str]) -> JobSeekerProfile:
    """Attach/replace normalized skills on seeker profile."""
    skills = []
    for name in skill_names:
        clean_name = name.strip()
        if not clean_name:
            continue
        skill = Skill.objects.filter(name__iexact=clean_name).first()
        if skill is None:
            skill = Skill.objects.create(
                name=clean_name[:80],
                slug=unique_slugify(Skill, clean_name, max_length=100),
            )
        skills.append(skill)
    profile.skills.set(skills)
    refresh_profile_completion(profile)
    return profile


@transaction.atomic
def add_seeker_skill(*, profile: JobSeekerProfile, skill_name: str) -> JobSeekerProfile:
    clean_name = skill_name.strip()
    skill = Skill.objects.filter(name__iexact=clean_name).first()
    if skill is None:
        skill = Skill.objects.create(
            name=clean_name[:80],
            slug=unique_slugify(Skill, clean_name, max_length=100),
        )
    profile.skills.add(skill)
    refresh_profile_completion(profile)
    return profile


@transaction.atomic
def remove_seeker_skill(*, profile: JobSeekerProfile, skill_id: int) -> None:
    skill = get_object_or_404(Skill, pk=skill_id)
    profile.skills.remove(skill)
    refresh_profile_completion(profile)


@transaction.atomic
def create_education(*, profile: JobSeekerProfile, validated_data: dict) -> Education:
    edu = Education.objects.create(profile=profile, **validated_data)
    refresh_profile_completion(profile)
    return edu


@transaction.atomic
def update_education(*, profile: JobSeekerProfile, edu_id: int, validated_data: dict) -> Education:
    edu = get_object_or_404(Education, pk=edu_id, profile=profile)
    for attr, val in validated_data.items():
        setattr(edu, attr, val)
    edu.save()
    refresh_profile_completion(profile)
    return edu


@transaction.atomic
def delete_education(*, profile: JobSeekerProfile, edu_id: int) -> None:
    edu = get_object_or_404(Education, pk=edu_id, profile=profile)
    edu.delete()
    refresh_profile_completion(profile)


@transaction.atomic
def create_experience(*, profile: JobSeekerProfile, validated_data: dict) -> WorkExperience:
    exp = WorkExperience.objects.create(profile=profile, **validated_data)
    refresh_profile_completion(profile)
    return exp


@transaction.atomic
def update_experience(*, profile: JobSeekerProfile, exp_id: int, validated_data: dict) -> WorkExperience:
    exp = get_object_or_404(WorkExperience, pk=exp_id, profile=profile)
    for attr, val in validated_data.items():
        setattr(exp, attr, val)
    exp.save()
    refresh_profile_completion(profile)
    return exp


@transaction.atomic
def delete_experience(*, profile: JobSeekerProfile, exp_id: int) -> None:
    exp = get_object_or_404(WorkExperience, pk=exp_id, profile=profile)
    exp.delete()
    refresh_profile_completion(profile)


def replace_resume(user, file, title: str = "") -> Resume:
    """Safely validate and replace a candidate's single resume.

    Order:
      1. Validate new file FIRST (before touching DB or storage).
      2. Inside transaction.atomic(), lock the profile & existing resume row with select_for_update().
      3. Save new file to storage under resumes/<user_id>/<uuid>.<ext>.
      4. Delete old Resume row (post_delete schedules old file removal on_commit) and save new Resume row.
         If DB save fails, delete the newly written file and roll back so the old resume stays untouched.
    """
    validate_resume_file(file)
    orig_name = sanitize_resume_filename(getattr(file, "name", "") or "resume.pdf")
    _, ext = os.path.splitext(orig_name.lower())
    clean_title = sanitize_plain_text(title or "")[:100]
    if not clean_title:
        clean_title = orig_name[:100]
    detected_mime = getattr(file, "_detected_mime_type", "application/octet-stream")[:120]

    with transaction.atomic():
        profile, _ = JobSeekerProfile.objects.get_or_create(user=user)
        profile = JobSeekerProfile.objects.select_for_update().get(pk=profile.pk)
        old_resume = Resume.objects.select_for_update().filter(profile=profile).first()
        replaced_previous = old_resume is not None

        target_path = f"resumes/{user.id}/{uuid.uuid4().hex}{ext}"
        file.seek(0)
        saved_path = default_storage.save(target_path, file)

        try:
            if old_resume is not None:
                old_resume.delete()

            resume = Resume.objects.create(
                profile=profile,
                title=clean_title,
                file=saved_path,
                original_filename=orig_name,
                file_size=file.size,
                mime_type=detected_mime,
            )
        except Exception:
            try:
                default_storage.delete(saved_path)
            except FileNotFoundError:
                pass
            raise

        refresh_profile_completion(profile)
        resume._replaced_previous = replaced_previous
        return resume


@transaction.atomic
def delete_resume(*, profile: JobSeekerProfile, resume_id: int | None = None) -> bool:
    """Delete the candidate's single resume row (signal cleans up file on commit)."""
    qs = Resume.objects.select_for_update().filter(profile=profile)
    if resume_id is not None:
        resume = get_object_or_404(qs, pk=resume_id)
    else:
        resume = qs.first()
        if resume is None:
            return False
    resume.delete()
    refresh_profile_completion(profile)
    return True
