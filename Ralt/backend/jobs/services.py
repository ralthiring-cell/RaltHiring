"""Business services for saving jobs, view tracking, search analytics, and cache invalidation."""

from __future__ import annotations

import hashlib
from typing import Any

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.db.models import F
from django.http import HttpRequest

from accounts.models import User
from analytics.models import JobViewEvent, PopularSearchStat
from core.services import get_client_ip
from jobs.models import Job, SavedJob, SearchHistory
from jobs.selectors import FACETS_CACHE_KEY, POPULAR_SEARCHES_CACHE_KEY


def invalidate_jobs_cache() -> None:
    """Clear Redis-cached job sidebar facets and popular search chips."""
    cache.delete_many([FACETS_CACHE_KEY, POPULAR_SEARCHES_CACHE_KEY])


@transaction.atomic
def toggle_save_job(*, user: User, job: Job) -> tuple[bool, int]:
    """Save or unsave a job atomically and maintain Job.saves_count."""
    existing = SavedJob.objects.filter(user=user, job=job).first()
    if existing is not None:
        existing.delete()
        Job.objects.filter(pk=job.pk, saves_count__gt=0).update(saves_count=F("saves_count") - 1)
        is_saved = False
    else:
        SavedJob.objects.create(user=user, job=job)
        Job.objects.filter(pk=job.pk).update(saves_count=F("saves_count") + 1)
        is_saved = True
    job.refresh_from_db(fields=["saves_count"])
    return is_saved, job.saves_count


def record_job_view(
    *, job: Job, user: User | None = None, request: HttpRequest | None = None
) -> None:
    """Increment job view counter and append a privacy-safe hashed-IP view event."""
    Job.objects.filter(pk=job.pk).update(views_count=F("views_count") + 1)
    raw_ip = get_client_ip(request) or ""
    ip_hash = ""
    if raw_ip:
        salt = settings.SECRET_KEY[:16]
        ip_hash = hashlib.sha256(f"{salt}:{raw_ip}".encode("utf-8")).hexdigest()
    referrer = (request.META.get("HTTP_REFERER", "") if request else "")[:200]
    session_key = ""
    if request is not None and hasattr(request, "session") and request.session.session_key:
        session_key = str(request.session.session_key)[:64]

    JobViewEvent.objects.create(
        job=job,
        user=user if (user and user.is_authenticated) else None,
        session_key=session_key,
        ip_hash=ip_hash,
        referrer=referrer,
    )


def record_search_event(
    *,
    keyword: str,
    filters: dict[str, Any],
    results_count: int,
    user: User | None = None,
) -> None:
    """Persist search history and bump popular search chip counts safely."""
    cleaned_kw = (keyword or "").strip()[:120]
    if not cleaned_kw and not filters:
        return

    SearchHistory.objects.create(
        user=user if (user and user.is_authenticated) else None,
        keyword=cleaned_kw,
        location_text=",".join(filters.get("location", []))[:120],
        filters=filters,
        results_count=results_count,
    )
    if len(cleaned_kw) >= 2:
        stat, created = PopularSearchStat.objects.get_or_create(
            keyword=cleaned_kw,
            defaults={"search_count": 1},
        )
        if not created:
            PopularSearchStat.objects.filter(pk=stat.pk).update(search_count=F("search_count") + 1)
