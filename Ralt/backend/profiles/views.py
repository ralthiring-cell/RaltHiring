"""Thin DRF API views for job seeker profile management and private signed resume downloads."""

from __future__ import annotations

from django.http import FileResponse
from drf_spectacular.utils import extend_schema
from rest_framework import status as http_status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core.exceptions import NotFoundAppError, ValidationAppError
from core.permissions import IsJobSeeker
from core.responses import api_response
from profiles import selectors, services
from profiles.serializers import (
    CandidateSkillInputSerializer,
    CandidateSkillOutputSerializer,
    EducationInputSerializer,
    EducationOutputSerializer,
    EducationPatchSerializer,
    JobSeekerProfileOutputSerializer,
    PhotoUploadInputSerializer,
    ProfileUpdateInputSerializer,
    ResumeOutputSerializer,
    ResumeUploadInputSerializer,
    WorkExperienceInputSerializer,
    WorkExperienceOutputSerializer,
    WorkExperiencePatchSerializer,
)


class MyProfileView(APIView):
    permission_classes = [IsJobSeeker]

    @extend_schema(tags=["Profiles"], responses={200: JobSeekerProfileOutputSerializer})
    def get(self, request: Request) -> Response:
        profile = selectors.get_or_create_profile_with_details(request.user)
        return api_response(JobSeekerProfileOutputSerializer(profile).data)

    @extend_schema(
        tags=["Profiles"],
        request=ProfileUpdateInputSerializer,
        responses={200: JobSeekerProfileOutputSerializer},
    )
    def patch(self, request: Request) -> Response:
        serializer = ProfileUpdateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = selectors.get_or_create_profile_with_details(request.user)
        services.update_profile(
            profile=profile, data=serializer.validated_data, request=request._request
        )
        fresh = selectors.get_or_create_profile_with_details(request.user)
        return api_response(JobSeekerProfileOutputSerializer(fresh).data)


class MyProfilePhotoView(APIView):
    permission_classes = [IsJobSeeker]
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(tags=["Profiles"], request=PhotoUploadInputSerializer)
    def post(self, request: Request) -> Response:
        serializer = PhotoUploadInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = selectors.get_or_create_profile_with_details(request.user)
        services.upload_profile_photo(profile=profile, photo_file=serializer.validated_data["photo"])
        return api_response(
            {
                "photo_url": profile.photo.url if profile.photo else None,
                "profile_completion_pct": profile.profile_completion_pct,
            }
        )


