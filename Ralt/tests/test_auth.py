"""Authentication, JWT lifecycle, verification, lockout, and rate-limit tests."""
import re

from django.core import mail
import pytest
from rest_framework import status

from accounts.models import AuditLog, User
from core.choices import UserRole


@pytest.mark.django_db(transaction=True)
class TestAuthenticationFlow:
    def test_job_seeker_register_and_verify_email(self, api_client):
        payload = {
            "first_name": "Kiran",
            "last_name": "Desai",
            "email": "Kiran.Desai@Example.com",
            "phone": "9876543210",
            "password": "Strong@Password9",
            "confirm_password": "Strong@Password9",
            "headline": "Python Engineer",
            "location": "Bengaluru",
        }
        resp = api_client.post("/api/v1/auth/register/seeker/", payload, format="json")
        assert resp.status_code == status.HTTP_201_CREATED
        assert resp.data["success"] is True
        assert resp.data["data"]["user"]["email"] == "kiran.desai@example.com"
        assert resp.data["data"]["user"]["role"] == UserRole.JOB_SEEKER
        assert "access" in resp.data["data"]["tokens"]
        assert "refresh" in resp.data["data"]["tokens"]

        user = User.objects.get(email="kiran.desai@example.com")
        assert user.password.startswith("argon2$")
        assert user.is_verified is False
        assert AuditLog.objects.filter(actor=user, action="USER_REGISTERED").exists()

        # Verification email sent eagerly in tests
        assert len(mail.outbox) == 1
        match = re.search(r"Verification token: (\S+)", mail.outbox[0].body)
        assert match is not None
        raw_token = match.group(1)

        verify_resp = api_client.post(
            "/api/v1/auth/verify-email/", {"token": raw_token}, format="json"
        )
        assert verify_resp.status_code == status.HTTP_200_OK
        user.refresh_from_db()
        assert user.is_verified is True

        # Token is single-use
        reuse_resp = api_client.post(
            "/api/v1/auth/verify-email/", {"token": raw_token}, format="json"
        )
        assert reuse_resp.status_code == status.HTTP_400_BAD_REQUEST
        assert reuse_resp.data["code"] == "INVALID_OR_EXPIRED_TOKEN"

    def test_employer_register_creates_company(self, api_client):
        payload = {
            "first_name": "Neha",
            "last_name": "Kulkarni",
            "email": "neha@novatech.in",
            "phone": "9811122233",
            "password": "Strong@Password9",
            "confirm_password": "Strong@Password9",
            "company_name": "NovaTech Solutions",
            "designation": "Head of Talent",
            "industry": "IT & Software",
            "headquarters": "Pune",
        }
        resp = api_client.post("/api/v1/auth/register/employer/", payload, format="json")
        assert resp.status_code == status.HTTP_201_CREATED
        user = User.objects.get(email="neha@novatech.in")
        assert user.role == UserRole.EMPLOYER
        assert user.employer_profile.company.name == "NovaTech Solutions"

    def test_login_refresh_and_logout_blacklists_token(self, api_client, seeker_user):
        login_resp = api_client.post(
            "/api/v1/auth/login/",
            {"email": seeker_user.email, "password": "Strong@Password1"},
            format="json",
        )
        assert login_resp.status_code == status.HTTP_200_OK
        access = login_resp.data["data"]["tokens"]["access"]
        refresh = login_resp.data["data"]["tokens"]["refresh"]

        # Refresh rotates and returns a new refresh token
        refresh_resp = api_client.post(
            "/api/v1/auth/token/refresh/", {"refresh": refresh}, format="json"
        )
        assert refresh_resp.status_code == status.HTTP_200_OK
        new_refresh = refresh_resp.data["data"]["refresh"]
        new_access = refresh_resp.data["data"]["access"]

        # Logout blacklists new_refresh
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {new_access}")
        logout_resp = api_client.post(
            "/api/v1/auth/logout/", {"refresh": new_refresh}, format="json"
        )
        assert logout_resp.status_code == status.HTTP_200_OK

        # Using blacklisted refresh fails
        api_client.credentials()
        reuse_refresh = api_client.post(
            "/api/v1/auth/token/refresh/", {"refresh": new_refresh}, format="json"
        )
        assert reuse_refresh.status_code == status.HTTP_401_UNAUTHORIZED
        assert reuse_refresh.data["success"] is False

    def test_account_lockout_and_rate_limiting(self, api_client, seeker_user, settings):
        # First 4 failed attempts fail with 401; 5th locks account with 423; 6th hits 5/min rate limit (429)
        for i in range(4):
            r = api_client.post(
                "/api/v1/auth/login/",
                {"email": seeker_user.email, "password": "Wrong@Password1"},
                format="json",
            )
            assert r.status_code == status.HTTP_401_UNAUTHORIZED

        r5 = api_client.post(
            "/api/v1/auth/login/",
            {"email": seeker_user.email, "password": "Wrong@Password1"},
            format="json",
        )
        assert r5.status_code == status.HTTP_423_LOCKED
        assert r5.data["code"] == "ACCOUNT_LOCKED"

        # 6th request within 1 minute triggers 5/min rate limiter
        r6 = api_client.post(
            "/api/v1/auth/login/",
            {"email": seeker_user.email, "password": "Strong@Password1"},
            format="json",
        )
        assert r6.status_code == status.HTTP_429_TOO_MANY_REQUESTS
        assert r6.data["code"] == "RATE_LIMIT_EXCEEDED"

    def test_forgot_and_reset_password_clears_lockout(self, api_client, seeker_user):
        seeker_user.failed_login_attempts = 5
        seeker_user.save(update_fields=["failed_login_attempts"])

        resp = api_client.post(
            "/api/v1/auth/forgot-password/", {"email": seeker_user.email}, format="json"
        )
        assert resp.status_code == status.HTTP_200_OK
        assert len(mail.outbox) == 1
        match = re.search(r"Reset token: (\S+)", mail.outbox[0].body)
        assert match is not None

        reset_resp = api_client.post(
            "/api/v1/auth/reset-password/",
            {
                "token": match.group(1),
                "new_password": "NewStrong@Password2",
                "confirm_password": "NewStrong@Password2",
            },
            format="json",
        )
        assert reset_resp.status_code == status.HTTP_200_OK

        login_resp = api_client.post(
            "/api/v1/auth/login/",
            {"email": seeker_user.email, "password": "NewStrong@Password2"},
            format="json",
        )
        assert login_resp.status_code == status.HTTP_200_OK

    def test_change_password(self, auth_client, seeker_user):
        resp = auth_client.post(
            "/api/v1/auth/change-password/",
            {
                "current_password": "Strong@Password1",
                "new_password": "Updated@Password99",
                "confirm_password": "Updated@Password99",
            },
            format="json",
        )
        assert resp.status_code == status.HTTP_200_OK
        seeker_user.refresh_from_db()
        assert seeker_user.check_password("Updated@Password99")

    def test_unified_register_otp_verify_mobile_login_remember_me_and_me_patch(
        self, api_client
    ):
        # Unified /auth/register/ with full_name + mobile + OTP verification
        payload = {
            "full_name": "Dr. Ananya K.",
            "email": "ananya.k@example.com",
            "mobile": "9812345678",
            "password": "Strong@Password9",
            "confirm_password": "Strong@Password9",
            "role": "job_seeker",
            "experience_level": "experienced",
            "terms_accepted": True,
        }
        reg_resp = api_client.post("/api/v1/auth/register/", payload, format="json")
        assert reg_resp.status_code == status.HTTP_201_CREATED
        assert reg_resp.data["data"]["user"]["full_name"] == "Dr. Ananya K."
        assert reg_resp.data["data"]["user"]["mobile"] == "9812345678"
        assert "access" in reg_resp.data["data"]

        # Extract 6-digit OTP from verification email
        assert len(mail.outbox) == 1
        otp_match = re.search(r"Verification OTP: (\d{6})", mail.outbox[0].body)
        assert otp_match is not None
        otp_code = otp_match.group(1)

        # Unverified user blocked from IsVerified endpoint
        api_client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {reg_resp.data['data']['access']}"
        )
        unverified_resp = api_client.get("/api/v1/auth/verified-status/")
        assert unverified_resp.status_code == status.HTTP_403_FORBIDDEN

        # Verify using OTP
        verify_otp = api_client.post(
            "/api/v1/auth/verify-email/",
            {"email": "ananya.k@example.com", "otp": otp_code},
            format="json",
        )
        assert verify_otp.status_code == status.HTTP_200_OK
        assert verify_otp.data["data"]["user"]["is_email_verified"] is True

        # Verified user now passes IsVerified endpoint
        verified_resp = api_client.get("/api/v1/auth/verified-status/")
        assert verified_resp.status_code == status.HTTP_200_OK

        # Login using mobile + remember_me
        api_client.credentials()
        login_mobile = api_client.post(
            "/api/v1/auth/login/",
            {"identifier": "9812345678", "password": "Strong@Password9", "remember_me": True},
            format="json",
        )
        assert login_mobile.status_code == status.HTTP_200_OK
        assert login_mobile.data["data"]["user"]["last_login_ip"] is not None

        # Live check-email & PATCH /auth/me/
        chk_taken = api_client.get("/api/v1/auth/check-email/?email=ananya.k@example.com")
        assert chk_taken.data["data"]["available"] is False
        chk_free = api_client.get("/api/v1/auth/check-email/?email=fresh.user@example.com")
        assert chk_free.data["data"]["available"] is True

        api_client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {login_mobile.data['data']['access']}"
        )
        me_patch = api_client.patch(
            "/api/v1/auth/me/", {"full_name": "Ananya Krishnan"}, format="json"
        )
        assert me_patch.status_code == status.HTTP_200_OK
        assert me_patch.data["data"]["full_name"] == "Ananya Krishnan"
