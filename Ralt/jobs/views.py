"""Jobs, search, categories, saved jobs, job alerts, and admin job moderation views."""
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView

from core.permissions import (
    IsAdminRole,
    IsEmployer,
    IsJobCompanyOwner,
    IsJobSeeker,
)
from core.responses import success_response
from core.throttling import SearchRateThrottle

from .filters import JobFilter, apply_job_sorting
from .models import Job, JobAlert, Skill
from .selectors import (
    get_active_jobs_queryset,
    get_featured_jobs,
    get_popular_searches,
    get_public_job_by_identifier,
    get_search_suggestions,
    get_similar_jobs,
    list_all_jobs_for_admin,
    list_categories_with_counts,
    list_employer_jobs,
    list_job_alerts_for_user,
    list_saved_jobs_for_user,
)
from .serializers import (
    AdminJobModerateSerializer,
    JobAlertSerializer,
    JobCategorySerializer,
    JobDetailSerializer,
    JobListSerializer,
    JobWriteSerializer,
    SavedJobSerializer,
    SkillSerializer,
)
from .services import (
    close_job,
    create_job,
    create_job_alert,
    increment_job_view_count,
    moderate_job,
    record_search_history,
    save_job_for_user,
    toggle_save_job,
    unsave_job_for_user,
    update_job,
)


def _user_job_context(request) -> dict:
    ctx = {"request": request}
    if request and request.user.is_authenticated:
        from applications.models import Application
        from .models import SavedJob

        ctx["saved_job_ids"] = set(
            SavedJob.objects.filter(user=request.user).values_list("job_id", flat=True)
        )
        ctx["applied_job_ids"] = set(
            Application.objects.filter(applicant=request.user).values_list("job_id", flat=True)
        )
    return ctx


class JobListCreateView(generics.ListCreateAPIView):
    """Search/filter active jobs (public) or create a new job (Employers only)."""

    filterset_class = JobFilter

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsEmployer()]
        return [AllowAny()]

    def get_throttles(self):
        if self.request.method == "GET" and (
            self.request.query_params.get("q")
            or self.request.query_params.get("keyword")
            or self.request.query_params.get("loc")
            or self.request.query_params.get("location")
        ):
            return [SearchRateThrottle()]
        return super().get_throttles()

    def get_serializer_class(self):
        if self.request.method == "POST":
            return JobWriteSerializer
        return JobListSerializer

    def get_serializer_context(self):
        return _user_job_context(self.request)

    def get_queryset(self):
        return get_active_jobs_queryset()

    def filter_queryset(self, queryset):
        qs = super().filter_queryset(queryset)
        return apply_job_sorting(qs, self.request.query_params.get("sort"))

    @extend_schema(tags=["Jobs"])
    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        kw = request.query_params.get("q") or request.query_params.get("keyword") or ""
        loc = request.query_params.get("loc") or request.query_params.get("location") or ""
        if kw or loc:
            record_search_history(
                user=request.user,
                keyword=kw,
                location=loc,
                filters=dict(request.query_params),
                results_count=queryset.count(),
            )
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = self.get_serializer(queryset, many=True)
        return success_response(data=serializer.data, message="Jobs fetched.")

    @extend_schema(tags=["Jobs"], request=JobWriteSerializer)
    def create(self, request, *args, **kwargs):
        serializer = JobWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        job = create_job(
            employer_user=request.user,
            validated_data=serializer.validated_data,
            request=request,
        )
        return success_response(
            data=JobDetailSerializer(job, context=_user_job_context(request)).data,
            message="Job posted successfully.",
            status_code=status.HTTP_201_CREATED,
        )


