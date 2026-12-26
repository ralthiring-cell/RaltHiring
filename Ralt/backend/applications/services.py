"""Application submission, duplicate prevention, status pipeline transitions, and notifications."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.conf import settings
from django.db import transaction
from django.db.models import F, Q
from django.http import HttpRequest
from django.utils import timezone

from accounts.models import User
from applications.models import Application, ApplicationStatusHistory, ScreeningAnswer
from companies.models import RecruiterProfile
from core.exceptions import ConflictAppError, NotFoundAppError, ValidationAppError
from core.services import record_audit_log
from core.validators import sanitize_html
from jobs.models import Job
from notifications.models import Notification
from notifications.services import create_notification
from profiles.models import JobSeekerProfile, Resume


@transaction.atomic
def apply_to_job(
    *,
    candidate: User,
    job_slug: str,
    resume_id: int | None = None,
    cover_letter: str = "",
    expected_ctc_lpa: Decimal | None = None,
    screening_answers: list[dict[str, Any]] | None = None,
    request: HttpRequest | None = None,
) -> Application:
    """Submit a job application with IDOR-safe resume check & required screening validation."""
    now = timezone.now()
    job = (
        Job.objects.select_related("company")
        .prefetch_related("screening_questions")
        .filter(slug=job_slug, status=Job.Status.PUBLISHED)
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
        .first()
    )
    if job is None:
        raise NotFoundAppError("This job is not found or is no longer accepting applications.")

    if Application.all_objects.filter(job=job, candidate=candidate).exists():
        raise ConflictAppError("You have already applied to this job.")

    profile, _ = JobSeekerProfile.objects.get_or_create(user=candidate)
    if resume_id is not None:
        resume = Resume.objects.filter(pk=resume_id, profile=profile).first()
        if resume is None:
            raise ValidationAppError(
                "Selected resume was not found in your account.",
                details=[{"field": "resume_id", "message": "Invalid resume."}],
            )
    else:
        resume = (
            Resume.objects.filter(profile=profile)
            .order_by("-is_default", "-created_at")
            .first()
        )
        if resume is None:
            raise ValidationAppError(
                "Please upload a resume before applying.",
                details=[{"field": "resume_id", "message": "Resume required."}],
            )

    # Validate screening answers against job questions
    questions = {q.id: q for q in job.screening_questions.all()}
    provided = {int(a["question_id"]): str(a["answer_text"]).strip() for a in (screening_answers or [])}
    missing_errors = []
    for q_id, q_obj in questions.items():
        if q_obj.is_required and not provided.get(q_id):
            missing_errors.append(
                {
                    "field": f"screening_answers.{q_id}",
                    "message": f"Answer required for: {q_obj.question_text}",
                }
            )
    if missing_errors:
        raise ValidationAppError("Please answer all required screening questions.", details=missing_errors)

    application = Application.objects.create(
        job=job,
        candidate=candidate,
        resume=resume,
        cover_letter=sanitize_html(cover_letter),
        status=Application.Status.APPLIED,
        status_updated_at=now,
        expected_ctc_lpa=expected_ctc_lpa if expected_ctc_lpa is not None else profile.expected_ctc_lpa,
        notice_period_snapshot=profile.notice_period,
    )

    answer_rows = [
        ScreeningAnswer(
            application=application,
            question=questions[q_id],
            answer_text=ans[:2000],
        )
        for q_id, ans in provided.items()
        if q_id in questions and ans
    ]
    if answer_rows:
        ScreeningAnswer.objects.bulk_create(answer_rows)

    ApplicationStatusHistory.objects.create(
        application=application,
        from_status="",
        to_status=Application.Status.APPLIED,
        changed_by=candidate,
        note="Application submitted via HireHub.",
    )
    Job.objects.filter(pk=job.pk).update(applications_count=F("applications_count") + 1)

    # Notify candidate (in-app + HTML email)
    create_notification(
        user=candidate,
        notif_type=Notification.Type.APPLICATION_STATUS,
        title=f"Applied to {job.title}",
        body=f"Your application to {job.company.name} has been received.",
        link="/user/my-applications.html",
        metadata={"application_id": application.id, "job_slug": job.slug},
        email_subject=f"Application received: {job.title} at {job.company.name}",
        email_template="emails/application_status.html",
        email_context={
            "title": "Application Submitted!",
            "message": f"Your application for {job.title} at {job.company.name} was submitted successfully.",
            "cta_url": f"{settings.FRONTEND_URL}/user/my-applications.html",
            "cta_label": "Track Application",
        },
    )

    # Notify company recruiters
    recruiter_users = [
        rp.user
        for rp in RecruiterProfile.objects.filter(company=job.company).select_related("user")
        if rp.user.is_active and not rp.user.is_blocked
    ]
    for rec_user in recruiter_users:
        create_notification(
            user=rec_user,
            notif_type=Notification.Type.NEW_APPLICATION,
            title=f"New applicant for {job.title}",
            body=f"{candidate.full_name} applied to {job.title}.",
            link=f"/admin/application-detail.html?id={application.id}",
            metadata={"application_id": application.id, "job_id": job.id},
        )

    record_audit_log(
        actor=candidate,
        action="APPLICATION_SUBMITTED",
        entity_type="Application",
        entity_id=application.id,
        description=f"job={job.slug}",
        request=request,
    )
    return application


@transaction.atomic
def transition_application_status(
    *,
    actor: User,
    application: Application,
    to_status: str,
    note: str = "",
    request: HttpRequest | None = None,
    notify_candidate: bool = True,
) -> Application:
    """Validate and apply an application pipeline transition with row-lock, history & email."""
    application = (
        Application.objects.select_for_update()
        .select_related("job", "job__company", "candidate")
        .get(pk=application.pk)
    )
    if to_status == application.status:
        return application
    allowed = Application.ALLOWED_TRANSITIONS.get(application.status, set())
    if to_status not in allowed:
        raise ValidationAppError(
            f"Cannot transition application from '{application.status}' to '{to_status}'."
        )

    old_status = application.status
    application.status = to_status
    application.status_updated_at = timezone.now()
    update_fields = ["status", "status_updated_at", "updated_at"]
    if to_status == Application.Status.WITHDRAWN:
        application.withdrawn_at = timezone.now()
        application.withdrawal_reason = note[:255]
        update_fields.extend(["withdrawn_at", "withdrawal_reason"])
    application.save(update_fields=update_fields)

    ApplicationStatusHistory.objects.create(
        application=application,
        from_status=old_status,
        to_status=to_status,
        changed_by=actor,
        note=note[:500],
    )

    if notify_candidate and to_status != Application.Status.WITHDRAWN:
        label = application.get_status_display()
        create_notification(
            user=application.candidate,
            notif_type=Notification.Type.APPLICATION_STATUS,
            title=f"Application update: {label}",
            body=f"Your application for {application.job.title} at {application.job.company.name} is now {label}.",
            link="/user/my-applications.html",
            metadata={"application_id": application.id, "status": to_status},
            email_subject=f"Update on your application for {application.job.title}",
            email_template="emails/application_status.html",
            email_context={
                "title": f"Status Updated: {label}",
                "message": (
                    f"Your application for {application.job.title} at "
                    f"{application.job.company.name} has moved to {label}."
                ),
                "note": note,
                "cta_url": f"{settings.FRONTEND_URL}/user/my-applications.html",
                "cta_label": "View Details",
            },
        )

    record_audit_log(
        actor=actor,
        action="APPLICATION_STATUS_CHANGED",
        entity_type="Application",
        entity_id=application.id,
        description=f"{old_status} -> {to_status}",
        changes={"from": old_status, "to": to_status, "note": note[:200]},
        request=request,
    )
    return application


@transaction.atomic
def withdraw_application(
    *,
    candidate: User,
    application_id: int,
    reason: str = "",
    request: HttpRequest | None = None,
) -> Application:
    application = (
        Application.objects.select_related("job", "job__company", "candidate")
        .filter(pk=application_id, candidate=candidate)
        .first()
    )
    if application is None:
        raise NotFoundAppError("Application not found.")
    return transition_application_status(
        actor=candidate,
        application=application,
        to_status=Application.Status.WITHDRAWN,
        note=reason or "Withdrawn by candidate.",
        request=request,
        notify_candidate=False,
    )
