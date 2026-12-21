"""Read-only selectors for companies, company reviews, and employer dashboard."""
from django.db.models import Avg, Count, Q, QuerySet, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone

from core.choices import ApprovalStatus, JobStatus

from .models import Company, CompanyReview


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

    jobs_qs = Job.objects.filter(company=company)
    job_agg = jobs_qs.aggregate(
        total_jobs=Count("id"),
        active_jobs=Count("id", filter=Q(status=JobStatus.ACTIVE)),
        draft_jobs=Count("id", filter=Q(status=JobStatus.DRAFT)),
        closed_jobs=Count("id", filter=Q(status=JobStatus.CLOSED)),
        total_views=Sum("views_count"),
    )
    apps_qs = Application.objects.filter(job__company=company)
    status_breakdown = {
        row["status"]: row["count"]
        for row in apps_qs.values("status").annotate(count=Count("id"))
    }
    top_jobs = list(
        jobs_qs.values("id", "title", "status", "views_count", "applications_count")
        .order_by("-applications_count", "-views_count")[:5]
    )
    return {
        "company": {
            "id": company.id,
            "name": company.name,
            "approval_status": company.approval_status,
            "is_verified": company.is_verified,
        },
        "total_jobs": job_agg["total_jobs"] or 0,
        "active_jobs": job_agg["active_jobs"] or 0,
        "draft_jobs": job_agg["draft_jobs"] or 0,
        "closed_jobs": job_agg["closed_jobs"] or 0,
        "total_views": job_agg["total_views"] or 0,
        "total_applications": apps_qs.count(),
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
