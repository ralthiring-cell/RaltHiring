"""Phase 2 tests: Auth, lockout, refresh reuse detection, RBAC, validators, security headers."""

from __future__ import annotations

import re

import pytest
from django.core import mail
from django.test import RequestFactory
from rest_framework import serializers

from accounts import services as auth_services
from accounts.models import User, UserSession
from core.logging_utils import mask_email, mask_pii
from core.permissions import (
    IsJobSeeker,
    IsModerator,
    IsRecruiter,
    IsSuperAdmin,
)
from core.validators import (
    escape_like_wildcards,
    sanitize_html,
    validate_indian_phone,
    validate_linkedin_url,
    validate_person_name,
)

pytestmark = pytest.mark.django_db


def _auth_headers(access_token: str) -> dict[str, str]:
    return {"HTTP_AUTHORIZATION": f"Bearer {access_token}"}


# ---------------------------------------------------------------------------
# Health, Readiness, Middleware & Envelope
# ---------------------------------------------------------------------------


def test_health_and_readiness_endpoints(api_client) -> None:
    health = api_client.get("/api/v1/health/")
    assert health.status_code == 200
    assert health.json()["success"] is True
    assert health.json()["data"]["status"] == "ok"
    assert health["X-Request-ID"].startswith("req_")
    assert health["X-Content-Type-Options"] == "nosniff"
    assert health["X-Frame-Options"] == "DENY"
    assert health["Cache-Control"] == "no-store"

    ready = api_client.get("/api/v1/ready/")
    assert ready.status_code == 200
    assert ready.json()["data"]["checks"] == {"database": "ok", "cache": "ok"}


def test_custom_request_id_echoed(api_client) -> None:
    res = api_client.get("/api/v1/health/", HTTP_X_REQUEST_ID="trace-abc-123")
    assert res["X-Request-ID"] == "trace-abc-123"


# ---------------------------------------------------------------------------
# Registration & Strict Input Validation
# ---------------------------------------------------------------------------


def test_register_happy_path_and_verification_email(api_client) -> None:
    res = api_client.post(
        "/api/v1/auth/register/",
        {
            "email": "  New.User@Example.COM ",
            "password": "ValidPassword2026",
            "full_name": "  Rohan   Verma ",
            "role": "job_seeker",
            "phone": "9876543210",
        },
        format="json",
    )
    assert res.status_code == 201
    body = res.json()
    assert body["success"] is True
    assert body["data"]["user"]["email"] == "new.user@example.com"
    assert body["data"]["user"]["full_name"] == "Rohan Verma"
    assert body["data"]["user"]["phone"] == "+919876543210"
    assert "access" in body["data"]["tokens"]
    assert "refresh" in body["data"]["tokens"]
    assert len(mail.outbox) == 1
    assert "verify_token=" in mail.outbox[0].body


def test_register_rejects_unknown_fields_and_privileged_role(api_client) -> None:
    unknown_res = api_client.post(
        "/api/v1/auth/register/",
        {
            "email": "hacker@example.com",
            "password": "ValidPassword2026",
            "full_name": "Test User",
            "is_superuser": True,
        },
        format="json",
    )
    assert unknown_res.status_code == 400
    assert unknown_res.json()["success"] is False
    assert unknown_res.json()["error"]["code"] == "VALIDATION_ERROR"

    role_res = api_client.post(
        "/api/v1/auth/register/",
        {
            "email": "admin2@example.com",
            "password": "ValidPassword2026",
            "full_name": "Test User",
            "role": "super_admin",
        },
        format="json",
    )
    assert role_res.status_code == 400


def test_register_duplicate_email_returns_conflict(api_client, seeker_user) -> None:
    res = api_client.post(
        "/api/v1/auth/register/",
        {
            "email": seeker_user.email.upper(),
            "password": "ValidPassword2026",
            "full_name": "Duplicate User",
        },
        format="json",
    )
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "CONFLICT"


def test_register_rejects_weak_and_common_passwords(api_client) -> None:
    res1 = api_client.post(
        "/api/v1/auth/register/",
        {"email": "w1@example.com", "password": "onlyletters", "full_name": "Weak One"},
        format="json",
    )
    assert res1.status_code == 400

    res2 = api_client.post(
        "/api/v1/auth/register/",
        {"email": "w2@example.com", "password": "password123", "full_name": "Weak Two"},
        format="json",
    )
    assert res2.status_code == 400


# ---------------------------------------------------------------------------
# Login, Account Lockout & Blocked Account
# ---------------------------------------------------------------------------


