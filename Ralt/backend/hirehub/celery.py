"""Celery application configuration for HireHub."""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "hirehub.settings.dev")

app = Celery("hirehub")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
