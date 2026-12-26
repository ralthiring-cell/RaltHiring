"""Celery tasks for sending templated HTML emails with backoff retries & dead-letter logging."""

from __future__ import annotations

import logging
from typing import Any

from celery import shared_task
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.html import strip_tags

from core.logging_utils import mask_email
from notifications.email_service import EmailService, build_unsubscribe_url
from notifications.models import EmailDeadLetter, EmailLog, EmailPreference

logger = logging.getLogger("hirehub.emails")


def _is_suppressed(email: str, template_name: str) -> bool:
    """Respect hard bounces/complaints and non-security unsubscribe preferences."""
    if any(k in template_name for k in ("password_reset", "verify_email")):
        return False
    pref = EmailPreference.objects.filter(email=email.strip().lower()).first()
    if pref is None:
        return False
    if pref.suppressed:
        return True
    if "alert" in template_name and not pref.job_alerts_enabled:
        return True
    if "application_status" in template_name and not pref.application_updates_enabled:
        return True
    return False


@shared_task(
    name="notifications.send_templated_email_task",
    bind=True,
    max_retries=3,
    default_retry_delay=30,
)
def send_templated_email_task(
    self,
    *,
    recipient_email: str,
    subject: str,
    template_name: str,
    context: dict[str, Any],
    related_user_id: int | None = None,
) -> dict[str, Any]:
    """Render an HTML email template, send via EmailService, retry with backoff, or DLQ."""
    normalized_email = recipient_email.strip().lower()
    if _is_suppressed(normalized_email, template_name):
        logger.info("Skipping suppressed email (%s) to %s", template_name, mask_email(normalized_email))
        return {"status": "suppressed"}

    log_entry = EmailLog.objects.create(
        recipient_email=normalized_email,
        template_name=template_name,
        subject=subject[:200],
        status=EmailLog.Status.QUEUED,
        related_user_id=related_user_id,
    )
    try:
        unsub_url = build_unsubscribe_url(normalized_email, category="all")
        render_ctx = {**context, "subject": subject, "unsubscribe_url": unsub_url}
        html_body = render_to_string(template_name, render_ctx)
        text_body = strip_tags(html_body)
        EmailService.send(
            recipient=normalized_email,
            subject=subject,
            text_body=text_body,
            html_body=html_body,
            unsubscribe_url=unsub_url,
        )

        log_entry.status = EmailLog.Status.SENT
        log_entry.sent_at = timezone.now()
        log_entry.save(update_fields=["status", "sent_at", "updated_at"])
        return {"status": "sent", "email_log_id": log_entry.id}
    except Exception as exc:
        logger.exception("Email delivery failed to %s", mask_email(normalized_email))
        log_entry.status = EmailLog.Status.FAILED
        log_entry.error_message = str(exc)[:500]
        log_entry.save(update_fields=["status", "error_message", "updated_at"])
        attempt_num = int(getattr(self.request, "retries", 0)) + 1
        if self.request.retries < self.max_retries:
            countdown = 30 * (2 ** self.request.retries)  # exponential backoff: 30s, 60s, 120s
            raise self.retry(exc=exc, countdown=countdown) from exc

        EmailDeadLetter.objects.create(
            recipient_email=normalized_email,
            template_name=template_name,
            subject=subject[:200],
            context_json={k: str(v)[:300] for k, v in (context or {}).items()},
            last_error=str(exc)[:1000],
            attempts=attempt_num,
        )
        return {"status": "dead_letter", "email_log_id": log_entry.id}
