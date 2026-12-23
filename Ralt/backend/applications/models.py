"""Applications, screening answers, immutable status history, and recruiter notes."""

from __future__ import annotations

from django.conf import settings
from django.db import models

from core.models import SoftDeleteModel, TimeStampedModel
from jobs.models import Job, ScreeningQuestion
from profiles.models import Resume


class Application(SoftDeleteModel):
    """Candidate application to a specific job with duplicate-apply DB constraint."""

    class Status(models.TextChoices):
        APPLIED = "applied", "Applied"
        VIEWED = "viewed", "Viewed"
        SHORTLISTED = "shortlisted", "Shortlisted"
        INTERVIEW = "interview", "Interview"
        OFFERED = "offered", "Offered"
        REJECTED = "rejected", "Rejected"
        WITHDRAWN = "withdrawn", "Withdrawn"

    ALLOWED_TRANSITIONS: dict[str, set[str]] = {
        Status.APPLIED: {Status.VIEWED, Status.SHORTLISTED, Status.REJECTED, Status.WITHDRAWN},
        Status.VIEWED: {Status.SHORTLISTED, Status.INTERVIEW, Status.REJECTED, Status.WITHDRAWN},
        Status.SHORTLISTED: {Status.INTERVIEW, Status.OFFERED, Status.REJECTED, Status.WITHDRAWN},
        Status.INTERVIEW: {Status.OFFERED, Status.REJECTED, Status.WITHDRAWN},
        Status.OFFERED: {Status.REJECTED, Status.WITHDRAWN},
        Status.REJECTED: set(),
        Status.WITHDRAWN: set(),
    }

    job = models.ForeignKey(Job, on_delete=models.PROTECT, related_name="applications")
    candidate = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="applications",
    )
    resume = models.ForeignKey(
        Resume,
        on_delete=models.PROTECT,
        related_name="applications",
    )
    cover_letter = models.TextField(max_length=4000, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.APPLIED)
    status_updated_at = models.DateTimeField(auto_now_add=True)
    source = models.CharField(max_length=40, default="web")
    expected_ctc_lpa = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    notice_period_snapshot = models.CharField(max_length=30, blank=True)
    withdrawn_at = models.DateTimeField(null=True, blank=True)
    withdrawal_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = "applications_application"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["job", "candidate"], name="uniq_application_job_candidate"
            ),
        ]
        indexes = [
            models.Index(
                fields=["candidate", "status", "-created_at"], name="idx_app_candidate_status"
            ),
            models.Index(fields=["job", "status", "-created_at"], name="idx_app_job_status"),
        ]

    def __str__(self) -> str:
        return f"Application #{self.pk}: {self.candidate_id} -> {self.job_id} ({self.status})"


class ScreeningAnswer(TimeStampedModel):
    """Candidate response to a job's screening question."""

    application = models.ForeignKey(
        Application, on_delete=models.CASCADE, related_name="screening_answers"
    )
    question = models.ForeignKey(
        ScreeningQuestion, on_delete=models.PROTECT, related_name="answers"
    )
    answer_text = models.TextField(max_length=2000)

    class Meta:
        db_table = "applications_screening_answer"
        constraints = [
            models.UniqueConstraint(
                fields=["application", "question"], name="uniq_answer_app_question"
            )
        ]

    def __str__(self) -> str:
        return f"Answer for app={self.application_id} q={self.question_id}"


class ApplicationStatusHistory(TimeStampedModel):
    """Immutable log of every pipeline status transition (who/when/note)."""

    application = models.ForeignKey(
        Application, on_delete=models.CASCADE, related_name="status_history"
    )
    from_status = models.CharField(max_length=20, blank=True)
    to_status = models.CharField(max_length=20, choices=Application.Status.choices)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="application_status_changes",
    )
    note = models.CharField(max_length=500, blank=True)

    class Meta:
        db_table = "applications_status_history"
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["application", "-created_at"], name="idx_apphist_app_created"
            ),
        ]

    def __str__(self) -> str:
        return f"App {self.application_id}: {self.from_status or 'NEW'} -> {self.to_status}"


class RecruiterNote(TimeStampedModel):
    """Internal recruiter/moderator note on an application (never shown to candidates)."""

    application = models.ForeignKey(
        Application, on_delete=models.CASCADE, related_name="recruiter_notes"
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="recruiter_notes",
    )
    body = models.TextField(max_length=2000)

    class Meta:
        db_table = "applications_recruiter_note"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Note #{self.pk} on App {self.application_id}"
