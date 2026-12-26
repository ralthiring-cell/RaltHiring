"""Output serializers for master data and career advice articles."""

from __future__ import annotations

from rest_framework import serializers

from core.models import Article, Department, EducationLevel, Industry, Location, Skill


class IndustryOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = Industry
        fields = ["id", "name", "slug", "icon", "display_order"]
        read_only_fields = fields


class DepartmentOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = ["id", "name", "slug", "display_order"]
        read_only_fields = fields


class SkillOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = Skill
        fields = ["id", "name", "slug", "category"]
        read_only_fields = fields


class LocationOutputSerializer(serializers.ModelSerializer):
    display_name = serializers.SerializerMethodField()

    class Meta:
        model = Location
        fields = ["id", "city", "state", "country", "slug", "is_popular", "display_name"]
        read_only_fields = fields

    def get_display_name(self, obj: Location) -> str:
        return f"{obj.city}, {obj.state}" if obj.city != "Remote" else "Remote"


class EducationLevelOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = EducationLevel
        fields = ["id", "name", "slug", "rank"]
        read_only_fields = fields


class ArticleListOutputSerializer(serializers.ModelSerializer):
    author_name = serializers.CharField(source="author.full_name", read_only=True, default="HireHub Editorial")

    class Meta:
        model = Article
        fields = [
            "id",
            "title",
            "slug",
            "category",
            "excerpt",
            "cover_image_url",
            "author_name",
            "read_time_minutes",
            "published_at",
            "views_count",
        ]
        read_only_fields = fields


class ArticleDetailOutputSerializer(ArticleListOutputSerializer):
    class Meta(ArticleListOutputSerializer.Meta):
        fields = [*ArticleListOutputSerializer.Meta.fields, "body"]
        read_only_fields = fields