def test_login_lockout_after_repeated_failures(api_client, seeker_user, settings) -> None:
    settings.ACCOUNT_LOCKOUT_THRESHOLD = 3
    for _ in range(3):
        res = api_client.post(
            "/api/v1/auth/login/",
            {"email": seeker_user.email, "password": "WrongPassword9"},
            format="json",
        )
        assert res.status_code == 401

    locked = api_client.post(
        "/api/v1/auth/login/",
        {"email": seeker_user.email, "password": "StrongPassword123"},
        format="json",
    )
    assert locked.status_code == 423
    assert locked.json()["error"]["code"] == "ACCOUNT_LOCKED"


def test_blocked_user_cannot_login(api_client, seeker_user) -> None:
    seeker_user.is_blocked = True
    seeker_user.save(update_fields=["is_blocked"])
    res = api_client.post(
        "/api/v1/auth/login/",
        {"email": seeker_user.email, "password": "StrongPassword123"},
        format="json",
    )
    assert res.status_code == 403


# ---------------------------------------------------------------------------
# Refresh Rotation, Reuse Detection & Session Management
# ---------------------------------------------------------------------------


def test_refresh_rotation_and_reuse_detection(api_client, seeker_user) -> None:
    login_res = api_client.post(
        "/api/v1/auth/login/",
        {"email": seeker_user.email, "password": "StrongPassword123", "device_name": "Chrome Win"},
        format="json",
    )
    assert login_res.status_code == 200
    old_refresh = login_res.json()["data"]["tokens"]["refresh"]

    # First rotation succeeds
    rot_res = api_client.post("/api/v1/auth/refresh/", {"refresh": old_refresh}, format="json")
    assert rot_res.status_code == 200
    new_refresh = rot_res.json()["data"]["tokens"]["refresh"]
    assert new_refresh != old_refresh

    # Reusing the rotated token triggers reuse detection and kills the entire family
    reuse_res = api_client.post("/api/v1/auth/refresh/", {"refresh": old_refresh}, format="json")
    assert reuse_res.status_code == 401
    assert reuse_res.json()["error"]["code"] == "TOKEN_REUSE_DETECTED"
    assert UserSession.objects.filter(user=seeker_user, is_revoked=False).count() == 0

    # Even the newly rotated token from that family is now rejected
    after_res = api_client.post("/api/v1/auth/refresh/", {"refresh": new_refresh}, format="json")
    assert after_res.status_code == 401


def test_sessions_list_revoke_and_idor_protection(api_client, seeker_user, second_seeker) -> None:
    login_a = api_client.post(
        "/api/v1/auth/login/",
        {"email": seeker_user.email, "password": "StrongPassword123", "device_name": "Laptop A"},
        format="json",
    ).json()["data"]["tokens"]
    login_b = api_client.post(
        "/api/v1/auth/login/",
        {"email": second_seeker.email, "password": "StrongPassword123", "device_name": "Phone B"},
        format="json",
    ).json()["data"]["tokens"]

    # Seeker A cannot revoke Seeker B's session
    idor_res = api_client.post(
        f"/api/v1/auth/sessions/{login_b['session_id']}/revoke/",
        **_auth_headers(login_a["access"]),
    )
    assert idor_res.status_code == 404

    # Seeker A lists & revokes own session
    list_res = api_client.get("/api/v1/auth/sessions/", **_auth_headers(login_a["access"]))
    assert list_res.status_code == 200
    assert len(list_res.json()["data"]) == 1

    logout_all = api_client.post("/api/v1/auth/logout-all/", **_auth_headers(login_a["access"]))
    assert logout_all.status_code == 200
    assert logout_all.json()["data"]["revoked_sessions"] == 1


# ---------------------------------------------------------------------------
# Change Password, Forgot/Reset Password, Email Verify & Phone OTP
# ---------------------------------------------------------------------------


