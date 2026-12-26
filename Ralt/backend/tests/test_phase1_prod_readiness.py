"""Phase 1 Production Readiness tests: feature flags, email v2, OTP cooldown, DPDP, SEO, metrics."""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import timedelta

import pytest
from django.core import mail
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from companies.models import Company
from core.features import is_feature_enabled
from core.models import Department, EducationLevel, Industry, Location
from core.privacy_models import AccountDeletionRequest, ConsentLog, DataExportRequest
from core.privacy_services import anonymize_user_account
from jobs.models import Job
from notifications.email_service import build_unsubscribe_token
from notifications.models import EmailDeadLetter, EmailPreference, EmailWebhookEvent
from notifications.tasks import send_templated_email_task


@pytest.fixture
def phase1_user(db):
    return User.objects.create_user(
        email="dpdp@test.demo",
        password="StrongPassword1!",
        full_name="DPDP Tester",
        role=User.Role.JOB_SEEKER,
    )


@pytest.mark.django_db
def test_feature_flags_and_disabled_gate():
    assert is_feature_enabled("EMAIL_V2") is True
    with override_settings(FEATURE_FLAGS={"DPDP_PRIVACY": False}):
        client = APIClient()
        res = client.post(
            "/api/v1/privacy/consents/",
            {"consent_type": "cookies", "granted": True},
            format="json",
        )
        assert res.status_code == 404
        assert res.data["error"]["code"] == "FEATURE_DISABLED"


@pytest.mark.django_db
def test_email_unsubscribe_and_hmac_bounce_webhook(phase1_user):
    client = APIClient()
    # Unsubscribe via signed token
    token = build_unsubscribe_token(phase1_user.email, category="job_alerts")
    res = client.post("/api/v1/notifications/unsubscribe/", {"token": token}, format="json")
    assert res.status_code == 200
    pref = EmailPreference.objects.get(email=phase1_user.email)
    assert pref.job_alerts_enabled is False

    # Suppressed preference skips sending job alert email
    mail.outbox.clear()
    out = send_templated_email_task.run(
        recipient_email=phase1_user.email,
        subject="Daily Job Alert",
        template_name="emails/job_alert_digest.html",
        context={"jobs": []},
    )
    assert out["status"] == "suppressed"

    # HMAC-verified bounce webhook + idempotent replay protection
    secret = "test-webhook-secret-xyz"
    payload = {
        "event_id": "evt_bounce_1",
        "provider": "sendgrid",
        "event_type": "hard_bounce",
        "email": phase1_user.email,
    }
    raw = json.dumps(payload).encode("utf-8")
    sig = hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()

    with override_settings(EMAIL_WEBHOOK_SECRET=secret):
        bad = client.post(
            "/api/v1/notifications/webhooks/email/",
            data=raw,
            content_type="application/json",
            HTTP_X_EMAIL_SIGNATURE="bad-sig",
        )
        assert bad.status_code == 403

        ok = client.post(
            "/api/v1/notifications/webhooks/email/",
            data=raw,
            content_type="application/json",
            HTTP_X_EMAIL_SIGNATURE=sig,
        )
        assert ok.status_code == 200
        assert ok.data["data"]["status"] == "processed"

        dup = client.post(
            "/api/v1/notifications/webhooks/email/",
            data=raw,
            content_type="application/json",
            HTTP_X_EMAIL_SIGNATURE=sig,
        )
        assert dup.status_code == 200
        assert dup.data["data"]["status"] == "duplicate_ignored"

    pref.refresh_from_db()
    assert pref.suppressed is True
    assert EmailWebhookEvent.objects.filter(event_id="evt_bounce_1").count() == 1


@pytest.mark.django_db
def test_email_dead_letter_on_exhausted_retries(phase1_user, monkeypatch):
    def boom(**kwargs):
        raise RuntimeError("SMTP down")

    monkeypatch.setattr("notifications.email_service.EmailService.send", boom)
    monkeypatch.setattr(send_templated_email_task, "max_retries", 0)
    res = send_templated_email_task.run(
        recipient_email=phase1_user.email,
        subject="Welcome!",
        template_name="emails/welcome.html",
        context={"recipient_name": "Tester"},
    )
    assert res["status"] == "dead_letter"
    assert EmailDeadLetter.objects.filter(recipient_email=phase1_user.email).exists()


