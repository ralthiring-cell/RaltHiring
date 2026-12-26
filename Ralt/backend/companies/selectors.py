"""Read-only selectors for companies and approved company reviews."""

from __future__ import annotations

from django.db.models import Q, QuerySet

from companies.models import Company, CompanyReview
from core.validators import escape_like_wildcards


def list_companies(
    *,
    query: str = "",
    industry_slug: str = "",
    location_slug: str = "",
    verified_only: bool = False,
) -> QuerySet[Company]:
    qs = Company.objects.select_related("industry", "hq_location")
    if verified_only:
        qs = qs.filter(is_verified=True)
    if industry_slug.strip():
        qs = qs.filter(industry__slug=industry_slug.strip())
    if location_slug.strip():
        qs = qs.filter(hq_location__slug=location_slug.strip())
    cleaned = query.strip()
    if cleaned:
        escaped = escape_like_wildcards(cleaned)
        qs = qs.filter(Q(name__icontains=escaped) | Q(tagline__icontains=escaped))
    return qs.order_by("-is_verified", "-active_jobs_count", "name")


def get_company_by_slug(slug: str) -> Company | None:
    return (
        Company.objects.select_related("industry", "hq_location")
        .filter(slug=slug)
        .first()
    )


def get_approved_reviews(company: Company) -> QuerySet[CompanyReview]:
    return (
        CompanyReview.objects.filter(company=company, status=CompanyReview.Status.APPROVED)
        .select_related("author")
        .order_by("-created_at")
    )
