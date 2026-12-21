"""Read-only query selectors for notifications."""
from django.db.models import QuerySet

from .models import Notification


def get_user_notifications(user, unread_only: bool | None = None) -> QuerySet[Notification]:
    """Return notifications belonging to the authenticated user."""
    qs = Notification.objects.filter(recipient=user).order_by("-created_at")
    if unread_only is True:
        qs = qs.filter(is_read=False)
    elif unread_only is False:
        qs = qs.filter(is_read=True)
    return qs


def get_unread_count(user) -> int:
    """Return unread notification count for the header bell badge."""
    return Notification.objects.filter(recipient=user, is_read=False).count()
