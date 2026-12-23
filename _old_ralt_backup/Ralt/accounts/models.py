"""Custom User model, verification/OTP tokens, and security audit logs."""
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.utils import timezone

from core.choices import UserRole
from core.models import SoftDeleteModel, TimeStampedModel


class UserManager(BaseUserManager):
    """Default user manager filtering out soft-deleted accounts."""

    use_in_migrations = True

    def get_queryset(self):
        return super().get_queryset().filter(is_deleted=False)

    def _create_user(self, email: str, password: str | None = None, **extra_fields):
        if not email:
            raise ValueError("Email address must be provided.")
        skip_employer_signal = extra_fields.pop("_skip_employer_signal", False)
        if "is_verified" in extra_fields:
            extra_fields.setdefault("is_email_verified", extra_fields.pop("is_verified"))
        if "phone" in extra_fields and "mobile" not in extra_fields and extra_fields["phone"]:
            extra_fields["mobile"] = extra_fields["phone"]
        if "mobile" in extra_fields and "phone" not in extra_fields and extra_fields["mobile"]:
            extra_fields["phone"] = extra_fields["mobile"]

        normalized_email = self.normalize_email(email).strip().lower()
        user = self.model(email=normalized_email, **extra_fields)
        if skip_employer_signal:
            user._skip_employer_signal = True
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_user(self, email: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        extra_fields.setdefault("role", UserRole.JOB_SEEKER)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_email_verified", True)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("role", UserRole.ADMIN)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self._create_user(email, password, **extra_fields)


class AllUsersManager(BaseUserManager):
    """Manager returning all user records including soft-deleted ones."""

    def get_queryset(self):
        return super().get_queryset()


class User(AbstractBaseUser, PermissionsMixin, SoftDeleteModel):
    """Custom platform user supporting Job Seekers, Employers, and Admins."""

    email = models.EmailField(max_length=255, unique=True)
    full_name = models.CharField(max_length=50, blank=True, default="")
    first_name = models.CharField(max_length=50, blank=True, default="")
    last_name = models.CharField(max_length=50, blank=True, default="")
    mobile = models.CharField(max_length=15, unique=True, null=True, blank=True)
    phone = models.CharField(max_length=15, blank=True, default="")
    role = models.CharField(
        max_length=20,
        choices=UserRole.choices,
        default=UserRole.JOB_SEEKER,
        db_index=True,
    )
    is_email_verified = models.BooleanField(default=False, db_index=True)
    is_mobile_verified = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True, db_index=True)
    is_staff = models.BooleanField(default=False)

    # Security & account lockout tracking
    failed_login_attempts = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    last_login_ip = models.GenericIPAddressField(null=True, blank=True)
    auth_provider = models.CharField(max_length=20, default="email")
    google_sub = models.CharField(max_length=255, blank=True, default="")
    linkedin_sub = models.CharField(max_length=255, blank=True, default="")

    objects = UserManager()
    all_objects = AllUsersManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        db_table = "users"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["role", "is_active"], name="idx_users_role_active"),
        ]

    @property
    def is_verified(self) -> bool:
        return self.is_email_verified

    @is_verified.setter
    def is_verified(self, value: bool) -> None:
        self.is_email_verified = bool(value)

    def is_currently_locked(self) -> bool:
        return bool(self.locked_until and self.locked_until > timezone.now())

    def clean(self):
        if self.email:
            self.email = self.email.strip().lower()

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.strip().lower()

        if self.full_name and (not self.first_name and not self.last_name):
            parts = self.full_name.strip().split(" ", 1)
            self.first_name = parts[0][:50]
            self.last_name = (parts[1] if len(parts) > 1 else "")[:50]
        elif (self.first_name or self.last_name) and not self.full_name:
            self.full_name = f"{self.first_name} {self.last_name}".strip()[:50]

        if self.mobile:
            self.mobile = self.mobile.strip()
            self.phone = self.mobile
        elif self.phone:
            self.phone = self.phone.strip()
            self.mobile = self.phone
        else:
            self.mobile = None

        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.email} ({self.role})"


class VerificationToken(TimeStampedModel):
    """Single-use hashed token and optional 6-digit OTP for verification and password reset."""

    PURPOSE_EMAIL_VERIFY = "email_verify"
    PURPOSE_PASSWORD_RESET = "password_reset"
    PURPOSE_CHOICES = [
        (PURPOSE_EMAIL_VERIFY, "Email Verification"),
        (PURPOSE_PASSWORD_RESET, "Password Reset"),
    ]

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="verification_tokens",
    )
    token_hash = models.CharField(max_length=64, unique=True)
    otp_hash = models.CharField(max_length=64, blank=True, default="", db_index=True)
    purpose = models.CharField(max_length=30, choices=PURPOSE_CHOICES, db_index=True)
    expires_at = models.DateTimeField(db_index=True)
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "verification_tokens"
        ordering = ["-created_at"]

    @property
    def is_valid(self) -> bool:
        return self.used_at is None and self.expires_at > timezone.now()


class AuditLog(models.Model):
    """Immutable audit log of sensitive user, security, and moderation actions."""

    actor = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_logs",
    )
    action = models.CharField(max_length=80, db_index=True)
    target_type = models.CharField(max_length=60, blank=True, default="")
    target_id = models.CharField(max_length=64, blank=True, default="")
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=500, blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "audit_logs"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["action", "-created_at"], name="idx_audit_action_created"),
            models.Index(fields=["target_type", "target_id"], name="idx_audit_target"),
        ]

    def __str__(self) -> str:
        return f"{self.action} by {self.actor_id} at {self.created_at}"
