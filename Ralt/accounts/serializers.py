"""Strict DRF serializers for accounts, unified registration, login, and user management."""
from django.db.models import Q
from rest_framework import serializers

from core.choices import UserRole
from core.sanitization import sanitize_plain_text
from core.validators import (
    validate_email_address,
    validate_indian_phone,
    validate_person_name,
    validate_strong_password,
)

from .models import User


class UserPublicSerializer(serializers.ModelSerializer):
    is_verified = serializers.BooleanField(source="is_email_verified", read_only=True)
    profile_complete = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            "id",
            "full_name",
            "first_name",
            "last_name",
            "email",
            "mobile",
            "phone",
            "role",
            "is_email_verified",
            "is_verified",
            "is_mobile_verified",
            "is_active",
            "profile_complete",
            "last_login",
            "last_login_ip",
            "created_at",
        )
        read_only_fields = fields

    def get_profile_complete(self, obj: User) -> bool:
        if obj.role == UserRole.JOB_SEEKER:
            profile = getattr(obj, "seeker_profile", None)
            return bool(profile and profile.profile_completion >= 70)
        if obj.role == UserRole.EMPLOYER:
            emp = getattr(obj, "employer_profile", None)
            return bool(emp and emp.company_id)
        return True


def _validate_unique_mobile(value: str, exclude_user_id: int | None = None) -> str:
    cleaned = validate_indian_phone(value)
    qs = User.all_objects.filter(Q(mobile=cleaned) | Q(phone=cleaned))
    if exclude_user_id is not None:
        qs = qs.exclude(pk=exclude_user_id)
    if qs.exists():
        raise serializers.ValidationError("An account with this mobile number already exists.")
    return cleaned


class UnifiedRegisterSerializer(serializers.Serializer):
    """Unified Naukri-style signup serializer supporting job_seeker and employer."""

    full_name = serializers.CharField(max_length=50)
    email = serializers.EmailField(max_length=255)
    mobile = serializers.CharField(max_length=15)
    password = serializers.CharField(write_only=True, min_length=8, max_length=64)
    confirm_password = serializers.CharField(write_only=True, min_length=8, max_length=64)
    role = serializers.ChoiceField(
        choices=[
            (UserRole.JOB_SEEKER, "Job Seeker"),
            (UserRole.EMPLOYER, "Employer"),
        ]
    )
    experience_level = serializers.ChoiceField(
        choices=[("fresher", "Fresher"), ("experienced", "Experienced")],
        required=False,
        default="fresher",
    )
    company_name = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    designation = serializers.CharField(max_length=100, required=False, allow_blank=True, default="Recruiter")
    headline = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    location = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    terms_accepted = serializers.BooleanField()

    def validate_full_name(self, value: str) -> str:
        return validate_person_name(sanitize_plain_text(value), field_label="Full name")

    def validate_email(self, value: str) -> str:
        normalized = validate_email_address(value)
        if User.all_objects.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return normalized

    def validate_mobile(self, value: str) -> str:
        return _validate_unique_mobile(value)

    def validate_company_name(self, value: str) -> str:
        return sanitize_plain_text(value)[:100]

    def validate_designation(self, value: str) -> str:
        return sanitize_plain_text(value)[:100]

    def validate_headline(self, value: str) -> str:
        return sanitize_plain_text(value)[:200]

    def validate_location(self, value: str) -> str:
        return sanitize_plain_text(value)[:120]

    def validate_terms_accepted(self, value: bool) -> bool:
        if value is not True:
            raise serializers.ValidationError("You must accept the Terms of Service and Privacy Policy.")
        return value

    def validate(self, attrs: dict) -> dict:
        if attrs["password"] != attrs["confirm_password"]:
            raise serializers.ValidationError({"confirm_password": ["Passwords do not match."]})

        if attrs["role"] == UserRole.EMPLOYER:
            comp = (attrs.get("company_name") or "").strip()
            if len(comp) < 2 or len(comp) > 100:
                raise serializers.ValidationError(
                    {"company_name": ["Company name must be between 2 and 100 characters for employers."]}
                )

        candidate_user = User(
            email=attrs.get("email", ""),
            full_name=attrs.get("full_name", ""),
        )
        try:
            validate_strong_password(attrs["password"], user=candidate_user)
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({"password": exc.detail})
        return attrs


