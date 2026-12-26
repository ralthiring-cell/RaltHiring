"""Thin DRF API views for Admin/Recruiter dashboard KPIs and date-range reports."""

from __future__ import annotations

from datetime import date, timedelta

from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from analytics import selectors
from core.exceptions import ValidationAppError
from core.permissions import IsRecruiterOrStaff
from core.responses import api_response


class AdminDashboardView(APIView):
    permission_classes = [IsRecruiterOrStaff]

    @extend_schema(tags=["Admin"], summary="KPIs, pipeline funnel, and daily time-series")
    def get(self, request: Request) -> Response:
        raw_days = request.query_params.get("days", "14")
        try:
            days = int(raw_days)
        except ValueError as exc:
            raise ValidationAppError("Parameter 'days' must be an integer.") from exc
        return api_response(selectors.get_dashboard_data(request.user, days=days))


class AdminReportsView(APIView):
    permission_classes = [IsRecruiterOrStaff]

    @extend_schema(tags=["Admin"], summary="Date-range analytics report")
    def get(self, request: Request) -> Response:
        today = timezone.localdate()
        raw_start = request.query_params.get("start_date")
        raw_end = request.query_params.get("end_date")
        try:
            end_date = date.fromisoformat(raw_end) if raw_end else today
            start_date = date.fromisoformat(raw_start) if raw_start else end_date - timedelta(days=29)
        except ValueError as exc:
            raise ValidationAppError("Dates must follow YYYY-MM-DD format.") from exc
        if start_date > end_date:
            raise ValidationAppError("start_date cannot be after end_date.")
        if (end_date - start_date).days > 366:
            raise ValidationAppError("Report date range cannot exceed 366 days.")
        return api_response(selectors.get_date_range_report(request.user, start_date, end_date))
