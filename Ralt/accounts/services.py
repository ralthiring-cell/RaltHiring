"""Business logic services for authentication, tokens, OTP, lockout, and audit logs."""
from datetime import timedelta
import hashlib
import secrets
from typing import Any

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from core.choices import ApprovalStatus, CompanyVerificationStatus, UserRole
from core.exceptions import (
    AccountLockedException,
    AppAPIException,
    EmailNotVerifiedException,
    InvalidTokenException,
)
from core.utils import dispatch_async_task, get_client_ip, get_user_agent, unique_slugify
from notifications.tasks import send_password_reset_email_task, send_verification_email_task

from .models import AuditLog, User, VerificationToken


def _hash_token(raw_value: str) -> str:
    return hashlib.sha256(raw_value.encode("utf-8")).hexdigest()


def record_audit_log(
    *,
    action: str,
    actor: User | None = None,
    target_type: str = "",
    target_id: Any = "",
    request=None,
    metadata: dict | None = None,
) -> AuditLog:
    """Persist an immutable audit log entry."""
    return AuditLog.objects.create(
        actor=actor,
        action=action,
        target_type=target_type,
        target_id=str(target_id) if target_id != "" else "",
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
        metadata=metadata or {},
    )


def issue_jwt_tokens(user: User, *, remember_me: bool = False) -> dict[str, str]:
    """Generate SimpleJWT access and refresh pair including role claim."""
    refresh = RefreshToken.for_user(user)
    refresh["role"] = user.role
    refresh["email"] = user.email
    if remember_me:
        days = getattr(settings, "REMEMBER_ME_REFRESH_DAYS", 30)
        refresh.set_exp(lifetime=timedelta(days=days))
    return {
        "access": str(refresh.access_token),
        "refresh": str(refresh),
    }


def _create_verification_token(
    *,
    user: User,
    purpose: str,
    expiry_delta: timedelta,
    with_otp: bool = False,
) -> tuple[str, str]:
    """Invalidate previous unused tokens of same purpose and issue a fresh token (+ optional OTP)."""
    VerificationToken.objects.filter(
        user=user, purpose=purpose, used_at__isnull=True
    ).update(used_at=timezone.now())
    raw_token = secrets.token_urlsafe(32)
    otp_code = f"{secrets.randbelow(1_000_000):06d}" if with_otp else ""
    VerificationToken.objects.create(
        user=user,
        token_hash=_hash_token(raw_token),
        otp_hash=_hash_token(f"{user.id}:{otp_code}") if otp_code else "",
        purpose=purpose,
        expires_at=timezone.now() + expiry_delta,
    )
    return raw_token, otp_code


def _split_full_name(full_name: str) -> tuple[str, str]:
    parts = (full_name or "").strip().split(" ", 1)
    first = parts[0][:50] if parts else ""
    last = parts[1][:50] if len(parts) > 1 else ""
    return first, last


