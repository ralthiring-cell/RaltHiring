"""Celery tasks for async DPDP data export generation & scheduled retention/anonymization."""

from __future__ import annotations

import logging
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.utils import timezone

from core.privacy_models import AccountDeletionRequest, DataExportRequest
from core.privacy_services import anonymize_user_account, build_user_export_bundle

logger = logging.getLogger("hirehub.privacy")


@shared_task(name="core.generate_data_export_task")
def generate_data_export_task(export_request_id: int) -> dict:
    req = DataExportRequest.objects.select_related("user").filter(pk=export_request_id).first()
    if req is None:
        return {"status": "missing"}
    req.status = DataExportRequest.Status.PROCESSING
    req.save(update_fields=["status", "updated_at"])
    try:
        req.payload_json = build_user_export_bundle(req.user)
        req.status = DataExportRequest.Status.READY
        req.completed_at = timezone.now()
        req.expires_at = timezone.now() + timedelta(days=7)
        req.save(update_fields=["payload_json", "status", "completed_at", "expires_at", "updated_at"])
        return {"status": "ready", "export_request_id": req.id}
    except Exception as exc:
        logger.exception("Data export failed for id=%s", req.id)
        req.status = DataExportRequest.Status.FAILED
        req.error_message = str(exc)[:300]
        req.save(update_fields=["status", "error_message", "updated_at"])
        return {"status": "failed", "export_request_id": req.id}


@shared_task(name="core.run_data_retention_task")
def run_data_retention_task() -> dict:
    """Process due account deletions & expire stale data export bundles."""
    now = timezone.now()

    due_deletions = list(
        AccountDeletionRequest.objects.select_related("user").filter(
            status=AccountDeletionRequest.Status.PENDING,
            scheduled_for__lte=now,
        )
    )
    anonymized_count = 0
    for dreq in due_deletions:
        anonymize_user_account(dreq.user)
        dreq.status = AccountDeletionRequest.Status.COMPLETED
        dreq.completed_at = now
        dreq.save(update_fields=["status", "completed_at", "updated_at"])
        anonymized_count += 1

    expired_exports = DataExportRequest.objects.filter(
        status=DataExportRequest.Status.READY,
        expires_at__lte=now,
    ).update(status=DataExportRequest.Status.EXPIRED, payload_json={})

    retention_days = int(getattr(settings, "DATA_RETENTION_INACTIVE_DAYS", 730))
    return {
        "anonymized_accounts": anonymized_count,
        "expired_exports": expired_exports,
        "retention_days_policy": retention_days,
    }
