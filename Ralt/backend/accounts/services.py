"""Authentication, session, lockout, refresh-reuse detection, reset, and OTP services."""

from __future__ import annotations

import hashlib
import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone as dt_timezone
from typing import Any

from django.conf import settings
from django.contrib.auth.password_validation import validate_password as django_validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.http import HttpRequest
from django.utils import timezone
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.state import token_backend
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import OneTimeToken, User, UserSession
from accounts.otp_providers import get_otp_provider
from accounts.selectors import get_session_by_id_for_user, get_user_by_email
from core.exceptions import (
    AccountLockedError,
    AuthAppError,
    ConflictAppError,
    ForbiddenAppError,
    NotFoundAppError,
    ValidationAppError,
)
from core.logging_utils import mask_email
from core.services import get_client_ip, get_user_agent, record_audit_log
from profiles.models import JobSeekerProfile

logger = logging.getLogger("hirehub.auth")

SELF_REGISTER_ROLES = {User.Role.JOB_SEEKER, User.Role.RECRUITER}
MAX_OTP_ATTEMPTS = 5


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _token_expiry_dt(token: RefreshToken) -> datetime:
    exp_ts = int(token["exp"])
    return datetime.fromtimestamp(exp_ts, tz=dt_timezone.utc)


def _issue_session_tokens(
    user: User,
    *,
    request: HttpRequest | None = None,
    device_name: str = "",
    family_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """Mint a JWT access + refresh pair and persist a tracked UserSession row."""
    refresh = RefreshToken.for_user(user)
    refresh["role"] = user.role
    refresh_jti = str(refresh["jti"])
    expires_at = _token_expiry_dt(refresh)

    session = UserSession.objects.create(
        user=user,
        refresh_jti=refresh_jti,
        family_id=family_id or uuid.uuid4(),
        device_name=(device_name or get_user_agent(request)[:80] or "Web Client")[:160],
        user_agent=get_user_agent(request),
        ip_address=get_client_ip(request),
        last_used_at=timezone.now(),
        expires_at=expires_at,
    )
    access = refresh.access_token
    access["role"] = user.role
    access["sid"] = str(session.id)

    return {
        "access": str(access),
        "refresh": str(refresh),
        "session_id": str(session.id),
        "expires_at": expires_at.isoformat(),
    }


def _create_one_time_token(
    user: User, purpose: str, ttl: timedelta, *, numeric_otp: bool = False
) -> str:
    """Invalidate previous unused tokens of the same purpose and create a hashed replacement."""
    OneTimeToken.objects.filter(user=user, purpose=purpose, is_used=False).update(
        is_used=True, used_at=timezone.now()
    )
    if numeric_otp:
        raw_token = f"{secrets.randbelow(900000) + 100000}"
    else:
        raw_token = secrets.token_urlsafe(32)
    OneTimeToken.objects.create(
        user=user,
        purpose=purpose,
        token_hash=_hash_token(raw_token),
        expires_at=timezone.now() + ttl,
    )
    return raw_token


def _send_security_email(recipient: str, subject: str, body: str) -> None:
    try:
        send_mail(
            subject=subject,
            message=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient],
            fail_silently=False,
        )
    except Exception:
        logger.exception("Failed sending security email to %s", mask_email(recipient))


@transaction.atomic
def register_user(
    *,
    email: str,
    password: str,
    full_name: str,
    role: str = User.Role.JOB_SEEKER,
    phone: str = "",
    request: HttpRequest | None = None,
) -> tuple[User, dict[str, Any]]:
    """Register a job_seeker or recruiter, enforce password policy, and send verify email."""
    if role not in SELF_REGISTER_ROLES:
        raise ForbiddenAppError("Self-registration is only allowed for job seekers and recruiters.")

    normalized_email = email.strip().lower()
    if User.all_objects.filter(email=normalized_email).exists():
        raise ConflictAppError(
            "An account with this email already exists.",
            details=[{"field": "email", "message": "Email is already registered."}],
        )

    temp_user = User(email=normalized_email, full_name=full_name, role=role)
    try:
        django_validate_password(password, user=temp_user)
    except DjangoValidationError as exc:
        raise ValidationAppError(
            "Password does not meet security requirements.",
            details=[{"field": "password", "message": msg} for msg in exc.messages],
        ) from exc

    user = User.objects.create_user(
        email=normalized_email,
        password=password,
        full_name=full_name,
        role=role,
        phone=phone,
        password_changed_at=timezone.now(),
        last_login_ip=get_client_ip(request),
    )

    if role == User.Role.JOB_SEEKER:
        JobSeekerProfile.objects.get_or_create(user=user)

    send_email_verification(user=user, request=request)
    tokens = _issue_session_tokens(user, request=request)
    record_audit_log(
        actor=user,
        action="USER_REGISTERED",
        entity_type="User",
        entity_id=user.id,
        description=f"Registered account with role={role}",
        request=request,
    )
    return user, tokens


