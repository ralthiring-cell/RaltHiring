"""Strict django-filter FilterSet matching homepage & advanced search UI controls."""
from datetime import timedelta
import re

import django_filters
from django.db import connection
from django.db.models import Case, F, IntegerField, Q, Value, When
from django.db.models.expressions import RawSQL
from django.utils import timezone

from core.choices import JobStatus, JobType, WorkMode

from .models import Job

_EXP_MAP = {
    "fresher": (0, 1),
    "0": (0, 1),
    "1-3": (1, 3),
    "1–3 years": (1, 3),
    "1-3 years": (1, 3),
    "3-5": (3, 5),
    "3–5 years": (3, 5),
    "3-5 years": (3, 5),
    "5+": (5, 50),
    "5+ years": (5, 50),
}

_SAL_RANGE_MAP = {
    "0-5": (0, 5),
    "5-10": (5, 10),
    "10-20": (10, 20),
    "20-30": (20, 30),
    "30+": (30, None),
}


def _normalize_job_type_token(raw: str) -> str:
    cleaned = raw.strip().lower().replace("_", "-").replace(" ", "-")
    alias = {
        "fulltime": JobType.FULL_TIME,
        "parttime": JobType.PART_TIME,
        "wfh": JobType.REMOTE,
    }
    return alias.get(cleaned, cleaned)


