"""Read-only selectors for master data and career advice articles (with Redis caching)."""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.core.cache import cache
from django.db.models import QuerySet

from core.models import Article, Department, EducationLevel, Industry, Location, Skill
from core.validators import escape_like_wildcards

MASTERS_CACHE_KEY = "hirehub:masters:combined:v1"


def get_industries() -> QuerySet[Industry]:
    return Industry.objects.filter(is_active=True).order_by("display_order", "name")


def get_departments() -> QuerySet[Department]:
    return Department.objects.filter(is_active=True).order_by("display_order", "name")


def get_locations(popular_only: bool = False) -> QuerySet[Location]:
    qs = Location.objects.filter(is_active=True)
    if popular_only:
        qs = qs.filter(is_popular=True)
    return qs.order_by("-is_popular", "city")


def get_education_levels() -> QuerySet[EducationLevel]:
    return EducationLevel.objects.filter(is_active=True).order_by("rank", "name")


def search_skills(query: str = "", limit: int = 50) -> QuerySet[Skill]:
    qs = Skill.objects.filter(is_active=True)
    cleaned = query.strip()
    if cleaned:
        qs = qs.filter(name__icontains=escape_like_wildcards(cleaned))
    return qs.order_by("name")[: min(limit, 100)]


def get_combined_masters() -> dict[str, list[dict[str, Any]]]:
    """Return cached combined master data payload for fast frontend bootstrap."""
    cached = cache.get(MASTERS_CACHE_KEY)
    if cached is not None:
        return cached

    data = {
        "industries": list(get_industries().values("id", "name", "slug", "icon")),
        "departments": list(get_departments().values("id", "name", "slug")),
        "locations": list(get_locations().values("id", "city", "state", "slug", "is_popular")),
        "education_levels": list(get_education_levels().values("id", "name", "slug", "rank")),
        "skills": list(Skill.objects.filter(is_active=True).order_by("name").values("id", "name", "slug", "category")),
    }
    ttl = int(getattr(settings, "CACHE_TTL_META", 600))
    cache.set(MASTERS_CACHE_KEY, data, timeout=ttl)
    return data


def invalidate_masters_cache() -> None:
    """Clear cached master lists after any admin mutation."""
    cache.delete(MASTERS_CACHE_KEY)


def get_published_articles(category: str = "") -> QuerySet[Article]:
    qs = (
        Article.objects.filter(status=Article.Status.PUBLISHED)
        .select_related("author")
        .order_by("-published_at", "-created_at")
    )
    if category.strip():
        qs = qs.filter(category__iexact=category.strip())
    return qs


def get_published_article_by_slug(slug: str) -> Article | None:
    return (
        Article.objects.filter(status=Article.Status.PUBLISHED, slug=slug)
        .select_related("author")
        .first()
    )
