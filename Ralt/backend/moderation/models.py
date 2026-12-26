"""Trust & Safety models: job moderation, risk scoring, reports/appeals, KYC, and view caps."""

from __future__ import annotations

import uuid
from pathlib import Path

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from companies.models import Company
from core.models import SoftDeleteModel, TimeStampedModel
from jobs.models import Job


def get_kyc_private_storage():
    from core.storage import get_private_storage

    return get_private_storage()


def kyc_upload_path(instance: CompanyKYCDocument, filename: str) -> str:
    ext = Path(filename).suffix.lower()[:10]
    return f"kyc/{instance.company_id}/{uuid.uuid4().hex}{ext}"


class BlocklistEntry(TimeStampedModel):
    """Blocked URLs, email domains, phones, or scam phrases evaluated by the risk engine."""

    class Kind(models.TextChoices):
        DOMAIN = "domain", "Domain / URL"
        PHONE = "phone", "Phone Number"
        KEYWORD = "keyword", "Keyword / Phrase"
        EMAIL = "email", "Email Address"

    kind = models.CharField(max_length=20, choices=Kind.choices)
    value = models.CharField(max_length=200)
    reason = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )

    class Meta:
        db_table = "moderation_blocklist"
        constraints = [
            models.UniqueConstraint(fields=["kind", "value"], name="uniq_blocklist_kind_value")
        ]
        indexes = [models.Index(fields=["kind", "is_active"], name="idx_blocklist_kind_active")]

    def __str__(self) -> str:
        return f"{self.kind}:{self.value}"


class RiskAssessment(TimeStampedModel):
    """Automated risk score and signals captured on every job create/edit."""

    class Level(models.TextChoices):
        LOW = "low", "Low"
        MEDIUM = "medium", "Medium"
        HIGH = "high", "High"

    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="risk_assessments")
    score = models.PositiveSmallIntegerField(
        default=0, validators=[MinValueValidator(0), MaxValueValidator(100)]
    )
    level = models.CharField(max_length=16, choices=Level.choices, default=Level.LOW)
    reasons = models.JSONField(default=list, blank=True)
    duplicate_of_job_id = models.PositiveIntegerField(null=True, blank=True)
    auto_held = models.BooleanField(default=False)
    fingerprint = models.CharField(max_length=64, blank=True, db_index=True)

    class Meta:
        db_table = "moderation_risk_assessment"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["job", "-created_at"], name="idx_risk_job_created")]

    def __str__(self) -> str:
        return f"Risk(job={self.job_id}, score={self.score}, {self.level})"


