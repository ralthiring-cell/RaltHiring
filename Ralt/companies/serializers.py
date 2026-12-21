"""Serializers for companies, company reviews, and employer profile."""
from django.utils import timezone
from rest_framework import serializers

from core.sanitization import sanitize_multiline_text, sanitize_plain_text

from .models import Company, CompanyReview


class CompanyListSerializer(serializers.ModelSerializer):
    active_jobs_count = serializers.IntegerField(read_only=True, default=0)
    average_rating = serializers.SerializerMethodField()
    reviews_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Company
        fields = (
            "id",
            "name",
            "slug",
            "industry",
            "company_size",
            "headquarters",
            "website",
            "logo_url",
            "is_verified",
            "approval_status",
            "active_jobs_count",
            "average_rating",
            "reviews_count",
        )

    def get_average_rating(self, obj) -> float | None:
        val = getattr(obj, "average_rating", None)
        return round(float(val), 1) if val is not None else None


class CompanyDetailSerializer(CompanyListSerializer):
    class Meta(CompanyListSerializer.Meta):
        fields = CompanyListSerializer.Meta.fields + (
            "description",
            "founded_year",
            "created_at",
        )


class CompanyUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = (
            "industry",
            "company_size",
            "headquarters",
            "website",
            "logo_url",
            "description",
            "founded_year",
        )

    def validate_industry(self, value: str) -> str:
        return sanitize_plain_text(value)[:100]

    def validate_company_size(self, value: str) -> str:
        return sanitize_plain_text(value)[:40]

    def validate_headquarters(self, value: str) -> str:
        cleaned = sanitize_plain_text(value)
        if len(cleaned) < 2:
            raise serializers.ValidationError("Headquarters city is required.")
        return cleaned[:120]

    def validate_description(self, value: str) -> str:
        return sanitize_multiline_text(value)[:5000]

    def validate_founded_year(self, value: int | None) -> int | None:
        if value is not None and (value < 1800 or value > timezone.now().year):
            raise serializers.ValidationError("Enter a valid founding year.")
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
