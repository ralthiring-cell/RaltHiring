"""DPDP Act 2023 privacy API endpoints: consent, data export ZIP, account deletion lifecycle."""

from __future__ import annotations

from django.http import HttpResponse
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status as http_status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core.exceptions import NotFoundAppError
from core.features import require_feature
from core.permissions import IsActiveUser
from core.privacy_models import AccountDeletionRequest, DataExportRequest
from core.privacy_services import (
    build_export_zip_bytes,
    cancel_account_deletion,
    record_consent,
    request_account_deletion,
)
from core.privacy_tasks import generate_data_export_task
from core.responses import api_response
from core.validators import StrictSerializerMixin


class ConsentInputSerializer(StrictSerializerMixin, serializers.Serializer):
    consent_type = serializers.ChoiceField(
        choices=["cookies", "marketing", "dpdp_notice", "resume_visibility"]
    )
    granted = serializers.BooleanField()
    policy_version = serializers.CharField(max_length=20, required=False, default="2026-01")
    preferences = serializers.DictField(required=False, default=dict)
    anonymous_id = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")


class DeletionRequestInputSerializer(StrictSerializerMixin, serializers.Serializer):
    reason = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class ConsentCreateView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(tags=["Privacy"], request=ConsentInputSerializer)
    def post(self, request: Request) -> Response:
        require_feature("DPDP_PRIVACY")
        serializer = ConsentInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        entry = record_consent(
            user=request.user if request.user.is_authenticated else None,
            request=request._request,
            **serializer.validated_data,
        )
        return api_response(
            {
                "id": entry.id,
                "consent_type": entry.consent_type,
                "granted": entry.granted,
                "policy_version": entry.policy_version,
                "created_at": entry.created_at.isoformat(),
            },
            status=http_status.HTTP_201_CREATED,
        )


class DataExportView(APIView):
    permission_classes = [IsActiveUser]

    @extend_schema(tags=["Privacy"], summary="List my DPDP data export requests")
    def get(self, request: Request) -> Response:
        require_feature("DPDP_PRIVACY")
        items = [
            {
                "id": r.id,
                "status": r.status,
                "completed_at": r.completed_at.isoformat() if r.completed_at else None,
                "expires_at": r.expires_at.isoformat() if r.expires_at else None,
                "created_at": r.created_at.isoformat(),
            }
            for r in DataExportRequest.objects.filter(user=request.user)[:10]
        ]
        return api_response(items)

    @extend_schema(tags=["Privacy"], summary="Request async ZIP/JSON export of my personal data")
    def post(self, request: Request) -> Response:
        require_feature("DPDP_PRIVACY")
        export_req = DataExportRequest.objects.create(user=request.user)
        generate_data_export_task.delay(export_req.id)
        export_req.refresh_from_db()
        return api_response(
            {
                "id": export_req.id,
                "status": export_req.status,
                "completed_at": export_req.completed_at.isoformat() if export_req.completed_at else None,
                "expires_at": export_req.expires_at.isoformat() if export_req.expires_at else None,
            },
            status=http_status.HTTP_202_ACCEPTED,
        )


class DataExportDownloadView(APIView):
    permission_classes = [IsActiveUser]

    @extend_schema(tags=["Privacy"], summary="Download ready DPDP data export ZIP")
    def get(self, request: Request, export_id: int) -> HttpResponse:
        require_feature("DPDP_PRIVACY")
        export_req = DataExportRequest.objects.filter(
            pk=export_id, user=request.user, status=DataExportRequest.Status.READY
        ).first()
        if export_req is None:
            raise NotFoundAppError("Ready data export not found.")
        payload = build_export_zip_bytes(export_req)
        resp = HttpResponse(payload, content_type="application/zip")
        resp["Content-Disposition"] = f'attachment; filename="ralt-my-data-{export_req.id}.zip"'
        resp["X-Content-Type-Options"] = "nosniff"
        resp["Cache-Control"] = "no-store"
        return resp


class AccountDeletionView(APIView):
    permission_classes = [IsActiveUser]

    @extend_schema(tags=["Privacy"], summary="Get current account deletion status")
    def get(self, request: Request) -> Response:
        require_feature("DPDP_PRIVACY")
        pending = AccountDeletionRequest.objects.filter(
            user=request.user, status=AccountDeletionRequest.Status.PENDING
        ).first()
        if not pending:
            return api_response({"pending": False})
        return api_response(
            {
                "pending": True,
                "id": pending.id,
                "status": pending.status,
                "reason": pending.reason,
                "scheduled_for": pending.scheduled_for.isoformat(),
            }
        )

    @extend_schema(tags=["Privacy"], request=DeletionRequestInputSerializer)
    def post(self, request: Request) -> Response:
        require_feature("DPDP_PRIVACY")
        serializer = DeletionRequestInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        dreq = request_account_deletion(
            user=request.user,
            reason=serializer.validated_data.get("reason", ""),
            request=request._request,
        )
        return api_response(
            {
                "id": dreq.id,
                "status": dreq.status,
                "scheduled_for": dreq.scheduled_for.isoformat(),
            },
            status=http_status.HTTP_201_CREATED,
        )

    @extend_schema(tags=["Privacy"], summary="Cancel pending account deletion within grace period")
    def delete(self, request: Request) -> Response:
        require_feature("DPDP_PRIVACY")
        dreq = cancel_account_deletion(user=request.user, request=request._request)
        return api_response({"id": dreq.id, "status": dreq.status})
