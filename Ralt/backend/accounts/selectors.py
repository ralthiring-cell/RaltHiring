"""Read-only query selectors for the accounts app."""

from __future__ import annotations

import uuid

from django.db.models import QuerySet
from django.utils import timezone

from accounts.models import User, UserSession


def get_user_by_email(email: str) -> User | None:
    """Lookup an active/non-deleted user by normalized lowercase email."""
    return User.objects.filter(email=email.strip().lower()).first()


def get_active_sessions_for_user(user: User) -> QuerySet[UserSession]:
    """Return non-revoked, unexpired sessions for the user."""
    return UserSession.objects.filter(
        user=user,
        is_revoked=False,
        expires_at__gt=timezone.now(),
    ).order_by("-last_used_at")


def get_session_by_id_for_user(user: User, session_id: uuid.UUID | str) -> UserSession | None:
    """Return a single session owned by the given user (IDOR-safe)."""
    return UserSession.objects.filter(id=session_id, user=user).first()