class JobModerationReview(TimeStampedModel):
    """Moderation queue entry tracking SLA, edit diffs, decision, and reviewer notes."""

    class Decision(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        NEEDS_CHANGES = "needs_changes", "Needs Changes"
        REJECTED = "rejected", "Rejected"

    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="moderation_reviews")
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="submitted_job_reviews",
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="decided_job_reviews",
    )
    decision = models.CharField(max_length=20, choices=Decision.choices, default=Decision.PENDING)
    reason_template = models.CharField(max_length=80, blank=True)
    notes = models.CharField(max_length=500, blank=True)
    diff_json = models.JSONField(default=dict, blank=True)
    risk_score = models.PositiveSmallIntegerField(default=0)
    sla_due_at = models.DateTimeField(db_index=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "moderation_job_review"
        ordering = ["sla_due_at", "-created_at"]
        indexes = [
            models.Index(fields=["decision", "sla_due_at"], name="idx_modjob_dec_sla"),
            models.Index(fields=["job", "-created_at"], name="idx_modjob_job_created"),
        ]

    def __str__(self) -> str:
        return f"ModReview(job={self.job_id}, {self.decision})"


class ContentReport(SoftDeleteModel):
    """User report against a job, company, user, or review with auto-hide threshold."""

    class TargetType(models.TextChoices):
        JOB = "job", "Job"
        COMPANY = "company", "Company"
        USER = "user", "User"
        REVIEW = "review", "Company Review"

    class Reason(models.TextChoices):
        SCAM_FEE = "scam_fee", "Asking for Money / Fee"
        FAKE_JOB = "fake_job", "Fake / Misleading Listing"
        HARASSMENT = "harassment", "Harassment / Abuse"
        SPAM = "spam", "Spam / Duplicate"
        INACCURATE = "inaccurate", "Inaccurate Information"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        UNDER_REVIEW = "under_review", "Under Review"
        RESOLVED = "resolved", "Resolved"
        DISMISSED = "dismissed", "Dismissed"

    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="filed_reports",
    )
    target_type = models.CharField(max_length=20, choices=TargetType.choices)
    target_id = models.PositiveIntegerField()
    reason = models.CharField(max_length=30, choices=Reason.choices)
    details = models.TextField(max_length=1500, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    action_taken = models.CharField(max_length=80, blank=True)
    resolution_note = models.CharField(max_length=500, blank=True)
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="handled_reports",
    )
    handled_at = models.DateTimeField(null=True, blank=True)
    auto_hidden_triggered = models.BooleanField(default=False)

    class Meta:
        db_table = "moderation_content_report"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["target_type", "target_id", "status"], name="idx_rep_target_status"),
            models.Index(fields=["status", "-created_at"], name="idx_rep_status_created"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["reporter", "target_type", "target_id"],
                name="uniq_report_per_reporter_target",
            )
        ]

    def __str__(self) -> str:
        return f"Report({self.target_type}:{self.target_id}, {self.reason})"


class ReportAppeal(TimeStampedModel):
    """Appeal filed by a company/user contesting a moderation decision or report action."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        UPHELD = "upheld", "Decision Upheld"
        OVERTURNED = "overturned", "Appeal Approved (Overturned)"

    report = models.ForeignKey(ContentReport, on_delete=models.CASCADE, related_name="appeals")
    appellant = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="report_appeals"
    )
    message = models.TextField(max_length=1500)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_appeals",
    )
    review_note = models.CharField(max_length=500, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "moderation_report_appeal"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Appeal #{self.pk} on Report {self.report_id} ({self.status})"


class CompanyKYCDocument(SoftDeleteModel):
    """Private GST/CIN/Incorporation document for employer verification."""

    class DocType(models.TextChoices):
        GST = "gst", "GST Certificate"
        CIN = "cin", "CIN / MCA Extract"
        INCORPORATION = "incorporation", "Certificate of Incorporation"
        DOMAIN_OTP = "domain_otp", "Company Domain Email Verification"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending Review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name="kyc_documents")
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="uploaded_kyc_docs"
    )
    doc_type = models.CharField(max_length=24, choices=DocType.choices)
    document_number = models.CharField(max_length=80, blank=True)
    file = models.FileField(storage=get_kyc_private_storage, upload_to=kyc_upload_path, null=True, blank=True)
    original_filename = models.CharField(max_length=255, blank=True)
    domain_email = models.EmailField(max_length=254, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_kyc_docs",
    )
    review_note = models.CharField(max_length=300, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "moderation_company_kyc"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["company", "status"], name="idx_kyc_company_status")]

    def __str__(self) -> str:
        return f"KYC({self.company_id}, {self.doc_type}, {self.status})"


class CandidateViewLog(TimeStampedModel):
    """Per-day recruiter profile/contact view log for anti-scraping caps and suspicious flags."""

    recruiter = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="candidate_views"
    )
    company = models.ForeignKey(
        Company, on_delete=models.CASCADE, null=True, blank=True, related_name="candidate_views"
    )
    candidate = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile_views_by_recruiters"
    )
    view_date = models.DateField(db_index=True)
    flagged_suspicious = models.BooleanField(default=False)

    class Meta:
        db_table = "moderation_candidate_view_log"
        indexes = [
            models.Index(fields=["recruiter", "view_date"], name="idx_cview_rec_date"),
        ]

    def __str__(self) -> str:
        return f"View(rec={self.recruiter_id} -> cand={self.candidate_id} on {self.view_date})"