def authenticate_user(
    *,
    email: str,
    password: str,
    device_name: str = "",
    request: HttpRequest | None = None,
) -> tuple[User, dict[str, Any]]:
    """Authenticate email/password with progressive lockout and session tracking.

    Note: intentionally NOT wrapped in a single @transaction.atomic so failed-attempt
    increments and lockout timestamps persist instead of rolling back on AuthAppError.
    """
    user = get_user_by_email(email)
    if user is None:
        raise AuthAppError("Invalid email or password.")

    if user.is_blocked or not user.is_active:
        raise ForbiddenAppError("Your account has been disabled or blocked. Contact support.")

    if user.is_locked:
        remaining = int((user.locked_until - timezone.now()).total_seconds() // 60) + 1  # type: ignore[operator]
        raise AccountLockedError(
            f"Account is locked due to repeated failed logins. Try again in {remaining} minutes."
        )

    if not user.check_password(password):
        threshold = int(getattr(settings, "ACCOUNT_LOCKOUT_THRESHOLD", 5))
        lock_mins = int(getattr(settings, "ACCOUNT_LOCKOUT_MINUTES", 30))
        with transaction.atomic():
            locked_user = User.objects.select_for_update().get(pk=user.pk)
            locked_user.failed_login_attempts += 1
            update_fields = ["failed_login_attempts", "updated_at"]
            if locked_user.failed_login_attempts >= threshold:
                locked_user.locked_until = timezone.now() + timedelta(minutes=lock_mins)
                update_fields.append("locked_until")
                record_audit_log(
                    actor=locked_user,
                    action="ACCOUNT_LOCKED",
                    entity_type="User",
                    entity_id=locked_user.id,
                    description=f"Locked after {locked_user.failed_login_attempts} failed attempts",
                    request=request,
                )
            locked_user.save(update_fields=update_fields)
        raise AuthAppError("Invalid email or password.")

    with transaction.atomic():
        user.failed_login_attempts = 0
        user.locked_until = None
        user.last_login = timezone.now()
        user.last_login_ip = get_client_ip(request)
        user.save(
            update_fields=[
                "failed_login_attempts",
                "locked_until",
                "last_login",
                "last_login_ip",
                "updated_at",
            ]
        )

        tokens = _issue_session_tokens(user, request=request, device_name=device_name)
        record_audit_log(
            actor=user,
            action="USER_LOGIN",
            entity_type="User",
            entity_id=user.id,
            description="Successful login",
            request=request,
        )
    return user, tokens


def refresh_session_tokens(
    *, raw_refresh: str, request: HttpRequest | None = None
) -> dict[str, Any]:
    """Rotate a refresh token and revoke the whole session family if reuse is detected.

    Note: validates signature/expiry via token_backend BEFORE blacklist check so presenting
    an already-rotated (blacklisted) token reliably triggers family-wide reuse revocation
    and persists that revocation instead of rolling back on AuthAppError.
    """
    try:
        payload = token_backend.decode(raw_refresh, verify=True)
    except TokenError as exc:
        raise AuthAppError("Invalid or expired refresh token.") from exc

    if payload.get("token_type") != "refresh" or "jti" not in payload:
        raise AuthAppError("Invalid refresh token.")

    jti = str(payload["jti"])
    reuse_detected = False
    inactive_user = False
    new_tokens: dict[str, Any] = {}

    with transaction.atomic():
        session = (
            UserSession.objects.select_for_update()
            .select_related("user")
            .filter(refresh_jti=jti)
            .first()
        )
        if session is None:
            raise AuthAppError("Session not found or token already invalidated.")

        if session.is_revoked:
            UserSession.objects.filter(family_id=session.family_id, is_revoked=False).update(
                is_revoked=True,
                revoked_at=timezone.now(),
                revoked_reason="refresh_token_reuse_detected",
            )
            record_audit_log(
                actor=session.user,
                action="TOKEN_REUSE_DETECTED",
                entity_type="UserSession",
                entity_id=session.family_id,
                description="Revoked entire session family after reused refresh token.",
                request=request,
            )
            reuse_detected = True
        else:
            user = session.user
            if user.is_blocked or not user.is_active or user.is_deleted:
                session.is_revoked = True
                session.revoked_at = timezone.now()
                session.revoked_reason = "user_inactive"
                session.save(
                    update_fields=["is_revoked", "revoked_at", "revoked_reason", "updated_at"]
                )
                inactive_user = True
            else:
                try:
                    old_token = RefreshToken(raw_refresh)
                    old_token.blacklist()
                except TokenError:
                    pass

                session.is_revoked = True
                session.revoked_at = timezone.now()
                session.revoked_reason = "rotated"
                session.save(
                    update_fields=["is_revoked", "revoked_at", "revoked_reason", "updated_at"]
                )
                new_tokens = _issue_session_tokens(
                    user,
                    request=request,
                    device_name=session.device_name,
                    family_id=session.family_id,
                )

    if reuse_detected:
        raise AuthAppError(
            "Security alert: refresh token reuse detected. Please log in again.",
            code="TOKEN_REUSE_DETECTED",
        )
    if inactive_user:
        raise ForbiddenAppError("Your account is inactive or blocked.")
    return new_tokens


@transaction.atomic
def logout_session(
    *, user: User, raw_refresh: str | None = None, request: HttpRequest | None = None
) -> None:
    """Logout current session and blacklist its refresh token when provided."""
    if raw_refresh:
        try:
            token = RefreshToken(raw_refresh)
            jti = str(token["jti"])
            try:
                token.blacklist()
            except TokenError:
                pass
            UserSession.objects.filter(user=user, refresh_jti=jti, is_revoked=False).update(
                is_revoked=True,
                revoked_at=timezone.now(),
                revoked_reason="user_logout",
            )
        except TokenError:
            pass
    record_audit_log(
        actor=user,
        action="USER_LOGOUT",
        entity_type="User",
        entity_id=user.id,
        request=request,
    )


@transaction.atomic
def logout_all_sessions(*, user: User, request: HttpRequest | None = None) -> int:
    """Revoke every active device session for the user."""
    count = UserSession.objects.filter(user=user, is_revoked=False).update(
        is_revoked=True,
        revoked_at=timezone.now(),
        revoked_reason="logout_all",
    )
    record_audit_log(
        actor=user,
        action="USER_LOGOUT_ALL",
        entity_type="User",
        entity_id=user.id,
        description=f"Revoked {count} active sessions",
        request=request,
    )
    return count


@transaction.atomic
def revoke_session(*, user: User, session_id: uuid.UUID, request: HttpRequest | None = None) -> None:
    """Revoke a specific device session owned by the user."""
    session = get_session_by_id_for_user(user, session_id)
    if session is None:
        raise NotFoundAppError("Session not found.")
    if not session.is_revoked:
        session.is_revoked = True
        session.revoked_at = timezone.now()
        session.revoked_reason = "manual_revoke"
        session.save(update_fields=["is_revoked", "revoked_at", "revoked_reason", "updated_at"])
        record_audit_log(
            actor=user,
            action="SESSION_REVOKED",
            entity_type="UserSession",
            entity_id=session.id,
            request=request,
        )


@transaction.atomic
def change_password(
    *,
    user: User,
    current_password: str,
    new_password: str,
    request: HttpRequest | None = None,
) -> dict[str, Any]:
    """Change authenticated user's password, revoke prior sessions, and issue fresh tokens."""
    if not user.check_password(current_password):
        raise ValidationAppError(
            "Current password is incorrect.",
            details=[{"field": "current_password", "message": "Incorrect current password."}],
        )
    if current_password == new_password:
        raise ValidationAppError(
            "New password must differ from current password.",
            details=[{"field": "new_password", "message": "Choose a different password."}],
        )

    try:
        django_validate_password(new_password, user=user)
    except DjangoValidationError as exc:
        raise ValidationAppError(
            "New password does not meet security requirements.",
            details=[{"field": "new_password", "message": msg} for msg in exc.messages],
        ) from exc

    user.set_password(new_password)
    user.password_changed_at = timezone.now()
    user.save(update_fields=["password", "password_changed_at", "updated_at"])

    UserSession.objects.filter(user=user, is_revoked=False).update(
        is_revoked=True,
        revoked_at=timezone.now(),
        revoked_reason="password_changed",
    )
    tokens = _issue_session_tokens(user, request=request)
    record_audit_log(
        actor=user,
        action="PASSWORD_CHANGED",
        entity_type="User",
        entity_id=user.id,
        request=request,
    )
    return tokens


@transaction.atomic
def send_email_verification(*, user: User, request: HttpRequest | None = None) -> None:
    """Create a hashed expiring verification token and send verification email."""
    if user.is_email_verified:
        return
    hours = int(getattr(settings, "EMAIL_VERIFY_TOKEN_HOURS", 24))
    raw_token = _create_one_time_token(user, OneTimeToken.Purpose.EMAIL_VERIFY, timedelta(hours=hours))
    verify_url = f"{settings.FRONTEND_URL}/user/login.html?verify_token={raw_token}"
    _send_security_email(
        recipient=user.email,
        subject=f"Verify your {settings.SITE_NAME} email address",
        body=(
            f"Hi {user.full_name},\n\n"
            f"Please verify your email address within {hours} hours using the link below:\n"
            f"{verify_url}\n\n"
            "If you did not sign up for HireHub, you can safely ignore this message."
        ),
    )


@transaction.atomic
def verify_email(*, raw_token: str, request: HttpRequest | None = None) -> User:
    """Consume an email verification token and mark the user verified."""
    token_obj = (
        OneTimeToken.objects.select_for_update()
        .select_related("user")
        .filter(
            purpose=OneTimeToken.Purpose.EMAIL_VERIFY,
            token_hash=_hash_token(raw_token),
            is_used=False,
        )
        .first()
    )
    if token_obj is None or token_obj.expires_at <= timezone.now():
        raise ValidationAppError("Verification link is invalid or has expired.")

    token_obj.is_used = True
    token_obj.used_at = timezone.now()
    token_obj.save(update_fields=["is_used", "used_at", "updated_at"])

    user = token_obj.user
    user.is_email_verified = True
    user.email_verified_at = timezone.now()
    user.save(update_fields=["is_email_verified", "email_verified_at", "updated_at"])
    record_audit_log(
        actor=user,
        action="EMAIL_VERIFIED",
        entity_type="User",
        entity_id=user.id,
        request=request,
    )
    return user


@transaction.atomic
def request_password_reset(*, email: str, request: HttpRequest | None = None) -> None:
    """Send a signed expiring reset token without leaking whether the email exists."""
    user = get_user_by_email(email)
    if user is None or user.is_blocked or not user.is_active:
        return

    minutes = int(getattr(settings, "PASSWORD_RESET_TOKEN_MINUTES", 30))
    raw_token = _create_one_time_token(
        user, OneTimeToken.Purpose.PASSWORD_RESET, timedelta(minutes=minutes)
    )
    reset_url = f"{settings.FRONTEND_URL}/user/reset-password.html?token={raw_token}"
    _send_security_email(
        recipient=user.email,
        subject=f"Reset your {settings.SITE_NAME} password",
        body=(
            f"Hi {user.full_name},\n\n"
            f"Use this link within {minutes} minutes to reset your password:\n{reset_url}\n\n"
            "If you did not request a reset, ignore this email."
        ),
    )
    record_audit_log(
        actor=user,
        action="PASSWORD_RESET_REQUESTED",
        entity_type="User",
        entity_id=user.id,
        request=request,
    )


@transaction.atomic
def confirm_password_reset(
    *, raw_token: str, new_password: str, request: HttpRequest | None = None
) -> None:
    """Consume a valid password reset token, update password, and revoke all sessions."""
    token_obj = (
        OneTimeToken.objects.select_for_update()
        .select_related("user")
        .filter(
            purpose=OneTimeToken.Purpose.PASSWORD_RESET,
            token_hash=_hash_token(raw_token),
            is_used=False,
        )
        .first()
    )
    if token_obj is None or token_obj.expires_at <= timezone.now():
        raise ValidationAppError("Password reset link is invalid or has expired.")

    user = token_obj.user
    try:
        django_validate_password(new_password, user=user)
    except DjangoValidationError as exc:
        raise ValidationAppError(
            "Password does not meet security requirements.",
            details=[{"field": "new_password", "message": msg} for msg in exc.messages],
        ) from exc

    token_obj.is_used = True
    token_obj.used_at = timezone.now()
    token_obj.save(update_fields=["is_used", "used_at", "updated_at"])

    user.set_password(new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    user.password_changed_at = timezone.now()
    user.save(
        update_fields=[
            "password",
            "failed_login_attempts",
            "locked_until",
            "password_changed_at",
            "updated_at",
        ]
    )
    UserSession.objects.filter(user=user, is_revoked=False).update(
        is_revoked=True,
        revoked_at=timezone.now(),
        revoked_reason="password_reset",
    )
    record_audit_log(
        actor=user,
        action="PASSWORD_RESET_COMPLETED",
        entity_type="User",
        entity_id=user.id,
        request=request,
    )


@transaction.atomic
def send_phone_otp(*, user: User, phone: str, request: HttpRequest | None = None) -> None:
    """Generate a 6-digit OTP, enforce resend cooldown + per-phone hourly cap, and deliver."""
    from django.core.cache import cache

    from core.exceptions import RateLimitAppError
    from core.features import require_feature

    require_feature("SMS_OTP")
    cooldown_s = int(getattr(settings, "OTP_RESEND_COOLDOWN_SECONDS", 60))
    phone_hash = _hash_token(phone.strip())[:16]
    cooldown_key = f"otp:cooldown:{phone_hash}"
    if cache.get(cooldown_key):
        raise RateLimitAppError(
            f"Please wait {cooldown_s} seconds before requesting another OTP."
        )

    hourly_key = f"otp:hourly:{phone_hash}"
    sent_count = int(cache.get(hourly_key) or 0)
    if sent_count >= 5:
        raise RateLimitAppError("Too many OTP requests for this phone number. Try again in an hour.")

    minutes = int(getattr(settings, "OTP_EXPIRY_MINUTES", 5))
    user.phone = phone
    user.is_phone_verified = False
    user.phone_verified_at = None
    user.save(update_fields=["phone", "is_phone_verified", "phone_verified_at", "updated_at"])

    otp_code = _create_one_time_token(
        user, OneTimeToken.Purpose.PHONE_OTP, timedelta(minutes=minutes), numeric_otp=True
    )
    provider = get_otp_provider()
    provider.send_otp(phone, otp_code)
    cache.set(cooldown_key, "1", timeout=cooldown_s)
    cache.set(hourly_key, sent_count + 1, timeout=3600)
    record_audit_log(
        actor=user,
        action="PHONE_OTP_SENT",
        entity_type="User",
        entity_id=user.id,
        request=request,
    )


def verify_phone_otp(*, user: User, otp_code: str, request: HttpRequest | None = None) -> User:
    """Verify the active 6-digit phone OTP with brute-force attempt capping.

    Commits failed-attempt increments before raising ValidationAppError.
    """
    error_message: str | None = None
    with transaction.atomic():
        token_obj = (
            OneTimeToken.objects.select_for_update()
            .filter(
                user=user,
                purpose=OneTimeToken.Purpose.PHONE_OTP,
                is_used=False,
            )
            .order_by("-created_at")
            .first()
        )
        if token_obj is None or token_obj.expires_at <= timezone.now():
            error_message = "OTP has expired or was not requested."
        elif token_obj.attempts >= MAX_OTP_ATTEMPTS:
            token_obj.is_used = True
            token_obj.used_at = timezone.now()
            token_obj.save(update_fields=["is_used", "used_at", "updated_at"])
            error_message = "Too many incorrect OTP attempts. Request a new code."
        elif not secrets.compare_digest(token_obj.token_hash, _hash_token(otp_code.strip())):
            token_obj.attempts += 1
            token_obj.save(update_fields=["attempts", "updated_at"])
            error_message = "Invalid OTP code."
        else:
            token_obj.is_used = True
            token_obj.used_at = timezone.now()
            token_obj.save(update_fields=["is_used", "used_at", "updated_at"])
            user.is_phone_verified = True
            user.phone_verified_at = timezone.now()
            user.save(update_fields=["is_phone_verified", "phone_verified_at", "updated_at"])
            record_audit_log(
                actor=user,
                action="PHONE_VERIFIED",
                entity_type="User",
                entity_id=user.id,
                request=request,
            )

    if error_message is not None:
        raise ValidationAppError(error_message)
    return user