class JobDetailView(APIView):
    """Retrieve, update, or soft-delete a job by ID or slug."""

    def get_permissions(self):
        if self.request.method == "GET":
            return [AllowAny()]
        return [IsJobCompanyOwner()]

    def _get_job_checked(self, request, identifier: str) -> Job:
        job = get_public_job_by_identifier(identifier)
        if request.method != "GET":
            self.check_object_permissions(request, job)
        return job

    @extend_schema(tags=["Jobs"], responses={200: JobDetailSerializer})
    def get(self, request, identifier: str):
        job = self._get_job_checked(request, identifier)
        increment_job_view_count(job=job)
        return success_response(
            data=JobDetailSerializer(job, context=_user_job_context(request)).data,
            message="Job details fetched.",
        )

    @extend_schema(tags=["Jobs"], request=JobWriteSerializer, responses={200: JobDetailSerializer})
    def patch(self, request, identifier: str):
        job = self._get_job_checked(request, identifier)
        serializer = JobWriteSerializer(job, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        updated = update_job(
            job=job,
            validated_data=serializer.validated_data,
            actor=request.user,
            request=request,
        )
        return success_response(
            data=JobDetailSerializer(updated, context=_user_job_context(request)).data,
            message="Job updated successfully.",
        )

    @extend_schema(tags=["Jobs"], request=JobWriteSerializer, responses={200: JobDetailSerializer})
    def put(self, request, identifier: str):
        job = self._get_job_checked(request, identifier)
        serializer = JobWriteSerializer(job, data=request.data, partial=False)
        serializer.is_valid(raise_exception=True)
        updated = update_job(
            job=job,
            validated_data=serializer.validated_data,
            actor=request.user,
            request=request,
        )
        return success_response(
            data=JobDetailSerializer(updated, context=_user_job_context(request)).data,
            message="Job updated successfully.",
        )

    @extend_schema(tags=["Jobs"], responses={200: OpenApiTypes.OBJECT})
    def delete(self, request, identifier: str):
        job = self._get_job_checked(request, identifier)
        job.delete()
        return success_response(data={}, message="Job deleted successfully.")


class JobCloseView(APIView):
    """Close an active job posting (Employer owner or Admin)."""

    permission_classes = (IsJobCompanyOwner,)

    @extend_schema(tags=["Jobs"], request=None, responses={200: JobDetailSerializer})
    def post(self, request, identifier: str):
        job = get_public_job_by_identifier(identifier)
        self.check_object_permissions(request, job)
        closed = close_job(job=job, actor=request.user, request=request)
        return success_response(
            data=JobDetailSerializer(closed, context=_user_job_context(request)).data,
            message="Job closed successfully.",
        )


class FeaturedJobsView(APIView):
    """List featured active jobs for homepage spotlight."""

    permission_classes = (AllowAny,)

    @extend_schema(tags=["Jobs"], responses={200: JobListSerializer(many=True)})
    def get(self, request):
        limit = min(20, max(1, int(request.query_params.get("limit", 8))))
        jobs = get_featured_jobs(limit=limit)
        data = JobListSerializer(jobs, many=True, context=_user_job_context(request)).data
        return success_response(data=data, message="Featured jobs fetched.")


class SimilarJobsView(APIView):
    """List jobs similar to the specified job."""

    permission_classes = (AllowAny,)

    @extend_schema(tags=["Jobs"], responses={200: JobListSerializer(many=True)})
    def get(self, request, identifier: str):
        job = get_public_job_by_identifier(identifier)
        similar = get_similar_jobs(job=job, limit=6)
        data = JobListSerializer(similar, many=True, context=_user_job_context(request)).data
        return success_response(data=data, message="Similar jobs fetched.")


class PopularSearchesView(APIView):
    """Return popular search chips for the hero section."""

    permission_classes = (AllowAny,)

    @extend_schema(tags=["Search"], responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        return success_response(
            data=get_popular_searches(limit=6),
            message="Popular searches fetched.",
        )


class SearchSuggestionsView(APIView):
    """Autocomplete endpoint returning matching job titles, skills, and companies."""

    permission_classes = (AllowAny,)
    throttle_classes = (SearchRateThrottle,)

    @extend_schema(
        tags=["Search"],
        responses={200: OpenApiTypes.OBJECT},
        parameters=[OpenApiParameter(name="q", type=str, required=True)],
    )
    def get(self, request):
        query = request.query_params.get("q", "")
        suggestions = get_search_suggestions(query=query)
        return success_response(data=suggestions, message="Search suggestions fetched.")


class CategoryListView(APIView):
    """List job categories with live active job counts."""

    permission_classes = (AllowAny,)

    @extend_schema(tags=["Categories"], responses={200: JobCategorySerializer(many=True)})
    def get(self, request):
        categories = list_categories_with_counts()
        return success_response(
            data=JobCategorySerializer(categories, many=True).data,
            message="Categories fetched.",
        )


class SkillListView(generics.ListAPIView):
    """Search normalized skills."""

    serializer_class = SkillSerializer
    permission_classes = (AllowAny,)

    @extend_schema(tags=["Jobs"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        q = (self.request.query_params.get("q") or "").strip()
        qs = Skill.objects.all()
        if q:
            qs = qs.filter(name__icontains=q)
        return qs.order_by("name")


class EmployerJobsListView(generics.ListAPIView):
    """List all jobs posted by the authenticated employer's company."""

    serializer_class = JobListSerializer
    permission_classes = (IsEmployer,)

    @extend_schema(tags=["Employer"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Job.objects.none()
        return list_employer_jobs(
            company=request_company(self.request),
            status_filter=self.request.query_params.get("status"),
        )


def request_company(request):
    return request.user.employer_profile.company


class SavedJobListView(generics.ListAPIView):
    """List saved/bookmarked jobs for the authenticated Job Seeker."""

    serializer_class = SavedJobSerializer
    permission_classes = (IsJobSeeker,)

    @extend_schema(tags=["Saved Jobs"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.serializer_class.Meta.model.objects.none()
        return list_saved_jobs_for_user(self.request.user)


class SavedJobActionView(APIView):
    """Save or unsave a specific job by job ID."""

    permission_classes = (IsJobSeeker,)

    @extend_schema(tags=["Saved Jobs"], request=None, responses={200: SavedJobSerializer})
    def post(self, request, job_id: int):
        saved, created = save_job_for_user(user=request.user, job_id=job_id)
        return success_response(
            data=SavedJobSerializer(saved, context=_user_job_context(request)).data,
            message="Job saved." if created else "Job was already saved.",
            status_code=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    @extend_schema(tags=["Saved Jobs"], responses={200: OpenApiTypes.OBJECT})
    def delete(self, request, job_id: int):
        unsave_job_for_user(user=request.user, job_id=job_id)
        return success_response(data={}, message="Job removed from saved list.")


class JobToggleSaveView(APIView):
    """Convenience toggle bookmark endpoint matching UI bookmark button."""

    permission_classes = (IsJobSeeker,)

    @extend_schema(tags=["Saved Jobs"], request=None, responses={200: OpenApiTypes.OBJECT})
    def post(self, request, identifier: str):
        job = get_public_job_by_identifier(identifier)
        is_saved = toggle_save_job(user=request.user, job=job)
        return success_response(
            data={"job_id": job.id, "is_saved": is_saved},
            message="Job saved." if is_saved else "Job removed from saved list.",
        )


class JobAlertListCreateView(generics.ListCreateAPIView):
    """List or create saved-search job alerts for Job Seekers."""

    serializer_class = JobAlertSerializer
    permission_classes = (IsJobSeeker,)

    @extend_schema(tags=["Job Alerts"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(tags=["Job Alerts"], request=JobAlertSerializer)
    def post(self, request, *args, **kwargs):
        serializer = JobAlertSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        alert = create_job_alert(
            user=request.user, validated_data=serializer.validated_data
        )
        return success_response(
            data=JobAlertSerializer(alert).data,
            message="Job alert created.",
            status_code=status.HTTP_201_CREATED,
        )

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return JobAlert.objects.none()
        return list_job_alerts_for_user(self.request.user)


class JobAlertDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Update or delete a Job Seeker's saved job alert."""

    serializer_class = JobAlertSerializer
    permission_classes = (IsJobSeeker,)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return JobAlert.objects.none()
        return JobAlert.objects.filter(user=self.request.user)

    @extend_schema(tags=["Job Alerts"])
    def retrieve(self, request, *args, **kwargs):
        return success_response(
            data=self.get_serializer(self.get_object()).data,
            message="Job alert fetched.",
        )

    @extend_schema(tags=["Job Alerts"])
    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return success_response(data=serializer.data, message="Job alert updated.")

    @extend_schema(tags=["Job Alerts"])
    def destroy(self, request, *args, **kwargs):
        self.get_object().delete()
        return success_response(data={}, message="Job alert deleted.")


class AdminJobListView(generics.ListAPIView):
    """Admin list of all jobs for moderation."""

    serializer_class = JobListSerializer
    permission_classes = (IsAdminRole,)

    @extend_schema(tags=["Admin"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        approved_param = self.request.query_params.get("approved")
        approved = None
        if approved_param in ("true", "1"):
            approved = True
        elif approved_param in ("false", "0"):
            approved = False
        return list_all_jobs_for_admin(
            status_filter=self.request.query_params.get("status"),
            approved=approved,
            search=self.request.query_params.get("q"),
        )


class AdminJobModerateView(APIView):
    """Admin approves/rejects or features a job posting."""

    permission_classes = (IsAdminRole,)

    @extend_schema(tags=["Admin"], request=AdminJobModerateSerializer, responses={200: JobDetailSerializer})
    def patch(self, request, pk: int):
        serializer = AdminJobModerateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        job = moderate_job(
            job_id=pk,
            admin_user=request.user,
            is_approved=serializer.validated_data["is_approved"],
            is_featured=serializer.validated_data.get("is_featured"),
            request=request,
        )
        return success_response(
            data=JobDetailSerializer(job).data,
            message="Job moderation updated.",
        )