@pytest.mark.django_db
def test_dpdp_consent_export_and_deletion_lifecycle(phase1_user):
    client = APIClient()
    # Anonymous cookie consent
    c_res = client.post(
        "/api/v1/privacy/consents/",
        {"consent_type": "cookies", "granted": True, "anonymous_id": "anon-1"},
        format="json",
    )
    assert c_res.status_code == 201
    assert ConsentLog.objects.filter(anonymous_id="anon-1").exists()

    # Data export + ZIP download
    client.force_authenticate(user=phase1_user)
    exp = client.post("/api/v1/privacy/exports/", {}, format="json")
    assert exp.status_code == 202
    export_id = exp.data["data"]["id"]
    assert DataExportRequest.objects.get(pk=export_id).status == DataExportRequest.Status.READY

    dl = client.get(f"/api/v1/privacy/exports/{export_id}/download/")
    assert dl.status_code == 200
    assert dl["Content-Type"] == "application/zip"

    # Deletion request + cancel
    dreq = client.post("/api/v1/privacy/deletion/", {"reason": "No longer looking"}, format="json")
    assert dreq.status_code == 201
    assert AccountDeletionRequest.objects.filter(user=phase1_user, status="pending").exists()

    cancel = client.delete("/api/v1/privacy/deletion/")
    assert cancel.status_code == 200
    assert cancel.data["data"]["status"] == "cancelled"

    # Anonymization replaces PII cleanly
    anonymize_user_account(phase1_user)
    phase1_user.refresh_from_db()
    assert phase1_user.is_active is False
    assert phase1_user.full_name == "Deleted User"
    assert "@anonymized.invalid" in phase1_user.email


@pytest.mark.django_db
def test_seo_sitemap_robots_and_expired_410():
    ind = Industry.objects.create(name="IT")
    dept = Department.objects.create(name="Eng")
    edu = EducationLevel.objects.create(name="B.Tech")
    loc = Location.objects.create(city="Pune", state="Maharashtra")
    comp = Company.objects.create(name="SeoCorp", industry=ind, hq_location=loc)
    live_job = Job.objects.create(
        company=comp,
        title="Live SEO Role",
        description="desc",
        requirements="req",
        location=loc,
        industry=ind,
        department=dept,
        education=edu,
        status=Job.Status.PUBLISHED,
        published_at=timezone.now(),
        expires_at=timezone.now() + timedelta(days=10),
    )
    expired_job = Job.objects.create(
        company=comp,
        title="Expired Role",
        description="desc",
        requirements="req",
        location=loc,
        industry=ind,
        department=dept,
        education=edu,
        status=Job.Status.CLOSED,
        published_at=timezone.now() - timedelta(days=40),
        expires_at=timezone.now() - timedelta(days=5),
    )

    client = APIClient()
    assert "Sitemap:" in client.get("/robots.txt").content.decode("utf-8")
    assert "sitemapindex" in client.get("/sitemap.xml").content.decode("utf-8")
    jobs_xml = client.get("/sitemap-jobs-1.xml").content.decode("utf-8")
    assert live_job.slug in jobs_xml
    assert expired_job.slug not in jobs_xml

    assert client.get(f"/api/v1/seo/jobs/{live_job.slug}/").status_code == 200
    assert client.get(f"/api/v1/seo/jobs/{expired_job.slug}/").status_code == 410


@pytest.mark.django_db
def test_otp_resend_cooldown_enforced(phase1_user, monkeypatch):
    from django.core.cache import cache

    cache.clear()

    class OkProvider:
        def send_otp(self, phone: str, otp_code: str) -> bool:
            return True

    monkeypatch.setattr("accounts.services.get_otp_provider", lambda: OkProvider())
    client = APIClient()
    client.force_authenticate(user=phase1_user)

    r1 = client.post("/api/v1/auth/otp/send/", {"phone": "+919876543210"}, format="json")
    assert r1.status_code == 200
    r2 = client.post("/api/v1/auth/otp/send/", {"phone": "+919876543210"}, format="json")
    assert r2.status_code == 429
