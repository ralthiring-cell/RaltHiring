"""DRF views for Skill Assessments and Verified Badges."""

from __future__ import annotations

from datetime import timedelta

from django.db.models import Count
from drf_spectacular.utils import extend_schema
from rest_framework import status as http_status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core.permissions import IsActiveUser, IsJobSeeker
from core.responses import api_response
from profiles.assessment_models import (
    AssessmentAttempt,
    SkillAssessment,
    VerifiedSkillBadge,
)
from profiles.assessment_serializers import (
    AssessmentAttemptOutputSerializer,
    AssessmentSubmitInputSerializer,
    SkillAssessmentOutputSerializer,
    VerifiedSkillBadgeSerializer,
)
from profiles.assessment_services import (
    start_assessment_attempt,
    submit_assessment_attempt,
)


class AssessmentListView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(tags=["Assessments"], responses={200: SkillAssessmentOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        qs = (
            SkillAssessment.objects.select_related("skill")
            .filter(is_active=True)
            .annotate(question_count=Count("questions"))
            .order_by("title")
        )
        badges_by_skill: dict[int, VerifiedSkillBadge] = {}
        if request.user and request.user.is_authenticated:
            badges_by_skill = {
                b.skill_id: b
                for b in VerifiedSkillBadge.objects.filter(user=request.user)
            }
        return api_response(
            SkillAssessmentOutputSerializer(
                qs, many=True, context={"badges_by_skill": badges_by_skill}
            ).data
        )


class MyBadgesView(APIView):
    permission_classes = [IsActiveUser]

    @extend_schema(tags=["Assessments"], responses={200: VerifiedSkillBadgeSerializer(many=True)})
    def get(self, request: Request) -> Response:
        badges = (
            VerifiedSkillBadge.objects.select_related("skill", "assessment")
            .filter(user=request.user)
            .order_by("-earned_at")
        )
        return api_response(VerifiedSkillBadgeSerializer(badges, many=True).data)


class MyAttemptsView(APIView):
    permission_classes = [IsJobSeeker]

    @extend_schema(tags=["Assessments"], responses={200: AssessmentAttemptOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        attempts = (
            AssessmentAttempt.objects.select_related("assessment", "assessment__skill")
            .filter(user=request.user)
            .order_by("-started_at")[:30]
        )
        return api_response(AssessmentAttemptOutputSerializer(attempts, many=True).data)


class AssessmentStartView(APIView):
    permission_classes = [IsJobSeeker]

    @extend_schema(tags=["Assessments"], summary="Start a timed skill assessment attempt")
    def post(self, request: Request, slug: str) -> Response:
        attempt, questions = start_assessment_attempt(
            user=request.user, slug=slug, request=request._request
        )
        expires_at = attempt.started_at + timedelta(minutes=int(attempt.assessment.duration_minutes))
        return api_response(
            {
                "attempt_id": attempt.id,
                "assessment": {
                    "slug": attempt.assessment.slug,
                    "title": attempt.assessment.title,
                    "skill_name": attempt.assessment.skill.name,
                    "duration_minutes": attempt.assessment.duration_minutes,
                    "pass_percentage": attempt.assessment.pass_percentage,
                },
                "started_at": attempt.started_at.isoformat(),
                "expires_at": expires_at.isoformat(),
                "questions": questions,
            },
            status=http_status.HTTP_201_CREATED,
        )


class AssessmentSubmitView(APIView):
    permission_classes = [IsJobSeeker]

    @extend_schema(tags=["Assessments"], request=AssessmentSubmitInputSerializer)
    def post(self, request: Request, attempt_id: int) -> Response:
        serializer = AssessmentSubmitInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = submit_assessment_attempt(
            user=request.user,
            attempt_id=attempt_id,
            answers=serializer.validated_data["answers"],
            request=request._request,
        )
        return api_response(result)
