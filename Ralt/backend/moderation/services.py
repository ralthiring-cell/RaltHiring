"""Trust & Safety services: job moderation queue, reports/appeals, auto-hide, and company KYC."""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from urllib.parse import urlparse

from django.conf import settings
from django.core import signing
from django.db import transaction
from django.http import HttpRequest
from django.utils import timezone

from accounts.models import User
from companies.models import Company, CompanyReview, RecruiterProfile
from core.exceptions import ConflictAppError, NotFoundAppError, ValidationAppError
from core.features import is_feature_enabled
from core.services import record_audit_log
from core.storage import generate_presigned_private_url
from jobs.models import Job
from jobs.services import invalidate_jobs_cache
from moderation.models import (
    CompanyKYCDocument,
    ContentReport,
    JobModerationReview,
    ReportAppeal,
)
from moderation.risk_engine import score_job_risk
from notifications.models import Notification
from notifications.services import create_notification

DOMAIN_OTP_SALT = "ralt.kyc.domain.otp.v1"

REASON_TEMPLATES = {
    "missing_jd": "Job description lacks role responsibilities or requirements.",
    "scam_risk": "Posting triggered automated fraud/fee safety checks.",
    "salary_unrealistic": "Salary range appears unrealistic or inconsistent with experience.",
    "duplicate_listing": "Duplicate of an existing live job from the same company.",
    "policy_violation": "Content violates RALT Hiring posting guidelines.",
    "approved_clean": "Verified compliant and approved for publication.",
}


