"""Strict input and output serializers for job seeker applications."""

from __future__ import annotations

from rest_framework import serializers

from applications.models import Application, ApplicationStatusHistory, ScreeningAnswer
from core.validators import StrictSerializerMixin


class ScreeningAnswerInputSerializer(StrictSerializerMixin, serializers.Serializer):
    question_id = serializers.IntegerField(min_value=1)
    answer_text = serializers.CharField(max_length=2000, allow_blank=False)


class ApplyInputSerializer(StrictSerializerMixin, serializers.Serializer):
    job_slug = serializers.SlugField(max_length=210)
    resume_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    cover_letter = serializers.CharField(max_length=4000, required=False, allow_blank=True, default="")
    expected_ctc_lpa = serializers.DecimalField(
        max_digits=7, decimal_places=2, min_value=0, required=False, allow_null=True
    )
    screening_answers = ScreeningAnswerInputSerializer(many=True, required=False, default=list)


class WithdrawInputSerializer(StrictSerializerMixin, serializers.Serializer):
    reason = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")


class StatusHistoryOutputSerializer(serializers.ModelSerializer):
    changed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = ApplicationStatusHistory
        fields = ["id", "from_status", "to_status", "changed_by_name", "note", "created_at"]
        read_only_fields = fields

    def get_changed_by_name(self, obj: ApplicationStatusHistory) -> str:
        return obj.changed_by.full_name if obj.changed_by else "System"


class ScreeningAnswerOutputSerializer(serializers.ModelSerializer):
    question_text = serializers.CharField(source="question.question_text", read_only=True)

    class Meta:
        model = ScreeningAnswer
        fields = ["id", "question_id", "question_text", "answer_text"]
        read_only_fields = fields


class ApplicationListOutputSerializer(serializers.ModelSerializer):
    job = serializers.SerializerMethodField()
    resume_title = serializers.CharField(source="resume.title", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Application
        fields = [
            "id",
            "job",
            "resume_id",
            "resume_title",
            "status",
            "status_label",
            "expected_ctc_lpa",
            "status_updated_at",
            "withdrawn_at",
            "created_at",
        ]
        read_only_fields = fields

    def get_job(self, obj: Application) -> dict:
        return {
            "id": obj.job.id,
            "slug": obj.job.slug,
            "title": obj.job.title,
            "company_name": obj.job.company.name,
            "company_slug": obj.job.company.slug,
            "company_verified": obj.job.company.is_verified,
            "location": obj.job.location.city,
            "work_mode": obj.job.work_mode,
            "salary_display": obj.job.salary_display,
        }


class ApplicationDetailOutputSerializer(ApplicationListOutputSerializer):
    status_history = StatusHistoryOutputSerializer(many=True, read_only=True)
    screening_answers = ScreeningAnswerOutputSerializer(many=True, read_only=True)

    class Meta(ApplicationListOutputSerializer.Meta):
        fields = [
            *ApplicationListOutputSerializer.Meta.fields,
            "cover_letter",
            "notice_period_snapshot",
            "withdrawal_reason",
            "status_history",
            "screening_answers",
        ]
        read_only_fields = fields
