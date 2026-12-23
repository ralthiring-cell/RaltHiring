"""Thin DRF API views for saved-search job alerts (/api/v1/alerts/*)."""

from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework import status as http_status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core.exceptions import NotFoundAppError, ValidationAppError
from core.permissions import IsJobSeeker
from core.responses import api_response
from jobs.alerts_serializers import (
    JobAlertCreateSerializer,
    JobAlertOutputSerializer,
    JobAlertPatchSerializer,
)
from jobs.models import JobAlert

MAX_ALERTS_PER_USER = 15


class JobAlertListCreateView(APIView):
    permission_classes = [IsJobSeeker]

    @extend_schema(tags=["Alerts"], responses={200: JobAlertOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        alerts = JobAlert.objects.filter(user=request.user).order_by("-created_at")
        return api_response(JobAlertOutputSerializer(alerts, many=True).data)

    @extend_schema(
        tags=["Alerts"],
        request=JobAlertCreateSerializer,
        responses={201: JobAlertOutputSerializer},
    )
    def post(self, request: Request) -> Response:
        if JobAlert.objects.filter(user=request.user).count() >= MAX_ALERTS_PER_USER:
            raise ValidationAppError(f"You can create at most {MAX_ALERTS_PER_USER} job alerts.")
        serializer = JobAlertCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        alert = JobAlert.objects.create(user=request.user, **serializer.validated_data)
        return api_response(
            JobAlertOutputSerializer(alert).data, status=http_status.HTTP_201_CREATED
        )


class JobAlertDetailView(APIView):
    permission_classes = [IsJobSeeker]

    @extend_schema(
        tags=["Alerts"],
        request=JobAlertPatchSerializer,
        responses={200: JobAlertOutputSerializer},
    )
    def patch(self, request: Request, alert_id: int) -> Response:
        alert = JobAlert.objects.filter(user=request.user, pk=alert_id).first()
        if alert is None:
            raise NotFoundAppError("Job alert not found.")
        serializer = JobAlertPatchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        for field, value in serializer.validated_data.items():
            setattr(alert, field, value)
        alert.save()
        return api_response(JobAlertOutputSerializer(alert).data)

    @extend_schema(tags=["Alerts"], summary="Soft delete job alert")
    def delete(self, request: Request, alert_id: int) -> Response:
        alert = JobAlert.objects.filter(user=request.user, pk=alert_id).first()
        if alert is None:
            raise NotFoundAppError("Job alert not found.")
        alert.delete()
        return api_response({"deleted": True})
