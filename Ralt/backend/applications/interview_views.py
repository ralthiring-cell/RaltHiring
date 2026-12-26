"""Candidate and Admin/Recruiter DRF views for Interview Scheduling and .ics invites."""

from __future__ import annotations

from django.http import HttpResponse
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status as http_status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from analytics.selectors import get_scoped_company_id
from applications.interview_services import (
    build_ics_invite,
    respond_to_interview,
    schedule_interview,
    update_interview,
)
from applications.models import Application, Interview
from core.exceptions import NotFoundAppError
from core.permissions import IsJobSeeker, IsRecruiterOrStaff
from core.responses import api_response
from core.validators import StrictSerializerMixin


class InterviewOutputSerializer(serializers.ModelSerializer):
    interview_type_label = serializers.CharField(source="get_interview_type_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    candidate_response_label = serializers.CharField(source="get_candidate_response_display", read_only=True)
    job_title = serializers.CharField(source="application.job.title", read_only=True)
    job_slug = serializers.CharField(source="application.job.slug", read_only=True)
    company_name = serializers.CharField(source="application.job.company.name", read_only=True)
    candidate_name = serializers.CharField(source="application.candidate.full_name", read_only=True)
    candidate_email = serializers.EmailField(source="application.candidate.email", read_only=True)
    scheduled_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Interview
        fields = [
            "id",
            "application_id",
            "job_title",
            "job_slug",
            "company_name",
            "candidate_name",
            "candidate_email",
            "round_title",
            "interview_type",
            "interview_type_label",
            "scheduled_at",
            "duration_minutes",
            "meeting_link",
            "location_address",
            "interviewer_names",
            "notes",
            "status",
            "status_label",
            "candidate_response",
            "candidate_response_label",
            "response_note",
            "scheduled_by_name",
            "created_at",
        ]
        read_only_fields = fields

    def get_scheduled_by_name(self, obj: Interview) -> str:
        return obj.scheduled_by.full_name if obj.scheduled_by else "Hiring Team"


class ScheduleInterviewInputSerializer(StrictSerializerMixin, serializers.Serializer):
    round_title = serializers.CharField(min_length=2, max_length=120)
    interview_type = serializers.ChoiceField(choices=Interview.InterviewType.choices)
    scheduled_at = serializers.DateTimeField()
    duration_minutes = serializers.IntegerField(min_value=15, max_value=240, default=45)
    meeting_link = serializers.URLField(max_length=400, required=False, allow_blank=True, default="")
    location_address = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    interviewer_names = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    notes = serializers.CharField(max_length=1000, required=False, allow_blank=True, default="")


class UpdateInterviewInputSerializer(StrictSerializerMixin, serializers.Serializer):
    round_title = serializers.CharField(min_length=2, max_length=120, required=False)
    interview_type = serializers.ChoiceField(choices=Interview.InterviewType.choices, required=False)
    scheduled_at = serializers.DateTimeField(required=False)
    duration_minutes = serializers.IntegerField(min_value=15, max_value=240, required=False)
    meeting_link = serializers.URLField(max_length=400, required=False, allow_blank=True)
    location_address = serializers.CharField(max_length=255, required=False, allow_blank=True)
    interviewer_names = serializers.CharField(max_length=200, required=False, allow_blank=True)
    notes = serializers.CharField(max_length=1000, required=False, allow_blank=True)
    status = serializers.ChoiceField(choices=Interview.Status.choices, required=False)


class InterviewRespondInputSerializer(StrictSerializerMixin, serializers.Serializer):
    response = serializers.ChoiceField(
        choices=[
            (Interview.CandidateResponse.ACCEPTED, "Accepted"),
            (Interview.CandidateResponse.DECLINED, "Declined"),
        ]
    )
    note = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


def _ics_response(interview: Interview) -> HttpResponse:
    payload = build_ics_invite(interview)
    resp = HttpResponse(payload, content_type="text/calendar; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="ralt-interview-{interview.id}.ics"'
    resp["X-Content-Type-Options"] = "nosniff"
    resp["Cache-Control"] = "no-store"
    return resp


def _scoped_interviews_qs(user):
    company_id = get_scoped_company_id(user)
    qs = Interview.objects.select_related(
        "application",
        "application__job",
        "application__job__company",
        "application__candidate",
        "scheduled_by",
    ).order_by("scheduled_at", "id")
    if company_id is not None:
        qs = qs.filter(application__job__company_id=company_id)
    return qs


class CandidateInterviewListView(APIView):
    permission_classes = [IsJobSeeker]

    @extend_schema(tags=["Applications"], responses={200: InterviewOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        qs = (
            Interview.objects.select_related(
                "application",
                "application__job",
                "application__job__company",
                "application__candidate",
                "scheduled_by",
            )
            .filter(application__candidate=request.user)
            .order_by("scheduled_at", "id")
        )
        return api_response(InterviewOutputSerializer(qs, many=True).data)


class CandidateInterviewRespondView(APIView):
    permission_classes = [IsJobSeeker]

    @extend_schema(
        tags=["Applications"],
        request=InterviewRespondInputSerializer,
        responses={200: InterviewOutputSerializer},
    )
    def post(self, request: Request, interview_id: int) -> Response:
        serializer = InterviewRespondInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        interview = respond_to_interview(
            candidate=request.user,
            interview_id=interview_id,
            response=serializer.validated_data["response"],
            note=serializer.validated_data.get("note", ""),
            request=request._request,
        )
        fresh = (
            Interview.objects.select_related(
                "application",
                "application__job",
                "application__job__company",
                "application__candidate",
                "scheduled_by",
            )
            .get(pk=interview.pk)
        )
        return api_response(InterviewOutputSerializer(fresh).data)


class CandidateInterviewICSView(APIView):
    permission_classes = [IsJobSeeker]

    @extend_schema(tags=["Applications"], summary="Download RFC 5545 .ics invite for candidate interview")
    def get(self, request: Request, interview_id: int) -> HttpResponse:
        interview = (
            Interview.objects.select_related(
                "application",
                "application__job",
                "application__job__company",
                "application__candidate",
            )
            .filter(pk=interview_id, application__candidate=request.user)
            .first()
        )
        if interview is None:
            raise NotFoundAppError("Interview not found.")
        return _ics_response(interview)


class AdminInterviewListView(APIView):
    permission_classes = [IsRecruiterOrStaff]

    @extend_schema(tags=["Admin"], responses={200: InterviewOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        qs = _scoped_interviews_qs(request.user)
        status_param = (request.query_params.get("status") or "").strip()
        if status_param in Interview.Status.values:
            qs = qs.filter(status=status_param)
        if str(request.query_params.get("upcoming", "")).lower() in {"1", "true"}:
            qs = qs.filter(
                scheduled_at__gte=timezone.now(),
                status__in=[Interview.Status.SCHEDULED, Interview.Status.RESCHEDULED],
            )
        return api_response(InterviewOutputSerializer(qs[:200], many=True).data)


class AdminApplicationScheduleInterviewView(APIView):
    permission_classes = [IsRecruiterOrStaff]

    @extend_schema(
        tags=["Admin"],
        request=ScheduleInterviewInputSerializer,
        responses={201: InterviewOutputSerializer},
    )
    def post(self, request: Request, application_id: int) -> Response:
        company_id = get_scoped_company_id(request.user)
        qs = Application.objects.select_related("job", "job__company", "candidate")
        if company_id is not None:
            qs = qs.filter(job__company_id=company_id)
        app = qs.filter(pk=application_id).first()
        if app is None:
            raise NotFoundAppError("Application not found.")

        serializer = ScheduleInterviewInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        interview = schedule_interview(
            actor=request.user,
            application=app,
            request=request._request,
            **serializer.validated_data,
        )
        fresh = _scoped_interviews_qs(request.user).get(pk=interview.pk)
        return api_response(InterviewOutputSerializer(fresh).data, status=http_status.HTTP_201_CREATED)


class AdminInterviewDetailView(APIView):
    permission_classes = [IsRecruiterOrStaff]

    @extend_schema(
        tags=["Admin"],
        request=UpdateInterviewInputSerializer,
        responses={200: InterviewOutputSerializer},
    )
    def patch(self, request: Request, interview_id: int) -> Response:
        interview = _scoped_interviews_qs(request.user).filter(pk=interview_id).first()
        if interview is None:
            raise NotFoundAppError("Interview not found.")
        serializer = UpdateInterviewInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        update_interview(
            actor=request.user,
            interview=interview,
            data=serializer.validated_data,
            request=request._request,
        )
        fresh = _scoped_interviews_qs(request.user).get(pk=interview.pk)
        return api_response(InterviewOutputSerializer(fresh).data)


class AdminInterviewICSView(APIView):
    permission_classes = [IsRecruiterOrStaff]

    @extend_schema(tags=["Admin"], summary="Download RFC 5545 .ics invite for recruiter interview")
    def get(self, request: Request, interview_id: int) -> HttpResponse:
        interview = _scoped_interviews_qs(request.user).filter(pk=interview_id).first()
        if interview is None:
            raise NotFoundAppError("Interview not found.")
        return _ics_response(interview)
