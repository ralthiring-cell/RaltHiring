"""Shared core services including immutable audit logging and client metadata helpers."""

from __future__ import annotations

from typing import Any

from django.http import HttpRequest

from core.models import AuditLog


def get_client_ip(request: HttpRequest | None) -> str | None:
    """Extract client IP address respecting X-Forwarded-For first hop when present."""
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip()[:45]
    remote = request.META.get("REMOTE_ADDR")
    return remote[:45] if remote else None


def get_user_agent(request: HttpRequest | None) -> str:
    """Return bounded User-Agent string from request headers."""
    if request is None:
        return ""
    return (request.META.get("HTTP_USER_AGENT", "") or "")[:300]


def record_audit_log(
    *,
    actor: Any = None,
    action: str,
    entity_type: str,
    entity_id: str | int = "",
    description: str = "",
    changes: dict[str, Any] | None = None,
    request: HttpRequest | None = None,
) -> AuditLog:
    """Append an immutable audit log record without exposing sensitive secrets."""
    sanitized_changes = dict(changes or {})
    for secret_key in ("password", "token", "refresh", "access", "otp", "secret"):
        if secret_key in sanitized_changes:
            sanitized_changes[secret_key] = "[REDACTED]"

    return AuditLog.objects.create(
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        action=action[:80],
        entity_type=entity_type[:80],
        entity_id=str(entity_id)[:64],
        description=description[:500],
        changes=sanitized_changes,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
        request_id=getattr(request, "request_id", "") if request is not None else "",
    )
