"""Interview scheduling, rescheduling, candidate RSVP, and RFC 5545 .ics calendar generation."""

from __future__ import annotations

from datetime import timedelta, timezone as dt_timezone
from typing import Any

from django.conf import settings
from django.db import transaction
from django.http import HttpRequest
from django.utils import timezone

from accounts.models import User
from applications.models import Application, Interview
from applications.services import transition_application_status
from companies.models import RecruiterProfile
from core.exceptions import NotFoundAppError, ValidationAppError
from core.services import record_audit_log
from core.validators import normalize_whitespace, validate_safe_url
from notifications.models import Notification
from notifications.services import create_notification


def _ics_escape(value: str) -> str:
    """Escape text values per RFC 5545 section 3.3.11."""
    return (
        (value or "")
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
        .replace("\r", "\\n")
    )


def build_ics_invite(interview: Interview) -> bytes:
    """Generate an RFC 5545 compliant .ics calendar invite for an interview."""
    start_utc = interview.scheduled_at.astimezone(dt_timezone.utc)
    end_utc = start_utc + timedelta(minutes=int(interview.duration_minutes or 45))
    now_utc = timezone.now().astimezone(dt_timezone.utc)

    job = interview.application.job
    company = job.company
    summary = f"{interview.round_title} - {job.title} ({company.name})"

    location = ""
    if interview.interview_type == Interview.InterviewType.VIDEO and interview.meeting_link:
        location = interview.meeting_link
    elif interview.interview_type == Interview.InterviewType.ONSITE and interview.location_address:
        location = interview.location_address
    elif interview.interview_type == Interview.InterviewType.PHONE:
        location = "Phone Call"

    desc_lines = [
        f"Role: {job.title}",
        f"Company: {company.name}",
        f"Round: {interview.round_title} ({interview.get_interview_type_display()})",
        f"Candidate: {interview.application.candidate.full_name}",
    ]
    if interview.interviewer_names:
        desc_lines.append(f"Interviewer(s): {interview.interviewer_names}")
    if interview.meeting_link:
        desc_lines.append(f"Meeting Link: {interview.meeting_link}")
    if interview.location_address:
        desc_lines.append(f"Address: {interview.location_address}")
    if interview.notes:
        desc_lines.append(f"Notes: {interview.notes}")

    status_map = {
        Interview.Status.CANCELLED: "CANCELLED",
        Interview.Status.RESCHEDULED: "CONFIRMED",
        Interview.Status.COMPLETED: "CONFIRMED",
    }
    ical_status = status_map.get(interview.status, "CONFIRMED")

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//RALT Hiring//Interview Scheduler//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:ralt-interview-{interview.id}@ralthiring.in",
        f"DTSTAMP:{now_utc.strftime('%Y%m%dT%H%M%SZ')}",
        f"DTSTART:{start_utc.strftime('%Y%m%dT%H%M%SZ')}",
        f"DTEND:{end_utc.strftime('%Y%m%dT%H%M%SZ')}",
        f"SUMMARY:{_ics_escape(summary)}",
        f"DESCRIPTION:{_ics_escape(chr(10).join(desc_lines))}",
        f"LOCATION:{_ics_escape(location)}",
        f"STATUS:{ical_status}",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return ("\r\n".join(lines) + "\r\n").encode("utf-8")


@transaction.atomic
def schedule_interview(
    *,
    actor: User,
    application: Application,
    round_title: str,
    interview_type: str,
    scheduled_at: Any,
    duration_minutes: int = 45,
    meeting_link: str = "",
    location_address: str = "",
    interviewer_names: str = "",
    notes: str = "",
    request: HttpRequest | None = None,
) -> Interview:
    """Create an interview slot, move application to 'interview' if valid, and notify candidate."""
    if application.status in {Application.Status.REJECTED, Application.Status.WITHDRAWN}:
        raise ValidationAppError("Cannot schedule an interview for a rejected or withdrawn application.")

    if scheduled_at <= timezone.now():
        raise ValidationAppError(
            "Interview time must be in the future.",
            details=[{"field": "scheduled_at", "message": "Select a future date and time."}],
        )

    cleaned_link = (meeting_link or "").strip()
    if cleaned_link:
        validate_safe_url(cleaned_link)
    if interview_type == Interview.InterviewType.VIDEO and not cleaned_link:
        raise ValidationAppError(
            "Meeting link is required for video interviews.",
            details=[{"field": "meeting_link", "message": "Provide a valid http/https meeting link."}],
        )
    cleaned_address = normalize_whitespace(location_address or "")
    if interview_type == Interview.InterviewType.ONSITE and not cleaned_address:
        raise ValidationAppError(
            "Location address is required for on-site interviews.",
            details=[{"field": "location_address", "message": "Provide the interview address."}],
        )

    interview = Interview.objects.create(
        application=application,
        scheduled_by=actor,
        round_title=normalize_whitespace(round_title)[:120] or "Technical Interview",
        interview_type=interview_type,
        scheduled_at=scheduled_at,
        duration_minutes=max(15, min(240, int(duration_minutes))),
        meeting_link=cleaned_link,
        location_address=cleaned_address[:255],
        interviewer_names=normalize_whitespace(interviewer_names or "")[:200],
        notes=(notes or "").strip()[:1000],
        status=Interview.Status.SCHEDULED,
        candidate_response=Interview.CandidateResponse.PENDING,
    )

    # Auto-advance pipeline to Interview stage when eligible
    if application.status in {Application.Status.VIEWED, Application.Status.SHORTLISTED}:
        transition_application_status(
            actor=actor,
            application=application,
            to_status=Application.Status.INTERVIEW,
            note=f"Scheduled {interview.round_title} for {interview.scheduled_at.strftime('%d %b %Y, %I:%M %p')}",
            request=request,
            notify_candidate=False,
        )

    when_str = timezone.localtime(interview.scheduled_at).strftime("%d %b %Y, %I:%M %p %Z")
    job = application.job
    create_notification(
        user=application.candidate,
        notif_type=Notification.Type.INTERVIEW_SCHEDULED,
        title=f"Interview scheduled: {interview.round_title}",
        body=f"{job.company.name} scheduled '{interview.round_title}' for {job.title} on {when_str}.",
        link="/user/my-applications.html",
        metadata={"interview_id": interview.id, "application_id": application.id},
        email_subject=f"Interview Invite: {interview.round_title} at {job.company.name}",
        email_template="emails/application_status.html",
        email_context={
            "title": f"Interview Scheduled: {interview.round_title}",
            "message": (
                f"{job.company.name} has scheduled your {interview.get_interview_type_display().lower()} "
                f"for {job.title} on {when_str} ({interview.duration_minutes} mins)."
            ),
            "note": cleaned_link or cleaned_address or notes,
            "cta_url": f"{settings.FRONTEND_URL}/user/my-applications.html",
            "cta_label": "View & RSVP",
        },
    )

    record_audit_log(
        actor=actor,
        action="INTERVIEW_SCHEDULED",
        entity_type="Interview",
        entity_id=interview.id,
        description=f"app={application.id} round={interview.round_title} at={interview.scheduled_at.isoformat()}",
        request=request,
    )
    return interview