class JobFilter(django_filters.FilterSet):
    """Comprehensive multi-criteria search filter for public job listings."""

    q = django_filters.CharFilter(method="filter_keyword")
    keyword = django_filters.CharFilter(method="filter_keyword")
    location = django_filters.CharFilter(method="filter_location")
    loc = django_filters.CharFilter(method="filter_location")
    category = django_filters.CharFilter(method="filter_category")
    experience = django_filters.CharFilter(method="filter_experience_label")
    exp = django_filters.CharFilter(method="filter_experience_label")
    experience_min = django_filters.NumberFilter(field_name="experience_max", lookup_expr="gte")
    experience_max = django_filters.NumberFilter(field_name="experience_min", lookup_expr="lte")
    salary_min = django_filters.NumberFilter(field_name="salary_max", lookup_expr="gte")
    salary_max = django_filters.NumberFilter(field_name="salary_min", lookup_expr="lte")
    salary_range = django_filters.CharFilter(method="filter_salary_range")
    sal = django_filters.CharFilter(method="filter_salary_range")
    job_type = django_filters.CharFilter(method="filter_job_type")
    type = django_filters.CharFilter(method="filter_job_type")
    work_mode = django_filters.CharFilter(method="filter_work_mode")
    mode = django_filters.CharFilter(method="filter_work_mode")
    posted_within = django_filters.CharFilter(method="filter_posted_within")
    date = django_filters.CharFilter(method="filter_posted_within")
    company = django_filters.CharFilter(method="filter_company")
    industry = django_filters.CharFilter(field_name="company__industry", lookup_expr="icontains")
    department = django_filters.CharFilter(field_name="department", lookup_expr="icontains")
    dept = django_filters.CharFilter(field_name="department", lookup_expr="icontains")
    education = django_filters.CharFilter(field_name="education_requirement", lookup_expr="icontains")
    edu = django_filters.CharFilter(field_name="education_requirement", lookup_expr="icontains")
    is_featured = django_filters.BooleanFilter(field_name="is_featured")

    class Meta:
        model = Job
        fields = [
            "q",
            "keyword",
            "location",
            "category",
            "job_type",
            "work_mode",
            "company",
            "is_featured",
        ]

    def filter_keyword(self, queryset, name, value: str):
        term = (value or "").strip()
        if not term:
            return queryset

        ic_query = (
            Q(title__icontains=term)
            | Q(description__icontains=term)
            | Q(skills__name__icontains=term)
            | Q(company__name__icontains=term)
        )

        # On MySQL 8, leverage FULLTEXT index idx_jobs_fulltext for natural language relevance
        if connection.vendor == "mysql" and len(re.findall(r"[A-Za-z0-9]{3,}", term)) > 0:
            ft_expr = RawSQL(
                "MATCH(jobs.title, jobs.description) AGAINST(%s IN NATURAL LANGUAGE MODE)",
                [term],
                output_field=IntegerField(),
            )
            queryset = queryset.annotate(ft_score=ft_expr).filter(
                ic_query | Q(ft_score__gt=0)
            )
        else:
            queryset = queryset.filter(ic_query)

        # Relevance boost: exact/title matches rank ahead of description-only matches
        return queryset.annotate(
            relevance_boost=Case(
                When(title__iexact=term, then=Value(30)),
                When(title__icontains=term, then=Value(20)),
                When(skills__name__iexact=term, then=Value(15)),
                When(company__name__icontains=term, then=Value(10)),
                default=Value(1),
                output_field=IntegerField(),
            )
        ).distinct()

    def filter_location(self, queryset, name, value: str):
        term = (value or "").strip()
        if not term:
            return queryset
        if term.lower() == "remote":
            return queryset.filter(
                Q(location__icontains="remote")
                | Q(work_mode=WorkMode.REMOTE)
                | Q(job_type=JobType.REMOTE)
            )
        parts = [p.strip() for p in term.split(",") if p.strip()]
        loc_q = Q()
        for part in parts:
            loc_q |= Q(location__icontains=part)
        return queryset.filter(loc_q)

    def filter_category(self, queryset, name, value: str):
        term = (value or "").strip()
        if not term:
            return queryset
        if term.isdigit():
            return queryset.filter(category_id=int(term))
        return queryset.filter(
            Q(category__slug__iexact=term) | Q(category__name__iexact=term)
        )

    def filter_experience_label(self, queryset, name, value: str):
        raw = (value or "").strip().lower()
        if not raw or raw == "any":
            return queryset
        if raw.isdigit():
            yrs = int(raw)
            return queryset.filter(experience_min__lte=yrs, experience_max__gte=yrs)

        tokens = [t.strip().lower() for t in raw.split(",") if t.strip()]
        exp_q = Q()
        matched = False
        for token in tokens:
            bounds = _EXP_MAP.get(token)
            if bounds:
                matched = True
                exp_min, exp_max = bounds
                exp_q |= Q(experience_min__lte=exp_max, experience_max__gte=exp_min)
        return queryset.filter(exp_q) if matched else queryset

    def filter_salary_range(self, queryset, name, value: str):
        raw = (value or "").strip().lower()
        if not raw:
            return queryset
        bounds = _SAL_RANGE_MAP.get(raw)
        if bounds:
            s_min, s_max = bounds
            qs = queryset.filter(salary_max__gte=s_min)
            if s_max is not None:
                qs = qs.filter(salary_min__lte=s_max)
            return qs
        return queryset

    def filter_job_type(self, queryset, name, value: str):
        tokens = [_normalize_job_type_token(v) for v in value.split(",") if v.strip()]
        if not tokens:
            return queryset
        return queryset.filter(job_type__in=tokens)

    def filter_work_mode(self, queryset, name, value: str):
        tokens = [v.strip().lower().replace(" ", "-") for v in value.split(",") if v.strip()]
        if not tokens:
            return queryset
        return queryset.filter(work_mode__in=tokens)

    def filter_posted_within(self, queryset, name, value: str):
        raw = (value or "").strip().lower()
        mapping = {"24h": 1, "1": 1, "3d": 3, "3": 3, "7d": 7, "7": 7, "30d": 30, "30": 30}
        days = mapping.get(raw)
        if days is None:
            return queryset
        cutoff = timezone.now() - timedelta(days=days)
        return queryset.filter(posted_at__gte=cutoff)

    def filter_company(self, queryset, name, value: str):
        term = (value or "").strip()
        if not term:
            return queryset
        if term.isdigit():
            return queryset.filter(company_id=int(term))
        return queryset.filter(
            Q(company__slug__iexact=term) | Q(company__name__icontains=term)
        )


def apply_job_sorting(queryset, sort_param: str | None):
    """Apply relevance, date, salary, or popularity sorting."""
    sort_key = (sort_param or "relevance").strip().lower()
    if sort_key == "date":
        return queryset.order_by("-posted_at", "-id")
    if sort_key == "salary":
        return queryset.order_by("-salary_max", "-salary_min", "-posted_at")
    if sort_key in ("applicants", "popular"):
        return queryset.order_by("-applications_count", "-views_count", "-posted_at")
    # Default: relevance
    if hasattr(queryset.model, "relevance_boost") or "relevance_boost" in queryset.query.annotations:
        return queryset.order_by("-relevance_boost", "-is_featured", "-posted_at")
    return queryset.order_by("-is_featured", "-posted_at")
