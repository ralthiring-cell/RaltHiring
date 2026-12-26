"""Serializers for Skill Assessments and Verified Skill Badges."""

from __future__ import annotations

from rest_framework import serializers

from core.validators import StrictSerializerMixin
from profiles.assessment_models import (
    AssessmentAttempt,
    SkillAssessment,
    VerifiedSkillBadge,
)


class VerifiedSkillBadgeSerializer(serializers.ModelSerializer):
    skill_id = serializers.IntegerField(source="skill.id", read_only=True)
    skill_name = serializers.CharField(source="skill.name", read_only=True)
    skill_slug = serializers.CharField(source="skill.slug", read_only=True)
    assessment_title = serializers.SerializerMethodField()

    class Meta:
        model = VerifiedSkillBadge
        fields = [
            "id",
            "skill_id",
            "skill_name",
            "skill_slug",
            "assessment_title",
            "best_score_pct",
            "earned_at",
        ]
        read_only_fields = fields

    def get_assessment_title(self, obj: VerifiedSkillBadge) -> str:
        return obj.assessment.title if obj.assessment else f"{obj.skill.name} Assessment"


class SkillAssessmentOutputSerializer(serializers.ModelSerializer):
    skill_id = serializers.IntegerField(source="skill.id", read_only=True)
    skill_name = serializers.CharField(source="skill.name", read_only=True)
    skill_slug = serializers.CharField(source="skill.slug", read_only=True)
    question_count = serializers.SerializerMethodField()
    difficulty_label = serializers.CharField(source="get_difficulty_display", read_only=True)
    user_badge = serializers.SerializerMethodField()

    class Meta:
        model = SkillAssessment
        fields = [
            "id",
            "slug",
            "title",
            "description",
            "skill_id",
            "skill_name",
            "skill_slug",
            "difficulty",
            "difficulty_label",
            "duration_minutes",
            "pass_percentage",
            "question_count",
            "user_badge",
        ]
        read_only_fields = fields

    def get_question_count(self, obj: SkillAssessment) -> int:
        return getattr(obj, "question_count", None) or obj.questions.count()

    def get_user_badge(self, obj: SkillAssessment) -> dict | None:
        badges_by_skill = self.context.get("badges_by_skill") or {}
        badge = badges_by_skill.get(obj.skill_id)
        if not badge:
            return None
        return {
            "best_score_pct": badge.best_score_pct,
            "earned_at": badge.earned_at.isoformat(),
        }


class AssessmentAttemptOutputSerializer(serializers.ModelSerializer):
    assessment_slug = serializers.CharField(source="assessment.slug", read_only=True)
    assessment_title = serializers.CharField(source="assessment.title", read_only=True)
    skill_name = serializers.CharField(source="assessment.skill.name", read_only=True)

    class Meta:
        model = AssessmentAttempt
        fields = [
            "id",
            "assessment_slug",
            "assessment_title",
            "skill_name",
            "status",
            "score_pct",
            "correct_count",
            "total_questions",
            "passed",
            "badge_awarded",
            "started_at",
            "submitted_at",
        ]
        read_only_fields = fields


class AssessmentSubmitInputSerializer(StrictSerializerMixin, serializers.Serializer):
    answers = serializers.DictField(
        child=serializers.IntegerField(min_value=0, max_value=5),
        allow_empty=True,
    )