def test_change_password_and_forgot_reset_flow(api_client, seeker_user) -> None:
    tokens = api_client.post(
        "/api/v1/auth/login/",
        {"email": seeker_user.email, "password": "StrongPassword123"},
        format="json",
    ).json()["data"]["tokens"]

    change_res = api_client.post(
        "/api/v1/auth/change-password/",
        {"current_password": "StrongPassword123", "new_password": "NewStrongPassword456"},
        format="json",
        **_auth_headers(tokens["access"]),
    )
    assert change_res.status_code == 200

    # Forgot password (non-enumerating)
    mail.outbox.clear()
    forgot_unknown = api_client.post(
        "/api/v1/auth/forgot-password/", {"email": "nobody@example.com"}, format="json"
    )
    assert forgot_unknown.status_code == 200
    assert len(mail.outbox) == 0

    forgot_known = api_client.post(
        "/api/v1/auth/forgot-password/", {"email": seeker_user.email}, format="json"
    )
    assert forgot_known.status_code == 200
    assert len(mail.outbox) == 1
    token_match = re.search(r"token=([A-Za-z0-9\-_]+)", mail.outbox[0].body)
    assert token_match is not None
    raw_token = token_match.group(1)

    reset_res = api_client.post(
        "/api/v1/auth/reset-password/",
        {"token": raw_token, "new_password": "ResetPassword789"},
        format="json",
    )
    assert reset_res.status_code == 200

    # Replay must fail
    replay_res = api_client.post(
        "/api/v1/auth/reset-password/",
        {"token": raw_token, "new_password": "AnotherPassword999"},
        format="json",
    )
    assert replay_res.status_code == 400


def test_email_verify_and_phone_otp_flows(api_client, seeker_user, monkeypatch) -> None:
    mail.outbox.clear()
    auth_services.send_email_verification(user=seeker_user)
    match = re.search(r"verify_token=([A-Za-z0-9\-_]+)", mail.outbox[0].body)
    assert match is not None

    verify_res = api_client.post(
        "/api/v1/auth/verify-email/", {"token": match.group(1)}, format="json"
    )
    assert verify_res.status_code == 200
    assert verify_res.json()["data"]["user"]["is_email_verified"] is True

    captured: dict[str, str] = {}

    class DummyProvider:
        def send_otp(self, phone: str, otp_code: str) -> bool:
            captured["otp"] = otp_code
            return True

    monkeypatch.setattr("accounts.services.get_otp_provider", lambda: DummyProvider())
    tokens = api_client.post(
        "/api/v1/auth/login/",
        {"email": seeker_user.email, "password": "StrongPassword123"},
        format="json",
    ).json()["data"]["tokens"]

    send_res = api_client.post(
        "/api/v1/auth/otp/send/",
        {"phone": "+919876501234"},
        format="json",
        **_auth_headers(tokens["access"]),
    )
    assert send_res.status_code == 200

    bad_otp = api_client.post(
        "/api/v1/auth/otp/verify/",
        {"otp": "000000"},
        format="json",
        **_auth_headers(tokens["access"]),
    )
    assert bad_otp.status_code == 400

    ok_otp = api_client.post(
        "/api/v1/auth/otp/verify/",
        {"otp": captured["otp"]},
        format="json",
        **_auth_headers(tokens["access"]),
    )
    assert ok_otp.status_code == 200
    assert ok_otp.json()["data"]["user"]["is_phone_verified"] is True


# ---------------------------------------------------------------------------
# Validators, Sanitization, PII Masking & RBAC Unit Tests
# ---------------------------------------------------------------------------


def test_validators_and_sanitization() -> None:
    assert validate_indian_phone("98765 43210") == "+919876543210"
    with pytest.raises(serializers.ValidationError):
        validate_indian_phone("1234567890")

    assert validate_person_name("  Priya   O'Connor ") == "Priya O'Connor"
    assert validate_linkedin_url("https://www.linkedin.com/in/aarav") == "https://www.linkedin.com/in/aarav"
    with pytest.raises(serializers.ValidationError):
        validate_linkedin_url("https://evil.com/in/aarav")

    clean = sanitize_html('<p>Hello</p><script>alert(1)</script><img src=x onerror=alert(2)>')
    assert "<script" not in clean.lower()
    assert "onerror" not in clean.lower()
    assert "<p>Hello</p>" in clean

    assert escape_like_wildcards(r"100%_test\a") == r"100\%\_test\\a"
    assert "***" in mask_email("aarav.sharma@example.com")
    assert "987****210" in mask_pii("Call +919876543210")


def test_rbac_permission_classes(seeker_user, recruiter_user, moderator_user, super_admin_user) -> None:
    rf = RequestFactory()

    def _req(user):
        req = rf.get("/")
        req.user = user
        return req

    assert IsJobSeeker().has_permission(_req(seeker_user), None) is True
    assert IsJobSeeker().has_permission(_req(recruiter_user), None) is False
    assert IsRecruiter().has_permission(_req(recruiter_user), None) is True
    assert IsModerator().has_permission(_req(moderator_user), None) is True
    assert IsModerator().has_permission(_req(super_admin_user), None) is True
    assert IsModerator().has_permission(_req(recruiter_user), None) is False
    assert IsSuperAdmin().has_permission(_req(super_admin_user), None) is True
    assert IsSuperAdmin().has_permission(_req(moderator_user), None) is False
