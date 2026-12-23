"""Asynchronous Celery tasks for emails, job alerts, and scheduled job expiry."""
from datetime import timedelta
import logging

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.db.models import Q
from django.utils import timezone

from core.choices import AlertFrequency, JobStatus, NotificationType

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_verification_email_task(
    self, user_id: int, verify_url: str, raw_token: str, otp_code: str = ""
) -> bool:
    """Send account email verification link and 6-digit OTP asynchronously."""
    from accounts.models import User

    try:
        user = User.objects.get(pk=user_id)
    except User.DoesNotExist:
        return False

    otp_line = f"Verification OTP: {otp_code}\n" if otp_code else ""
    subject = "Verify your RaltHiring account"
    body = (
        f"Hi {user.full_name},\n\n"
        f"Welcome to RaltHiring! Please verify your email address using the link below:\n"
        f"{verify_url}\n\n"
        f"Verification token: {raw_token}\n"
        f"{otp_line}"
        f"This link/OTP expires in {settings.EMAIL_VERIFICATION_EXPIRY_HOURS} hours.\n\n"
        f"If you did not create this account, please ignore this email.\n"
        f"— RaltHiring Team"
    )
    try:
        send_mail(
            subject=subject,
            message=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            fail_silently=False,
        )
        return True
    except Exception as exc:
        logger.warning("Retrying verification email for user %s: %s", user_id, exc)
        raise self.retry(exc=exc)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_password_reset_email_task(self, user_id: int, reset_url: str, raw_token: str) -> bool:
    """Send password reset instructions asynchronously."""
    from accounts.models import User

    try:
        user = User.objects.get(pk=user_id)
    except User.DoesNotExist:
        return False

    expiry_mins = getattr(settings, "PASSWORD_RESET_EXPIRY_MINUTES", 15)
    subject = "Reset your RaltHiring password"
    body = (
        f"Hi {user.full_name},\n\n"
        f"We received a request to reset your RaltHiring password.\n"
        f"Use the link below to set a new password:\n{reset_url}\n\n"
        f"Reset token: {raw_token}\n"
        f"This token expires in {expiry_mins} minutes.\n\n"
        f"If you did not request this, you can safely ignore this message.\n"
        f"— RaltHiring Security Team"
    )
    try:
        send_mail(
            subject=subject,
            message=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            fail_silently=False,
        )
        return True
    except Exception as exc:
        logger.warning("Retrying password reset email for user %s: %s", user_id, exc)
        raise self.retry(exc=exc)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_application_status_email_task(self, application_id: int, new_status: str) -> bool:
    """Notify job seeker by email when employer updates application status."""
    from applications.models import Application

    try:
        app = Application.objects.select_related("applicant", "job", "job__company").get(
            pk=application_id
        )
    except Application.DoesNotExist:
        return False

    subject = f"Application Update: {app.job.title} at {app.job.company.name}"
    body = (
        f"Hi {app.applicant.full_name},\n\n"
        f"Your application for '{app.job.title}' at {app.job.company.name} "
        f"has been updated to: {new_status.upper()}.\n\n"
        f"Log in to your RaltHiring dashboard to view full details.\n"
        f"— RaltHiring Team"
    )
    try:
        send_mail(
            subject=subject,
            message=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[app.applicant.email],
            fail_silently=False,
        )
        return True
    except Exception as exc:
        logger.warning("Retrying status email for application %s: %s", application_id, exc)
        raise self.retry(exc=exc)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_new_application_employer_email_task(self, application_id: int) -> bool:
    """Notify employer when a candidate applies to their job."""
    from applications.models import Application

    try:
        app = Application.objects.select_related(
            "applicant", "job", "job__company", "job__posted_by"
        ).get(pk=application_id)
    except Application.DoesNotExist:
        return False

    employer = app.job.posted_by
    subject = f"New Applicant for {app.job.title}: {app.applicant.full_name}"
    body = (
        f"Hi {employer.full_name},\n\n"
        f"{app.applicant.full_name} ({app.applicant.email}) applied for '{app.job.title}' "
        f"at {app.job.company.name}.\n\n"
        f"Review the applicant in your Employer Dashboard.\n"
        f"— RaltHiring Team"
    )
    try:
        send_mail(
            subject=subject,
            message=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[employer.email],
            fail_silently=False,
        )
        return True
    except Exception as exc:
        logger.warning("Retrying employer email for application %s: %s", application_id, exc)
        raise self.retry(exc=exc)


