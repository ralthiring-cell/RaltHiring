"""Tenant-scoping helpers and read-only analytics selectors for dashboard & reports."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.utils import timezone

from accounts.models import User
from applications.models import Application
from companies.models import Company
from core.exceptions import ForbiddenAppError
from core.permissions import STAFF_ROLES
from jobs.models import Job


def get_scoped_company_id(user: User) -> int | None:
    """Return None for platform staff (unrestricted) or company_id for a recruiter.

    Raises ForbiddenAppError if a recruiter account is missing a RecruiterProfile.
    """
    if user.role in STAFF_ROLES:
        return None
    if user.role == User.Role.RECRUITER:
        rec_profile = getattr(user, "recruiter_profile", None)
        if rec_profile is None:
            raise ForbiddenAppError("Your recruiter account is not linked to any company.")
        return rec_profile.company_id
    raise ForbiddenAppError("Admin or recruiter role required.")


def get_dashboard_data(user: User, days: int = 14) -> dict[str, Any]:
    """Compute dashboard KPIs, pipeline funnel, and daily time-series scoped by role."""
    days = max(1, min(days, 90))
    company_id = get_scoped_company_id(user)
    is_staff_view = company_id is None
    since_dt = timezone.now() - timedelta(days=days - 1)
    since_date = since_dt.date()

    jobs_qs = Job.objects.all() if is_staff_view else Job.objects.filter(company_id=company_id)
    apps_qs = (
        Application.objects.all()
        if is_staff_view
        else Application.objects.filter(job__company_id=company_id)
    )

    kpis: dict[str, Any] = {
        "total_jobs": jobs_qs.count(),
        "published_jobs": jobs_qs.filter(status=Job.Status.PUBLISHED).count(),
        "draft_jobs": jobs_qs.filter(status=Job.Status.DRAFT).count(),
        "total_applications": apps_qs.count(),
        "shortlisted_count": apps_qs.filter(status=Application.Status.SHORTLISTED).count(),
        "interview_count": apps_qs.filter(status=Application.Status.INTERVIEW).count(),
        "offered_count": apps_qs.filter(status=Application.Status.OFFERED).count(),
    }
    if is_staff_view:
        kpis["total_users"] = User.objects.count()
        kpis["total_seekers"] = User.objects.filter(role=User.Role.JOB_SEEKER).count()
        kpis["total_companies"] = Company.objects.count()
        kpis["verified_companies"] = Company.objects.filter(is_verified=True).count()

    # Pipeline funnel across all statuses
    status_counts = dict(
        apps_qs.values_list("status").annotate(total=Count("id")).values_list("status", "total")
    )
    funnel = [
        {"status": st, "label": label, "count": status_counts.get(st, 0)}
        for st, label in Application.Status.choices
    ]

    # Applications per day
    app_daily = {
        row["day"]: row["count"]
        for row in apps_qs.filter(created_at__date__gte=since_date)
        .annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(count=Count("id"))
    }
    applications_series = [
        {"date": (since_date + timedelta(days=i)).isoformat(), "count": app_daily.get(since_date + timedelta(days=i), 0)}
        for i in range(days)
    ]

    signups_series: list[dict[str, Any]] = []
    if is_staff_view:
        signup_daily = {
            row["day"]: row["count"]
            for row in User.objects.filter(created_at__date__gte=since_date)
            .annotate(day=TruncDate("created_at"))
            .values("day")
            .annotate(count=Count("id"))
        }
        signups_series = [
            {
                "date": (since_date + timedelta(days=i)).isoformat(),
                "count": signup_daily.get(since_date + timedelta(days=i), 0),
            }
            for i in range(days)
        ]

    jobs_by_industry = list(
        jobs_qs.values("industry__name")
        .annotate(count=Count("id"))
        .order_by("-count", "industry__name")[:10]
    )
    top_companies = (
        list(
            Company.objects.annotate(
                total_apps=Count("jobs__applications", filter=Q(jobs__applications__is_deleted=False))
            )
            .values("id", "name", "slug", "is_verified", "active_jobs_count", "total_apps")
            .order_by("-total_apps", "-active_jobs_count")[:8]
        )
        if is_staff_view
        else []
    )

    return {
        "scope": "platform" if is_staff_view else "company",
        "range_days": days,
        "kpis": kpis,
        "pipeline_funnel": funnel,
        "applications_per_day": applications_series,
        "signups_per_day": signups_series,
        "jobs_by_industry": [
            {"industry": row["industry__name"], "count": row["count"]} for row in jobs_by_industry
        ],
        "top_companies": top_companies,
    }


def get_date_range_report(user: User, start_date: date, end_date: date) -> dict[str, Any]:
    """Generate a scoped summary report between two inclusive calendar dates."""
    company_id = get_scoped_company_id(user)
    is_staff_view = company_id is None

    jobs_qs = Job.objects.filter(created_at__date__gte=start_date, created_at__date__lte=end_date)
    apps_qs = Application.objects.filter(
        created_at__date__gte=start_date, created_at__date__lte=end_date
    )
    if not is_staff_view:
        jobs_qs = jobs_qs.filter(company_id=company_id)
        apps_qs = apps_qs.filter(job__company_id=company_id)

    status_breakdown = {
        row["status"]: row["count"]
        for row in apps_qs.values("status").annotate(count=Count("id"))
    }
    by_department = [
        {"department": row["department__name"], "jobs": row["count"]}
        for row in jobs_qs.values("department__name").annotate(count=Count("id")).order_by("-count")
    ]
    return {
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "scope": "platform" if is_staff_view else "company",
        "summary": {
            "jobs_created": jobs_qs.count(),
            "jobs_published": jobs_qs.filter(status=Job.Status.PUBLISHED).count(),
            "applications_received": apps_qs.count(),
            "status_breakdown": status_breakdown,
            "new_users": User.objects.filter(
                created_at__date__gte=start_date, created_at__date__lte=end_date
            ).count()
            if is_staff_view
            else None,
        },
        "jobs_by_department": by_department,
    }