class _BaseRegistrationSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=50, required=False, allow_blank=True)
    first_name = serializers.CharField(max_length=50, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=50, required=False, allow_blank=True)
    email = serializers.EmailField(max_length=255)
    phone = serializers.CharField(max_length=15, required=False)
    mobile = serializers.CharField(max_length=15, required=False)
    password = serializers.CharField(write_only=True, min_length=8, max_length=64)
    confirm_password = serializers.CharField(write_only=True, min_length=8, max_length=64)

    def validate_full_name(self, value: str) -> str:
        if not value:
            return ""
        return validate_person_name(sanitize_plain_text(value), field_label="Full name")

    def validate_first_name(self, value: str) -> str:
        if not value:
            return ""
        return validate_person_name(sanitize_plain_text(value), field_label="First name")

    def validate_last_name(self, value: str) -> str:
        if not value:
            return ""
        return validate_person_name(sanitize_plain_text(value), field_label="Last name")

    def validate_email(self, value: str) -> str:
        normalized = validate_email_address(value)
        if User.all_objects.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return normalized

    def validate_phone(self, value: str) -> str:
        return _validate_unique_mobile(value)

    def validate_mobile(self, value: str) -> str:
        return _validate_unique_mobile(value)

    def validate(self, attrs: dict) -> dict:
        if not attrs.get("full_name"):
            first = (attrs.get("first_name") or "").strip()
            last = (attrs.get("last_name") or "").strip()
            if not first:
                raise serializers.ValidationError({"first_name": ["First name or full name is required."]})
            if not last:
                raise serializers.ValidationError({"last_name": ["Last name is required."]})
            attrs["full_name"] = f"{first} {last}".strip()[:50]

        mobile = attrs.get("mobile") or attrs.get("phone")
        if not mobile:
            raise serializers.ValidationError({"mobile": ["Mobile number is required."]})
        attrs["mobile"] = mobile
        attrs["phone"] = mobile

        if attrs["password"] != attrs["confirm_password"]:
            raise serializers.ValidationError({"confirm_password": ["Passwords do not match."]})

        candidate_user = User(
            email=attrs.get("email", ""),
            full_name=attrs.get("full_name", ""),
            first_name=attrs.get("first_name", ""),
            last_name=attrs.get("last_name", ""),
        )
        try:
            validate_strong_password(attrs["password"], user=candidate_user)
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({"password": exc.detail})
        return attrs


class JobSeekerRegisterSerializer(_BaseRegistrationSerializer):
    headline = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    location = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    experience_level = serializers.ChoiceField(
        choices=[("fresher", "Fresher"), ("experienced", "Experienced")],
        required=False,
        default="fresher",
    )

    def validate_headline(self, value: str) -> str:
        return sanitize_plain_text(value)[:200]

    def validate_location(self, value: str) -> str:
        return sanitize_plain_text(value)[:120]


class EmployerRegisterSerializer(_BaseRegistrationSerializer):
    company_name = serializers.CharField(max_length=100)
    designation = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    department = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    industry = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    company_size = serializers.CharField(max_length=40, required=False, allow_blank=True, default="")
    headquarters = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    website = serializers.URLField(max_length=255, required=False, allow_blank=True, default="")

    def validate_company_name(self, value: str) -> str:
        cleaned = sanitize_plain_text(value)
        if len(cleaned) < 2 or len(cleaned) > 100:
            raise serializers.ValidationError("Company name must be between 2 and 100 characters.")
        return cleaned

    def validate_designation(self, value: str) -> str:
        cleaned = sanitize_plain_text(value)
        if cleaned and (len(cleaned) < 2 or len(cleaned) > 100):
            raise serializers.ValidationError("Designation must be between 2 and 100 characters.")
        return cleaned

    def validate_department(self, value: str) -> str:
        return sanitize_plain_text(value)[:100]

    def validate_industry(self, value: str) -> str:
        return sanitize_plain_text(value)[:100]

    def validate_headquarters(self, value: str) -> str:
        return sanitize_plain_text(value)[:120]


