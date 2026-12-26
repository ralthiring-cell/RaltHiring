"""In-app notifications, outbound email audit logs, and job alert delivery tracking."""

from __future__ import annotations

from django.conf import settings
from django.db import models

from core.models import TimeStampedModel
from jobs.models import Job, JobAlert


class Notification(TimeStampedModel):
    """In-app notification item displayed in the navbar bell dropdown and center page."""

    class Type(models.TextChoices):
        APPLICATION_STATUS = "application_status", "Application Status"
        NEW_APPLICATION = "new_application", "New Application"
        INTERVIEW_SCHEDULED = "interview_scheduled", "Interview Scheduled"
        JOB_ALERT = "job_alert", "Job Alert Match"
        REVIEW_MODERATED = "review_moderated", "Review Moderated"
        SKILL_BADGE = "skill_badge", "Skill Badge Earned"
        ACCOUNT_SECURITY = "account_security", "Account Security"
        SYSTEM = "system", "System"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    notif_type = models.CharField(max_length=30, choices=Type.choices, default=Type.SYSTEM)
    title = models.CharField(max_length=160)
    body = models.CharField(max_length=500)
    link = models.CharField(max_length=300, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "notifications_notification"
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["user", "is_read", "-created_at"], name="idx_notif_user_read_created"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.title} -> {self.user_id}"


class EmailLog(TimeStampedModel):
    """Append-only record of outbound transactional and digest emails."""

    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"

    recipient_email = models.EmailField(max_length=254, db_index=True)
    template_name = models.CharField(max_length=120)
    subject = models.CharField(max_length=200)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.QUEUED)
    sent_at = models.DateTimeField(null=True, blank=True)
    error_message = models.TextField(blank=True)
    related_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="email_logs",
    )

    class Meta:
        db_table = "notifications_email_log"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.template_name} -> {self.recipient_email} ({self.status})"


class JobAlertDelivery(TimeStampedModel):
    """Deduplication log guaranteeing an alert never delivers the same job twice."""

    alert = models.ForeignKey(JobAlert, on_delete=models.CASCADE, related_name="deliveries")
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="alert_deliveries")
    delivered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "notifications_alert_delivery"
        constraints = [
            models.UniqueConstraint(fields=["alert", "job"], name="uniq_alert_job_delivery")
        ]

    def __str__(self) -> str:
        return f"Alert {self.alert_id} -> Job {self.job_id}"


class EmailPreference(TimeStampedModel):
    """Per-email suppression and communication preferences (unsubscribe + bounce/complaint)."""

    email = models.EmailField(max_length=254, unique=True)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="email_preference",
    )
    job_alerts_enabled = models.BooleanField(default=True)
    marketing_enabled = models.BooleanField(default=True)
    application_updates_enabled = models.BooleanField(default=True)
    suppressed = models.BooleanField(default=False)
    suppression_reason = models.CharField(max_length=120, blank=True)
    unsubscribed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "notifications_email_preference"

    def __str__(self) -> str:
        return f"EmailPref({self.email}, suppressed={self.suppressed})"


class EmailDeadLetter(TimeStampedModel):
    """Dead-letter queue capturing emails that exhausted all Celery retries."""

    recipient_email = models.EmailField(max_length=254, db_index=True)
    template_name = models.CharField(max_length=120)
    subject = models.CharField(max_length=200)
    context_json = models.JSONField(default=dict, blank=True)
    last_error = models.TextField(blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    resolved = models.BooleanField(default=False)

    class Meta:
        db_table = "notifications_email_dead_letter"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["resolved", "-created_at"], name="idx_email_dlq_res")]

    def __str__(self) -> str:
        return f"DLQ #{self.pk}: {self.subject[:40]}"


class EmailWebhookEvent(TimeStampedModel):
    """Idempotent log of email provider bounce/complaint events (replay protection)."""

    event_id = models.CharField(max_length=120, unique=True)
    provider = models.CharField(max_length=40, default="generic")
    event_type = models.CharField(max_length=40)
    recipient_email = models.EmailField(max_length=254, db_index=True)
    payload = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "notifications_email_webhook_event"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.provider}:{self.event_type}:{self.event_id}"
