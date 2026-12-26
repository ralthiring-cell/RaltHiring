"""Services for creating in-app notifications and queueing HTML emails."""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.utils import timezone

from accounts.models import User
from core.exceptions import NotFoundAppError
from notifications.models import Notification
from notifications.tasks import send_templated_email_task


def create_notification(
    *,
    user: User,
    notif_type: str,
    title: str,
    body: str,
    link: str = "",
    metadata: dict[str, Any] | None = None,
    email_subject: str | None = None,
    email_template: str | None = None,
    email_context: dict[str, Any] | None = None,
) -> Notification:
    """Create an in-app notification and optionally schedule an async HTML email."""
    notif = Notification.objects.create(
        user=user,
        notif_type=notif_type,
        title=title[:160],
        body=body[:500],
        link=link[:300],
        metadata=metadata or {},
    )
    if email_template and email_subject:
        ctx = {"recipient_name": user.full_name, **(email_context or {})}
        transaction.on_commit(
            lambda: send_templated_email_task.delay(
                recipient_email=user.email,
                subject=email_subject,
                template_name=email_template,
                context=ctx,
                related_user_id=user.id,
            )
        )
    return notif


def mark_notification_read(*, user: User, notification_id: int) -> Notification:
    notif = Notification.objects.filter(user=user, pk=notification_id).first()
    if notif is None:
        raise NotFoundAppError("Notification not found.")
    if not notif.is_read:
        notif.is_read = True
        notif.read_at = timezone.now()
        notif.save(update_fields=["is_read", "read_at", "updated_at"])
    return notif


def mark_all_read(*, user: User) -> int:
    return Notification.objects.filter(user=user, is_read=False).update(
        is_read=True, read_at=timezone.now()
    )
