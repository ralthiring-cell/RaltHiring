"""DRF serializers with strict server-side validation for job seeker profiles."""
from django.utils import timezone
from rest_framework import serializers

from core.sanitization import sanitize_multiline_text, sanitize_plain_text
from core.validators import (
    validate_indian_phone,
    validate_linkedin_url,
    validate_person_name,
    validate_resume_file,
)
from jobs.models import Skill

from .models import Education, JobSeekerProfile, Resume, WorkExperience
from .selectors import calculate_profile_completion_breakdown


class SkillTagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Skill
        fields = ("id", "name", "slug")
        read_only_fields = fields


class EducationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Education
        fields = (
            "id",
            "degree",
            "field_of_study",
            "institution",
            "start_year",
            "end_year",
            "is_current",
            "grade",
            "created_at",
        )
        read_only_fields = ("id", "created_at")

    def validate_degree(self, value: str) -> str:
        cleaned = sanitize_plain_text(value)
        if len(cleaned) < 2:
            raise serializers.ValidationError("Degree must be at least 2 characters.")
        return cleaned[:120]

    def validate_field_of_study(self, value: str) -> str:
        return sanitize_plain_text(value)[:120]

    def validate_institution(self, value: str) -> str:
        cleaned = sanitize_plain_text(value)
        if len(cleaned) < 2:
            raise serializers.ValidationError("Institution name is required.")
        return cleaned[:180]

    def validate_grade(self, value: str) -> str:
        return sanitize_plain_text(value)[:40]

    def validate_start_year(self, value: int) -> int:
        current_year = timezone.now().year
        if value < 1950 or value > current_year:
            raise serializers.ValidationError(
                f"Start year must be between 1950 and {current_year}."
            )
        return value

    def validate(self, attrs: dict) -> dict:
        start_year = attrs.get("start_year", getattr(self.instance, "start_year", None))
        end_year = attrs.get("end_year", getattr(self.instance, "end_year", None))
        is_current = attrs.get("is_current", getattr(self.instance, "is_current", False))

        if is_current:
            attrs["end_year"] = None
        elif end_year is not None and start_year is not None and end_year < start_year:
            raise serializers.ValidationError(
                {"end_year": ["End year cannot be earlier than start year."]}
            )
        return attrs


