"""Serializers for public company profiles and moderated reviews."""

from __future__ import annotations

from rest_framework import serializers

from companies.models import Company, CompanyReview
from core.validators import StrictSerializerMixin


class CompanyListOutputSerializer(serializers.ModelSerializer):
    industry = serializers.SerializerMethodField()
    hq_location = serializers.SerializerMethodField()
    display_logo_url = serializers.SerializerMethodField()

    class Meta:
        model = Company
        fields = [
            "id",
            "name",
            "slug",
            "tagline",
            "display_logo_url",
            "industry",
            "hq_location",
            "company_size",
            "founded_year",
            "is_verified",
            "avg_rating",
            "reviews_count",
            "active_jobs_count",
        ]
        read_only_fields = fields

    def get_industry(self, obj: Company) -> dict:
        return {"id": obj.industry.id, "name": obj.industry.name, "slug": obj.industry.slug}

    def get_hq_location(self, obj: Company) -> dict | None:
        if obj.hq_location is None:
            return None
        return {"id": obj.hq_location.id, "city": obj.hq_location.city, "state": obj.hq_location.state, "slug": obj.hq_location.slug}

    def get_display_logo_url(self, obj: Company) -> str | None:
        if obj.logo:
            return obj.logo.url
        return obj.logo_url or None


class CompanyDetailOutputSerializer(CompanyListOutputSerializer):
    class Meta(CompanyListOutputSerializer.Meta):
        fields = [*CompanyListOutputSerializer.Meta.fields, "description", "website", "verified_at"]
        read_only_fields = fields


class CompanyReviewOutputSerializer(serializers.ModelSerializer):
    author_name = serializers.SerializerMethodField()

    class Meta:
        model = CompanyReview
        fields = [
            "id",
            "rating",
            "title",
            "pros",
            "cons",
            "employment_role",
            "author_name",
            "status",
            "created_at",
        ]
        read_only_fields = fields

    def get_author_name(self, obj: CompanyReview) -> str:
        return obj.author.full_name if obj.author else "Verified Employee"


class CompanyReviewInputSerializer(StrictSerializerMixin, serializers.Serializer):
    rating = serializers.IntegerField(min_value=1, max_value=5)
    title = serializers.CharField(min_length=5, max_length=160)
    pros = serializers.CharField(min_length=10, max_length=1500)
    cons = serializers.CharField(min_length=10, max_length=1500)
    employment_role = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
