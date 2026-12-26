"""Thin DRF API views for job search, facets, detail, similar jobs, and save toggle."""

from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core.exceptions import NotFoundAppError
from core.pagination import StandardPageNumberPagination
from core.permissions import IsActiveUser
from core.responses import api_response
from core.throttles import SearchRateThrottle
from jobs import selectors, services
from jobs.matching import load_candidate_snapshot
from jobs.serializers import JobCardOutputSerializer, JobDetailOutputSerializer


class JobListView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [SearchRateThrottle]

    @extend_schema(tags=["Jobs"], responses={200: JobCardOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        qs, applied_filters = selectors.filter_jobs(request.query_params)
        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        job_ids = [j.id for j in page]
        saved_ids, applied_ids = selectors.get_user_job_flags(request.user, job_ids)

        if request.query_params.get("page", "1") == "1" and (applied_filters.get("q") or applied_filters):
            services.record_search_event(
                keyword=applied_filters.get("q", ""),
                filters=applied_filters,
                results_count=paginator.page.paginator.count,
                user=request.user,
            )

        serializer = JobCardOutputSerializer(
            page,
            many=True,
            context={
                "saved_job_ids": saved_ids,
                "applied_job_ids": applied_ids,
                "candidate_snapshot": load_candidate_snapshot(request.user),
            },
        )
        return paginator.get_paginated_response(serializer.data)


class JobFacetsView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(tags=["Jobs"], summary="Live Redis-cached sidebar filter counts")
    def get(self, request: Request) -> Response:
        return api_response(selectors.get_job_facets())


class PopularSearchesView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(tags=["Jobs"], summary="Trending search chips")
    def get(self, request: Request) -> Response:
        return api_response(selectors.get_popular_searches())


class SavedJobsListView(APIView):
    permission_classes = [IsActiveUser]

    @extend_schema(tags=["Jobs"], responses={200: JobCardOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        qs = selectors.get_saved_jobs_qs(request.user)
        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        job_ids = [j.id for j in page]
        saved_ids, applied_ids = selectors.get_user_job_flags(request.user, job_ids)
        serializer = JobCardOutputSerializer(
            page,
            many=True,
            context={
                "saved_job_ids": saved_ids,
                "applied_job_ids": applied_ids,
                "candidate_snapshot": load_candidate_snapshot(request.user),
            },
        )
        return paginator.get_paginated_response(serializer.data)


class JobDetailView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(tags=["Jobs"], responses={200: JobDetailOutputSerializer})
    def get(self, request: Request, slug: str) -> Response:
        job = selectors.get_job_detail_by_slug(slug)
        if job is None:
            raise NotFoundAppError("Job not found or no longer accepting applications.")
        services.record_job_view(job=job, user=request.user, request=request._request)
        job.views_count += 1
        saved_ids, applied_ids = selectors.get_user_job_flags(request.user, [job.id])
        return api_response(
            JobDetailOutputSerializer(
                job,
                context={
                    "saved_job_ids": saved_ids,
                    "applied_job_ids": applied_ids,
                    "candidate_snapshot": load_candidate_snapshot(request.user),
                },
            ).data
        )


class SimilarJobsView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(tags=["Jobs"], responses={200: JobCardOutputSerializer(many=True)})
    def get(self, request: Request, slug: str) -> Response:
        job = selectors.get_job_detail_by_slug(slug)
        if job is None:
            raise NotFoundAppError("Job not found.")
        similar = list(selectors.get_similar_jobs(job))
        saved_ids, applied_ids = selectors.get_user_job_flags(
            request.user, [j.id for j in similar]
        )
        return api_response(
            JobCardOutputSerializer(
                similar,
                many=True,
                context={
                    "saved_job_ids": saved_ids,
                    "applied_job_ids": applied_ids,
                    "candidate_snapshot": load_candidate_snapshot(request.user),
                },
            ).data
        )


class JobSaveToggleView(APIView):
    permission_classes = [IsActiveUser]

    @extend_schema(tags=["Jobs"], summary="Toggle bookmark state for a published job")
    def post(self, request: Request, slug: str) -> Response:
        job = selectors.get_job_detail_by_slug(slug)
        if job is None:
            raise NotFoundAppError("Job not found.")
        is_saved, saves_count = services.toggle_save_job(user=request.user, job=job)
        return api_response({"slug": job.slug, "is_saved": is_saved, "saves_count": saves_count})
