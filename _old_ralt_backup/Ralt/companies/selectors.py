"""Read-only selectors for companies, company reviews, and employer dashboard."""
from datetime import timedelta

from django.db import transaction
from django.db.models import Avg, Count, Q, QuerySet, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone

from core.choices import ApprovalStatus, ApplicationStatus, CompanyVerificationStatus, JobStatus
from core.utils import unique_slugify

from .models import Company, CompanyReview, EmployerProfile


@transaction.atomic
def get_or_create_employer_profile(user) -> EmployerProfile:
    """Return EmployerProfile (with company) for user, creating safely if missing."""
    profile = (
        EmployerProfile.objects.select_related("company", "user")
        .filter(user=user)
        .first()
    )
    if profile is not None:
        return profile

    base_name = (
        (user.full_name or f"{user.first_name} {user.last_name}").strip()
        or user.email.split("@", 1)[0]
    )
    comp_name = f"{base_name}'s Company"[:150]
    if Company.all_objects.filter(name__iexact=comp_name).exists():
        comp_name = f"{base_name[:120]} Company #{user.pk}"
    company = Company.objects.create(
        name=comp_name,
        slug=unique_slugify(Company, comp_name, max_length=190),
        approval_status=ApprovalStatus.APPROVED,
        is_verified=False,
        verification_status=CompanyVerificationStatus.PENDING,
    )
    profile, _ = EmployerProfile.objects.get_or_create(
        user=user,
        defaults={
            "company": company,
            "designation": "",
            "is_primary_contact": True,
        },
    )
    profile.company.recalculate_completion(save=True)
    return profile


def _annotated_companies_qs(base_qs: QuerySet[Company]) -> QuerySet[Company]:
    now = timezone.now()
    return base_qs.annotate(
        active_jobs_count=Count(
            "jobs",
            filter=Q(
                jobs__is_deleted=False,
                jobs__status=JobStatus.ACTIVE,
                jobs__is_approved=True,
                jobs__expires_at__gt=now,
            ),
            distinct=True,
        ),
        average_rating=Avg(
            "reviews__rating",
            filter=Q(reviews__is_deleted=False, reviews__is_approved=True),
        ),
        reviews_count=Count(
            "reviews",
            filter=Q(reviews__is_deleted=False, reviews__is_approved=True),
            distinct=True,
        ),
    )


def list_public_companies(
    *,
    search: str | None = None,
    industry: str | None = None,
    headquarters: str | None = None,
    verified_only: bool = False,
) -> QuerySet[Company]:
    """List approved companies with active job count and review rating annotations."""
    qs = _annotated_companies_qs(
        Company.objects.filter(approval_status=ApprovalStatus.APPROVED)
    )
    if search:
        term = search.strip()
        qs = qs.filter(
            Q(name__icontains=term)
            | Q(industry__icontains=term)
            | Q(headquarters__icontains=term)
        )
    if industry:
        qs = qs.filter(industry__icontains=industry.strip())
    if headquarters:
        qs = qs.filter(headquarters__icontains=headquarters.strip())
    if verified_only:
        qs = qs.filter(is_verified=True)
    return qs.order_by("-is_verified", "-active_jobs_count", "name")


def get_public_company(identifier: str) -> Company:
    """Resolve approved company by numeric ID or slug."""
    qs = _annotated_companies_qs(
        Company.objects.filter(approval_status=ApprovalStatus.APPROVED)
    )
    if str(identifier).isdigit():
        return get_object_or_404(qs, pk=int(identifier))
    return get_object_or_404(qs, slug=identifier)


def get_company_reviews(company: Company) -> QuerySet[CompanyReview]:
    return (
        CompanyReview.objects.select_related("reviewer")
        .filter(company=company, is_approved=True)
        .order_by("-created_at")
    )


