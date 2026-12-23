"""Health, Readiness, Master Data, and Career Advice Article views."""

from __future__ import annotations

import logging

from django.core.cache import cache
from django.db import connection
from django.db.models import F
from drf_spectacular.utils import extend_schema
from rest_framework import status as http_status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core import selectors
from core.exceptions import NotFoundAppError
from core.pagination import StandardPageNumberPagination
from core.responses import api_error, api_response
from core.serializers import (
    ArticleDetailOutputSerializer,
    ArticleListOutputSerializer,
    DepartmentOutputSerializer,
    EducationLevelOutputSerializer,
    IndustryOutputSerializer,
    LocationOutputSerializer,
    SkillOutputSerializer,
)

logger = logging.getLogger("hirehub.health")


class HealthCheckView(APIView):
    """Lightweight liveness probe used by Docker/Kubernetes."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []

    @extend_schema(tags=["Health"], summary="Liveness probe")
    def get(self, request: Request) -> Response:
        return api_response({"status": "ok", "service": "hirehub-api"})


class ReadinessCheckView(APIView):
    """Readiness probe verifying database and cache connectivity."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []

    @extend_schema(tags=["Health"], summary="Readiness probe (DB + Cache)")
    def get(self, request: Request) -> Response:
        checks: dict[str, str] = {}
        healthy = True

        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
            checks["database"] = "ok"
        except Exception:
            logger.exception("Database readiness check failed")
            checks["database"] = "error"
            healthy = False

        try:
            cache_key = "hirehub_ready_probe"
            cache.set(cache_key, "1", timeout=5)
            checks["cache"] = "ok" if cache.get(cache_key) == "1" else "error"
            if checks["cache"] != "ok":
                healthy = False
        except Exception:
            logger.exception("Cache readiness check failed")
            checks["cache"] = "error"
            healthy = False

        if healthy:
            return api_response({"status": "ready", "checks": checks})
        return api_error(
            code="SERVICE_UNAVAILABLE",
            message="One or more dependencies are unavailable.",
            details=[{"field": k, "message": v} for k, v in checks.items() if v != "ok"],
            status=http_status.HTTP_503_SERVICE_UNAVAILABLE,
            request_id=getattr(request, "request_id", None),
        )


# ---------------------------------------------------------------------------
# Public Cached Master Data Endpoints
# ---------------------------------------------------------------------------


class CombinedMastersView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(tags=["Masters"], summary="Combined Redis-cached master lists")
    def get(self, request: Request) -> Response:
        return api_response(selectors.get_combined_masters())


class IndustryListView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(tags=["Masters"], responses={200: IndustryOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        return api_response(IndustryOutputSerializer(selectors.get_industries(), many=True).data)


class DepartmentListView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(tags=["Masters"], responses={200: DepartmentOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        return api_response(DepartmentOutputSerializer(selectors.get_departments(), many=True).data)


class SkillListView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(tags=["Masters"], responses={200: SkillOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        query = request.query_params.get("q", "")
        skills = selectors.search_skills(query=query)
        return api_response(SkillOutputSerializer(skills, many=True).data)


class LocationListView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(tags=["Masters"], responses={200: LocationOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        popular_only = request.query_params.get("popular", "").lower() in {"1", "true", "yes"}
        return api_response(
            LocationOutputSerializer(selectors.get_locations(popular_only=popular_only), many=True).data
        )


class EducationLevelListView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(tags=["Masters"], responses={200: EducationLevelOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        return api_response(
            EducationLevelOutputSerializer(selectors.get_education_levels(), many=True).data
        )


# ---------------------------------------------------------------------------
# Public Career Advice Articles
# ---------------------------------------------------------------------------


class ArticleListView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(tags=["Masters"], responses={200: ArticleListOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        category = request.query_params.get("category", "")
        qs = selectors.get_published_articles(category=category)
        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        serializer = ArticleListOutputSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)


class ArticleDetailView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(tags=["Masters"], responses={200: ArticleDetailOutputSerializer})
    def get(self, request: Request, slug: str) -> Response:
        article = selectors.get_published_article_by_slug(slug)
        if article is None:
            raise NotFoundAppError("Article not found.")
        article.__class__.objects.filter(pk=article.pk).update(views_count=F("views_count") + 1)
        article.views_count += 1
        return api_response(ArticleDetailOutputSerializer(article).data)
