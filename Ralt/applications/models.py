"""Application and ApplicationStatusHistory models."""
import os
import uuid

from django.conf import settings
from django.db import models

from core.choices import ApplicationStatus
from core.models import SoftDeleteModel


def application_resume_snapshot_path(instance, filename: str) -> str:
    """Store immutable per-application resume snapshot under applications/<application_id>/<uuid>.<ext>."""
    _, ext = os.path.splitext(os.path.basename(filename or ""))
    app_id = instance.pk or "pending"
    return f"applications/{app_id}/{uuid.uuid4().hex}{ext.lower()}"


class Application(SoftDeleteModel):
    """Job application submitted by a Job Seeker for a specific Job."""

    job = models.ForeignKey(
        "jobs.Job",
        on_delete=models.CASCADE,
        related_name="applications",
    )
    applicant = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="applications",
    )
    resume_snapshot = models.FileField(
        upload_to=application_resume_snapshot_path,
        null=True,
        blank=True,
    )
    resume_original_filename = models.CharField(max_length=255, blank=True, default="")
    resume_mime_type = models.CharField(max_length=120, blank=True, default="")
    resume_file_size = models.PositiveIntegerField(default=0)
    cover_note = models.TextField(blank=True, default="")
    current_location = models.CharField(max_length=120, blank=True, default="")
    notice_period = models.CharField(max_length=30, blank=True, default="")
    expected_salary_lpa = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True
    )
    status = models.CharField(
        max_length=20,
        choices=ApplicationStatus.choices,
        default=ApplicationStatus.APPLIED,
        db_index=True,
    )
    match_score = models.PositiveSmallIntegerField(null=True, blank=True)
    viewed_at = models.DateTimeField(null=True, blank=True, db_index=True)
    employer_notes = models.TextField(blank=True, default="")
    applied_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "applications"
        ordering = ["-applied_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["job", "applicant"],
                name="uq_application_job_applicant",
            ),
        ]
        indexes = [
            models.Index(
                fields=["applicant", "-applied_at"],
                name="idx_app_applicant_date",
            ),
            models.Index(fields=["job", "status"], name="idx_app_job_status"),
        ]

    def __str__(self) -> str:
        return f"App#{self.pk}: {self.applicant_id} -> {self.job_id} ({self.status})"


class ApplicationStatusHistory(models.Model):
    """Audit trail of every status transition on an Application."""

    application = models.ForeignKey(
        Application,
        on_delete=models.CASCADE,
        related_name="status_history",
    )
    from_status = models.CharField(max_length=20, blank=True, default="")
    to_status = models.CharField(max_length=20, choices=ApplicationStatus.choices)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="application_status_changes",
    )
    note = models.TextField(blank=True, default="")
    changed_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "application_status_history"
        ordering = ["-changed_at"]

    def __str__(self) -> str:
        return f"App#{self.application_id}: {self.from_status} -> {self.to_status}"
