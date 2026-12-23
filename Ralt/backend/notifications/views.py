"""Thin DRF API views for the in-app notification center."""

from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core.pagination import StandardPageNumberPagination
from core.permissions import IsActiveUser
from core.responses import api_response
from notifications import selectors, services
from notifications.serializers import NotificationOutputSerializer


class NotificationListView(APIView):
    permission_classes = [IsActiveUser]

    @extend_schema(tags=["Notifications"], responses={200: NotificationOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        unread_only = request.query_params.get("unread", "").lower() in {"1", "true"}
        qs = selectors.get_user_notifications(request.user, unread_only=unread_only)
        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        return paginator.get_paginated_response(NotificationOutputSerializer(page, many=True).data)


class UnreadNotificationCountView(APIView):
    permission_classes = [IsActiveUser]

    @extend_schema(tags=["Notifications"], summary="Navbar unread bell badge count")
    def get(self, request: Request) -> Response:
        return api_response({"unread_count": selectors.get_unread_count(request.user)})


class NotificationMarkReadView(APIView):
    permission_classes = [IsActiveUser]

    @extend_schema(tags=["Notifications"], responses={200: NotificationOutputSerializer})
    def post(self, request: Request, notification_id: int) -> Response:
        notif = services.mark_notification_read(user=request.user, notification_id=notification_id)
        return api_response(NotificationOutputSerializer(notif).data)


class NotificationMarkAllReadView(APIView):
    permission_classes = [IsActiveUser]

    @extend_schema(tags=["Notifications"], summary="Mark all notifications as read")
    def post(self, request: Request) -> Response:
        count = services.mark_all_read(user=request.user)
        return api_response({"marked_read": count})
