"""Thin DRF API views for job seeker applications."""

from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework import status as http_status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from applications import selectors, services
from applications.serializers import (
    ApplicationDetailOutputSerializer,
    ApplicationListOutputSerializer,
    ApplyInputSerializer,
    WithdrawInputSerializer,
)
from core.exceptions import NotFoundAppError
from core.pagination import StandardPageNumberPagination
from core.permissions import IsJobSeeker
from core.responses import api_response
from core.throttles import ApplyRateThrottle


class ApplicationListCreateView(APIView):
    permission_classes = [IsJobSeeker]

    def get_throttles(self):
        if self.request.method == "POST":
            return [ApplyRateThrottle()]
        return super().get_throttles()

    @extend_schema(tags=["Applications"], responses={200: ApplicationListOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        qs = selectors.get_candidate_applications(
            request.user, status_filter=request.query_params.get("status", "")
        )
        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        return paginator.get_paginated_response(
            ApplicationListOutputSerializer(page, many=True).data
        )

    @extend_schema(
        tags=["Applications"],
        request=ApplyInputSerializer,
        responses={201: ApplicationDetailOutputSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = ApplyInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        app = services.apply_to_job(
            candidate=request.user,
            request=request._request,
            **serializer.validated_data,
        )
        fresh = selectors.get_candidate_application_detail(request.user, app.id)
        return api_response(
            ApplicationDetailOutputSerializer(fresh).data,
            status=http_status.HTTP_201_CREATED,
        )


class ApplicationDetailView(APIView):
    permission_classes = [IsJobSeeker]

    @extend_schema(tags=["Applications"], responses={200: ApplicationDetailOutputSerializer})
    def get(self, request: Request, application_id: int) -> Response:
        app = selectors.get_candidate_application_detail(request.user, application_id)
        if app is None:
            raise NotFoundAppError("Application not found.")
        return api_response(ApplicationDetailOutputSerializer(app).data)


class ApplicationWithdrawView(APIView):
    permission_classes = [IsJobSeeker]

    @extend_schema(
        tags=["Applications"],
        request=WithdrawInputSerializer,
        responses={200: ApplicationDetailOutputSerializer},
    )
    def post(self, request: Request, application_id: int) -> Response:
        serializer = WithdrawInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.withdraw_application(
            candidate=request.user,
            application_id=application_id,
            reason=serializer.validated_data.get("reason", ""),
            request=request._request,
        )
        fresh = selectors.get_candidate_application_detail(request.user, application_id)
        return api_response(ApplicationDetailOutputSerializer(fresh).data)
