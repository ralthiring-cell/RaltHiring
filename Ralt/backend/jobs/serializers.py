"""Output serializers for job listings, detail views, and screening questions."""

from __future__ import annotations

from django.conf import settings
from rest_framework import serializers

from jobs.matching import compute_job_match
from jobs.models import Job, ScreeningQuestion


class ScreeningQuestionOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = ScreeningQuestion
        fields = ["id", "question_text", "question_type", "options", "is_required", "display_order"]
        read_only_fields = fields


class JobCardOutputSerializer(serializers.ModelSerializer):
    """Lightweight job card serializer consumed by Browse Jobs list/grid and similar jobs."""

    company = serializers.SerializerMethodField()
    location = serializers.SerializerMethodField()
    industry = serializers.SerializerMethodField()
    department = serializers.SerializerMethodField()
    skills = serializers.SerializerMethodField()
    salary_display = serializers.CharField(read_only=True)
    is_saved = serializers.SerializerMethodField()
    has_applied = serializers.SerializerMethodField()
    match = serializers.SerializerMethodField()
    work_mode_label = serializers.CharField(source="get_work_mode_display", read_only=True)
    job_type_label = serializers.CharField(source="get_job_type_display", read_only=True)
    experience_level_label = serializers.CharField(source="get_experience_level_display", read_only=True)

    class Meta:
        model = Job
        fields = [
            "id",
            "slug",
            "title",
            "company",
            "location",
            "industry",
            "department",
            "work_mode",
            "work_mode_label",
            "job_type",
            "job_type_label",
            "experience_min",
            "experience_max",
            "experience_level",
            "experience_level_label",
            "salary_min_lpa",
            "salary_max_lpa",
            "hide_salary",
            "salary_display",
            "skills",
            "openings",
            "is_featured",
            "is_urgent",
            "views_count",
            "applications_count",
            "saves_count",
            "is_saved",
            "has_applied",
            "match",
            "published_at",
            "expires_at",
        ]
        read_only_fields = fields

    def get_company(self, obj: Job) -> dict:
        logo_url = obj.company.logo.url if obj.company.logo else (obj.company.logo_url or None)
        return {
            "id": obj.company.id,
            "name": obj.company.name,
            "slug": obj.company.slug,
            "logo_url": logo_url,
            "is_verified": obj.company.is_verified,
            "verification_level": obj.company.verification_level,
            "avg_rating": str(obj.company.avg_rating),
        }

    def get_location(self, obj: Job) -> dict:
        return {
            "id": obj.location.id,
            "city": obj.location.city,
            "state": obj.location.state,
            "slug": obj.location.slug,
        }

    def get_industry(self, obj: Job) -> dict:
        return {"slug": obj.industry.slug, "name": obj.industry.name}

    def get_department(self, obj: Job) -> dict:
        return {"slug": obj.department.slug, "name": obj.department.name}

    def get_skills(self, obj: Job) -> list[str]:
        return [link.skill.name for link in obj.skill_links.all()]

    def get_is_saved(self, obj: Job) -> bool:
        return obj.id in self.context.get("saved_job_ids", set())

    def get_has_applied(self, obj: Job) -> bool:
        return obj.id in self.context.get("applied_job_ids", set())

    def get_match(self, obj: Job) -> dict | None:
        snapshot = self.context.get("candidate_snapshot")
        if snapshot is None:
            return None
        return compute_job_match(obj, snapshot)

    def to_representation(self, instance: Job) -> dict:
        data = super().to_representation(instance)
        # Never leak hidden salary bounds to clients
        if instance.hide_salary:
            data["salary_min_lpa"] = None
            data["salary_max_lpa"] = None
        return data


class JobDetailOutputSerializer(JobCardOutputSerializer):
    education = serializers.SerializerMethodField()
    screening_questions = ScreeningQuestionOutputSerializer(many=True, read_only=True)
    share_url = serializers.SerializerMethodField()

    class Meta(JobCardOutputSerializer.Meta):
        fields = [
            *JobCardOutputSerializer.Meta.fields,
            "description",
            "requirements",
            "benefits",
            "education",
            "screening_questions",
            "share_url",
        ]
        read_only_fields = fields

    def get_education(self, obj: Job) -> dict | None:
        if obj.education is None:
            return None
        return {"id": obj.education.id, "name": obj.education.name, "slug": obj.education.slug}

    def get_share_url(self, obj: Job) -> str:
        return f"{settings.FRONTEND_URL}/user/job-detail.html?slug={obj.slug}"
