"""Read-only selectors for the notifications app."""

from __future__ import annotations

from django.db.models import QuerySet

from accounts.models import User
from notifications.models import Notification


def get_user_notifications(user: User, unread_only: bool = False) -> QuerySet[Notification]:
    qs = Notification.objects.filter(user=user)
    if unread_only:
        qs = qs.filter(is_read=False)
    return qs.order_by("-created_at")


def get_unread_count(user: User) -> int:
    return Notification.objects.filter(user=user, is_read=False).count()
