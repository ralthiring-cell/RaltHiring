"""Optimized read selectors for job search, faceted sidebar counts, detail, and similar jobs."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.db.models import Count, Prefetch, Q, QuerySet
from django.db.models.expressions import RawSQL
from django.utils import timezone

from accounts.models import User
from analytics.models import PopularSearchStat
from applications.models import Application
from core.validators import escape_like_wildcards
from jobs.models import Job, JobSkill, SavedJob

FACETS_CACHE_KEY = "hirehub:jobs:facets:v1"
POPULAR_SEARCHES_CACHE_KEY = "hirehub:jobs:popular_searches:v1"


def parse_multi_param(query_params: Any, key: str) -> list[str]:
    """Accept ?k=a&k=b, ?k[]=a&k[]=b, or ?k=a,b cleanly and safely."""
    values: list[str] = []
    if hasattr(query_params, "getlist"):
        raw = query_params.getlist(key) + query_params.getlist(f"{key}[]")
    else:
        val = query_params.get(key)
        raw = val if isinstance(val, list) else ([val] if val else [])
    for item in raw:
        for part in str(item).split(","):
            cleaned = part.strip()
            if cleaned and cleaned not in values:
                values.append(cleaned)
    return values[:25]


def _parse_decimal(raw: str | None) -> Decimal | None:
    if not raw:
        return None
    try:
        val = Decimal(str(raw).strip())
        return val if val >= 0 else None
    except InvalidOperation:
        return None


def _parse_int(raw: str | None) -> int | None:
    if not raw:
        return None
    try:
        val = int(str(raw).strip())
        return val if val >= 0 else None
    except ValueError:
        return None


def base_live_jobs_qs() -> QuerySet[Job]:
    """Base queryset of live, published, unexpired jobs with zero-N+1 joins."""
    now = timezone.now()
    return (
        Job.objects.filter(status=Job.Status.PUBLISHED)
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
        .select_related("company", "company__hq_location", "location", "industry", "department", "education")
        .prefetch_related(
            Prefetch(
                "skill_links",
                queryset=JobSkill.objects.select_related("skill").order_by("-is_required", "skill__name"),
            )
        )
    )


def filter_jobs(query_params: Any) -> tuple[QuerySet[Job], dict[str, Any]]:
    """Apply all Browse Jobs filters and sorting rules safely with parameterized SQL."""
    qs = base_live_jobs_qs()
    applied_filters: dict[str, Any] = {}
    used_m2m_join = False

    # 1. Keyword search (MySQL 8 FULLTEXT relevance + company/skill OR safe SQLite fallback)
    keyword = (query_params.get("q") or "").strip()[:160]
    if keyword:
        applied_filters["q"] = keyword
        escaped = escape_like_wildcards(keyword)
        used_m2m_join = True
        if connection.vendor == "mysql":
            ft_score = RawSQL(
                "MATCH(jobs_job.title, jobs_job.description) AGAINST (%s IN NATURAL LANGUAGE MODE)",
                (keyword,),
            )
            qs = qs.annotate(ft_rank=ft_score).filter(
                Q(ft_rank__gt=0)
                | Q(title__icontains=escaped)
                | Q(company__name__icontains=escaped)
                | Q(skills__name__icontains=escaped)
            )
        else:
            qs = qs.filter(
                Q(title__icontains=escaped)
                | Q(description__icontains=escaped)
                | Q(company__name__icontains=escaped)
                | Q(skills__name__icontains=escaped)
            )

    # 2. Multi-value taxonomy filters
    locations = parse_multi_param(query_params, "location")
    if locations:
        applied_filters["location"] = locations
        loc_q = Q()
        for loc in locations:
            loc_q |= Q(location__slug__iexact=loc) | Q(location__city__iexact=loc)
        qs = qs.filter(loc_q)

    industries = parse_multi_param(query_params, "industry")
    if industries:
        applied_filters["industry"] = industries
        qs = qs.filter(industry__slug__in=industries)

    departments = parse_multi_param(query_params, "department")
    if departments:
        applied_filters["department"] = departments
        qs = qs.filter(department__slug__in=departments)

    educations = parse_multi_param(query_params, "education")
    if educations:
        applied_filters["education"] = educations
        qs = qs.filter(education__slug__in=educations)

    companies = parse_multi_param(query_params, "company")
    if companies:
        applied_filters["company"] = companies
        qs = qs.filter(company__slug__in=companies)

    skills = parse_multi_param(query_params, "skills")
    if skills:
        applied_filters["skills"] = skills
        used_m2m_join = True
        qs = qs.filter(skills__slug__in=skills)

    # 3. Enum filters
    allowed_work_modes = set(Job.WorkMode.values)
    work_modes = [w for w in parse_multi_param(query_params, "work_mode") if w in allowed_work_modes]
    if work_modes:
        applied_filters["work_mode"] = work_modes
        qs = qs.filter(work_mode__in=work_modes)

    allowed_job_types = set(Job.JobType.values)
    job_types = [t for t in parse_multi_param(query_params, "job_type") if t in allowed_job_types]
    if job_types:
        applied_filters["job_type"] = job_types
        qs = qs.filter(job_type__in=job_types)

    allowed_exp_levels = set(Job.ExperienceLevel.values)
    exp_levels = [
        lvl for lvl in parse_multi_param(query_params, "experience_level") if lvl in allowed_exp_levels
    ]
    if exp_levels:
        applied_filters["experience_level"] = exp_levels
        qs = qs.filter(experience_level__in=exp_levels)

    # 4. Experience years (matches jobs where [exp_min, exp_max] covers requested years)
    exp_years = _parse_int(query_params.get("experience"))
    if exp_years is not None:
        applied_filters["experience"] = exp_years
        qs = qs.filter(experience_min__lte=exp_years, experience_max__gte=exp_years)

    # 5. Salary range (LPA overlap; hides undisclosed salaries when explicit filter used)
    sal_min = _parse_decimal(query_params.get("salary_min"))
    sal_max = _parse_decimal(query_params.get("salary_max"))
    if sal_min is not None:
        applied_filters["salary_min"] = str(sal_min)
        qs = qs.filter(hide_salary=False, salary_max_lpa__gte=sal_min)
    if sal_max is not None:
        applied_filters["salary_max"] = str(sal_max)
        qs = qs.filter(hide_salary=False, salary_min_lpa__lte=sal_max)

    # 6. Posted within (days)
    posted_days = _parse_int(query_params.get("posted_within"))
    if posted_days is not None and posted_days > 0:
        applied_filters["posted_within"] = posted_days
        cutoff = timezone.now() - timedelta(days=min(posted_days, 365))
        qs = qs.filter(published_at__gte=cutoff)

    # 7. Optional quick flags
    if str(query_params.get("featured", "")).lower() in {"1", "true"}:
        qs = qs.filter(is_featured=True)
    if str(query_params.get("urgent", "")).lower() in {"1", "true"}:
        qs = qs.filter(is_urgent=True)

    if used_m2m_join:
        qs = qs.distinct()

    # 8. Sort order
    sort = (query_params.get("sort") or "relevance").strip().lower()
    if sort == "latest":
        qs = qs.order_by("-published_at", "-id")
    elif sort == "salary":
        qs = qs.order_by("hide_salary", "-salary_max_lpa", "-salary_min_lpa", "-published_at")
    elif keyword and connection.vendor == "mysql":
        qs = qs.order_by("-ft_rank", "-is_featured", "-is_urgent", "-published_at")
    else:
        qs = qs.order_by("-is_featured", "-is_urgent", "-published_at", "-id")

    return qs, applied_filters


def get_user_job_flags(user: User | None, job_ids: list[int]) -> tuple[set[int], set[int]]:
    """Return (saved_ids, applied_ids) in at most 2 bulk queries (zero N+1)."""
    if not user or not user.is_authenticated or not job_ids:
        return set(), set()
    saved_ids = set(
        SavedJob.objects.filter(user=user, job_id__in=job_ids).values_list("job_id", flat=True)
    )
    applied_ids = set(
        Application.objects.filter(candidate=user, job_id__in=job_ids).values_list("job_id", flat=True)
    )
    return saved_ids, applied_ids


def get_job_facets() -> dict[str, Any]:
    """Compute and cache live counts for every sidebar filter group."""
    cached = cache.get(FACETS_CACHE_KEY)
    if cached is not None:
        return cached

    now = timezone.now()
    live = Job.objects.filter(status=Job.Status.PUBLISHED).filter(
        Q(expires_at__isnull=True) | Q(expires_at__gt=now)
    )

    facets = {
        "total_live_jobs": live.count(),
        "locations": [
            {"slug": r["location__slug"], "label": r["location__city"], "count": r["count"]}
            for r in live.values("location__slug", "location__city")
            .annotate(count=Count("id"))
            .order_by("-count", "location__city")
        ],
        "industries": [
            {"slug": r["industry__slug"], "label": r["industry__name"], "count": r["count"]}
            for r in live.values("industry__slug", "industry__name")
            .annotate(count=Count("id"))
            .order_by("-count", "industry__name")
        ],
        "departments": [
            {"slug": r["department__slug"], "label": r["department__name"], "count": r["count"]}
            for r in live.values("department__slug", "department__name")
            .annotate(count=Count("id"))
            .order_by("-count", "department__name")
        ],
        "education_levels": [
            {"slug": r["education__slug"], "label": r["education__name"], "count": r["count"]}
            for r in live.exclude(education__isnull=True)
            .values("education__slug", "education__name")
            .annotate(count=Count("id"))
            .order_by("-count", "education__name")
        ],
        "work_modes": [
            {
                "value": r["work_mode"],
                "label": dict(Job.WorkMode.choices).get(r["work_mode"], r["work_mode"]),
                "count": r["count"],
            }
            for r in live.values("work_mode").annotate(count=Count("id")).order_by("-count")
        ],
        "job_types": [
            {
                "value": r["job_type"],
                "label": dict(Job.JobType.choices).get(r["job_type"], r["job_type"]),
                "count": r["count"],
            }
            for r in live.values("job_type").annotate(count=Count("id")).order_by("-count")
        ],
        "experience_levels": [
            {
                "value": r["experience_level"],
                "label": dict(Job.ExperienceLevel.choices).get(
                    r["experience_level"], r["experience_level"]
                ),
                "count": r["count"],
            }
            for r in live.values("experience_level").annotate(count=Count("id")).order_by("-count")
        ],
        "top_skills": [
            {"slug": r["skill__slug"], "label": r["skill__name"], "count": r["count"]}
            for r in JobSkill.objects.filter(job__in=live)
            .values("skill__slug", "skill__name")
            .annotate(count=Count("job_id", distinct=True))
            .order_by("-count", "skill__name")[:20]
        ],
        "posted_within": [
            {"days": d, "label": label, "count": live.filter(published_at__gte=now - timedelta(days=d)).count()}
            for d, label in [(1, "Last 24 hours"), (3, "Last 3 days"), (7, "Last 7 days"), (14, "Last 14 days"), (30, "Last 30 days")]
        ],
    }

    ttl = int(getattr(settings, "CACHE_TTL_FACETS", 120))
    cache.set(FACETS_CACHE_KEY, facets, timeout=ttl)
    return facets


def get_popular_searches(limit: int = 8) -> list[dict[str, Any]]:
    cached = cache.get(POPULAR_SEARCHES_CACHE_KEY)
    if cached is not None:
        return cached
    rows = list(
        PopularSearchStat.objects.order_by("-search_count", "-last_searched_at").values(
            "keyword", "search_count"
        )[:limit]
    )
    ttl = int(getattr(settings, "CACHE_TTL_POPULAR_SEARCHES", 300))
    cache.set(POPULAR_SEARCHES_CACHE_KEY, rows, timeout=ttl)
    return rows


def get_job_detail_by_slug(slug: str) -> Job | None:
    return (
        base_live_jobs_qs()
        .prefetch_related("screening_questions")
        .filter(slug=slug)
        .first()
    )


def get_similar_jobs(job: Job, limit: int = 6) -> QuerySet[Job]:
    """Find similar live jobs by shared skills, department, or industry."""
    skill_ids = list(job.skill_links.values_list("skill_id", flat=True))
    return (
        base_live_jobs_qs()
        .exclude(pk=job.pk)
        .filter(
            Q(department_id=job.department_id)
            | Q(industry_id=job.industry_id)
            | Q(skills__id__in=skill_ids)
        )
        .annotate(
            overlap_skills=Count("skills", filter=Q(skills__id__in=skill_ids), distinct=True)
        )
        .distinct()
        .order_by("-overlap_skills", "-is_featured", "-published_at")[:limit]
    )


def get_saved_jobs_qs(user: User) -> QuerySet[Job]:
    """Return live jobs saved by the user ordered newest bookmark first."""
    return (
        base_live_jobs_qs()
        .filter(saved_by_users__user=user)
        .order_by("-saved_by_users__created_at")
    )
