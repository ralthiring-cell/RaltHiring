"""Security headers, request-ID correlation, and slow-query logging middleware."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Callable

from django.conf import settings
from django.db import connection
from django.http import HttpRequest, HttpResponse

logger = logging.getLogger("hirehub.perf")


class RequestIDMiddleware:
    """Attach a correlation ID to every request and echo it via X-Request-ID."""

    header_name = "HTTP_X_REQUEST_ID"
    response_header = "X-Request-ID"

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        incoming = request.META.get(self.header_name, "").strip()
        # Accept only safe bounded correlation IDs
        if incoming and len(incoming) <= 64 and incoming.replace("-", "").replace("_", "").isalnum():
            request_id = incoming
        else:
            request_id = f"req_{uuid.uuid4().hex[:16]}"
        request.request_id = request_id  # type: ignore[attr-defined]
        response = self.get_response(request)
        response[self.response_header] = request_id
        return response


class SecurityHeadersMiddleware:
    """Attach baseline OWASP defensive HTTP headers to every response."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        response.setdefault("X-Content-Type-Options", "nosniff")
        response.setdefault("X-Frame-Options", "DENY")
        response.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        response.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        if request.path.startswith("/api/"):
            response.setdefault("Cache-Control", "no-store")
        return response


class SlowQueryLoggingMiddleware:
    """Log requests whose total DB execution time exceeds SLOW_QUERY_MS."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response
        self.threshold_ms = int(getattr(settings, "SLOW_QUERY_MS", 200))

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if not settings.DEBUG:
            return self.get_response(request)
        start_queries = len(connection.queries)
        start = time.monotonic()
        response = self.get_response(request)
        elapsed_ms = (time.monotonic() - start) * 1000
        query_count = len(connection.queries) - start_queries
        if elapsed_ms >= self.threshold_ms:
            logger.warning(
                "Slow request path=%s method=%s elapsed_ms=%.1f queries=%d request_id=%s",
                request.path,
                request.method,
                elapsed_ms,
                query_count,
                getattr(request, "request_id", ""),
            )
        return response