def _process_job_alerts_for_frequency(frequency: str) -> int:
    """Match active alerts against recent jobs and send digest emails + notifications."""
    from jobs.models import Job, JobAlert
    from notifications.services import create_notification

    now = timezone.now()
    default_lookback = timedelta(days=7 if frequency == AlertFrequency.WEEKLY else 1)
    alerts = (
        JobAlert.objects.select_related("user", "category")
        .filter(is_active=True, frequency=frequency, user__is_active=True)
    )
    sent_count = 0

    for alert in alerts:
        since = alert.last_sent_at or (now - default_lookback)
        qs = Job.objects.select_related("company", "category").filter(
            status=JobStatus.ACTIVE,
            is_approved=True,
            expires_at__gt=now,
            posted_at__gte=since,
        )
        if alert.keyword:
            kw = alert.keyword.strip()
            qs = qs.filter(
                Q(title__icontains=kw)
                | Q(description__icontains=kw)
                | Q(company__name__icontains=kw)
                | Q(skills__name__icontains=kw)
            ).distinct()
        if alert.location:
            qs = qs.filter(location__icontains=alert.location.strip())
        if alert.category_id:
            qs = qs.filter(category_id=alert.category_id)
        if alert.job_type:
            qs = qs.filter(job_type=alert.job_type)
        if alert.experience_min is not None:
            qs = qs.filter(experience_max__gte=alert.experience_min)
        if alert.salary_min is not None:
            qs = qs.filter(salary_max__gte=alert.salary_min)

        matched_jobs = list(qs.order_by("-posted_at")[:10])
        if not matched_jobs:
            continue

        lines = [
            f"- {job.title} at {job.company.name} ({job.location}) | ₹{job.salary_min}-{job.salary_max} LPA"
            for job in matched_jobs
        ]
        body = (
            f"Hi {alert.user.full_name},\n\n"
            f"Here are {len(matched_jobs)} new jobs matching your alert '{alert.name}':\n\n"
            + "\n".join(lines)
            + f"\n\nBrowse all matching jobs at {settings.FRONTEND_URL}/jobs/\n"
            "— RaltHiring Job Alerts"
        )
        send_mail(
            subject=f"RaltHiring Alert: {len(matched_jobs)} new jobs for '{alert.name}'",
            message=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[alert.user.email],
            fail_silently=True,
        )
        create_notification(
            recipient=alert.user,
            notification_type=NotificationType.JOB_ALERT,
            title=f"{len(matched_jobs)} new jobs match '{alert.name}'",
            message=f"Top match: {matched_jobs[0].title} at {matched_jobs[0].company.name}.",
            action_url="/jobs/",
            metadata={"alert_id": alert.id, "job_ids": [j.id for j in matched_jobs]},
        )
        alert.last_sent_at = now
        alert.save(update_fields=["last_sent_at", "updated_at"])
        sent_count += 1

    return sent_count


@shared_task
def send_daily_job_alert_digest() -> int:
    """Celery beat task sending daily job alert email digests."""
    return _process_job_alerts_for_frequency(AlertFrequency.DAILY)


@shared_task
def send_weekly_job_alert_digest() -> int:
    """Celery beat task sending weekly job alert email digests."""
    return _process_job_alerts_for_frequency(AlertFrequency.WEEKLY)


@shared_task
def mark_expired_jobs_task() -> int:
    """Scheduled task transitioning past-deadline active jobs to EXPIRED."""
    from jobs.models import Job

    now = timezone.now()
    return Job.objects.filter(status=JobStatus.ACTIVE, expires_at__lte=now).update(
        status=JobStatus.EXPIRED,
        updated_at=now,
    )
