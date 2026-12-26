"""Celery Beat tasks for job lifecycle expiry and saved-search job alert matching."""

from __future__ import annotations

import logging
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.utils import timezone

from companies.models import Company
from jobs.models import Job, JobAlert
from jobs.selectors import filter_jobs
from jobs.services import invalidate_jobs_cache
from notifications.models import JobAlertDelivery, Notification
from notifications.services import create_notification

logger = logging.getLogger("hirehub.jobs")


@shared_task(name="jobs.expire_stale_jobs_task")
def expire_stale_jobs_task() -> dict[str, int]:
    """Mark published jobs past expires_at as expired and refresh company job counts."""
    now = timezone.now()
    stale_qs = Job.objects.filter(
        status=Job.Status.PUBLISHED,
        expires_at__isnull=False,
        expires_at__lte=now,
    )
    affected_company_ids = list(stale_qs.values_list("company_id", flat=True).distinct())
    expired_count = stale_qs.update(status=Job.Status.EXPIRED, updated_at=now)

    if affected_company_ids:
        for company in Company.objects.filter(pk__in=affected_company_ids):
            company.active_jobs_count = Job.objects.filter(
                company=company, status=Job.Status.PUBLISHED
            ).count()
            company.save(update_fields=["active_jobs_count", "updated_at"])
        invalidate_jobs_cache()

    logger.info("Expired %d stale jobs across %d companies", expired_count, len(affected_company_ids))
    return {"expired_jobs": expired_count, "companies_updated": len(affected_company_ids)}


def _alert_matches_query_params(alert: JobAlert) -> dict:
    params = dict(alert.filters or {})
    if alert.keywords:
        params["q"] = alert.keywords
    return params


def _deliver_alert_jobs(alert: JobAlert, matched_jobs: list[Job]) -> int:
    """Create deduped JobAlertDelivery rows plus in-app + HTML email notification."""
    new_jobs: list[Job] = []
    for job in matched_jobs:
        _, created = JobAlertDelivery.objects.get_or_create(alert=alert, job=job)
        if created:
            new_jobs.append(job)

    if not new_jobs:
        return 0

    job_payload = [
        {
            "title": j.title,
            "company_name": j.company.name,
            "location_city": j.location.city,
            "salary_display": j.salary_display,
            "url": f"{settings.FRONTEND_URL}/user/job-detail.html?slug={j.slug}",
        }
        for j in new_jobs[:10]
    ]
    create_notification(
        user=alert.user,
        notif_type=Notification.Type.JOB_ALERT,
        title=f"{len(new_jobs)} new job(s) match '{alert.name}'",
        body=f"Latest: {new_jobs[0].title} at {new_jobs[0].company.name}",
        link="/user/jobs.html",
        metadata={"alert_id": alert.id, "job_ids": [j.id for j in new_jobs]},
        email_subject=f"{len(new_jobs)} new HireHub job(s) for '{alert.name}'",
        email_template="emails/job_alert_digest.html",
        email_context={"alert_name": alert.name, "jobs": job_payload},
    )
    alert.last_sent_at = timezone.now()
    alert.save(update_fields=["last_sent_at", "updated_at"])
    return len(new_jobs)


@shared_task(name="jobs.match_instant_job_alerts_task")
def match_instant_job_alerts_task(job_id: int) -> dict[str, int]:
    """Match a newly published job against active instant job alerts."""
    job = Job.objects.filter(pk=job_id, status=Job.Status.PUBLISHED).select_related("company", "location").first()
    if job is None:
        return {"matched_alerts": 0, "deliveries": 0}

    alerts = JobAlert.objects.filter(
        is_active=True, frequency=JobAlert.Frequency.INSTANT
    ).select_related("user")
    matched_alerts = 0
    deliveries = 0
    for alert in alerts:
        if not alert.user.is_active or alert.user.is_blocked:
            continue
        qs, _ = filter_jobs(_alert_matches_query_params(alert))
        if qs.filter(pk=job.pk).exists():
            sent = _deliver_alert_jobs(alert, [job])
            if sent:
                matched_alerts += 1
                deliveries += sent
    return {"matched_alerts": matched_alerts, "deliveries": deliveries}


@shared_task(name="jobs.send_daily_job_alert_digests_task")
def send_daily_job_alert_digests_task() -> dict[str, int]:
    """Daily digest matcher sending newly published jobs from the past 24h."""
    cutoff = timezone.now() - timedelta(hours=24)
    alerts = JobAlert.objects.filter(
        is_active=True, frequency=JobAlert.Frequency.DAILY
    ).select_related("user")
    alerts_sent = 0
    total_jobs = 0
    for alert in alerts:
        if not alert.user.is_active or alert.user.is_blocked:
            continue
        qs, _ = filter_jobs(_alert_matches_query_params(alert))
        recent_jobs = list(qs.filter(published_at__gte=cutoff)[:10])
        if recent_jobs:
            sent = _deliver_alert_jobs(alert, recent_jobs)
            if sent:
                alerts_sent += 1
                total_jobs += sent
    return {"alerts_sent": alerts_sent, "total_jobs_delivered": total_jobs}
