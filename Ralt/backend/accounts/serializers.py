"""Strict input and output serializers for the accounts app."""

from __future__ import annotations

from rest_framework import serializers

from accounts.models import User, UserSession
from core.validators import (
    StrictSerializerMixin,
    validate_indian_phone,
    validate_password_complexity,
    validate_person_name,
)


class UserOutputSerializer(serializers.ModelSerializer):
    """Safe public-to-self user representation (never exposes password or lockout internals)."""

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "full_name",
            "phone",
            "role",
            "is_email_verified",
            "is_phone_verified",
            "last_login",
            "created_at",
        ]
        read_only_fields = fields


class UserSessionOutputSerializer(serializers.ModelSerializer):
    """Active device/session representation for session management."""

    class Meta:
        model = UserSession
        fields = [
            "id",
            "device_name",
            "ip_address",
            "last_used_at",
            "expires_at",
            "created_at",
        ]
        read_only_fields = fields


class RegisterInputSerializer(StrictSerializerMixin, serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True, min_length=8, max_length=128)
    full_name = serializers.CharField(max_length=120)
    role = serializers.ChoiceField(
        choices=[User.Role.JOB_SEEKER, User.Role.RECRUITER],
        default=User.Role.JOB_SEEKER,
    )
    phone = serializers.CharField(max_length=16, required=False, allow_blank=True, default="")

    def validate_email(self, value: str) -> str:
        return value.strip().lower()

    def validate_full_name(self, value: str) -> str:
        return validate_person_name(value)

    def validate_password(self, value: str) -> str:
        return validate_password_complexity(value)

    def validate_phone(self, value: str) -> str:
        return validate_indian_phone(value)


class LoginInputSerializer(StrictSerializerMixin, serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True, max_length=128)
    device_name = serializers.CharField(max_length=160, required=False, allow_blank=True, default="")

    def validate_email(self, value: str) -> str:
        return value.strip().lower()


class RefreshInputSerializer(StrictSerializerMixin, serializers.Serializer):
    refresh = serializers.CharField(max_length=2048)


class LogoutInputSerializer(StrictSerializerMixin, serializers.Serializer):
    refresh = serializers.CharField(max_length=2048, required=False, allow_blank=True, default="")


class ChangePasswordInputSerializer(StrictSerializerMixin, serializers.Serializer):
    current_password = serializers.CharField(write_only=True, max_length=128)
    new_password = serializers.CharField(write_only=True, min_length=8, max_length=128)

    def validate_new_password(self, value: str) -> str:
        return validate_password_complexity(value)


class ForgotPasswordInputSerializer(StrictSerializerMixin, serializers.Serializer):
    email = serializers.EmailField(max_length=254)

    def validate_email(self, value: str) -> str:
        return value.strip().lower()


class ResetPasswordInputSerializer(StrictSerializerMixin, serializers.Serializer):
    token = serializers.CharField(max_length=256)
    new_password = serializers.CharField(write_only=True, min_length=8, max_length=128)

    def validate_new_password(self, value: str) -> str:
        return validate_password_complexity(value)


class VerifyEmailInputSerializer(StrictSerializerMixin, serializers.Serializer):
    token = serializers.CharField(max_length=256)


class SendOTPInputSerializer(StrictSerializerMixin, serializers.Serializer):
    phone = serializers.CharField(max_length=16)

    def validate_phone(self, value: str) -> str:
        normalized = validate_indian_phone(value)
        if not normalized:
            raise serializers.ValidationError("Phone number is required.")
        return normalized


class VerifyOTPInputSerializer(StrictSerializerMixin, serializers.Serializer):
    otp = serializers.RegexField(regex=r"^\d{6}$", max_length=6)
