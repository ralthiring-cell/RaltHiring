"""Strict input and output serializers for job seeker profiles, resumes, and CV sections."""

from __future__ import annotations

from rest_framework import serializers

from core.validators import (
    StrictSerializerMixin,
    normalize_whitespace,
    validate_linkedin_url,
    validate_safe_url,
)
from profiles.assessment_models import VerifiedSkillBadge
from profiles.assessment_serializers import VerifiedSkillBadgeSerializer
from profiles.models import (
    CandidateSkill,
    Education,
    JobSeekerProfile,
    Resume,
    WorkExperience,
)


class ResumeOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = Resume
        fields = [
            "id",
            "title",
            "original_filename",
            "mime_type",
            "file_size_bytes",
            "is_default",
            "virus_scan_status",
            "parse_status",
            "parsed_data",
            "created_at",
        ]
        read_only_fields = fields


class CandidateSkillOutputSerializer(serializers.ModelSerializer):
    skill_id = serializers.IntegerField(source="skill.id", read_only=True)
    skill_name = serializers.CharField(source="skill.name", read_only=True)
    skill_slug = serializers.CharField(source="skill.slug", read_only=True)

    class Meta:
        model = CandidateSkill
        fields = ["id", "skill_id", "skill_name", "skill_slug", "proficiency", "years_used"]
        read_only_fields = fields


class EducationOutputSerializer(serializers.ModelSerializer):
    education_level_id = serializers.IntegerField(source="education_level.id", read_only=True)
    education_level_name = serializers.CharField(source="education_level.name", read_only=True)

    class Meta:
        model = Education
        fields = [
            "id",
            "education_level_id",
            "education_level_name",
            "institution",
            "field_of_study",
            "start_year",
            "end_year",
            "grade",
            "is_current",
        ]
        read_only_fields = fields


class WorkExperienceOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = WorkExperience
        fields = [
            "id",
            "company_name",
            "job_title",
            "location_text",
            "start_date",
            "end_date",
            "is_current",
            "description",
        ]
        read_only_fields = fields


class JobSeekerProfileOutputSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="user.full_name", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
    phone = serializers.CharField(source="user.phone", read_only=True)
    location = serializers.SerializerMethodField()
    photo_url = serializers.SerializerMethodField()
    skills = CandidateSkillOutputSerializer(source="skill_entries", many=True, read_only=True)
    education = EducationOutputSerializer(source="education_entries", many=True, read_only=True)
    experience = WorkExperienceOutputSerializer(source="experience_entries", many=True, read_only=True)
    resumes = ResumeOutputSerializer(many=True, read_only=True)
    verified_badges = serializers.SerializerMethodField()

    class Meta:
        model = JobSeekerProfile
        fields = [
            "id",
            "full_name",
            "email",
            "phone",
            "headline",
            "summary",
            "location",
            "total_experience_years",
            "current_ctc_lpa",
            "expected_ctc_lpa",
            "notice_period",
            "is_open_to_work",
            "linkedin_url",
            "github_url",
            "portfolio_url",
            "photo_url",
            "profile_completion_pct",
            "skills",
            "education",
            "experience",
            "resumes",
            "verified_badges",
            "it_skills",
            "projects",
            "accomplishments",
            "career_profile",
            "personal_details",
            "languages",
            "diversity_info",
            "updated_at",
        ]
        read_only_fields = fields

    def get_location(self, obj: JobSeekerProfile) -> dict | None:
        if obj.location is None:
            return None
        return {"id": obj.location.id, "city": obj.location.city, "state": obj.location.state, "slug": obj.location.slug}

    def get_photo_url(self, obj: JobSeekerProfile) -> str | None:
        return obj.photo.url if obj.photo else None

    def get_verified_badges(self, obj: JobSeekerProfile) -> list[dict]:
        badges = (
            VerifiedSkillBadge.objects.select_related("skill", "assessment")
            .filter(user_id=obj.user_id)
            .order_by("-earned_at")
        )
        return VerifiedSkillBadgeSerializer(badges, many=True).data


