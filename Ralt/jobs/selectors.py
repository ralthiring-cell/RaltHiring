"""Read-only database selectors for jobs, categories, saved jobs, alerts, and suggestions."""
from django.db.models import Count, Q, QuerySet
from django.shortcuts import get_object_or_404
from django.utils import timezone

from core.choices import ApprovalStatus, JobStatus

from .models import Job, JobAlert, JobCategory, SavedJob, SearchHistory, Skill


def get_active_jobs_queryset() -> QuerySet[Job]:
    """Return base QuerySet of publicly visible, active, approved, non-expired jobs."""
    now = timezone.now()
    return (
        Job.objects.select_related("company", "category", "posted_by")
        .prefetch_related("skills")
        .filter(
            status=JobStatus.ACTIVE,
            is_approved=True,
            expires_at__gt=now,
            company__is_deleted=False,
            company__approval_status=ApprovalStatus.APPROVED,
        )
    )


def get_public_job_by_identifier(identifier: str) -> Job:
    """Resolve job by ID or slug for public detail viewing."""
    qs = Job.objects.select_related("company", "category", "posted_by").prefetch_related("skills")
    if str(identifier).isdigit():
        return get_object_or_404(qs, pk=int(identifier))
    return get_object_or_404(qs, slug=identifier)


def get_featured_jobs(limit: int = 8) -> QuerySet[Job]:
    """Return featured active jobs for homepage spotlight."""
    return get_active_jobs_queryset().filter(is_featured=True).order_by("-posted_at")[:limit]


def get_similar_jobs(*, job: Job, limit: int = 6) -> QuerySet[Job]:
    """Return active jobs in the same category or overlapping skills, excluding current job."""
    skill_ids = list(job.skills.values_list("id", flat=True))
    return (
        get_active_jobs_queryset()
        .exclude(pk=job.pk)
        .filter(Q(category_id=job.category_id) | Q(skills__id__in=skill_ids))
        .distinct()
        .order_by("-is_featured", "-posted_at")[:limit]
    )


def list_active_jobs_for_company(*, company) -> QuerySet[Job]:
    return get_active_jobs_queryset().filter(company=company).order_by("-posted_at")


def list_employer_jobs(*, company, status_filter: str | None = None) -> QuerySet[Job]:
    qs = (
        Job.objects.select_related("company", "category", "posted_by")
        .prefetch_related("skills")
        .filter(company=company)
    )
    if status_filter:
        qs = qs.filter(status=status_filter)
    return qs.order_by("-created_at")


def list_categories_with_counts() -> QuerySet[JobCategory]:
    now = timezone.now()
    return (
        JobCategory.objects.filter(is_active=True)
        .annotate(
            active_jobs_count=Count(
                "jobs",
                filter=Q(
                    jobs__is_deleted=False,
                    jobs__status=JobStatus.ACTIVE,
                    jobs__is_approved=True,
                    jobs__expires_at__gt=now,
                ),
                distinct=True,
            )
        )
        .order_by("name")
    )


def get_popular_searches(limit: int = 6) -> list[dict]:
    """Return most frequent search keywords, falling back to curated defaults if empty."""
    rows = list(
        SearchHistory.objects.exclude(keyword="")
        .values("keyword")
        .annotate(count=Count("id"))
        .order_by("-count")[:limit]
    )
    if rows:
        return rows
    defaults = [
        "Software Developer",
        "Data Scientist",
        "Frontend Developer",
        "Remote Jobs",
        "Full Stack Developer",
        "Product Manager",
    ]
    return [{"keyword": term, "count": 0} for term in defaults[:limit]]


def get_search_suggestions(*, query: str, limit: int = 8) -> dict:
    """Return autocomplete suggestions across job titles, skills, and companies."""
    from companies.models import Company

    term = (query or "").strip()
    if len(term) < 2:
        return {"titles": [], "skills": [], "companies": []}

    titles = list(
        get_active_jobs_queryset()
        .filter(title__icontains=term)
        .values_list("title", flat=True)
        .distinct()[:limit]
    )
    skills = list(
        Skill.objects.filter(name__icontains=term)
        .values_list("name", flat=True)[:limit]
    )
    companies = list(
        Company.objects.filter(
            approval_status=ApprovalStatus.APPROVED, name__icontains=term
        )
        .values_list("name", flat=True)[:limit]
    )
    return {"titles": titles, "skills": skills, "companies": companies}


def list_saved_jobs_for_user(user) -> QuerySet[SavedJob]:
    return (
        SavedJob.objects.select_related("job", "job__company", "job__category")
        .prefetch_related("job__skills")
        .filter(user=user, job__is_deleted=False)
        .order_by("-saved_at")
    )


def list_job_alerts_for_user(user) -> QuerySet[JobAlert]:
    return (
        JobAlert.objects.select_related("category")
        .filter(user=user)
        .order_by("-created_at")
    )


def list_all_jobs_for_admin(
    *, status_filter: str | None = None, approved: bool | None = None, search: str | None = None
) -> QuerySet[Job]:
    qs = Job.objects.select_related("company", "category", "posted_by").prefetch_related("skills")
    if status_filter:
        qs = qs.filter(status=status_filter)
    if approved is not None:
        qs = qs.filter(is_approved=approved)
    if search:
        term = search.strip()
        qs = qs.filter(Q(title__icontains=term) | Q(company__name__icontains=term))
    return qs.order_by("-created_at")
