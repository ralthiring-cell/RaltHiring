"""Business logic services for submitting, withdrawing, and reviewing applications."""
import os
import uuid

from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.db.models import F
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status

from accounts.services import record_audit_log
from core.choices import ApplicationStatus, NotificationType, WorkMode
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
from profiles.services import replace_resume

from .models import Application, ApplicationStatusHistory


def calculate_match_score(
    *,
    job: Job,
    seeker_profile,
    current_location: str = "",
    expected_salary_lpa=None,
) -> int | None:
    """Compute weighted 0-100 match score; returns None if candidate has no skills.

    Weights:
      - Required skills overlap: 50
      - Experience range fit:    20
      - Location match:          15
      - Salary expectation fit:  10
      - Education:                5
    """
    cand_skills = list(seeker_profile.skills.values_list("id", "name"))
    if not cand_skills:
        return None

    cand_skill_ids = {sid for sid, _ in cand_skills}
    cand_skill_names = {sname.strip().lower() for _, sname in cand_skills if sname}

    # 1. Required skills overlap (50 pts)
    job_skills = list(job.job_skills.select_related("skill").all())
    required_skills = [js.skill for js in job_skills if js.is_required] or [
        js.skill for js in job_skills
    ]
    if required_skills:
        overlap = sum(
            1
            for sk in required_skills
            if sk.id in cand_skill_ids or sk.name.strip().lower() in cand_skill_names
        )
        skills_pts = 50.0 * (overlap / len(required_skills))
    else:
        skills_pts = 50.0

    # 2. Experience range fit (20 pts)
    exp = float(seeker_profile.total_experience_years or 0)
    exp_min = float(job.experience_min or 0)
    exp_max = max(float(job.experience_max or 0), exp_min)
    if exp_min <= exp <= exp_max:
        exp_pts = 20.0
    elif exp < exp_min:
        exp_pts = max(0.0, 20.0 - (exp_min - exp) * 5.0)
    else:
        exp_pts = max(0.0, 20.0 - (exp - exp_max) * 3.0)

    # 3. Location match (15 pts)
    job_loc = (job.location or "").strip().lower()
    cand_locs = [
        (current_location or "").strip().lower(),
        (seeker_profile.current_city or "").strip().lower(),
        (seeker_profile.location or "").strip().lower(),
        (seeker_profile.preferred_locations or "").strip().lower(),
    ]
    if job.work_mode == WorkMode.REMOTE or "remote" in job_loc:
        loc_pts = 15.0
    elif job_loc and any(job_loc in cl or cl in job_loc for cl in cand_locs if cl):
        loc_pts = 15.0
    elif job.work_mode == WorkMode.HYBRID:
        loc_pts = 5.0
    else:
        loc_pts = 0.0

    # 4. Salary expectation fit (10 pts)
    exp_sal = (
        expected_salary_lpa
        if expected_salary_lpa is not None
        else seeker_profile.expected_salary_lpa
    )
    sal_max = float(job.salary_max or 0)
    if exp_sal is None or sal_max <= 0:
        sal_pts = 5.0
    else:
        es = float(exp_sal)
        if es <= sal_max:
            sal_pts = 10.0
        else:
            over_pct = (es - sal_max) / max(sal_max, 1.0)
            sal_pts = max(0.0, 10.0 * (1.0 - over_pct * 2.0))

    # 5. Education (5 pts)
    req_edu = (job.education_requirement or "").strip().lower()
    cand_edus = list(seeker_profile.educations.values_list("degree", "field_of_study"))
    if not req_edu or "any" in req_edu:
        edu_pts = 5.0 if cand_edus else 2.5
    elif cand_edus:
        edu_text = " ".join(f"{d} {f}".lower() for d, f in cand_edus)
        if (
            ("master" in req_edu and any(k in edu_text for k in ("master", "m.tech", "m.sc", "mca", "mba", "phd")))
            or ("bachelor" in req_edu and any(k in edu_text for k in ("bachelor", "b.tech", "b.e", "b.sc", "bca", "b.com", "master", "m.tech", "mba", "phd")))
            or ("diploma" in req_edu and any(k in edu_text for k in ("diploma", "bachelor", "b.tech", "master")))
            or any(word in edu_text for word in req_edu.split() if len(word) >= 3)
        ):
            edu_pts = 5.0
        else:
            edu_pts = 2.0
    else:
        edu_pts = 0.0

    total = round(skills_pts + exp_pts + loc_pts + sal_pts + edu_pts)
    return max(0, min(100, total))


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
    resume_file = validated_data.get("resume_file")

    if resume_file is not None:
        resume = replace_resume(
            user=applicant,
            file=resume_file,
            title=f"Resume for {job.title}"[:100],
        )
    else:
        resume = Resume.objects.filter(profile=profile).first()

    if resume is None or not resume.file:
        raise AppAPIException(
            detail="Upload your resume to apply.",
            code="RESUME_REQUIRED",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    try:
        with resume.file.open("rb") as fh:
            snapshot_bytes = fh.read()
    except FileNotFoundError:
        raise AppAPIException(
            detail="Upload your resume to apply.",
            code="RESUME_REQUIRED",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    resolved_loc = validated_data.get("current_location") or profile.location
    resolved_sal = (
        validated_data.get("expected_salary_lpa")
        if validated_data.get("expected_salary_lpa") is not None
        else profile.expected_salary_lpa
    )
    computed_match = calculate_match_score(
        job=job,
        seeker_profile=profile,
        current_location=resolved_loc,
        expected_salary_lpa=resolved_sal,
    )

    try:
        application = Application.objects.create(
            job=job,
            applicant=applicant,
            resume_original_filename=resume.original_filename,
            resume_mime_type=resume.mime_type,
            resume_file_size=resume.file_size,
            cover_note=validated_data.get("cover_note", ""),
            current_location=resolved_loc,
            notice_period=validated_data.get("notice_period") or profile.notice_period,
            expected_salary_lpa=resolved_sal,
            status=ApplicationStatus.APPLIED,
            match_score=computed_match,
        )
    except IntegrityError:
        raise DuplicateApplicationException()

    _, ext = os.path.splitext(resume.original_filename or resume.file.name or "")
    snap_filename = f"{uuid.uuid4().hex}{ext.lower() or '.pdf'}"
    application.resume_snapshot.save(snap_filename, ContentFile(snapshot_bytes), save=True)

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
    if application.viewed_at is None:
        application.viewed_at = timezone.now()
        update_fields.append("viewed_at")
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