class MyResumesView(APIView):
    permission_classes = [IsJobSeeker]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    @extend_schema(tags=["Profiles"], responses={200: ResumeOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        profile = selectors.get_or_create_profile_with_details(request.user)
        resumes = selectors.get_user_resumes(profile)
        return api_response(ResumeOutputSerializer(resumes, many=True).data)

    @extend_schema(
        tags=["Profiles"],
        request=ResumeUploadInputSerializer,
        responses={201: ResumeOutputSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = ResumeUploadInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = selectors.get_or_create_profile_with_details(request.user)
        resume = services.upload_resume(
            profile=profile,
            title=serializer.validated_data.get("title", ""),
            uploaded_file=serializer.validated_data["file"],
            is_default=serializer.validated_data.get("is_default", False),
            request=request._request,
        )
        return api_response(ResumeOutputSerializer(resume).data, status=http_status.HTTP_201_CREATED)


class MyResumeDetailView(APIView):
    permission_classes = [IsJobSeeker]

    @extend_schema(tags=["Profiles"], summary="Soft delete resume")
    def delete(self, request: Request, resume_id: int) -> Response:
        profile = selectors.get_or_create_profile_with_details(request.user)
        services.delete_resume(profile=profile, resume_id=resume_id)
        return api_response({"deleted": True})


class MyResumeSetDefaultView(APIView):
    permission_classes = [IsJobSeeker]

    @extend_schema(tags=["Profiles"], responses={200: ResumeOutputSerializer})
    def post(self, request: Request, resume_id: int) -> Response:
        profile = selectors.get_or_create_profile_with_details(request.user)
        resume = services.set_default_resume(profile=profile, resume_id=resume_id)
        return api_response(ResumeOutputSerializer(resume).data)


class MyResumeDownloadUrlView(APIView):
    permission_classes = [IsJobSeeker]

    @extend_schema(tags=["Profiles"], summary="Mint short-lived signed URL for private resume")
    def get(self, request: Request, resume_id: int) -> Response:
        profile = selectors.get_or_create_profile_with_details(request.user)
        resume = selectors.get_resume_for_profile(profile, resume_id)
        if resume is None:
            raise NotFoundAppError("Resume not found.")
        return api_response(services.generate_signed_resume_url(resume=resume, requester_id=request.user.id))


class PrivateResumeDownloadView(APIView):
    """Serve private resume bytes ONLY when a valid, unexpired cryptographic signature is supplied."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(tags=["Profiles"], summary="Download private resume via signed token")
    def get(self, request: Request):
        token = request.query_params.get("token", "").strip()
        if not token:
            raise ValidationAppError("Signed download token is required.")
        resume = services.resolve_signed_resume_token(token)
        file_handle = resume.file.open("rb")
        response = FileResponse(
            file_handle,
            as_attachment=True,
            filename=resume.original_filename,
            content_type=resume.mime_type,
        )
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        return response


class MySkillsView(APIView):
    permission_classes = [IsJobSeeker]

    @extend_schema(tags=["Profiles"], responses={200: CandidateSkillOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        profile = selectors.get_or_create_profile_with_details(request.user)
        return api_response(CandidateSkillOutputSerializer(profile.skill_entries.all(), many=True).data)

    @extend_schema(
        tags=["Profiles"],
        request=CandidateSkillInputSerializer,
        responses={201: CandidateSkillOutputSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = CandidateSkillInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = selectors.get_or_create_profile_with_details(request.user)
        entry = services.upsert_candidate_skill(profile=profile, **serializer.validated_data)
        return api_response(
            CandidateSkillOutputSerializer(entry).data, status=http_status.HTTP_201_CREATED
        )


class MySkillDetailView(APIView):
    permission_classes = [IsJobSeeker]

    @extend_schema(tags=["Profiles"], summary="Remove skill from profile")
    def delete(self, request: Request, entry_id: int) -> Response:
        profile = selectors.get_or_create_profile_with_details(request.user)
        services.remove_candidate_skill(profile=profile, entry_id=entry_id)
        return api_response({"deleted": True})


class MyEducationView(APIView):
    permission_classes = [IsJobSeeker]

    @extend_schema(tags=["Profiles"], responses={200: EducationOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        profile = selectors.get_or_create_profile_with_details(request.user)
        return api_response(EducationOutputSerializer(profile.education_entries.all(), many=True).data)

    @extend_schema(
        tags=["Profiles"],
        request=EducationInputSerializer,
        responses={201: EducationOutputSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = EducationInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = selectors.get_or_create_profile_with_details(request.user)
        entry = services.create_education(profile=profile, data=serializer.validated_data)
        return api_response(EducationOutputSerializer(entry).data, status=http_status.HTTP_201_CREATED)


class MyEducationDetailView(APIView):
    permission_classes = [IsJobSeeker]

    @extend_schema(
        tags=["Profiles"],
        request=EducationPatchSerializer,
        responses={200: EducationOutputSerializer},
    )
    def patch(self, request: Request, entry_id: int) -> Response:
        serializer = EducationPatchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = selectors.get_or_create_profile_with_details(request.user)
        entry = services.update_education(
            profile=profile, entry_id=entry_id, data=serializer.validated_data
        )
        return api_response(EducationOutputSerializer(entry).data)

    @extend_schema(tags=["Profiles"], summary="Delete education entry")
    def delete(self, request: Request, entry_id: int) -> Response:
        profile = selectors.get_or_create_profile_with_details(request.user)
        services.delete_education(profile=profile, entry_id=entry_id)
        return api_response({"deleted": True})


class MyExperienceView(APIView):
    permission_classes = [IsJobSeeker]

    @extend_schema(tags=["Profiles"], responses={200: WorkExperienceOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        profile = selectors.get_or_create_profile_with_details(request.user)
        return api_response(
            WorkExperienceOutputSerializer(profile.experience_entries.all(), many=True).data
        )

    @extend_schema(
        tags=["Profiles"],
        request=WorkExperienceInputSerializer,
        responses={201: WorkExperienceOutputSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = WorkExperienceInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = selectors.get_or_create_profile_with_details(request.user)
        entry = services.create_experience(profile=profile, data=serializer.validated_data)
        return api_response(
            WorkExperienceOutputSerializer(entry).data, status=http_status.HTTP_201_CREATED
        )


class MyExperienceDetailView(APIView):
    permission_classes = [IsJobSeeker]

    @extend_schema(
        tags=["Profiles"],
        request=WorkExperiencePatchSerializer,
        responses={200: WorkExperienceOutputSerializer},
    )
    def patch(self, request: Request, entry_id: int) -> Response:
        serializer = WorkExperiencePatchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = selectors.get_or_create_profile_with_details(request.user)
        entry = services.update_experience(
            profile=profile, entry_id=entry_id, data=serializer.validated_data
        )
        return api_response(WorkExperienceOutputSerializer(entry).data)

    @extend_schema(tags=["Profiles"], summary="Delete work experience entry")
    def delete(self, request: Request, entry_id: int) -> Response:
        profile = selectors.get_or_create_profile_with_details(request.user)
        services.delete_experience(profile=profile, entry_id=entry_id)
        return api_response({"deleted": True})