class ProfileUpdateInputSerializer(StrictSerializerMixin, serializers.Serializer):
    headline = serializers.CharField(max_length=160, required=False, allow_blank=True)
    summary = serializers.CharField(max_length=3000, required=False, allow_blank=True)
    location_id = serializers.IntegerField(required=False, allow_null=True)
    total_experience_years = serializers.DecimalField(
        max_digits=4, decimal_places=1, min_value=0, max_value=60, required=False
    )
    current_ctc_lpa = serializers.DecimalField(
        max_digits=7, decimal_places=2, min_value=0, required=False, allow_null=True
    )
    expected_ctc_lpa = serializers.DecimalField(
        max_digits=7, decimal_places=2, min_value=0, required=False, allow_null=True
    )
    notice_period = serializers.ChoiceField(
        choices=JobSeekerProfile.NoticePeriod.choices, required=False
    )
    is_open_to_work = serializers.BooleanField(required=False)
    linkedin_url = serializers.CharField(max_length=300, required=False, allow_blank=True)
    github_url = serializers.CharField(max_length=300, required=False, allow_blank=True)
    portfolio_url = serializers.CharField(max_length=300, required=False, allow_blank=True)
    it_skills = serializers.ListField(child=serializers.DictField(), required=False, max_length=50)
    projects = serializers.ListField(child=serializers.DictField(), required=False, max_length=30)
    accomplishments = serializers.DictField(required=False)
    career_profile = serializers.DictField(required=False)
    personal_details = serializers.DictField(required=False)
    languages = serializers.ListField(child=serializers.DictField(), required=False, max_length=20)
    diversity_info = serializers.DictField(required=False)

    def validate_headline(self, value: str) -> str:
        return normalize_whitespace(value)

    def validate_linkedin_url(self, value: str) -> str:
        return validate_linkedin_url(value)

    def validate_github_url(self, value: str) -> str:
        return validate_safe_url(value)

    def validate_portfolio_url(self, value: str) -> str:
        return validate_safe_url(value)


class PhotoUploadInputSerializer(StrictSerializerMixin, serializers.Serializer):
    photo = serializers.FileField()


class ResumeUploadInputSerializer(StrictSerializerMixin, serializers.Serializer):
    title = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    file = serializers.FileField()
    is_default = serializers.BooleanField(required=False, default=False)


class CandidateSkillInputSerializer(StrictSerializerMixin, serializers.Serializer):
    skill_id = serializers.IntegerField(min_value=1)
    proficiency = serializers.ChoiceField(
        choices=CandidateSkill.Proficiency.choices,
        default=CandidateSkill.Proficiency.INTERMEDIATE,
    )
    years_used = serializers.DecimalField(
        max_digits=4, decimal_places=1, min_value=0, max_value=50, default=0
    )


class EducationInputSerializer(StrictSerializerMixin, serializers.Serializer):
    education_level_id = serializers.IntegerField(min_value=1)
    institution = serializers.CharField(max_length=180)
    field_of_study = serializers.CharField(max_length=140, required=False, allow_blank=True, default="")
    start_year = serializers.IntegerField(min_value=1950, max_value=2035)
    end_year = serializers.IntegerField(min_value=1950, max_value=2040, required=False, allow_null=True)
    grade = serializers.CharField(max_length=40, required=False, allow_blank=True, default="")
    is_current = serializers.BooleanField(required=False, default=False)

    def validate_institution(self, value: str) -> str:
        return normalize_whitespace(value)

    def validate(self, attrs: dict) -> dict:
        if attrs.get("end_year") is not None and attrs["end_year"] < attrs["start_year"]:
            raise serializers.ValidationError({"end_year": "End year must be >= start year."})
        return attrs


class EducationPatchSerializer(StrictSerializerMixin, serializers.Serializer):
    education_level_id = serializers.IntegerField(min_value=1, required=False)
    institution = serializers.CharField(max_length=180, required=False)
    field_of_study = serializers.CharField(max_length=140, required=False, allow_blank=True)
    start_year = serializers.IntegerField(min_value=1950, max_value=2035, required=False)
    end_year = serializers.IntegerField(min_value=1950, max_value=2040, required=False, allow_null=True)
    grade = serializers.CharField(max_length=40, required=False, allow_blank=True)
    is_current = serializers.BooleanField(required=False)


class WorkExperienceInputSerializer(StrictSerializerMixin, serializers.Serializer):
    company_name = serializers.CharField(max_length=160)
    job_title = serializers.CharField(max_length=140)
    location_text = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    start_date = serializers.DateField()
    end_date = serializers.DateField(required=False, allow_null=True)
    is_current = serializers.BooleanField(required=False, default=False)
    description = serializers.CharField(max_length=2500, required=False, allow_blank=True, default="")

    def validate(self, attrs: dict) -> dict:
        if attrs.get("end_date") is not None and attrs["end_date"] < attrs["start_date"]:
            raise serializers.ValidationError({"end_date": "End date must be >= start date."})
        return attrs


class WorkExperiencePatchSerializer(StrictSerializerMixin, serializers.Serializer):
    company_name = serializers.CharField(max_length=160, required=False)
    job_title = serializers.CharField(max_length=140, required=False)
    location_text = serializers.CharField(max_length=120, required=False, allow_blank=True)
    start_date = serializers.DateField(required=False)
    end_date = serializers.DateField(required=False, allow_null=True)
    is_current = serializers.BooleanField(required=False)
    description = serializers.CharField(max_length=2500, required=False, allow_blank=True)
