"""Serializers with strict server-side validation for jobs, categories, saved jobs, and alerts."""
from django.utils import timezone
from rest_framework import serializers

from core.choices import JobStatus
from core.sanitization import sanitize_multiline_text, sanitize_plain_text
from core.utils import format_compact_count
from core.validators import validate_future_datetime, validate_job_title

from .models import Job, JobAlert, JobCategory, SavedJob, Skill


class SkillSerializer(serializers.ModelSerializer):
    class Meta:
        model = Skill
        fields = ("id", "name", "slug")


class JobCategorySerializer(serializers.ModelSerializer):
    active_jobs_count = serializers.IntegerField(read_only=True, default=0)
    display_count = serializers.SerializerMethodField()

    class Meta:
        model = JobCategory
        fields = (
            "id",
            "name",
            "slug",
            "icon",
            "description",
            "active_jobs_count",
            "display_count",
        )

    def get_display_count(self, obj) -> str:
        return format_compact_count(getattr(obj, "active_jobs_count", 0))


class JobCompanySummarySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    slug = serializers.CharField()
    industry = serializers.CharField()
    headquarters = serializers.CharField()
    logo_url = serializers.URLField(allow_blank=True)
    is_verified = serializers.BooleanField()


class JobCategorySummarySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    slug = serializers.CharField()


class JobListSerializer(serializers.ModelSerializer):
    company = JobCompanySummarySerializer(read_only=True)
    category = JobCategorySummarySerializer(read_only=True)
    skills = SkillSerializer(many=True, read_only=True)
    is_saved = serializers.SerializerMethodField()
    has_applied = serializers.SerializerMethodField()

    class Meta:
        model = Job
        fields = (
            "id",
            "title",
            "slug",
            "company",
            "category",
            "location",
            "job_type",
            "work_mode",
            "department",
            "education_requirement",
            "experience_min",
            "experience_max",
            "salary_min",
            "salary_max",
            "currency",
            "openings",
            "skills",
            "status",
            "is_featured",
            "is_approved",
            "views_count",
            "applications_count",
            "posted_at",
            "expires_at",
            "is_saved",
            "has_applied",
        )

    def get_is_saved(self, obj: Job) -> bool:
        saved_ids = self.context.get("saved_job_ids")
        if saved_ids is not None:
            return obj.id in saved_ids
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            return SavedJob.objects.filter(user=request.user, job_id=obj.id).exists()
        return False

    def get_has_applied(self, obj: Job) -> bool:
        applied_ids = self.context.get("applied_job_ids")
        if applied_ids is not None:
            return obj.id in applied_ids
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            return obj.applications.filter(applicant=request.user, is_deleted=False).exists()
        return False


class JobDetailSerializer(JobListSerializer):
    class Meta(JobListSerializer.Meta):
        fields = JobListSerializer.Meta.fields + (
            "description",
            "responsibilities",
            "qualifications",
            "created_at",
            "updated_at",
        )


