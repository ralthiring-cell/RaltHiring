"""Business logic services for submitting, withdrawing, and reviewing applications."""
from django.db import IntegrityError, transaction
from django.db.models import F
from django.shortcuts import get_object_or_404
from rest_framework import status

from accounts.services import record_audit_log
from core.choices import ApplicationStatus, NotificationType
from core.exceptions import (
    AppAPIException,
    DuplicateApplicationException,
    JobClosedException,
)
from core.utils import dispatch_async_task
from jobs.models import Job
from notifications.services import create_notification
from notifications.tasks import (
    send_application_status_email_task,
    send_new_application_employer_email_task,
)
from profiles.models import Resume
from profiles.selectors import get_or_create_seeker_profile
from profiles.services import upload_resume

from .models import Application, ApplicationStatusHistory


@transaction.atomic
def apply_to_job(
    *,
    applicant,
    job: Job,
    validated_data: dict,
    request=None,
) -> Application:
    """Submit a job application with strict status/duplicate/resume ownership checks."""
    if not job.is_accepting_applications:
        raise JobClosedException()

    if Application.all_objects.filter(job=job, applicant=applicant).exists():
        raise DuplicateApplicationException()

    profile = get_or_create_seeker_profile(applicant)
    resume = None
    resume_id = validated_data.get("resume_id")
    resume_file = validated_data.get("resume_file")

    if resume_file is not None:
        resume = upload_resume(
            profile=profile,
            uploaded_file=resume_file,
            title=f"Resume for {job.title}"[:150],
            is_primary=not profile.resumes.exists(),
        )
    elif resume_id is not None:
        resume = get_object_or_404(Resume, pk=resume_id, profile=profile)
    else:
        resume = profile.resumes.filter(is_primary=True).first() or profile.resumes.first()

    try:
        application = Application.objects.create(
            job=job,
            applicant=applicant,
            resume=resume,
            cover_note=validated_data.get("cover_note", ""),
            current_location=validated_data.get("current_location") or profile.location,
            notice_period=validated_data.get("notice_period") or profile.notice_period,
            expected_salary_lpa=validated_data.get("expected_salary_lpa")
            if validated_data.get("expected_salary_lpa") is not None
            else profile.expected_salary_lpa,
            status=ApplicationStatus.APPLIED,
        )
    except IntegrityError:
        raise DuplicateApplicationException()

    ApplicationStatusHistory.objects.create(
        application=application,
        from_status="",
        to_status=ApplicationStatus.APPLIED,
        changed_by=applicant,
        note="Application submitted by candidate.",
    )
    Job.objects.filter(pk=job.pk).update(applications_count=F("applications_count") + 1)

    # Notify employer in-app + async email
    create_notification(
        recipient=job.posted_by,
        notification_type=NotificationType.APPLICATION_SUBMITTED,
        title=f"New application for {job.title}",
        message=f"{applicant.full_name} applied for {job.title}.",
        action_url=f"/employer/applicants/?job={job.id}",
        metadata={"application_id": application.id, "job_id": job.id},
    )
    transaction.on_commit(
        lambda: dispatch_async_task(send_new_application_employer_email_task, application.id)
    )
    record_audit_log(
        action="APPLICATION_SUBMITTED",
        actor=applicant,
        target_type="Application",
        target_id=application.id,
        request=request,
        metadata={"job_id": job.id},
    )
    return application


@transaction.atomic
def withdraw_application(*, application: Application, applicant, request=None) -> Application:
    """Allow applicant to withdraw an active application."""
    if application.applicant_id != applicant.id:
        raise AppAPIException(
            detail="You can only withdraw your own applications.",
            code="PERMISSION_DENIED",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if application.status in (ApplicationStatus.WITHDRAWN, ApplicationStatus.HIRED):
        raise AppAPIException(
            detail=f"Cannot withdraw an application that is already '{application.status}'.",
            code="INVALID_STATUS_TRANSITION",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    prev = application.status
    application.status = ApplicationStatus.WITHDRAWN
    application.save(update_fields=["status", "updated_at"])
    ApplicationStatusHistory.objects.create(
        application=application,
        from_status=prev,
        to_status=ApplicationStatus.WITHDRAWN,
        changed_by=applicant,
        note="Withdrawn by candidate.",
    )
    record_audit_log(
        action="APPLICATION_WITHDRAWN",
        actor=applicant,
        target_type="Application",
        target_id=application.id,
        request=request,
    )
    return application


@transaction.atomic
def update_application_status(
    *,
    application: Application,
    employer_user,
    new_status: str,
    note: str = "",
    employer_notes: str | None = None,
    request=None,
) -> Application:
    """Employer updates application status, logs history, notifies applicant, and queues email."""
    if application.status == ApplicationStatus.WITHDRAWN:
        raise AppAPIException(
            detail="Cannot update status of a withdrawn application.",
            code="APPLICATION_WITHDRAWN",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    prev_status = application.status
    application.status = new_status
    update_fields = ["status", "updated_at"]
    if employer_notes is not None:
        application.employer_notes = employer_notes
        update_fields.append("employer_notes")
    application.save(update_fields=update_fields)

    ApplicationStatusHistory.objects.create(
        application=application,
        from_status=prev_status,
        to_status=new_status,
        changed_by=employer_user,
        note=note,
    )

    create_notification(
        recipient=application.applicant,
        notification_type=NotificationType.APPLICATION_STATUS,
        title=f"Application {new_status}: {application.job.title}",
        message=(
            f"{application.job.company.name} updated your application status for "
            f"{application.job.title} to {new_status.upper()}."
        ),
        action_url="/candidate/applications/",
        metadata={
            "application_id": application.id,
            "job_id": application.job_id,
            "status": new_status,
        },
    )
    transaction.on_commit(
        lambda: dispatch_async_task(
            send_application_status_email_task, application.id, new_status
        )
    )
    record_audit_log(
        action="APPLICATION_STATUS_CHANGED",
        actor=employer_user,
        target_type="Application",
        target_id=application.id,
        request=request,
        metadata={"from": prev_status, "to": new_status},
    )
    return application