class LoginSerializer(serializers.Serializer):
    identifier = serializers.CharField(max_length=255, required=False)
    email = serializers.CharField(max_length=255, required=False)
    mobile = serializers.CharField(max_length=15, required=False)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    remember_me = serializers.BooleanField(required=False, default=False)
    role = serializers.ChoiceField(
        choices=UserRole.choices, required=False, allow_blank=True, allow_null=True
    )

    def validate(self, attrs: dict) -> dict:
        ident = (
            attrs.get("identifier")
            or attrs.get("email")
            or attrs.get("mobile")
            or ""
        ).strip()
        if not ident:
            raise serializers.ValidationError(
                {"identifier": ["Email address or 10-digit mobile number is required."]}
            )
        attrs["identifier"] = ident
        return attrs


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class VerifyEmailSerializer(serializers.Serializer):
    token = serializers.CharField(min_length=10, max_length=256, required=False)
    email = serializers.EmailField(max_length=255, required=False)
    otp = serializers.CharField(min_length=6, max_length=6, required=False)

    def validate(self, attrs: dict) -> dict:
        has_token = bool(attrs.get("token"))
        has_otp = bool(attrs.get("email") and attrs.get("otp"))
        if not has_token and not has_otp:
            raise serializers.ValidationError("Provide either verification token or email + 6-digit OTP.")
        return attrs


class ResendVerificationSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=255, required=False)


class ForgotPasswordSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=255)

    def validate_email(self, value: str) -> str:
        return value.strip().lower()


class ResetPasswordSerializer(serializers.Serializer):
    token = serializers.CharField(min_length=10, max_length=256)
    new_password = serializers.CharField(write_only=True, min_length=8, max_length=64)
    confirm_password = serializers.CharField(write_only=True, min_length=8, max_length=64)

    def validate(self, attrs: dict) -> dict:
        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError({"confirm_password": ["Passwords do not match."]})
        try:
            validate_strong_password(attrs["new_password"])
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({"new_password": exc.detail})
        return attrs


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, min_length=8, max_length=64)
    confirm_password = serializers.CharField(write_only=True, min_length=8, max_length=64)

    def validate(self, attrs: dict) -> dict:
        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError({"confirm_password": ["Passwords do not match."]})
        user = self.context.get("user")
        try:
            validate_strong_password(attrs["new_password"], user=user)
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({"new_password": exc.detail})
        return attrs


class MeUpdateSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=50, required=False)
    mobile = serializers.CharField(max_length=15, required=False)

    def validate_full_name(self, value: str) -> str:
        return validate_person_name(sanitize_plain_text(value), field_label="Full name")

    def validate_mobile(self, value: str) -> str:
        user = self.context.get("user")
        return _validate_unique_mobile(value, exclude_user_id=getattr(user, "id", None))


class GoogleLoginSerializer(serializers.Serializer):
    id_token = serializers.CharField()


class AdminUserManageSerializer(serializers.ModelSerializer):
    is_verified = serializers.BooleanField(source="is_email_verified", required=False)

    class Meta:
        model = User
        fields = (
            "id",
            "full_name",
            "first_name",
            "last_name",
            "email",
            "mobile",
            "phone",
            "role",
            "is_email_verified",
            "is_verified",
            "is_mobile_verified",
            "is_active",
            "failed_login_attempts",
            "locked_until",
            "last_login",
            "last_login_ip",
            "created_at",
        )
        read_only_fields = ("id", "email", "created_at", "last_login", "last_login_ip")
