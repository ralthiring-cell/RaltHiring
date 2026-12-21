"""Business logic services for creating and updating notifications."""
from django.shortcuts import get_object_or_404
from django.utils import timezone

from .models import Notification


def create_notification(
    *,
    recipient,
    notification_type: str,
    title: str,
    message: str,
    action_url: str = "",
    metadata: dict | None = None,
) -> Notification:
    """Create an in-app notification for a user."""
    return Notification.objects.create(
        recipient=recipient,
        notification_type=notification_type,
        title=title[:200],
        message=message,
        action_url=action_url[:255],
        metadata=metadata or {},
    )


def mark_notification_read(*, user, notification_id: int) -> Notification:
    """Mark a single notification belonging to user as read."""
    notif = get_object_or_404(Notification, id=notification_id, recipient=user)
    if not notif.is_read:
        notif.is_read = True
        notif.read_at = timezone.now()
        notif.save(update_fields=["is_read", "read_at"])
    return notif


def mark_all_notifications_read(*, user) -> int:
    """Mark all unread notifications for user as read and return updated count."""
    return Notification.objects.filter(recipient=user, is_read=False).update(
        is_read=True,
        read_at=timezone.now(),
    )
