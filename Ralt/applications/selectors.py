"""Read-only selectors for job applications and applicant pipelines."""
from django.db.models import Q, QuerySet
from django.shortcuts import get_object_or_404

from .models import Application


def get_my_applications(*, user, status_filter: str | None = None) -> QuerySet[Application]:
    qs = (
        Application.objects.select_related(
            "job", "job__company", "job__category", "resume"
        )
        .prefetch_related("status_history")
        .filter(applicant=user)
    )
    if status_filter:
        qs = qs.filter(status=status_filter)
    return qs.order_by("-applied_at")


def get_employer_applicants(
    *,
    company,
    job_id: int | None = None,
    status_filter: str | None = None,
    search: str | None = None,
) -> QuerySet[Application]:
    qs = (
        Application.objects.select_related(
            "job",
            "job__company",
            "applicant",
            "applicant__seeker_profile",
            "resume",
        )
        .prefetch_related("status_history", "applicant__seeker_profile__skills")
        .filter(job__company=company)
    )
    if job_id is not None:
        qs = qs.filter(job_id=job_id)
    if status_filter:
        qs = qs.filter(status=status_filter)
    if search:
        term = search.strip()
        qs = qs.filter(
            Q(applicant__first_name__icontains=term)
            | Q(applicant__last_name__icontains=term)
            | Q(applicant__email__icontains=term)
            | Q(job__title__icontains=term)
        )
    return qs.order_by("-applied_at")


def get_application_for_participant(*, application_id: int) -> Application:
    return get_object_or_404(
        Application.objects.select_related(
            "job",
            "job__company",
            "applicant",
            "applicant__seeker_profile",
            "resume",
        ).prefetch_related("status_history"),
        pk=application_id,
    )