def compute_job_diff(before: dict[str, Any], after: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Build side-by-side field diff for moderator inspection on job edits."""
    diff: dict[str, dict[str, Any]] = {}
    for key in ("title", "description", "requirements", "salary_min_lpa", "salary_max_lpa", "work_mode"):
        b_val = str(before.get(key, "") or "")
        a_val = str(after.get(key, "") or "")
        if b_val != a_val:
            diff[key] = {"before": b_val[:600], "after": a_val[:600]}
    return diff


@transaction.atomic
def evaluate_job_on_submit(
    *,
    job: Job,
    actor: User,
    requested_status: str,
    before_snapshot: dict[str, Any] | None = None,
    request: HttpRequest | None = None,
) -> dict[str, Any]:
    """Run automated risk scoring & route job to published or pending_review."""
    risk = {"score": 0, "level": "low", "reasons": [], "auto_held": False}
    if is_feature_enabled("RISK_SCORING"):
        risk = score_job_risk(job, persist=True)

    # Draft/closed requests skip approval queue
    if requested_status != Job.Status.PUBLISHED:
        return risk

    if not is_feature_enabled("JOB_MODERATION"):
        return risk

    company = job.company
    is_staff = getattr(actor, "role", "") in {"moderator", "super_admin"}
    is_trusted = company.is_verified or company.verification_level in {
        Company.VerificationLevel.KYC_VERIFIED,
        Company.VerificationLevel.TRUSTED,
    }
    needs_review = risk["auto_held"] or (not is_trusted and not is_staff)

    if needs_review:
        job.status = Job.Status.PENDING_REVIEW
        job.save(update_fields=["status", "updated_at"])
        invalidate_jobs_cache()

        sla_hours = int(getattr(settings, "MODERATION_SLA_HOURS", 24))
        after_snap = {
            "title": job.title,
            "description": job.description,
            "requirements": job.requirements,
            "salary_min_lpa": job.salary_min_lpa,
            "salary_max_lpa": job.salary_max_lpa,
            "work_mode": job.work_mode,
        }
        diff = compute_job_diff(before_snapshot or {}, after_snap) if before_snapshot else {}
        JobModerationReview.objects.create(
            job=job,
            submitted_by=actor,
            decision=JobModerationReview.Decision.PENDING,
            risk_score=risk["score"],
            diff_json=diff,
            sla_due_at=timezone.now() + timedelta(hours=sla_hours),
        )
        record_audit_log(
            actor=actor,
            action="JOB_QUEUED_FOR_MODERATION",
            entity_type="Job",
            entity_id=job.id,
            description=f"risk={risk['score']} auto_held={risk['auto_held']}",
            request=request,
        )
    return risk


@transaction.atomic
def decide_job_moderation(
    *,
    moderator: User,
    job: Job,
    decision: str,
    reason_template: str = "",
    notes: str = "",
    request: HttpRequest | None = None,
) -> JobModerationReview:
    if decision not in {
        JobModerationReview.Decision.APPROVED,
        JobModerationReview.Decision.NEEDS_CHANGES,
        JobModerationReview.Decision.REJECTED,
    }:
        raise ValidationAppError("Invalid moderation decision.")

    now = timezone.now()
    review = (
        JobModerationReview.objects.filter(job=job, decision=JobModerationReview.Decision.PENDING)
        .order_by("-created_at")
        .first()
    )
    if review is None:
        review = JobModerationReview.objects.create(
            job=job,
            submitted_by=job.created_by,
            sla_due_at=now,
        )

    review.reviewer = moderator
    review.decision = decision
    review.reason_template = reason_template[:80]
    review.notes = (notes or REASON_TEMPLATES.get(reason_template, ""))[:500]
    review.decided_at = now
    review.save()

    if decision == JobModerationReview.Decision.APPROVED:
        job.status = Job.Status.PUBLISHED
        if not job.published_at:
            job.published_at = now
    elif decision == JobModerationReview.Decision.NEEDS_CHANGES:
        job.status = Job.Status.NEEDS_CHANGES
    else:
        job.status = Job.Status.REJECTED
    job.save(update_fields=["status", "published_at", "updated_at"])
    invalidate_jobs_cache()

    if job.created_by:
        create_notification(
            user=job.created_by,
            notif_type=Notification.Type.SYSTEM,
            title=f"Job {decision.replace('_', ' ')}: {job.title}",
            body=review.notes or f"Moderation decision: {decision}",
            link="/admin/jobs.html",
            metadata={"job_id": job.id, "decision": decision},
        )

    record_audit_log(
        actor=moderator,
        action="JOB_MODERATION_DECIDED",
        entity_type="Job",
        entity_id=job.id,
        description=f"decision={decision} reason={reason_template}",
        request=request,
    )
    return review


@transaction.atomic
def file_content_report(
    *,
    reporter: User,
    target_type: str,
    target_id: int,
    reason: str,
    details: str = "",
    request: HttpRequest | None = None,
) -> ContentReport:
    if ContentReport.objects.filter(
        reporter=reporter, target_type=target_type, target_id=target_id
    ).exists():
        raise ConflictAppError("You have already reported this item.")

    report = ContentReport.objects.create(
        reporter=reporter,
        target_type=target_type,
        target_id=target_id,
        reason=reason,
        details=(details or "").strip()[:1500],
    )

    # Auto-hide job when unique report threshold is reached
    threshold = int(getattr(settings, "REPORT_AUTO_HIDE_THRESHOLD", 3))
    if target_type == ContentReport.TargetType.JOB:
        unique_count = (
            ContentReport.objects.filter(
                target_type=ContentReport.TargetType.JOB,
                target_id=target_id,
                status__in=[ContentReport.Status.OPEN, ContentReport.Status.UNDER_REVIEW],
            )
            .values("reporter_id")
            .distinct()
            .count()
        )
        if unique_count >= threshold:
            updated = Job.objects.filter(pk=target_id, status=Job.Status.PUBLISHED).update(
                status=Job.Status.PENDING_REVIEW
            )
            if updated:
                report.auto_hidden_triggered = True
                report.save(update_fields=["auto_hidden_triggered", "updated_at"])
                invalidate_jobs_cache()

    record_audit_log(
        actor=reporter,
        action="CONTENT_REPORT_FILED",
        entity_type=target_type,
        entity_id=target_id,
        description=f"reason={reason}",
        request=request,
    )
    return report


@transaction.atomic
def handle_content_report(
    *,
    moderator: User,
    report: ContentReport,
    status: str,
    action_taken: str = "",
    resolution_note: str = "",
    request: HttpRequest | None = None,
) -> ContentReport:
    now = timezone.now()
    if action_taken == "hide_job" and report.target_type == ContentReport.TargetType.JOB:
        Job.objects.filter(pk=report.target_id).update(status=Job.Status.CLOSED)
        invalidate_jobs_cache()
    elif action_taken == "suspend_company" and report.target_type == ContentReport.TargetType.COMPANY:
        Company.objects.filter(pk=report.target_id).update(is_suspended=True, is_verified=False)
        Job.objects.filter(company_id=report.target_id, status=Job.Status.PUBLISHED).update(
            status=Job.Status.CLOSED
        )
        invalidate_jobs_cache()
    elif action_taken == "hide_review" and report.target_type == ContentReport.TargetType.REVIEW:
        CompanyReview.objects.filter(pk=report.target_id).update(status=CompanyReview.Status.REJECTED)
    elif action_taken == "warn_user" and report.target_type == ContentReport.TargetType.USER:
        target_user = User.objects.filter(pk=report.target_id).first()
        if target_user:
            create_notification(
                user=target_user,
                notif_type=Notification.Type.ACCOUNT_SECURITY,
                title="Safety Warning from Moderation Team",
                body=resolution_note or "Your account received a policy warning.",
                link="/user/terms.html",
            )

    report.status = status
    report.action_taken = action_taken[:80]
    report.resolution_note = (resolution_note or "")[:500]
    report.handled_by = moderator
    report.handled_at = now
    report.save()

    record_audit_log(
        actor=moderator,
        action="CONTENT_REPORT_HANDLED",
        entity_type="ContentReport",
        entity_id=report.id,
        description=f"status={status} action={action_taken}",
        request=request,
    )
    return report


@transaction.atomic
def create_domain_kyc_token(*, company: Company, domain_email: str, user: User) -> str:
    """Validate that domain_email matches company.website host and return a signed token."""
    email = domain_email.strip().lower()
    if "@" not in email:
        raise ValidationAppError("Enter a valid corporate email address.")
    email_host = email.split("@", 1)[1]
    if company.website:
        site_host = (urlparse(company.website).hostname or "").lower().removeprefix("www.")
        if site_host and not email_host.endswith(site_host):
            raise ValidationAppError(f"Email domain must match company website ({site_host}).")

    signer = signing.TimestampSigner(salt=DOMAIN_OTP_SALT)
    return signer.sign_object({"company_id": company.id, "email": email, "uid": user.id})


@transaction.atomic
def confirm_domain_kyc_token(*, token: str, user: User) -> Company:
    signer = signing.TimestampSigner(salt=DOMAIN_OTP_SALT)
    try:
        payload = signer.unsign_object(token, max_age=86400)
    except (signing.BadSignature, signing.SignatureExpired) as exc:
        raise ValidationAppError("Invalid or expired domain verification token.") from exc

    company = Company.objects.filter(pk=payload.get("company_id")).first()
    if company is None:
        raise NotFoundAppError("Company not found.")

    CompanyKYCDocument.objects.create(
        company=company,
        uploaded_by=user,
        doc_type=CompanyKYCDocument.DocType.DOMAIN_OTP,
        domain_email=payload.get("email", ""),
        status=CompanyKYCDocument.Status.APPROVED,
        reviewed_at=timezone.now(),
    )
    if company.verification_level == Company.VerificationLevel.UNVERIFIED:
        company.verification_level = Company.VerificationLevel.DOMAIN_VERIFIED
        company.save(update_fields=["verification_level", "updated_at"])
    return company


@transaction.atomic
def review_kyc_document(
    *,
    moderator: User,
    kyc_doc: CompanyKYCDocument,
    status: str,
    note: str = "",
    valid_days: int = 365,
    request: HttpRequest | None = None,
) -> CompanyKYCDocument:
    if status not in {CompanyKYCDocument.Status.APPROVED, CompanyKYCDocument.Status.REJECTED}:
        raise ValidationAppError("KYC status must be 'approved' or 'rejected'.")

    now = timezone.now()
    kyc_doc.status = status
    kyc_doc.reviewed_by = moderator
    kyc_doc.review_note = (note or "")[:300]
    kyc_doc.reviewed_at = now
    if status == CompanyKYCDocument.Status.APPROVED:
        kyc_doc.expires_at = now + timedelta(days=max(30, min(1095, valid_days)))
    kyc_doc.save()

    company = kyc_doc.company
    if status == CompanyKYCDocument.Status.APPROVED:
        company.is_verified = True
        company.verified_at = now
        company.verified_expires_at = kyc_doc.expires_at
        company.verification_level = Company.VerificationLevel.KYC_VERIFIED
        company.save(
            update_fields=[
                "is_verified",
                "verified_at",
                "verified_expires_at",
                "verification_level",
                "updated_at",
            ]
        )

    for rp in RecruiterProfile.objects.filter(company=company).select_related("user"):
        create_notification(
            user=rp.user,
            notif_type=Notification.Type.SYSTEM,
            title=f"KYC Verification {status.title()}: {company.name}",
            body=note or f"Your {kyc_doc.get_doc_type_display()} was {status}.",
            link="/admin/company-kyc.html",
        )

    record_audit_log(
        actor=moderator,
        action="COMPANY_KYC_REVIEWED",
        entity_type="CompanyKYCDocument",
        entity_id=kyc_doc.id,
        description=f"company={company.id} status={status}",
        request=request,
    )
    return kyc_doc


def get_kyc_download_url(kyc_doc: CompanyKYCDocument, requester_id: int) -> dict[str, Any]:
    if not kyc_doc.file:
        return {"download_url": None, "filename": None}
    s3_url = generate_presigned_private_url(kyc_doc.file)
    if s3_url:
        return {"download_url": s3_url, "filename": kyc_doc.original_filename}
    signer = signing.TimestampSigner(salt="ralt.kyc.download.v1")
    token = signer.sign_object({"kyc_id": kyc_doc.id, "uid": requester_id})
    return {
        "download_url": f"/api/v1/moderation/kyc/download/?token={token}",
        "filename": kyc_doc.original_filename,
    }


def create_appeal(
    *,
    appellant: User,
    report_id: int,
    message: str,
    request: HttpRequest | None = None,
) -> ReportAppeal:
    report = ContentReport.objects.filter(pk=report_id).first()
    if report is None:
        raise NotFoundAppError("Report not found.")
    appeal = ReportAppeal.objects.create(
        report=report,
        appellant=appellant,
        message=message.strip()[:1500],
    )
    record_audit_log(
        actor=appellant,
        action="REPORT_APPEAL_CREATED",
        entity_type="ReportAppeal",
        entity_id=appeal.id,
        description=f"report={report.id}",
        request=request,
    )
    return appeal