@transaction.atomic
def register_user_unified(*, validated_data: dict, request=None) -> tuple[User, dict[str, str]]:
    """Register either a Job Seeker or an Employer atomically with profile & verification."""
    from companies.models import Company, EmployerProfile
    from profiles.models import JobSeekerProfile
    from profiles.selectors import calculate_profile_completion

    role = validated_data["role"]
    full_name = validated_data.get("full_name") or (
        f"{validated_data.get('first_name', '')} {validated_data.get('last_name', '')}".strip()
    )
    first_name, last_name = _split_full_name(full_name)
    mobile = validated_data.get("mobile") or validated_data.get("phone") or ""

    if role == UserRole.EMPLOYER:
        company_name = validated_data["company_name"]
        existing_company = Company.objects.filter(name__iexact=company_name).first()
        if existing_company is not None:
            if existing_company.approval_status == ApprovalStatus.BANNED:
                raise AppAPIException(
                    detail="This company has been suspended and cannot register recruiters.",
                    code="COMPANY_BANNED",
                    status_code=status.HTTP_403_FORBIDDEN,
                )
            company = existing_company
        else:
            company = Company.objects.create(
                name=company_name,
                slug=unique_slugify(Company, company_name, max_length=190),
                industry=(validated_data.get("industry") or "").strip(),
                company_size=(validated_data.get("company_size") or "").strip(),
                headquarters=(validated_data.get("headquarters") or "").strip(),
                website=(validated_data.get("website") or "").strip(),
                approval_status=ApprovalStatus.APPROVED,
                is_verified=False,
                verification_status=CompanyVerificationStatus.PENDING,
            )

    user = User.objects.create_user(
        email=validated_data["email"],
        password=validated_data["password"],
        full_name=full_name[:50],
        first_name=first_name,
        last_name=last_name,
        mobile=mobile or None,
        phone=mobile,
        role=role,
        _skip_employer_signal=(role == UserRole.EMPLOYER),
    )

    if role == UserRole.JOB_SEEKER:
        profile, _ = JobSeekerProfile.objects.get_or_create(user=user)
        loc = validated_data.get("location", "")
        profile.headline = validated_data.get("headline", "")
        profile.location = loc
        profile.current_city = loc
        profile.experience_level = validated_data.get(
            "experience_level", JobSeekerProfile.EXPERIENCE_FRESHER
        )
        profile.save()
        profile.recalculate_completion(save=True)
        audit_action = "USER_REGISTERED"
        target_type = "User"
        target_id = user.id
        audit_meta = {"role": UserRole.JOB_SEEKER}
    else:
        EmployerProfile.objects.create(
            user=user,
            company=company,
            designation=(validated_data.get("designation") or "").strip(),
            department=(validated_data.get("department") or "").strip(),
            is_primary_contact=not company.employers.exists(),
        )
        company.recalculate_completion(save=True)
        audit_action = "EMPLOYER_REGISTERED"
        target_type = "Company"
        target_id = company.id
        audit_meta = {"company_name": company.name}

    raw_token, otp_code = _create_verification_token(
        user=user,
        purpose=VerificationToken.PURPOSE_EMAIL_VERIFY,
        expiry_delta=timedelta(hours=getattr(settings, "EMAIL_VERIFICATION_EXPIRY_HOURS", 24)),
        with_otp=True,
    )
    verify_url = f"{settings.FRONTEND_URL}/verify-email/?token={raw_token}"
    transaction.on_commit(
        lambda: dispatch_async_task(
            send_verification_email_task, user.id, verify_url, raw_token, otp_code
        )
    )
    record_audit_log(
        action=audit_action,
        actor=user,
        target_type=target_type,
        target_id=target_id,
        request=request,
        metadata=audit_meta,
    )
    tokens = issue_jwt_tokens(user)
    return user, tokens


@transaction.atomic
def register_job_seeker(*, validated_data: dict, request=None) -> tuple[User, dict[str, str]]:
    """Register a Job Seeker account."""
    data = {**validated_data, "role": UserRole.JOB_SEEKER}
    return register_user_unified(validated_data=data, request=request)


@transaction.atomic
def register_employer(*, validated_data: dict, request=None) -> tuple[User, dict[str, str]]:
    """Register an Employer/Recruiter account and company."""
    data = {**validated_data, "role": UserRole.EMPLOYER}
    return register_user_unified(validated_data=data, request=request)


def authenticate_user(
    *,
    identifier: str,
    password: str,
    remember_me: bool = False,
    expected_role: str | None = None,
    request=None,
) -> tuple[User, dict[str, str]]:
    """Authenticate by email OR mobile with lockout protection and audit logging."""
    ident = (identifier or "").strip()
    if "@" in ident:
        user = User.objects.filter(email__iexact=ident.lower()).first()
    else:
        user = User.objects.filter(Q(mobile=ident) | Q(phone=ident)).first()

    if user is None:
        record_audit_log(
            action="LOGIN_FAILED",
            target_type="User",
            target_id=ident.lower(),
            request=request,
            metadata={"reason": "invalid_credentials"},
        )
        raise AuthenticationFailed("Invalid credentials.")

    if not user.is_active:
        record_audit_log(
            action="LOGIN_FAILED",
            actor=user,
            target_type="User",
            target_id=user.id,
            request=request,
            metadata={"reason": "account_inactive"},
        )
        raise PermissionDenied("This account has been deactivated.")

    if user.is_currently_locked():
        remaining = int((user.locked_until - timezone.now()).total_seconds())
        raise AccountLockedException(
            detail=f"Account locked due to too many failed attempts. Try again in {max(1, remaining)} seconds."
        )

    if not user.check_password(password):
        max_attempts = getattr(settings, "MAX_FAILED_LOGIN_ATTEMPTS", 5)
        lockout_minutes = getattr(settings, "ACCOUNT_LOCKOUT_MINUTES", 15)
        user.failed_login_attempts += 1
        update_fields = ["failed_login_attempts", "updated_at"]
        if user.failed_login_attempts >= max_attempts:
            user.locked_until = timezone.now() + timedelta(minutes=lockout_minutes)
            update_fields.append("locked_until")
            record_audit_log(
                action="LOGIN_LOCKED",
                actor=user,
                target_type="User",
                target_id=user.id,
                request=request,
                metadata={"attempts": user.failed_login_attempts},
            )
        else:
            record_audit_log(
                action="LOGIN_FAILED",
                actor=user,
                target_type="User",
                target_id=user.id,
                request=request,
                metadata={"attempts": user.failed_login_attempts},
            )
        user.save(update_fields=update_fields)
        if user.is_currently_locked():
            raise AccountLockedException(
                detail=f"Account locked for {lockout_minutes} minutes after {max_attempts} failed attempts."
            )
        raise AuthenticationFailed("Invalid credentials.")

    if expected_role and user.role != expected_role:
        if expected_role == UserRole.EMPLOYER:
            raise AuthenticationFailed("No employer account found with these details.")
        if expected_role == UserRole.JOB_SEEKER:
            raise AuthenticationFailed("No candidate account found with these details.")
        raise AuthenticationFailed("Invalid credentials.")

    if (
        getattr(settings, "REQUIRE_EMAIL_VERIFICATION_FOR_LOGIN", False)
        and not user.is_email_verified
    ):
        raise EmailNotVerifiedException()

    # Reset failed login counters and record last_login + IP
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

    record_audit_log(
        action="LOGIN_SUCCESS",
        actor=user,
        target_type="User",
        target_id=user.id,
        request=request,
        metadata={"remember_me": remember_me},
    )
    tokens = issue_jwt_tokens(user, remember_me=remember_me)
    return user, tokens


