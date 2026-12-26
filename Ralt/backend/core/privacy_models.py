"""DPDP Act 2023 privacy models: consent logs, async data exports, and account deletion requests."""

from __future__ import annotations

from django.conf import settings
from django.db import models

from core.models import TimeStampedModel


class ConsentLog(TimeStampedModel):
    """Immutable ledger of user/visitor consent decisions (cookies, privacy, marketing)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="consent_logs",
    )
    anonymous_id = models.CharField(max_length=80, blank=True, db_index=True)
    consent_type = models.CharField(max_length=40, db_index=True)  # cookies, marketing, dpdp_notice
    granted = models.BooleanField(default=False)
    policy_version = models.CharField(max_length=20, default="2026-01")
    preferences = models.JSONField(default=dict, blank=True)
    ip_address = models.CharField(max_length=64, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = "core_consent_log"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "consent_type", "-created_at"], name="idx_consent_user_type"),
        ]

    def __str__(self) -> str:
        return f"Consent({self.consent_type}={self.granted}, u={self.user_id})"


class DataExportRequest(TimeStampedModel):
    """Async 'Download my data' ZIP/JSON export request under DPDP Act 2023."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        READY = "ready", "Ready"
        FAILED = "failed", "Failed"
        EXPIRED = "expired", "Expired"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="data_export_requests",
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    payload_json = models.JSONField(default=dict, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    error_message = models.CharField(max_length=300, blank=True)

    class Meta:
        db_table = "core_data_export_request"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "-created_at"], name="idx_dataexp_user_created")]

    def __str__(self) -> str:
        return f"DataExport #{self.pk} u={self.user_id} ({self.status})"


class AccountDeletionRequest(TimeStampedModel):
    """Self-service account deletion request with configurable grace period & anonymization."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending Grace Period"
        CANCELLED = "cancelled", "Cancelled"
        COMPLETED = "completed", "Completed & Anonymized"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="deletion_requests",
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    reason = models.CharField(max_length=300, blank=True)
    scheduled_for = models.DateTimeField(db_index=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "core_account_deletion_request"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"DeletionReq #{self.pk} u={self.user_id} ({self.status})"
