"""Prometheus metrics registry & endpoint (gracefully degrades if prometheus_client missing)."""

from __future__ import annotations

import hmac
import re
import time

from django.conf import settings
from django.db import connections
from django.http import HttpResponse
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.views import APIView

from core.features import is_feature_enabled

try:
    from prometheus_client import (
        CONTENT_TYPE_LATEST,
        Counter,
        Gauge,
        Histogram,
        generate_latest,
    )

    _PROM_OK = True
    HTTP_REQUESTS_TOTAL = Counter(
        "ralt_http_requests_total",
        "Total HTTP requests served by RALT Hiring API",
        ["method", "route", "status"],
    )
    HTTP_REQUEST_DURATION = Histogram(
        "ralt_http_request_duration_seconds",
        "HTTP request latency in seconds",
        ["method", "route"],
        buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
    )
    DB_ACTIVE_CONNECTIONS = Gauge(
        "ralt_db_connections_open",
        "Open Django DB connections in current worker process",
    )
    CELERY_QUEUE_DEPTH = Gauge(
        "ralt_celery_queue_depth",
        "Approximate Redis Celery queue depth (default queue)",
    )
except ImportError:  # pragma: no cover
    _PROM_OK = False

_ID_SEG_RE = re.compile(r"/\d+(?=/|$)")


def normalize_route(path: str) -> str:
    """Collapse numeric IDs to prevent high-cardinality Prometheus label explosion."""
    return _ID_SEG_RE.sub("/:id", path)[:80]


def observe_request(method: str, path: str, status_code: int, duration_s: float) -> None:
    if not _PROM_OK or not is_feature_enabled("OBSERVABILITY"):
        return
    route = normalize_route(path)
    HTTP_REQUESTS_TOTAL.labels(method=method, route=route, status=str(status_code)).inc()
    HTTP_REQUEST_DURATION.labels(method=method, route=route).observe(duration_s)


def _refresh_gauges() -> None:
    if not _PROM_OK:
        return
    open_conns = sum(1 for conn in connections.all(initialized_only=True) if conn.connection is not None)
    DB_ACTIVE_CONNECTIONS.set(open_conns)

    # Best-effort Redis Celery queue depth
    try:
        broker_url = getattr(settings, "CELERY_BROKER_URL", "")
        if broker_url.startswith("redis://"):
            import redis

            client = redis.from_url(broker_url, socket_timeout=1.0)
            CELERY_QUEUE_DEPTH.set(int(client.llen("celery") or 0))
    except Exception:
        CELERY_QUEUE_DEPTH.set(-1)


class MetricsMiddleware:
    """Lightweight WSGI middleware recording request latency & status counts."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start = time.perf_counter()
        response = self.get_response(request)
        duration = time.perf_counter() - start
        if not request.path.startswith("/metrics"):
            observe_request(request.method, request.path, response.status_code, duration)
        return response


class PrometheusMetricsView(APIView):
    """Scrape endpoint for Prometheus (optionally bearer-token protected via PROMETHEUS_METRICS_TOKEN)."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []

    def get(self, request: Request) -> HttpResponse:
        if not is_feature_enabled("OBSERVABILITY") or not _PROM_OK:
            return HttpResponse("metrics disabled\n", status=404, content_type="text/plain")
        expected = getattr(settings, "PROMETHEUS_METRICS_TOKEN", "")
        if expected:
            auth = request.headers.get("Authorization", "")
            token = auth.removeprefix("Bearer ").strip()
            if not hmac.compare_digest(token, expected):
                return HttpResponse("unauthorized\n", status=401, content_type="text/plain")
        _refresh_gauges()
        return HttpResponse(generate_latest(), content_type=CONTENT_TYPE_LATEST)
