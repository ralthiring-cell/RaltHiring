"""Serializers with strict validation for job applications and status updates."""
from rest_framework import serializers

from core.choices import ApplicationStatus
from core.sanitization import sanitize_multiline_text, sanitize_plain_text
from core.validators import validate_resume_file
from jobs.serializers import JobListSerializer

from .models import Application, ApplicationStatusHistory


class ApplicationStatusHistorySerializer(serializers.ModelSerializer):
    changed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = ApplicationStatusHistory
        fields = ("id", "from_status", "to_status", "changed_by_name", "note", "changed_at")

    def get_changed_by_name(self, obj: ApplicationStatusHistory) -> str:
        return obj.changed_by.full_name if obj.changed_by else "System"


class ApplicationCreateSerializer(serializers.Serializer):
    job = serializers.IntegerField(required=False)
    resume_id = serializers.IntegerField(required=False, allow_null=True)
    resume_file = serializers.FileField(required=False, allow_null=True)
    cover_note = serializers.CharField(
        max_length=4000, required=False, allow_blank=True, default=""
    )
    current_location = serializers.CharField(
        max_length=120, required=False, allow_blank=True, default=""
    )
    notice_period = serializers.CharField(
        max_length=30, required=False, allow_blank=True, default=""
    )
    expected_salary_lpa = serializers.DecimalField(
        max_digits=6, decimal_places=2, min_value=0, required=False, allow_null=True
    )

    def validate_cover_note(self, value: str) -> str:
        return sanitize_multiline_text(value)[:4000]

    def validate_current_location(self, value: str) -> str:
        return sanitize_plain_text(value)[:120]

    def validate_notice_period(self, value: str) -> str:
        return sanitize_plain_text(value)[:30]

    def validate_resume_file(self, value):
        if value is not None:
            return validate_resume_file(value)
        return value

    def validate(self, attrs: dict) -> dict:
        if attrs.get("resume_id") and attrs.get("resume_file"):
            raise serializers.ValidationError(
                "Provide either resume_id or resume_file, not both."
            )
        return attrs


class ApplicationStatusUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=[
            (ApplicationStatus.VIEWED, "Viewed"),
            (ApplicationStatus.SHORTLISTED, "Shortlisted"),
            (ApplicationStatus.INTERVIEW, "Interview"),
            (ApplicationStatus.REJECTED, "Rejected"),
            (ApplicationStatus.HIRED, "Hired"),
        ]
    )
    note = serializers.CharField(max_length=1000, required=False, allow_blank=True, default="")
    employer_notes = serializers.CharField(max_length=4000, required=False, allow_blank=True)

    def validate_note(self, value: str) -> str:
        return sanitize_multiline_text(value)[:1000]

    def validate_employer_notes(self, value: str) -> str:
        return sanitize_multiline_text(value)[:4000]


class ApplicantSummarySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    email = serializers.EmailField()
    full_name = serializers.CharField()
    phone = serializers.CharField()
    headline = serializers.CharField(source="seeker_profile.headline", default="")
    location = serializers.CharField(source="seeker_profile.location", default="")
    total_experience_years = serializers.DecimalField(
        source="seeker_profile.total_experience_years",
        max_digits=4,
        decimal_places=1,
        default=0,
    )
    skills = serializers.SerializerMethodField()

    def get_skills(self, obj) -> list[str]:
        profile = getattr(obj, "seeker_profile", None)
        if profile is None:
            return []
        return list(profile.skills.values_list("name", flat=True))


class ApplicationSerializer(serializers.ModelSerializer):
    job = JobListSerializer(read_only=True)
    applicant = ApplicantSummarySerializer(read_only=True)
    resume_filename = serializers.CharField(
        source="resume.original_filename", read_only=True, default=""
    )
    resume_download_url = serializers.SerializerMethodField()
    status_history = ApplicationStatusHistorySerializer(many=True, read_only=True)

    class Meta:
        model = Application
        fields = (
            "id",
            "job",
            "applicant",
            "resume",
            "resume_filename",
            "resume_download_url",
            "cover_note",
            "current_location",
            "notice_period",
            "expected_salary_lpa",
            "status",
            "employer_notes",
            "applied_at",
            "updated_at",
            "status_history",
        )

    def get_resume_download_url(self, obj: Application) -> str:
        if obj.resume_id:
            return f"/api/v1/applications/{obj.id}/resume/download/"
        return ""
