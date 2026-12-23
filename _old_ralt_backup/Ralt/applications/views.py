"""Application submission, tracking, withdrawal, and employer ATS views."""
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from core.choices import UserRole
from core.permissions import IsEmployer, IsJobSeeker
from core.responses import success_response
from core.throttling import ApplyRateThrottle
from jobs.models import Job
from jobs.selectors import get_public_job_by_identifier

from .selectors import (
    get_application_for_participant,
    get_employer_applicants,
    get_my_applications,
)
from .serializers import (
    ApplicationCreateSerializer,
    ApplicationSerializer,
    ApplicationStatusUpdateSerializer,
)
from .services import (
    apply_to_job,
    update_application_status,
    withdraw_application,
)


def _check_application_participant(user, application):
    if user.role == UserRole.ADMIN or user.is_superuser:
        return
    if application.applicant_id == user.id:
        return
    if user.role == UserRole.EMPLOYER:
        emp_profile = getattr(user, "employer_profile", None)
        if emp_profile and emp_profile.company_id == application.job.company_id:
            return
    raise PermissionDenied("You do not have permission to access this application.")


class ApplyJobView(APIView):
    """Apply to a job (Job Seekers only). Accepts JSON or multipart resume upload."""

    permission_classes = (IsJobSeeker,)
    throttle_classes = (ApplyRateThrottle,)
    parser_classes = (MultiPartParser, FormParser, JSONParser)

    @extend_schema(tags=["Applications"], request=ApplicationCreateSerializer, responses={201: ApplicationSerializer})
    def post(self, request, identifier: str | None = None):
        serializer = ApplicationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        if identifier is not None:
            job = get_public_job_by_identifier(identifier)
        else:
            job_id = serializer.validated_data.get("job")
            if not job_id:
                from rest_framework.exceptions import ValidationError

                raise ValidationError({"job": ["Job ID is required."]})
            job = get_object_or_404(Job, pk=job_id)

        application = apply_to_job(
            applicant=request.user,
            job=job,
            validated_data=serializer.validated_data,
            request=request,
        )
        return success_response(
            data=ApplicationSerializer(application, context={"request": request}).data,
            message="Application submitted successfully.",
            status_code=status.HTTP_201_CREATED,
        )


class MyApplicationsListView(generics.ListAPIView):
    """List Job Seeker's submitted applications."""

    serializer_class = ApplicationSerializer
    permission_classes = (IsJobSeeker,)

    @extend_schema(tags=["Applications"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.serializer_class.Meta.model.objects.none()
        return get_my_applications(
            user=self.request.user,
            status_filter=self.request.query_params.get("status"),
        )


class ApplicationDetailView(APIView):
    """Retrieve a single application (applicant or job's company employer only)."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(tags=["Applications"], responses={200: ApplicationSerializer})
    def get(self, request, pk: int):
        application = get_application_for_participant(application_id=pk)
        _check_application_participant(request.user, application)
        return success_response(
            data=ApplicationSerializer(application, context={"request": request}).data,
            message="Application details fetched.",
        )


class WithdrawApplicationView(APIView):
    """Withdraw a submitted application (applicant only)."""

    permission_classes = (IsJobSeeker,)

    @extend_schema(tags=["Applications"], request=None, responses={200: ApplicationSerializer})
    def post(self, request, pk: int):
        application = get_application_for_participant(application_id=pk)
        updated = withdraw_application(
            application=application, applicant=request.user, request=request
        )
        return success_response(
            data=ApplicationSerializer(updated, context={"request": request}).data,
            message="Application withdrawn.",
        )


class ApplicationStatusUpdateView(APIView):
    """Update application status and trigger candidate notification + email (Employer owner)."""

    permission_classes = (IsEmployer,)

    @extend_schema(tags=["Applications"], request=ApplicationStatusUpdateSerializer, responses={200: ApplicationSerializer})
    def patch(self, request, pk: int):
        application = get_application_for_participant(application_id=pk)
        if application.job.company_id != request.user.employer_profile.company_id:
            raise PermissionDenied("You do not own the job for this application.")

        serializer = ApplicationStatusUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = update_application_status(
            application=application,
            employer_user=request.user,
            new_status=serializer.validated_data["status"],
            note=serializer.validated_data.get("note", ""),
            employer_notes=serializer.validated_data.get("employer_notes"),
            request=request,
        )
        return success_response(
            data=ApplicationSerializer(updated, context={"request": request}).data,
            message=f"Application marked as {updated.status}.",
        )


class ApplicationResumeDownloadView(APIView):
    """Download the immutable resume snapshot attached to an application."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(tags=["Applications"], responses={200: OpenApiTypes.BINARY})
    def get(self, request, pk: int):
        application = get_application_for_participant(application_id=pk)
        _check_application_participant(request.user, application)
        if not application.resume_snapshot:
            return success_response(
                data={},
                message="No resume attached to this application.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        try:
            fh = application.resume_snapshot.open("rb")
        except FileNotFoundError:
            return success_response(
                data={},
                message="Resume snapshot file not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return FileResponse(
            fh,
            as_attachment=True,
            filename=application.resume_original_filename or "resume.pdf",
            content_type=application.resume_mime_type or "application/pdf",
        )


class EmployerApplicantsListView(generics.ListAPIView):
    """Employer views applicants across their company's jobs or a specific job."""

    serializer_class = ApplicationSerializer
    permission_classes = (IsEmployer,)

    @extend_schema(tags=["Employer"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.serializer_class.Meta.model.objects.none()
        job_id = self.kwargs.get("job_id") or self.request.query_params.get("job")
        parsed_job_id = int(job_id) if job_id and str(job_id).isdigit() else None
        if parsed_job_id is not None:
            get_object_or_404(
                Job, pk=parsed_job_id, company=self.request.user.employer_profile.company
            )
        return get_employer_applicants(
            company=self.request.user.employer_profile.company,
            job_id=parsed_job_id,
            status_filter=self.request.query_params.get("status"),
            search=self.request.query_params.get("q"),
        )
