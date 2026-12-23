"""Custom User model, RBAC roles, active sessions, and expiring one-time tokens."""

from __future__ import annotations

import uuid

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone

from core.models import SoftDeleteModel, SoftDeleteQuerySet, TimeStampedModel

INDIAN_PHONE_VALIDATOR = RegexValidator(
    regex=r"^\+91[6-9]\d{9}$",
    message="Enter a valid Indian phone number in +91XXXXXXXXXX format.",
)


class UserQuerySet(SoftDeleteQuerySet):
    """QuerySet for custom User supporting soft-delete helpers."""


class UserManager(BaseUserManager.from_queryset(UserQuerySet)):
    """Custom manager using normalized lowercase email as the unique identifier."""

    use_in_migrations = False

    def get_queryset(self) -> UserQuerySet:
        return UserQuerySet(self.model, using=self._db).filter(is_deleted=False)

    def create_user(
        self,
        email: str,
        password: str | None = None,
        full_name: str = "",
        role: str = "job_seeker",
        **extra_fields,
    ) -> User:
        if not email:
            raise ValueError("An email address is required.")
        normalized_email = self.normalize_email(email).strip().lower()
        user = self.model(
            email=normalized_email,
            full_name=full_name.strip(),
            role=role,
            **extra_fields,
        )
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(
        self, email: str, password: str, full_name: str = "HireHub Admin", **extra_fields
    ) -> User:
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_email_verified", True)
        extra_fields.setdefault("role", User.Role.SUPER_ADMIN)
        return self.create_user(email=email, password=password, full_name=full_name, **extra_fields)


class AllUsersManager(models.Manager):
    """Unfiltered user manager including soft-deleted accounts."""

    def get_queryset(self) -> UserQuerySet:
        return UserQuerySet(self.model, using=self._db)


class User(AbstractBaseUser, PermissionsMixin, SoftDeleteModel):
    """Platform user account supporting RBAC, lockout, verification, and soft delete."""

    class Role(models.TextChoices):
        JOB_SEEKER = "job_seeker", "Job Seeker"
        RECRUITER = "recruiter", "Recruiter"
        MODERATOR = "moderator", "Moderator"
        SUPER_ADMIN = "super_admin", "Super Admin"

    email = models.EmailField(max_length=254, unique=True)
    full_name = models.CharField(max_length=120)
    phone = models.CharField(
        max_length=13,
        blank=True,
        validators=[INDIAN_PHONE_VALIDATOR],
        help_text="Indian mobile number in +91XXXXXXXXXX format.",
    )
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.JOB_SEEKER)

    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    is_blocked = models.BooleanField(default=False)
    block_reason = models.CharField(max_length=255, blank=True)

    is_email_verified = models.BooleanField(default=False)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    is_phone_verified = models.BooleanField(default=False)
    phone_verified_at = models.DateTimeField(null=True, blank=True)

    failed_login_attempts = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    password_changed_at = models.DateTimeField(null=True, blank=True)
    last_login_ip = models.GenericIPAddressField(null=True, blank=True)

    objects = UserManager()
    all_objects = AllUsersManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        db_table = "accounts_user"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["role", "is_active", "is_deleted"], name="idx_user_role_act_del"),
            models.Index(fields=["is_blocked", "locked_until"], name="idx_user_block_lock"),
        ]

    @property
    def is_locked(self) -> bool:
        return bool(self.locked_until and self.locked_until > timezone.now())

    def save(self, *args, **kwargs) -> None:
        self.email = self.email.strip().lower()
        self.full_name = " ".join(self.full_name.split())
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.email} ({self.role})"


class UserSession(TimeStampedModel):
    """Tracked login session / device for refresh-token reuse detection & revoke."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sessions")
    refresh_jti = models.CharField(max_length=128, unique=True)
    family_id = models.UUIDField(default=uuid.uuid4, db_index=True)
    device_name = models.CharField(max_length=160, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    last_used_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()
    is_revoked = models.BooleanField(default=False)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_reason = models.CharField(max_length=100, blank=True)

    class Meta:
        db_table = "accounts_user_session"
        ordering = ["-last_used_at"]
        indexes = [
            models.Index(
                fields=["user", "is_revoked", "expires_at"], name="idx_session_user_active"
            ),
        ]

    def __str__(self) -> str:
        return f"Session {self.id} for {self.user_id}"


class OneTimeToken(TimeStampedModel):
    """Hashed, single-use, expiring tokens for email verification, password reset & OTP."""

    class Purpose(models.TextChoices):
        EMAIL_VERIFY = "email_verify", "Email Verification"
        PASSWORD_RESET = "password_reset", "Password Reset"
        PHONE_OTP = "phone_otp", "Phone OTP"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="one_time_tokens")
    purpose = models.CharField(max_length=30, choices=Purpose.choices)
    token_hash = models.CharField(max_length=128, unique=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "accounts_one_time_token"
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["user", "purpose", "is_used", "expires_at"],
                name="idx_ott_user_purpose_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.purpose} token for {self.user_id}"