class WorkExperienceSerializer(serializers.ModelSerializer):
    class Meta:
        model = WorkExperience
        fields = (
            "id",
            "job_title",
            "company_name",
            "location",
            "start_date",
            "end_date",
            "is_current",
            "description",
            "created_at",
        )
        read_only_fields = ("id", "created_at")

    def validate_job_title(self, value: str) -> str:
        cleaned = sanitize_plain_text(value)
        if len(cleaned) < 2:
            raise serializers.ValidationError("Job title must be at least 2 characters.")
        return cleaned[:150]

    def validate_company_name(self, value: str) -> str:
        cleaned = sanitize_plain_text(value)
        if len(cleaned) < 2:
            raise serializers.ValidationError("Company name must be at least 2 characters.")
        return cleaned[:150]

    def validate_location(self, value: str) -> str:
        return sanitize_plain_text(value)[:120]

    def validate_description(self, value: str) -> str:
        return sanitize_multiline_text(value)[:3000]

    def validate_start_date(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("Start date cannot be in the future.")
        return value

    def validate(self, attrs: dict) -> dict:
        start_date = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end_date = attrs.get("end_date", getattr(self.instance, "end_date", None))
        is_current = attrs.get("is_current", getattr(self.instance, "is_current", False))

        if is_current:
            attrs["end_date"] = None
        elif end_date is not None and start_date is not None and end_date < start_date:
            raise serializers.ValidationError(
                {"end_date": ["End date cannot be earlier than start date."]}
            )
        return attrs


class ResumeSerializer(serializers.ModelSerializer):
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = Resume
        fields = (
            "id",
            "title",
            "original_filename",
            "file_size",
            "mime_type",
            "download_url",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_download_url(self, obj: Resume) -> str:
        return f"/api/v1/profiles/me/resumes/{obj.id}/download/"


class ResumeUploadSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    file = serializers.FileField()

    def validate_title(self, value: str) -> str:
        return sanitize_plain_text(value)[:100]

    def validate_file(self, value):
        return validate_resume_file(value)


class ProfileSkillsSyncSerializer(serializers.Serializer):
    skills = serializers.ListField(
        child=serializers.CharField(max_length=80),
        max_length=50,
    )

    def validate_skills(self, value: list[str]) -> list[str]:
        cleaned = []
        seen = set()
        for item in value:
            s = sanitize_plain_text(item)[:80]
            if s and s.lower() not in seen:
                seen.add(s.lower())
                cleaned.append(s)
        return cleaned


class JobSeekerProfileSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="user.full_name", read_only=True)
    first_name = serializers.CharField(source="user.first_name", read_only=True)
    last_name = serializers.CharField(source="user.last_name", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
    phone = serializers.CharField(source="user.phone", read_only=True)
    mobile = serializers.CharField(source="user.mobile", read_only=True)
    photo_url = serializers.SerializerMethodField()
    skills = SkillTagSerializer(many=True, read_only=True)
    educations = EducationSerializer(many=True, read_only=True)
    experiences = WorkExperienceSerializer(many=True, read_only=True)
    resume = ResumeSerializer(read_only=True)
    resumes = serializers.SerializerMethodField()
    completion_breakdown = serializers.SerializerMethodField()
    missing_sections = serializers.SerializerMethodField()

    class Meta:
        model = JobSeekerProfile
        fields = (
            "id",
            "full_name",
            "first_name",
            "last_name",
            "email",
            "phone",
            "mobile",
            "photo_url",
            "headline",
            "summary",
            "current_city",
            "state",
            "location",
            "experience_level",
            "total_experience_years",
            "current_salary_lpa",
            "expected_salary_lpa",
            "notice_period",
            "job_type_preference",
            "preferred_roles",
            "preferred_locations",
            "linkedin_url",
            "github_url",
            "portfolio_url",
            "is_open_to_work",
            "profile_completion",
            "completion_breakdown",
            "missing_sections",
            "skills",
            "educations",
            "experiences",
            "resume",
            "resumes",
            "updated_at",
        )

    def get_resumes(self, obj: JobSeekerProfile) -> list[dict]:
        res = getattr(obj, "resume", None)
        if res is None:
            return []
        return [ResumeSerializer(res).data]

    def get_photo_url(self, obj: JobSeekerProfile) -> str:
        return obj.photo.url if obj.photo else ""

    def get_completion_breakdown(self, obj: JobSeekerProfile) -> dict[str, bool]:
        _, breakdown = calculate_profile_completion_breakdown(obj)
        return breakdown

    def get_missing_sections(self, obj: JobSeekerProfile) -> list[dict]:
        return obj.get_missing_sections()


class JobSeekerProfileUpdateSerializer(serializers.Serializer):
    first_name = serializers.CharField(max_length=50, required=False)
    last_name = serializers.CharField(max_length=50, required=False)
    phone = serializers.CharField(max_length=15, required=False)
    headline = serializers.CharField(max_length=100, required=False, allow_blank=True)
    summary = serializers.CharField(max_length=1000, required=False, allow_blank=True)
    current_city = serializers.CharField(max_length=120, required=False, allow_blank=True)
    state = serializers.CharField(max_length=100, required=False, allow_blank=True)
    location = serializers.CharField(max_length=120, required=False, allow_blank=True)
    job_type_preference = serializers.ChoiceField(
        choices=JobSeekerProfile._meta.get_field("job_type_preference").choices,
        required=False,
        allow_blank=True,
    )
    total_experience_years = serializers.DecimalField(
        max_digits=4, decimal_places=1, min_value=0, max_value=50, required=False
    )
    current_salary_lpa = serializers.DecimalField(
        max_digits=6, decimal_places=2, min_value=0, required=False, allow_null=True
    )
    expected_salary_lpa = serializers.DecimalField(
        max_digits=6, decimal_places=2, min_value=0, required=False, allow_null=True
    )
    notice_period = serializers.ChoiceField(
        choices=JobSeekerProfile._meta.get_field("notice_period").choices,
        required=False,
    )
    preferred_roles = serializers.CharField(max_length=255, required=False, allow_blank=True)
    preferred_locations = serializers.CharField(max_length=255, required=False, allow_blank=True)
    linkedin_url = serializers.URLField(max_length=255, required=False, allow_blank=True)
    github_url = serializers.URLField(max_length=255, required=False, allow_blank=True)
    portfolio_url = serializers.URLField(max_length=255, required=False, allow_blank=True)
    is_open_to_work = serializers.BooleanField(required=False)
    skill_names = serializers.ListField(
        child=serializers.CharField(max_length=80),
        max_length=50,
        required=False,
    )

    def validate_first_name(self, value: str) -> str:
        return validate_person_name(sanitize_plain_text(value), "First name")

    def validate_last_name(self, value: str) -> str:
        return validate_person_name(sanitize_plain_text(value), "Last name")

    def validate_phone(self, value: str) -> str:
        return validate_indian_phone(value)

    def validate_headline(self, value: str) -> str:
        return sanitize_plain_text(value)[:100]

    def validate_summary(self, value: str) -> str:
        cleaned = sanitize_multiline_text(value)
        if cleaned and (len(cleaned) < 20 or len(cleaned) > 1000):
            raise serializers.ValidationError(
                "Summary must be between 20 and 1000 characters."
            )
        return cleaned

    def validate_current_city(self, value: str) -> str:
        return sanitize_plain_text(value)[:120]

    def validate_state(self, value: str) -> str:
        return sanitize_plain_text(value)[:100]

    def validate_location(self, value: str) -> str:
        return sanitize_plain_text(value)[:120]

    def validate_linkedin_url(self, value: str) -> str:
        return validate_linkedin_url(value)

    def validate_preferred_roles(self, value: str) -> str:
        return sanitize_plain_text(value)[:255]

    def validate_preferred_locations(self, value: str) -> str:
        return sanitize_plain_text(value)[:255]

    def validate_skill_names(self, value: list[str]) -> list[str]:
        return [sanitize_plain_text(s)[:80] for s in value if sanitize_plain_text(s)]