def logout_user(*, refresh_token: str, user: User, request=None) -> None:
    """Blacklist provided refresh token."""
    try:
        token = RefreshToken(refresh_token)
        token.blacklist()
    except TokenError:
        raise InvalidTokenException(detail="Invalid or already blacklisted refresh token.")
    record_audit_log(
        action="LOGOUT",
        actor=user,
        target_type="User",
        target_id=user.id,
        request=request,
    )


@transaction.atomic
def verify_email_token(
    *, raw_token: str = "", email: str = "", otp: str = "", request=None
) -> User:
    """Validate email verification token or 6-digit OTP and mark user verified."""
    token_obj = None
    if raw_token:
        token_obj = (
            VerificationToken.objects.select_related("user")
            .filter(
                token_hash=_hash_token(raw_token),
                purpose=VerificationToken.PURPOSE_EMAIL_VERIFY,
            )
            .first()
        )
    elif email and otp:
        user = User.objects.filter(email__iexact=email.strip().lower()).first()
        if user is not None:
            token_obj = (
                VerificationToken.objects.select_related("user")
                .filter(
                    user=user,
                    otp_hash=_hash_token(f"{user.id}:{otp.strip()}"),
                    purpose=VerificationToken.PURPOSE_EMAIL_VERIFY,
                )
                .first()
            )

    if token_obj is None or not token_obj.is_valid:
        raise InvalidTokenException(detail="Email verification token or OTP is invalid or expired.")

    user = token_obj.user
    user.is_email_verified = True
    user.save(update_fields=["is_email_verified", "updated_at"])
    token_obj.used_at = timezone.now()
    token_obj.save(update_fields=["used_at", "updated_at"])
    record_audit_log(
        action="EMAIL_VERIFIED",
        actor=user,
        target_type="User",
        target_id=user.id,
        request=request,
    )
    return user


