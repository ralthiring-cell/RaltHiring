"""Centralized feature-flag helper sourced from FEATURE_<NAME> environment settings."""

from __future__ import annotations

from django.conf import settings

from core.exceptions import NotFoundAppError


def is_feature_enabled(name: str, default: bool = True) -> bool:
    """Return whether FEATURE_<NAME> is enabled in settings."""
    key = name.upper().removeprefix("FEATURE_")
    flags = getattr(settings, "FEATURE_FLAGS", {})
    if key in flags:
        return bool(flags[key])
    return bool(getattr(settings, f"FEATURE_{key}", default))


def require_feature(name: str) -> None:
    """Raise a 404 envelope when a gated feature flag is disabled."""
    if not is_feature_enabled(name, default=False):
        raise NotFoundAppError(
            f"Feature '{name.upper()}' is currently disabled.",
            code="FEATURE_DISABLED",
        )