class JobWriteSerializer(serializers.ModelSerializer):
    category = serializers.PrimaryKeyRelatedField(
        queryset=JobCategory.objects.filter(is_active=True)
    )
    skills = serializers.ListField(
        child=serializers.CharField(max_length=80),
        min_length=1,
        max_length=30,
        write_only=True,
    )

    class Meta:
        model = Job
        fields = (
            "title",
            "description",
            "responsibilities",
            "qualifications",
            "category",
            "department",
            "education_requirement",
            "location",
            "job_type",
            "work_mode",
            "experience_min",
            "experience_max",
            "salary_min",
            "salary_max",
            "currency",
            "openings",
            "skills",
            "status",
            "is_featured",
            "expires_at",
        )

    def validate_title(self, value: str) -> str:
        return validate_job_title(sanitize_plain_text(value))

    def validate_description(self, value: str) -> str:
        cleaned = sanitize_multiline_text(value)
        if len(cleaned) < 20:
            raise serializers.ValidationError(
                "Job description must be at least 20 characters."
            )
        return cleaned[:15000]

    def validate_responsibilities(self, value: str) -> str:
        return sanitize_multiline_text(value)[:10000]

    def validate_qualifications(self, value: str) -> str:
        return sanitize_multiline_text(value)[:10000]

    def validate_location(self, value: str) -> str:
        cleaned = sanitize_plain_text(value)
        if len(cleaned) < 2:
            raise serializers.ValidationError("Job location is required.")
        return cleaned[:120]

    def validate_department(self, value: str) -> str:
        return sanitize_plain_text(value)[:100]

    def validate_education_requirement(self, value: str) -> str:
        return sanitize_plain_text(value)[:100]

    def validate_openings(self, value: int) -> int:
        if value < 1:
            raise serializers.ValidationError("Openings must be at least 1.")
        return value

    def validate_expires_at(self, value):
        return validate_future_datetime(value)

    def validate_status(self, value: str) -> str:
        if value not in (JobStatus.DRAFT, JobStatus.ACTIVE, JobStatus.CLOSED):
            raise serializers.ValidationError(
                "Status must be draft, active, or closed."
            )
        return value

    def validate_skills(self, value: list[str]) -> list[str]:
        cleaned = []
        for s in value:
            s_clean = sanitize_plain_text(s)[:80]
            if s_clean:
                cleaned.append(s_clean)
        if not cleaned:
            raise serializers.ValidationError("Provide at least one valid skill.")
        return cleaned

    def validate(self, attrs: dict) -> dict:
        exp_min = attrs.get(
            "experience_min",
            getattr(self.instance, "experience_min", 0),
        )
        exp_max = attrs.get(
            "experience_max",
            getattr(self.instance, "experience_max", 0),
        )
        if exp_min > exp_max:
            raise serializers.ValidationError(
                {"experience_max": ["experience_max must be greater than or equal to experience_min."]}
            )
        if exp_max > 50:
            raise serializers.ValidationError(
                {"experience_max": ["Maximum experience cannot exceed 50 years."]}
            )

        sal_min = attrs.get(
            "salary_min",
            getattr(self.instance, "salary_min", 0),
        )
        sal_max = attrs.get(
            "salary_max",
            getattr(self.instance, "salary_max", 0),
        )
        if sal_min < 0 or sal_max < 0:
            raise serializers.ValidationError(
                {"salary_min": ["Salary values cannot be negative."]}
            )
        if sal_min > sal_max:
            raise serializers.ValidationError(
                {"salary_max": ["salary_max must be greater than or equal to salary_min."]}
            )
        return attrs


class SavedJobSerializer(serializers.ModelSerializer):
    job = JobListSerializer(read_only=True)

    class Meta:
        model = SavedJob
        fields = ("id", "job", "saved_at")


class JobAlertSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True, default="")

    class Meta:
        model = JobAlert
        fields = (
            "id",
            "name",
            "keyword",
            "location",
            "category",
            "category_name",
            "job_type",
            "experience_min",
            "salary_min",
            "frequency",
            "is_active",
            "last_sent_at",
            "created_at",
        )
        read_only_fields = ("id", "category_name", "last_sent_at", "created_at")

    def validate_name(self, value: str) -> str:
        cleaned = sanitize_plain_text(value)
        if len(cleaned) < 2:
            raise serializers.ValidationError("Alert name must be at least 2 characters.")
        return cleaned[:120]

    def validate_keyword(self, value: str) -> str:
        return sanitize_plain_text(value)[:150]

    def validate_location(self, value: str) -> str:
        return sanitize_plain_text(value)[:120]

    def validate(self, attrs: dict) -> dict:
        kw = attrs.get("keyword", getattr(self.instance, "keyword", ""))
        loc = attrs.get("location", getattr(self.instance, "location", ""))
        cat = attrs.get("category", getattr(self.instance, "category", None))
        jt = attrs.get("job_type", getattr(self.instance, "job_type", ""))
        if not any([kw, loc, cat, jt]):
            raise serializers.ValidationError(
                "Provide at least one alert criterion (keyword, location, category, or job_type)."
            )
        return attrs


class AdminJobModerateSerializer(serializers.Serializer):
    is_approved = serializers.BooleanField()
    is_featured = serializers.BooleanField(required=False)