def resend_verification_email(*, user: User | None = None, email: str = "") -> None:
    """Issue a new verification email + OTP if user is not yet verified."""
    target_user = user
    if target_user is None and email:
        target_user = User.objects.filter(email__iexact=email.strip().lower(), is_active=True).first()
    if target_user is None:
        return
    if target_user.is_email_verified:
        if user is not None:
            raise AppAPIException(
                detail="Email address is already verified.",
                code="ALREADY_VERIFIED",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        return

    raw_token, otp_code = _create_verification_token(
        user=target_user,
        purpose=VerificationToken.PURPOSE_EMAIL_VERIFY,
        expiry_delta=timedelta(hours=getattr(settings, "EMAIL_VERIFICATION_EXPIRY_HOURS", 24)),
        with_otp=True,
    )
    verify_url = f"{settings.FRONTEND_URL}/verify-email/?token={raw_token}"
    dispatch_async_task(
        send_verification_email_task, target_user.id, verify_url, raw_token, otp_code
    )


def request_password_reset(*, email: str, request=None) -> None:
    """Send 15-minute password reset email silently (without leaking account existence)."""
    user = User.objects.filter(email__iexact=email.strip().lower(), is_active=True).first()
    if user is None:
        return
    expiry_mins = getattr(settings, "PASSWORD_RESET_EXPIRY_MINUTES", 15)
    raw_token, _ = _create_verification_token(
        user=user,
        purpose=VerificationToken.PURPOSE_PASSWORD_RESET,
        expiry_delta=timedelta(minutes=expiry_mins),
        with_otp=False,
    )
    reset_url = f"{settings.FRONTEND_URL}/reset-password/?token={raw_token}"
    dispatch_async_task(send_password_reset_email_task, user.id, reset_url, raw_token)
    record_audit_log(
        action="PASSWORD_RESET_REQUESTED",
        actor=user,
        target_type="User",
        target_id=user.id,
        request=request,
    )


@transaction.atomic
def reset_password_with_token(*, raw_token: str, new_password: str, request=None) -> User:
    """Reset password using a valid single-use 15-minute reset token."""
    token_obj = (
        VerificationToken.objects.select_related("user")
        .filter(
            token_hash=_hash_token(raw_token),
            purpose=VerificationToken.PURPOSE_PASSWORD_RESET,
        )
        .first()
    )
    if token_obj is None or not token_obj.is_valid:
        raise InvalidTokenException(detail="Password reset token is invalid or expired.")

    user = token_obj.user
    user.set_password(new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    user.save(update_fields=["password", "failed_login_attempts", "locked_until", "updated_at"])

    token_obj.used_at = timezone.now()
    token_obj.save(update_fields=["used_at", "updated_at"])

    record_audit_log(
        action="PASSWORD_RESET_COMPLETED",
        actor=user,
        target_type="User",
        target_id=user.id,
        request=request,
    )
    return user


def change_user_password(
    *, user: User, current_password: str, new_password: str, request=None
) -> None:
    """Change authenticated user's password after verifying current password."""
    if not user.check_password(current_password):
        raise AppAPIException(
            detail="Current password is incorrect.",
            code="INVALID_CURRENT_PASSWORD",
            status_code=status.HTTP_400_BAD_REQUEST,
            errors={"current_password": ["Current password is incorrect."]},
        )
    if current_password == new_password:
        raise AppAPIException(
            detail="New password must differ from current password.",
            code="PASSWORD_UNCHANGED",
            status_code=status.HTTP_400_BAD_REQUEST,
            errors={"new_password": ["New password cannot match current password."]},
        )
    user.set_password(new_password)
    user.save(update_fields=["password", "updated_at"])
    record_audit_log(
        action="PASSWORD_CHANGED",
        actor=user,
        target_type="User",
        target_id=user.id,
        request=request,
    )


@transaction.atomic
def authenticate_with_google(*, id_token_str: str, request=None) -> tuple[User, dict[str, str]]:
    """Verify Google OAuth ID token (when GOOGLE_OAUTH_CLIENT_ID is configured) and issue JWTs."""
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token as google_id_token
    from profiles.models import JobSeekerProfile
    from profiles.selectors import calculate_profile_completion

    client_id = getattr(settings, "GOOGLE_OAUTH_CLIENT_ID", "")
    if not client_id:
        raise AppAPIException(
            detail="Google login is not configured on this server.",
            code="GOOGLE_OAUTH_NOT_CONFIGURED",
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
        )

    try:
        id_info = google_id_token.verify_oauth2_token(
            id_token_str,
            google_requests.Request(),
            client_id,
        )
    except Exception:
        raise AuthenticationFailed("Invalid Google ID token.")

    email = (id_info.get("email") or "").strip().lower()
    if not email or not id_info.get("email_verified"):
        raise AuthenticationFailed("Google account email is not verified.")

    user = User.objects.filter(email__iexact=email).first()
    if user is None:
        first_name = (id_info.get("given_name") or "User")[:50]
        last_name = (id_info.get("family_name") or "Member")[:50]
        full_name = f"{first_name} {last_name}".strip()[:50]
        user = User.objects.create_user(
            email=email,
            password=None,
            full_name=full_name,
            first_name=first_name,
            last_name=last_name,
            role=UserRole.JOB_SEEKER,
            is_email_verified=True,
            auth_provider="google",
            google_sub=id_info.get("sub", ""),
        )
        profile, _ = JobSeekerProfile.objects.get_or_create(user=user)
        profile.recalculate_completion(save=True)
    elif not user.is_active:
        raise PermissionDenied("This account has been deactivated.")

    record_audit_log(
        action="GOOGLE_LOGIN_SUCCESS",
        actor=user,
        target_type="User",
        target_id=user.id,
        request=request,
    )
    return user, issue_jwt_tokens(user)
