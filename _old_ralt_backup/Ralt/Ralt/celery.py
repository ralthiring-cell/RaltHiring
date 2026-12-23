"""Celery configuration for RaltHiring."""
import os

from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "Ralt.settings.dev")

app = Celery("Ralt")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

app.conf.beat_schedule = {
    "send-daily-job-alerts": {
        "task": "notifications.tasks.send_daily_job_alert_digest",
        "schedule": crontab(hour=8, minute=0),
    },
    "send-weekly-job-alerts": {
        "task": "notifications.tasks.send_weekly_job_alert_digest",
        "schedule": crontab(hour=8, minute=30, day_of_week="monday"),
    },
    "mark-expired-jobs-daily": {
        "task": "notifications.tasks.mark_expired_jobs_task",
        "schedule": crontab(hour=0, minute=5),
    },
}
