"""Notification API views."""
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from core.responses import success_response

from .selectors import get_unread_count, get_user_notifications
from .serializers import NotificationSerializer
from .services import mark_all_notifications_read, mark_notification_read


class NotificationListView(generics.ListAPIView):
    """List authenticated user's notifications with optional unread filter."""

    serializer_class = NotificationSerializer
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        tags=["Notifications"],
        responses={200: OpenApiTypes.OBJECT},
        parameters=[
            OpenApiParameter(
                name="unread",
                type=bool,
                required=False,
                description="Filter by read status (true/false).",
            )
        ],
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.serializer_class.Meta.model.objects.none()
        unread_param = self.request.query_params.get("unread")
        unread_only = None
        if unread_param is not None:
            if unread_param.lower() in ("true", "1"):
                unread_only = True
            elif unread_param.lower() in ("false", "0"):
                unread_only = False
        return get_user_notifications(self.request.user, unread_only=unread_only)


class NotificationUnreadCountView(APIView):
    """Return unread notification count for header bell badge."""

    permission_classes = (IsAuthenticated,)
    serializer_class = NotificationSerializer

    @extend_schema(tags=["Notifications"], responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        count = get_unread_count(request.user)
        return success_response(
            data={"unread_count": count},
            message="Unread notification count fetched.",
        )


class NotificationMarkReadView(APIView):
    """Mark a specific notification as read."""

    permission_classes = (IsAuthenticated,)
    serializer_class = NotificationSerializer

    @extend_schema(tags=["Notifications"], request=None, responses={200: NotificationSerializer})
    def patch(self, request, pk: int):
        notif = mark_notification_read(user=request.user, notification_id=pk)
        return success_response(
            data=NotificationSerializer(notif).data,
            message="Notification marked as read.",
            status_code=status.HTTP_200_OK,
        )


class NotificationMarkAllReadView(APIView):
    """Mark all unread notifications for current user as read."""

    permission_classes = (IsAuthenticated,)
    serializer_class = NotificationSerializer

    @extend_schema(tags=["Notifications"], request=None, responses={200: OpenApiTypes.OBJECT})
    def post(self, request):
        updated = mark_all_notifications_read(user=request.user)
        return success_response(
            data={"marked_read": updated, "unread_count": 0},
            message="All notifications marked as read.",
        )
