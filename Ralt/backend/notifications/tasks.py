"""Celery tasks for sending templated HTML emails with EmailLog tracking."""

from __future__ import annotations

import logging
from typing import Any

from celery import shared_task
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.html import strip_tags

from core.logging_utils import mask_email
from notifications.models import EmailLog

logger = logging.getLogger("hirehub.emails")


@shared_task(
    name="notifications.send_templated_email_task",
    bind=True,
    max_retries=2,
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
    """Render an HTML email template, send via Django mail backend, and log result."""
    log_entry = EmailLog.objects.create(
        recipient_email=recipient_email,
        template_name=template_name,
        subject=subject[:200],
        status=EmailLog.Status.QUEUED,
        related_user_id=related_user_id,
    )
    try:
        html_body = render_to_string(template_name, {**context, "subject": subject})
        text_body = strip_tags(html_body)
        msg = EmailMultiAlternatives(
            subject=subject,
            body=text_body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[recipient_email],
        )
        msg.attach_alternative(html_body, "text/html")
        msg.send(fail_silently=False)

        log_entry.status = EmailLog.Status.SENT
        log_entry.sent_at = timezone.now()
        log_entry.save(update_fields=["status", "sent_at", "updated_at"])
        return {"status": "sent", "email_log_id": log_entry.id}
    except Exception as exc:
        logger.exception("Email delivery failed to %s", mask_email(recipient_email))
        log_entry.status = EmailLog.Status.FAILED
        log_entry.error_message = str(exc)[:500]
        log_entry.save(update_fields=["status", "error_message", "updated_at"])
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc) from exc
        return {"status": "failed", "email_log_id": log_entry.id}
