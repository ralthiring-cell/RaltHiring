"""Read-only selectors for job seeker applications (zero N+1)."""

from __future__ import annotations

from django.db.models import Prefetch, QuerySet

from accounts.models import User
from applications.models import Application, ApplicationStatusHistory, ScreeningAnswer


def get_candidate_applications(user: User, status_filter: str = "") -> QuerySet[Application]:
    qs = (
        Application.objects.filter(candidate=user)
        .select_related("job", "job__company", "job__location", "resume")
        .order_by("-created_at")
    )
    if status_filter.strip() and status_filter.strip() in Application.Status.values:
        qs = qs.filter(status=status_filter.strip())
    return qs


def get_candidate_application_detail(user: User, application_id: int) -> Application | None:
    return (
        Application.objects.filter(candidate=user, pk=application_id)
        .select_related("job", "job__company", "job__location", "resume")
        .prefetch_related(
            Prefetch(
                "status_history",
                queryset=ApplicationStatusHistory.objects.select_related("changed_by").order_by(
                    "-created_at"
                ),
            ),
            Prefetch(
                "screening_answers",
                queryset=ScreeningAnswer.objects.select_related("question").order_by(
                    "question__display_order", "id"
                ),
            ),
        )
        .first()
    )
