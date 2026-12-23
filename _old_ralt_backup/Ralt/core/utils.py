"""General utility helpers for request metadata, slugs, formatting, and async tasks."""
import logging
import secrets
import socket
from typing import Any, Callable
from urllib.parse import urlparse

from django.conf import settings
from django.utils.text import slugify
from kombu.exceptions import OperationalError as BrokerOperationalError

logger = logging.getLogger(__name__)


def _is_broker_reachable() -> bool:
    """Fast 150ms TCP check to avoid 20x Redis retry hangs in local DEBUG dev."""
    broker_url = getattr(settings, "CELERY_BROKER_URL", "")
    if not broker_url.startswith(("redis://", "rediss://")):
        return True
    parsed = urlparse(broker_url)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 6379
    try:
        with socket.create_connection((host, port), timeout=0.15):
            return True
    except OSError:
        return False


def get_client_ip(request) -> str | None:
    """Extract client IP address respecting X-Forwarded-For when behind a proxy."""
    if request is None:
        return None
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        return x_forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def get_user_agent(request) -> str:
    """Extract truncated User-Agent header safely."""
    if request is None:
        return ""
    return (request.META.get("HTTP_USER_AGENT") or "")[:500]


def unique_slugify(model_cls, value: str, slug_field: str = "slug", max_length: int = 180) -> str:
    """Generate a unique slug for a given model instance."""
    normalized = value.replace("++", "pp").replace("#", "sharp").replace(".NET", "dotnet")
    base_slug = slugify(normalized)[: max_length - 12] or "item"
    candidate = base_slug
    manager = getattr(model_cls, "all_objects", model_cls.objects)
    if not manager.filter(**{slug_field: candidate}).exists():
        return candidate
    suffix = secrets.token_hex(4)
    candidate = f"{base_slug}-{suffix}"[:max_length]
    while manager.filter(**{slug_field: candidate}).exists():
        suffix = secrets.token_hex(4)
        candidate = f"{base_slug}-{suffix}"[:max_length]
    return candidate


def format_compact_count(count: int) -> str:
    """Format integer counts like '2.5k+' or '800+' for UI badges."""
    if count >= 1000:
        return f"{count / 1000:.1f}k+".replace(".0k+", "k+")
    return f"{count:,}+" if count >= 100 else str(count)


def dispatch_async_task(task: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
    """Enqueue a Celery task and fall back cleanly to in-process execution in DEBUG if Redis is down."""
    if getattr(settings, "DEBUG", False) and not getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False):
        if not _is_broker_reachable():
            logger.info(
                "Redis broker not reachable in DEBUG mode; executing %s synchronously.",
                getattr(task, "name", task),
            )
            task(*args, **kwargs)
            return

    try:
        task.delay(*args, **kwargs)
    except BrokerOperationalError as exc:
        if getattr(settings, "DEBUG", False):
            logger.warning("Celery broker unavailable in DEBUG mode (%s); running synchronously.", exc)
            task(*args, **kwargs)
        else:
            logger.error("Failed to dispatch Celery task %s: %s", getattr(task, "name", task), exc)
    except Exception as exc:  # pragma: no cover - defensive guard
        logger.exception("Unexpected error dispatching Celery task: %s", exc)
