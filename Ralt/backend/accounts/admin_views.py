"""Admin views for listing users and blocking/unblocking accounts."""

from __future__ import annotations

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User, UserSession
from core.exceptions import ForbiddenAppError, NotFoundAppError, ValidationAppError
from core.pagination import StandardPageNumberPagination
from core.permissions import IsModerator
from core.responses import api_response
from core.services import record_audit_log
from core.validators import StrictSerializerMixin, escape_like_wildcards


class AdminUserOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "full_name",
            "phone",
            "role",
            "is_active",
            "is_blocked",
            "block_reason",
            "is_email_verified",
            "last_login",
            "created_at",
        ]
        read_only_fields = fields


class BlockUserSerializer(StrictSerializerMixin, serializers.Serializer):
    is_blocked = serializers.BooleanField()
    reason = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")


class AdminUserListView(APIView):
    permission_classes = [IsModerator]

    @extend_schema(tags=["Admin"], responses={200: AdminUserOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        qs = User.objects.all().order_by("-created_at")
        role = (request.query_params.get("role") or "").strip()
        if role in User.Role.values:
            qs = qs.filter(role=role)
        blocked = (request.query_params.get("blocked") or "").lower()
        if blocked in {"true", "1"}:
            qs = qs.filter(is_blocked=True)
        elif blocked in {"false", "0"}:
            qs = qs.filter(is_blocked=False)
        q = (request.query_params.get("q") or "").strip()
        if q:
            esc = escape_like_wildcards(q)
            qs = qs.filter(Q(email__icontains=esc) | Q(full_name__icontains=esc))

        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        return paginator.get_paginated_response(AdminUserOutputSerializer(page, many=True).data)


class AdminUserBlockView(APIView):
    permission_classes = [IsModerator]

    @extend_schema(tags=["Admin"], request=BlockUserSerializer)
    @transaction.atomic
    def post(self, request: Request, user_id: int) -> Response:
        target = User.objects.filter(pk=user_id).first()
        if target is None:
            raise NotFoundAppError("User not found.")
        if target.id == request.user.id:
            raise ValidationAppError("You cannot block your own account.")
        if target.role == User.Role.SUPER_ADMIN and request.user.role != User.Role.SUPER_ADMIN:
            raise ForbiddenAppError("Moderators cannot block a super admin.")

        serializer = BlockUserSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        is_blocked = serializer.validated_data["is_blocked"]
        target.is_blocked = is_blocked
        target.block_reason = serializer.validated_data.get("reason", "") if is_blocked else ""
        target.save(update_fields=["is_blocked", "block_reason", "updated_at"])

        if is_blocked:
            UserSession.objects.filter(user=target, is_revoked=False).update(
                is_revoked=True,
                revoked_at=timezone.now(),
                revoked_reason="account_blocked",
            )
        record_audit_log(
            actor=request.user,
            action="USER_BLOCKED" if is_blocked else "USER_UNBLOCKED",
            entity_type="User",
            entity_id=target.id,
            description=target.block_reason,
            request=request._request,
        )
        return api_response(AdminUserOutputSerializer(target).data)