@transaction.atomic
def update_interview(
    *,
    actor: User,
    interview: Interview,
    data: dict[str, Any],
    request: HttpRequest | None = None,
) -> Interview:
    """Update, reschedule, complete, or cancel an interview."""
    rescheduled = False
    if "scheduled_at" in data and data["scheduled_at"] is not None:
        if data["scheduled_at"] <= timezone.now():
            raise ValidationAppError("New interview time must be in the future.")
        if data["scheduled_at"] != interview.scheduled_at:
            interview.scheduled_at = data["scheduled_at"]
            interview.candidate_response = Interview.CandidateResponse.PENDING
            interview.response_note = ""
            rescheduled = True

    for field in ("round_title", "interview_type", "duration_minutes", "location_address", "interviewer_names", "notes"):
        if field in data and data[field] is not None:
            setattr(interview, field, data[field])

    if "meeting_link" in data and data["meeting_link"] is not None:
        link = data["meeting_link"].strip()
        if link:
            validate_safe_url(link)
        interview.meeting_link = link

    new_status = data.get("status")
    if new_status:
        interview.status = new_status
    elif rescheduled and interview.status == Interview.Status.SCHEDULED:
        interview.status = Interview.Status.RESCHEDULED

    interview.save()

    job = interview.application.job
    when_str = timezone.localtime(interview.scheduled_at).strftime("%d %b %Y, %I:%M %p %Z")
    if new_status == Interview.Status.CANCELLED:
        title = f"Interview cancelled: {interview.round_title}"
        body = f"Your interview for {job.title} at {job.company.name} was cancelled."
    elif rescheduled:
        title = f"Interview rescheduled: {interview.round_title}"
        body = f"Your interview for {job.title} at {job.company.name} moved to {when_str}."
    else:
        title = ""
        body = ""

    if title:
        create_notification(
            user=interview.application.candidate,
            notif_type=Notification.Type.INTERVIEW_SCHEDULED,
            title=title,
            body=body,
            link="/user/my-applications.html",
            metadata={"interview_id": interview.id, "status": interview.status},
        )

    record_audit_log(
        actor=actor,
        action="INTERVIEW_UPDATED",
        entity_type="Interview",
        entity_id=interview.id,
        description=f"status={interview.status} rescheduled={rescheduled}",
        request=request,
    )
    return interview


@transaction.atomic
def respond_to_interview(
    *,
    candidate: User,
    interview_id: int,
    response: str,
    note: str = "",
    request: HttpRequest | None = None,
) -> Interview:
    """Candidate accepts or declines an active scheduled/rescheduled interview."""
    interview = (
        Interview.objects.select_related("application", "application__job", "application__job__company", "scheduled_by")
        .filter(pk=interview_id, application__candidate=candidate)
        .first()
    )
    if interview is None:
        raise NotFoundAppError("Interview not found.")
    if interview.status not in {Interview.Status.SCHEDULED, Interview.Status.RESCHEDULED}:
        raise ValidationAppError("This interview is no longer active for RSVP.")

    interview.candidate_response = response
    interview.response_note = normalize_whitespace(note or "")[:300]
    interview.save(update_fields=["candidate_response", "response_note", "updated_at"])

    # Notify scheduler & company recruiters
    recipients = set()
    if interview.scheduled_by and interview.scheduled_by.is_active:
        recipients.add(interview.scheduled_by)
    for rp in RecruiterProfile.objects.filter(company=interview.application.job.company).select_related("user"):
        if rp.user.is_active and not rp.user.is_blocked:
            recipients.add(rp.user)

    for rec in recipients:
        create_notification(
            user=rec,
            notif_type=Notification.Type.INTERVIEW_SCHEDULED,
            title=f"Candidate {response}: {interview.round_title}",
            body=(
                f"{candidate.full_name} {response} '{interview.round_title}' for "
                f"{interview.application.job.title}."
            ),
            link=f"/admin/application-detail.html?id={interview.application_id}",
            metadata={"interview_id": interview.id, "response": response},
        )

    record_audit_log(
        actor=candidate,
        action="INTERVIEW_RSVP",
        entity_type="Interview",
        entity_id=interview.id,
        description=f"response={response}",
        request=request,
    )
    return interview