def get_employer_dashboard_stats(*, company: Company) -> dict:
    """Aggregate job, view, and application analytics for an employer's company."""
    from applications.models import Application
    from jobs.models import Job

    now = timezone.now()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    prev_month_end = month_start
    prev_month_start = (month_start - timedelta(days=1)).replace(
        day=1, hour=0, minute=0, second=0, microsecond=0
    )

    jobs_qs = Job.objects.filter(company=company)
    job_agg = jobs_qs.aggregate(
        total_jobs=Count("id"),
        active_jobs=Count("id", filter=Q(status=JobStatus.ACTIVE, expires_at__gt=now)),
        pending_review_jobs=Count("id", filter=Q(status=JobStatus.PENDING_REVIEW)),
        draft_jobs=Count("id", filter=Q(status=JobStatus.DRAFT)),
        closed_jobs=Count("id", filter=Q(status=JobStatus.CLOSED)),
        jobs_this_month=Count("id", filter=Q(posted_at__gte=month_start)),
        jobs_last_month=Count(
            "id",
            filter=Q(posted_at__gte=prev_month_start, posted_at__lt=prev_month_end),
        ),
        total_views=Sum("views_count"),
    )
    apps_qs = Application.objects.filter(job__company=company)
    app_agg = apps_qs.aggregate(
        total_applications=Count("id"),
        shortlisted_count=Count("id", filter=Q(status=ApplicationStatus.SHORTLISTED)),
        applied_count=Count("id", filter=Q(status=ApplicationStatus.APPLIED)),
        interview_count=Count("id", filter=Q(status=ApplicationStatus.INTERVIEW)),
        hired_count=Count("id", filter=Q(status=ApplicationStatus.HIRED)),
        rejected_count=Count("id", filter=Q(status=ApplicationStatus.REJECTED)),
        apps_this_month=Count("id", filter=Q(applied_at__gte=month_start)),
        apps_last_month=Count(
            "id",
            filter=Q(applied_at__gte=prev_month_start, applied_at__lt=prev_month_end),
        ),
    )
    status_breakdown = {
        row["status"]: row["count"]
        for row in apps_qs.values("status").annotate(count=Count("id"))
    }
    top_jobs = list(
        jobs_qs.annotate(
            real_app_count=Count("applications", filter=Q(applications__is_deleted=False))
        )
        .values("id", "title", "location", "status", "views_count", "real_app_count", "expires_at")
        .order_by("-real_app_count", "-posted_at")[:5]
    )
    return {
        "company": {
            "id": company.id,
            "name": company.name,
            "approval_status": company.approval_status,
            "is_verified": company.is_verified,
            "verification_status": company.verification_status,
            "profile_completion": company.profile_completion,
            "plan_name": company.plan_name,
            "job_limit": company.job_limit,
        },
        "total_jobs": job_agg["total_jobs"] or 0,
        "active_jobs": job_agg["active_jobs"] or 0,
        "pending_review_jobs": job_agg["pending_review_jobs"] or 0,
        "draft_jobs": job_agg["draft_jobs"] or 0,
        "closed_jobs": job_agg["closed_jobs"] or 0,
        "jobs_this_month": job_agg["jobs_this_month"] or 0,
        "jobs_last_month": job_agg["jobs_last_month"] or 0,
        "total_views": job_agg["total_views"] or 0,
        "total_applications": app_agg["total_applications"] or 0,
        "shortlisted_count": app_agg["shortlisted_count"] or 0,
        "apps_this_month": app_agg["apps_this_month"] or 0,
        "apps_last_month": app_agg["apps_last_month"] or 0,
        "funnel_counts": {
            "applied": app_agg["applied_count"] or 0,
            "shortlisted": app_agg["shortlisted_count"] or 0,
            "interview": app_agg["interview_count"] or 0,
            "hired": app_agg["hired_count"] or 0,
            "rejected": app_agg["rejected_count"] or 0,
        },
        "applications_by_status": status_breakdown,
        "top_jobs": top_jobs,
    }


def list_companies_for_admin(*, approval_status: str | None = None, search: str | None = None) -> QuerySet[Company]:
    qs = _annotated_companies_qs(Company.objects.all())
    if approval_status:
        qs = qs.filter(approval_status=approval_status)
    if search:
        term = search.strip()
        qs = qs.filter(Q(name__icontains=term) | Q(industry__icontains=term))
    return qs.order_by("-created_at")
