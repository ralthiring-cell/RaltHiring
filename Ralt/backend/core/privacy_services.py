"""DPDP Act 2023 privacy services: consent recording, data portability export, and anonymization."""

from __future__ import annotations

import io
import json
import uuid
import zipfile
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.db import transaction
from django.http import HttpRequest
from django.utils import timezone

from accounts.models import User, UserSession
from applications.models import Application
from core.exceptions import ConflictAppError, NotFoundAppError
from core.privacy_models import AccountDeletionRequest, ConsentLog, DataExportRequest
from core.services import record_audit_log
from notifications.models import Notification
from profiles.assessment_models import VerifiedSkillBadge
from profiles.models import Education, JobSeekerProfile, Resume, WorkExperience


def record_consent(
    *,
    consent_type: str,
    granted: bool,
    policy_version: str = "2026-01",
    preferences: dict[str, Any] | None = None,
    anonymous_id: str = "",
    user: User | None = None,
    request: HttpRequest | None = None,
) -> ConsentLog:
    ip = ""
    ua = ""
    if request is not None:
        ip = str(request.META.get("REMOTE_ADDR", ""))[:64]
        ua = str(request.META.get("HTTP_USER_AGENT", ""))[:255]
    return ConsentLog.objects.create(
        user=user if (user and user.is_authenticated) else None,
        anonymous_id=(anonymous_id or "")[:80],
        consent_type=consent_type[:40],
        granted=bool(granted),
        policy_version=policy_version[:20],
        preferences=preferences or {},
        ip_address=ip,
        user_agent=ua,
    )


def build_user_export_bundle(user: User) -> dict[str, Any]:
    """Assemble all personal data owned by a user into a portable JSON dictionary."""
    profile = JobSeekerProfile.objects.filter(user=user).select_related("location").first()
    profile_data: dict[str, Any] | None = None
    if profile:
        profile_data = {
            "headline": profile.headline,
            "summary": profile.summary,
            "location": profile.location.city if profile.location else None,
            "total_experience_years": str(profile.total_experience_years),
            "current_ctc_lpa": str(profile.current_ctc_lpa) if profile.current_ctc_lpa is not None else None,
            "expected_ctc_lpa": str(profile.expected_ctc_lpa) if profile.expected_ctc_lpa is not None else None,
            "notice_period": profile.notice_period,
            "linkedin_url": profile.linkedin_url,
            "github_url": profile.github_url,
            "portfolio_url": profile.portfolio_url,
            "it_skills": profile.it_skills,
            "projects": profile.projects,
            "accomplishments": profile.accomplishments,
            "career_profile": profile.career_profile,
            "personal_details": profile.personal_details,
            "languages": profile.languages,
            "diversity_info": profile.diversity_info,
            "resumes": list(
                Resume.objects.filter(profile=profile).values("title", "original_filename", "mime_type", "created_at")
            ),
            "education": list(
                Education.objects.filter(profile=profile).values("institution", "field_of_study", "start_year", "end_year")
            ),
            "experience": list(
                WorkExperience.objects.filter(profile=profile).values("company_name", "job_title", "start_date", "end_date")
            ),
        }

    applications = [
        {
            "id": a.id,
            "job_title": a.job.title,
            "company": a.job.company.name,
            "status": a.status,
            "expected_ctc_lpa": str(a.expected_ctc_lpa) if a.expected_ctc_lpa is not None else None,
            "created_at": a.created_at.isoformat(),
        }
        for a in Application.objects.filter(candidate=user).select_related("job", "job__company")
    ]
    badges = [
        {"skill": b.skill.name, "best_score_pct": b.best_score_pct, "earned_at": b.earned_at.isoformat()}
        for b in VerifiedSkillBadge.objects.filter(user=user).select_related("skill")
    ]
    consents = [
        {
            "consent_type": c.consent_type,
            "granted": c.granted,
            "policy_version": c.policy_version,
            "created_at": c.created_at.isoformat(),
        }
        for c in ConsentLog.objects.filter(user=user)[:100]
    ]
    notifications = [
        {"title": n.title, "body": n.body, "created_at": n.created_at.isoformat()}
        for n in Notification.objects.filter(user=user)[:100]
    ]

    return {
        "exported_at": timezone.now().isoformat(),
        "account": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "phone": user.phone,
            "role": user.role,
            "created_at": user.created_at.isoformat(),
        },
        "profile": profile_data,
        "applications": applications,
        "verified_badges": badges,
        "consent_history": consents,
        "notifications": notifications,
    }


def build_export_zip_bytes(export_req: DataExportRequest) -> bytes:
    """Serialize a ready DataExportRequest into an in-memory ZIP archive."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "ralt_my_data.json",
            json.dumps(export_req.payload_json, indent=2, default=str),
        )
    return buf.getvalue()


@transaction.atomic
def request_account_deletion(
    *,
    user: User,
    reason: str = "",
    request: HttpRequest | None = None,
) -> AccountDeletionRequest:
    existing = AccountDeletionRequest.objects.filter(
        user=user, status=AccountDeletionRequest.Status.PENDING
    ).first()
    if existing:
        raise ConflictAppError("An account deletion request is already pending.")

    grace_days = int(getattr(settings, "ACCOUNT_DELETE_GRACE_DAYS", 14))
    scheduled_for = timezone.now() + timedelta(days=grace_days)
    req = AccountDeletionRequest.objects.create(
        user=user,
        reason=(reason or "").strip()[:300],
        scheduled_for=scheduled_for,
        status=AccountDeletionRequest.Status.PENDING,
    )
    record_audit_log(
        actor=user,
        action="ACCOUNT_DELETION_REQUESTED",
        entity_type="AccountDeletionRequest",
        entity_id=req.id,
        description=f"scheduled_for={scheduled_for.isoformat()}",
        request=request,
    )
    return req


@transaction.atomic
def cancel_account_deletion(*, user: User, request: HttpRequest | None = None) -> AccountDeletionRequest:
    req = AccountDeletionRequest.objects.filter(
        user=user, status=AccountDeletionRequest.Status.PENDING
    ).first()
    if req is None:
        raise NotFoundAppError("No pending account deletion request found.")
    req.status = AccountDeletionRequest.Status.CANCELLED
    req.cancelled_at = timezone.now()
    req.save(update_fields=["status", "cancelled_at", "updated_at"])
    record_audit_log(
        actor=user,
        action="ACCOUNT_DELETION_CANCELLED",
        entity_type="AccountDeletionRequest",
        entity_id=req.id,
        request=request,
    )
    return req


@transaction.atomic
def anonymize_user_account(user: User) -> None:
    """Irreversibly anonymize PII while retaining legal/audit-minimal foreign keys."""
    tombstone = uuid.uuid4().hex[:12]
    user.email = f"deleted-{tombstone}@anonymized.invalid"
    user.full_name = "Deleted User"
    user.phone = ""
    user.is_active = False
    user.is_deleted = True
    user.deleted_at = timezone.now()
    user.set_unusable_password()
    user.save()

    UserSession.objects.filter(user=user, is_revoked=False).update(
        is_revoked=True,
        revoked_at=timezone.now(),
        revoked_reason="account_deleted",
    )
    profile = JobSeekerProfile.objects.filter(user=user).first()
    if profile:
        profile.headline = ""
        profile.summary = ""
        profile.linkedin_url = ""
        profile.github_url = ""
        profile.portfolio_url = ""
        profile.personal_details = {}
        profile.diversity_info = {}
        profile.is_deleted = True
        profile.deleted_at = timezone.now()
        profile.save()
