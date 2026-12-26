"""Email preference, signed unsubscribe, and idempotent bounce/complaint webhook views."""

from __future__ import annotations

from django.core import signing
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status as http_status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core.exceptions import ForbiddenAppError, ValidationAppError
from core.features import require_feature
from core.permissions import IsActiveUser
from core.responses import api_response
from core.validators import StrictSerializerMixin
from notifications.email_service import verify_email_webhook_signature, verify_unsubscribe_token
from notifications.models import EmailPreference, EmailWebhookEvent


class EmailPreferenceSerializer(StrictSerializerMixin, serializers.Serializer):
    job_alerts_enabled = serializers.BooleanField(required=False)
    marketing_enabled = serializers.BooleanField(required=False)
    application_updates_enabled = serializers.BooleanField(required=False)


class EmailPreferenceView(APIView):
    permission_classes = [IsActiveUser]

    @extend_schema(tags=["Notifications"], summary="Get email communication preferences")
    def get(self, request: Request) -> Response:
        pref, _ = EmailPreference.objects.get_or_create(
            email=request.user.email.lower(),
            defaults={"user": request.user},
        )
        return api_response(
            {
                "email": pref.email,
                "job_alerts_enabled": pref.job_alerts_enabled,
                "marketing_enabled": pref.marketing_enabled,
                "application_updates_enabled": pref.application_updates_enabled,
                "suppressed": pref.suppressed,
                "suppression_reason": pref.suppression_reason,
            }
        )

    @extend_schema(tags=["Notifications"], request=EmailPreferenceSerializer)
    def patch(self, request: Request) -> Response:
        serializer = EmailPreferenceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        pref, _ = EmailPreference.objects.get_or_create(
            email=request.user.email.lower(),
            defaults={"user": request.user},
        )
        for field, value in serializer.validated_data.items():
            setattr(pref, field, value)
        pref.save()
        return api_response(
            {
                "job_alerts_enabled": pref.job_alerts_enabled,
                "marketing_enabled": pref.marketing_enabled,
                "application_updates_enabled": pref.application_updates_enabled,
                "suppressed": pref.suppressed,
            }
        )


class UnsubscribeView(APIView):
    """One-click RFC 8058 unsubscribe backed by signed expiring token."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(tags=["Notifications"], summary="Unsubscribe via signed email token")
    def get(self, request: Request) -> Response:
        return self._process(request.query_params.get("token", ""))

    @extend_schema(tags=["Notifications"], summary="One-click POST unsubscribe")
    def post(self, request: Request) -> Response:
        token = request.data.get("token") or request.query_params.get("token", "")
        return self._process(token)

    def _process(self, token: str) -> Response:
        if not token:
            raise ValidationAppError("Missing unsubscribe token.")
        try:
            payload = verify_unsubscribe_token(token)
        except (signing.BadSignature, signing.SignatureExpired) as exc:
            raise ValidationAppError("Invalid or expired unsubscribe token.") from exc

        email = payload.get("email", "").strip().lower()
        category = payload.get("category", "all")
        pref, _ = EmailPreference.objects.get_or_create(email=email)
        if category == "job_alerts":
            pref.job_alerts_enabled = False
        elif category == "marketing":
            pref.marketing_enabled = False
        else:
            pref.job_alerts_enabled = False
            pref.marketing_enabled = False
        pref.unsubscribed_at = timezone.now()
        pref.save()
        return api_response({"email": email, "unsubscribed": True, "category": category})


class EmailBounceWebhookView(APIView):
    """HMAC-verified, idempotent webhook for email provider bounce/complaint events."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []

    @extend_schema(tags=["Notifications"], summary="Handle provider bounce/complaint webhook")
    def post(self, request: Request) -> Response:
        require_feature("EMAIL_V2")
        sig = request.headers.get("X-Email-Signature", "")
        if not verify_email_webhook_signature(request.body, sig):
            raise ForbiddenAppError("Invalid webhook signature.", code="INVALID_SIGNATURE")

        event_id = str(request.data.get("event_id") or "").strip()[:120]
        event_type = str(request.data.get("event_type") or "").strip().lower()[:40]
        recipient = str(request.data.get("email") or "").strip().lower()[:254]
        provider = str(request.data.get("provider") or "generic").strip().lower()[:40]

        if not event_id or not event_type or not recipient:
            raise ValidationAppError("event_id, event_type, and email are required.")

        _, created = EmailWebhookEvent.objects.get_or_create(
            event_id=event_id,
            defaults={
                "provider": provider,
                "event_type": event_type,
                "recipient_email": recipient,
                "payload": dict(request.data) if isinstance(request.data, dict) else {},
            },
        )
        if not created:
            return api_response({"status": "duplicate_ignored", "event_id": event_id})

        if event_type in {"bounce", "hard_bounce", "complaint", "spam"}:
            pref, _ = EmailPreference.objects.get_or_create(email=recipient)
            pref.suppressed = True
            pref.suppression_reason = event_type
            pref.save(update_fields=["suppressed", "suppression_reason", "updated_at"])

        return api_response({"status": "processed", "event_id": event_id}, status=http_status.HTTP_200_OK)
