"""Company, company review, employer dashboard, and admin company moderation views."""
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticatedOrReadOnly
from rest_framework.views import APIView

from core.permissions import IsAdminRole, IsEmployer, IsJobSeeker
from core.responses import success_response
from jobs.selectors import list_active_jobs_for_company
from jobs.serializers import JobListSerializer

from .selectors import (
    get_company_reviews,
    get_employer_dashboard_stats,
    get_public_company,
    list_companies_for_admin,
    list_public_companies,
)
from .serializers import (
    CompanyDetailSerializer,
    CompanyListSerializer,
    CompanyReviewSerializer,
    CompanyUpdateSerializer,
)
from .services import (
    approve_company,
    ban_company,
    create_company_review,
    update_company_profile,
)


class CompanyListView(generics.ListAPIView):
    """Browse approved hiring companies with active job counts and ratings."""

    serializer_class = CompanyListSerializer
    permission_classes = (AllowAny,)

    @extend_schema(tags=["Companies"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        return list_public_companies(
            search=self.request.query_params.get("q"),
            industry=self.request.query_params.get("industry"),
            headquarters=self.request.query_params.get("location"),
            verified_only=self.request.query_params.get("verified") in ("true", "1"),
        )


class CompanyDetailView(APIView):
    """Get detailed public company profile."""

    permission_classes = (AllowAny,)

    @extend_schema(tags=["Companies"], responses={200: CompanyDetailSerializer})
    def get(self, request, identifier: str):
        company = get_public_company(identifier)
        return success_response(
            data=CompanyDetailSerializer(company).data,
            message="Company details fetched.",
        )


class CompanyJobsListView(generics.ListAPIView):
    """List active jobs posted by a specific company."""

    serializer_class = JobListSerializer
    permission_classes = (AllowAny,)

    @extend_schema(tags=["Companies"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            from jobs.models import Job

            return Job.objects.none()
        company = get_public_company(self.kwargs["identifier"])
        return list_active_jobs_for_company(company=company)


class CompanyReviewListCreateView(generics.ListCreateAPIView):
    """List reviews for a company or post a review (Job Seekers only)."""

    serializer_class = CompanyReviewSerializer
    permission_classes = (IsAuthenticatedOrReadOnly,)

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsJobSeeker()]
        return [AllowAny()]

    @extend_schema(tags=["Companies"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(tags=["Companies"], request=CompanyReviewSerializer)
    def post(self, request, *args, **kwargs):
        company = get_public_company(self.kwargs["identifier"])
        serializer = CompanyReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        review = create_company_review(
            company=company,
            reviewer=request.user,
            validated_data=serializer.validated_data,
        )
        return success_response(
            data=CompanyReviewSerializer(review).data,
            message="Review submitted successfully.",
            status_code=status.HTTP_201_CREATED,
        )

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            from .models import CompanyReview

            return CompanyReview.objects.none()
        company = get_public_company(self.kwargs["identifier"])
        return get_company_reviews(company)


class EmployerCompanyProfileView(APIView):
    """Employer views or updates their own company profile."""

    permission_classes = (IsEmployer,)

    @extend_schema(tags=["Employer"], responses={200: CompanyDetailSerializer})
    def get(self, request):
        company = request.user.employer_profile.company
        company_annotated = list_companies_for_admin().get(pk=company.pk)
        return success_response(
            data=CompanyDetailSerializer(company_annotated).data,
            message="Employer company profile fetched.",
        )

    @extend_schema(tags=["Employer"], request=CompanyUpdateSerializer, responses={200: CompanyDetailSerializer})
    def patch(self, request):
        company = request.user.employer_profile.company
        serializer = CompanyUpdateSerializer(company, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        updated = update_company_profile(
            company=company,
            validated_data=serializer.validated_data,
            actor=request.user,
            request=request,
        )
        return success_response(
            data=CompanyDetailSerializer(updated).data,
            message="Company profile updated.",
        )


class EmployerDashboardView(APIView):
    """Employer dashboard analytics (jobs, views, application funnel)."""

    permission_classes = (IsEmployer,)

    @extend_schema(tags=["Employer"], responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        company = request.user.employer_profile.company
        stats = get_employer_dashboard_stats(company=company)
        return success_response(
            data=stats,
            message="Employer dashboard statistics fetched.",
        )


class AdminCompanyListView(generics.ListAPIView):
    """Admin list of all companies across approval states."""

    serializer_class = CompanyListSerializer
    permission_classes = (IsAdminRole,)

    @extend_schema(tags=["Admin"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        return list_companies_for_admin(
            approval_status=self.request.query_params.get("status"),
            search=self.request.query_params.get("q"),
        )


class AdminCompanyApproveView(APIView):
    """Admin approves and verifies a company."""

    permission_classes = (IsAdminRole,)

    @extend_schema(tags=["Admin"], request=None, responses={200: CompanyDetailSerializer})
    def post(self, request, pk: int):
        company = approve_company(company_id=pk, admin_user=request.user, request=request)
        return success_response(
            data=CompanyDetailSerializer(company).data,
            message="Company approved and verified.",
        )


class AdminCompanyBanView(APIView):
    """Admin bans a company and closes its active jobs."""

    permission_classes = (IsAdminRole,)

    @extend_schema(tags=["Admin"], request=OpenApiTypes.OBJECT, responses={200: CompanyDetailSerializer})
    def post(self, request, pk: int):
        reason = str(request.data.get("reason", ""))[:300]
        company = ban_company(
            company_id=pk, admin_user=request.user, reason=reason, request=request
        )
        return success_response(
            data=CompanyDetailSerializer(company).data,
            message="Company banned and active jobs closed.",
        )
