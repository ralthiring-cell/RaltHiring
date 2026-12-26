"""Public/authenticated Trust & Safety endpoints: file reports, appeals, and signed KYC downloads."""

from __future__ import annotations

import mimetypes

from django.core import signing
from django.http import FileResponse, HttpResponse
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status as http_status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core.exceptions import NotFoundAppError, ValidationAppError
from core.features import require_feature
from core.permissions import IsActiveUser
from core.responses import api_response
from core.validators import StrictSerializerMixin
from moderation.models import CompanyKYCDocument, ContentReport
from moderation.services import create_appeal, file_content_report


class ReportInputSerializer(StrictSerializerMixin, serializers.Serializer):
    target_type = serializers.ChoiceField(choices=ContentReport.TargetType.choices)
    target_id = serializers.IntegerField(min_value=1)
    reason = serializers.ChoiceField(choices=ContentReport.Reason.choices)
    details = serializers.CharField(max_length=1500, required=False, allow_blank=True, default="")


class AppealInputSerializer(StrictSerializerMixin, serializers.Serializer):
    message = serializers.CharField(min_length=5, max_length=1500)


class FileReportView(APIView):
    permission_classes = [IsActiveUser]

    @extend_schema(tags=["Moderation"], request=ReportInputSerializer)
    def post(self, request: Request) -> Response:
        require_feature("REPORTS")
        serializer = ReportInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        report = file_content_report(
            reporter=request.user,
            request=request._request,
            **serializer.validated_data,
        )
        return api_response(
            {
                "id": report.id,
                "target_type": report.target_type,
                "target_id": report.target_id,
                "status": report.status,
                "auto_hidden_triggered": report.auto_hidden_triggered,
            },
            status=http_status.HTTP_201_CREATED,
        )


class FileAppealView(APIView):
    permission_classes = [IsActiveUser]

    @extend_schema(tags=["Moderation"], request=AppealInputSerializer)
    def post(self, request: Request, report_id: int) -> Response:
        require_feature("REPORTS")
        serializer = AppealInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        appeal = create_appeal(
            appellant=request.user,
            report_id=report_id,
            message=serializer.validated_data["message"],
            request=request._request,
        )
        return api_response(
            {"id": appeal.id, "report_id": appeal.report_id, "status": appeal.status},
            status=http_status.HTTP_201_CREATED,
        )


class PrivateKYCDownloadView(APIView):
    """Serve private KYC document bytes via short-lived signed token (never public URL)."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(tags=["Moderation"], summary="Download private KYC document by signed token")
    def get(self, request: Request) -> HttpResponse:
        token = request.query_params.get("token", "")
        if not token:
            raise ValidationAppError("Missing download token.")
        signer = signing.TimestampSigner(salt="ralt.kyc.download.v1")
        try:
            payload = signer.unsign_object(token, max_age=300)
        except (signing.BadSignature, signing.SignatureExpired) as exc:
            raise ValidationAppError("Invalid or expired KYC download token.") from exc

        doc = CompanyKYCDocument.objects.filter(pk=payload.get("kyc_id")).first()
        if doc is None or not doc.file:
            raise NotFoundAppError("KYC document not found.")

        mime_type, _ = mimetypes.guess_type(doc.original_filename or "doc.pdf")
        resp = FileResponse(
            doc.file.open("rb"),
            content_type=mime_type or "application/octet-stream",
            as_attachment=True,
            filename=doc.original_filename or f"kyc-{doc.id}.pdf",
        )
        resp["X-Content-Type-Options"] = "nosniff"
        resp["Cache-Control"] = "no-store"
        return resp
