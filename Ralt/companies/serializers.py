"""Serializers for companies, company reviews, and employer profile."""
from django.utils import timezone
from rest_framework import serializers

from core.choices import CompanySizeChoices
from core.sanitization import sanitize_multiline_text, sanitize_plain_text
from core.validators import (
    validate_company_linkedin_url,
    validate_company_website,
    validate_email_address,
    validate_gstin,
    validate_indian_phone,
)

from .models import Company, CompanyReview


class CompanyListSerializer(serializers.ModelSerializer):
    active_jobs_count = serializers.IntegerField(read_only=True, default=0)
    average_rating = serializers.SerializerMethodField()
    reviews_count = serializers.IntegerField(read_only=True, default=0)
    logo_url = serializers.SerializerMethodField()

    class Meta:
        model = Company
        fields = (
            "id",
            "name",
            "slug",
            "industry",
            "company_size",
            "headquarters",
            "city",
            "state",
            "website",
            "logo_url",
            "is_verified",
            "verification_status",
            "approval_status",
            "profile_completion",
            "active_jobs_count",
            "average_rating",
            "reviews_count",
        )

    def get_logo_url(self, obj: Company) -> str:
        return obj.display_logo_url

    def get_average_rating(self, obj) -> float | None:
        val = getattr(obj, "average_rating", None)
        return round(float(val), 1) if val is not None else None


class CompanyDetailSerializer(CompanyListSerializer):
    class Meta(CompanyListSerializer.Meta):
        fields = CompanyListSerializer.Meta.fields + (
            "about",
            "description",
            "address",
            "linkedin_url",
            "contact_email",
            "contact_phone",
            "gstin",
            "founded_year",
            "plan_name",
            "job_limit",
            "plan_expires_at",
            "created_at",
        )


class CompanyUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = (
            "name",
            "industry",
            "company_size",
            "headquarters",
            "city",
            "state",
            "address",
            "website",
            "logo_url",
            "about",
            "description",
            "linkedin_url",
            "contact_email",
            "contact_phone",
            "gstin",
            "founded_year",
        )

    def validate_name(self, value: str) -> str:
        cleaned = sanitize_plain_text(value)
        if len(cleaned) < 2 or len(cleaned) > 100:
            raise serializers.ValidationError("Company name must be between 2 and 100 characters.")
        qs = Company.all_objects.filter(name__iexact=cleaned)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A company with this name already exists.")
        return cleaned

    def validate_industry(self, value: str) -> str:
        return sanitize_plain_text(value)[:100]

    def validate_company_size(self, value: str) -> str:
        cleaned = sanitize_plain_text(value)[:40]
        if cleaned and cleaned not in set(CompanySizeChoices.values):
            raise serializers.ValidationError("Select a valid company size.")
        return cleaned

    def validate_headquarters(self, value: str) -> str:
        cleaned = sanitize_plain_text(value)
        if len(cleaned) < 2:
            raise serializers.ValidationError("Headquarters city is required.")
        return cleaned[:120]

    def validate_city(self, value: str) -> str:
        return sanitize_plain_text(value)[:100]

    def validate_state(self, value: str) -> str:
        return sanitize_plain_text(value)[:100]

    def validate_address(self, value: str) -> str:
        return sanitize_plain_text(value)[:255]

    def validate_website(self, value: str) -> str:
        return validate_company_website(value)

    def validate_linkedin_url(self, value: str) -> str:
        return validate_company_linkedin_url(value)

    def validate_contact_email(self, value: str) -> str:
        cleaned = (value or "").strip()
        if not cleaned:
            return ""
        return validate_email_address(cleaned)

    def validate_contact_phone(self, value: str) -> str:
        cleaned = (value or "").strip()
        if not cleaned:
            return ""
        return validate_indian_phone(cleaned)

    def validate_gstin(self, value: str) -> str:
        return validate_gstin(value)

    def validate_about(self, value: str) -> str:
        cleaned = sanitize_multiline_text(value)
        if cleaned and (len(cleaned) < 50 or len(cleaned) > 2000):
            raise serializers.ValidationError("About company must be between 50 and 2000 characters.")
        return cleaned

    def validate_description(self, value: str) -> str:
        return sanitize_multiline_text(value)[:2000]

    def validate_founded_year(self, value: int | None) -> int | None:
        if value is not None and (value < 1900 or value > timezone.now().year):
            raise serializers.ValidationError(
                f"Founding year must be between 1900 and {timezone.now().year}."
            )
        return value


class CompanyReviewSerializer(serializers.ModelSerializer):
    reviewer_name = serializers.SerializerMethodField()

    class Meta:
        model = CompanyReview
        fields = (
            "id",
            "rating",
            "title",
            "pros",
            "cons",
            "job_title",
            "employment_status",
            "is_anonymous",
            "reviewer_name",
            "created_at",
        )
        read_only_fields = ("id", "reviewer_name", "created_at")

    def get_reviewer_name(self, obj: CompanyReview) -> str:
        if obj.is_anonymous:
            return "Verified Employee"
        return obj.reviewer.full_name

    def validate_rating(self, value: int) -> int:
        if value < 1 or value > 5:
            raise serializers.ValidationError("Rating must be between 1 and 5.")
        return value

    def validate_title(self, value: str) -> str:
        cleaned = sanitize_plain_text(value)
        if len(cleaned) < 4:
            raise serializers.ValidationError("Review title must be at least 4 characters.")
        return cleaned[:150]

    def validate_pros(self, value: str) -> str:
        cleaned = sanitize_multiline_text(value)
        if len(cleaned) < 10:
            raise serializers.ValidationError("Pros must be at least 10 characters.")
        return cleaned[:3000]

    def validate_cons(self, value: str) -> str:
        return sanitize_multiline_text(value)[:3000]

    def validate_job_title(self, value: str) -> str:
        return sanitize_plain_text(value)[:100]
