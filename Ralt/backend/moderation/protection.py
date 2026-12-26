"""Candidate protection helpers: contact PII masking, daily view cap & scraping flags."""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.utils import timezone

from accounts.models import User
from applications.models import Application
from companies.models import Company
from core.exceptions import RateLimitAppError
from core.features import is_feature_enabled
from moderation.models import CandidateViewLog


def mask_email_address(email: str) -> str:
    text = (email or "").strip()
    if "@" not in text:
        return "***"
    local, domain = text.split("@", 1)
    prefix = local[:1] if local else "*"
    return f"{prefix}***@{domain}"


def mask_phone_number(phone: str) -> str:
    text = (phone or "").strip()
    if not text:
        return ""
    digits = "".join(c for c in text if c.isdigit())
    if len(digits) <= 4:
        return "****"
    return f"{'*' * (len(digits) - 4)}{digits[-4:]}"


def has_candidate_applied_to_company(candidate_id: int, company_id: int | None) -> bool:
    if company_id is None:
        return False
    return Application.objects.filter(
        candidate_id=candidate_id,
        job__company_id=company_id,
    ).exists()


def format_candidate_contact(
    *,
    viewer: User,
    candidate: User,
    company_id: int | None,
) -> dict[str, Any]:
    """Return unmasked contact details only for staff or when candidate applied to viewer's company."""
    is_staff = getattr(viewer, "role", "") in {"moderator", "super_admin"}
    applied = is_staff or has_candidate_applied_to_company(candidate.id, company_id)
    if not is_feature_enabled("CANDIDATE_PROTECTION") or applied:
        return {
            "email": candidate.email,
            "phone": candidate.phone,
            "contact_masked": False,
        }
    return {
        "email": mask_email_address(candidate.email),
        "phone": mask_phone_number(candidate.phone),
        "contact_masked": True,
    }


def record_and_enforce_profile_view(
    *,
    recruiter: User,
    candidate: User,
    company: Company | None = None,
) -> dict[str, Any]:
    """Track daily recruiter profile views and block bulk scraping past daily cap."""
    if getattr(recruiter, "role", "") in {"moderator", "super_admin"}:
        return {"views_today": 0, "cap": 9999, "flagged": False}
    if not is_feature_enabled("CANDIDATE_PROTECTION"):
        return {"views_today": 0, "cap": 9999, "flagged": False}

    today = timezone.localdate()
    cap = int(getattr(settings, "RECRUITER_DAILY_PROFILE_VIEW_CAP", 50))
    views_today = CandidateViewLog.objects.filter(recruiter=recruiter, view_date=today).count()
    suspicious = views_today >= int(cap * 0.8)

    if views_today >= cap:
        CandidateViewLog.objects.create(
            recruiter=recruiter,
            company=company,
            candidate=candidate,
            view_date=today,
            flagged_suspicious=True,
        )
        raise RateLimitAppError(
            f"Daily candidate profile view limit ({cap}) reached. Try again tomorrow."
        )

    CandidateViewLog.objects.create(
        recruiter=recruiter,
        company=company,
        candidate=candidate,
        view_date=today,
        flagged_suspicious=suspicious,
    )
    return {"views_today": views_today + 1, "cap": cap, "flagged": suspicious}
