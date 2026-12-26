"""Thin DRF views for public companies and moderated reviews."""

from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework import status as http_status
from rest_framework.permissions import AllowAny, IsAuthenticatedOrReadOnly
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from companies import selectors, services
from companies.serializers import (
    CompanyDetailOutputSerializer,
    CompanyListOutputSerializer,
    CompanyReviewInputSerializer,
    CompanyReviewOutputSerializer,
)
from core.exceptions import NotFoundAppError
from core.pagination import StandardPageNumberPagination
from core.permissions import IsActiveUser
from core.responses import api_response


class CompanyListView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(tags=["Companies"], responses={200: CompanyListOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        qs = selectors.list_companies(
            query=request.query_params.get("q", ""),
            industry_slug=request.query_params.get("industry", ""),
            location_slug=request.query_params.get("location", ""),
            verified_only=request.query_params.get("verified", "").lower() in {"1", "true"},
        )
        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        return paginator.get_paginated_response(CompanyListOutputSerializer(page, many=True).data)


class CompanyDetailView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(tags=["Companies"], responses={200: CompanyDetailOutputSerializer})
    def get(self, request: Request, slug: str) -> Response:
        company = selectors.get_company_by_slug(slug)
        if company is None:
            raise NotFoundAppError("Company not found.")
        return api_response(CompanyDetailOutputSerializer(company).data)


class CompanyReviewsView(APIView):
    permission_classes = [IsAuthenticatedOrReadOnly]

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsActiveUser()]
        return [AllowAny()]

    @extend_schema(tags=["Companies"], responses={200: CompanyReviewOutputSerializer(many=True)})
    def get(self, request: Request, slug: str) -> Response:
        company = selectors.get_company_by_slug(slug)
        if company is None:
            raise NotFoundAppError("Company not found.")
        qs = selectors.get_approved_reviews(company)
        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        return paginator.get_paginated_response(CompanyReviewOutputSerializer(page, many=True).data)

    @extend_schema(
        tags=["Companies"],
        request=CompanyReviewInputSerializer,
        responses={201: CompanyReviewOutputSerializer},
    )
    def post(self, request: Request, slug: str) -> Response:
        company = selectors.get_company_by_slug(slug)
        if company is None:
            raise NotFoundAppError("Company not found.")
        serializer = CompanyReviewInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        review = services.submit_company_review(
            company=company,
            author=request.user,
            request=request._request,
            **serializer.validated_data,
        )
        return api_response(
            CompanyReviewOutputSerializer(review).data,
            status=http_status.HTTP_201_CREATED,
        )
