"""Job Seeker profile, skills, education, work experience, and resume API views."""
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.views import APIView

from core.permissions import IsJobSeeker
from core.responses import success_response

from .models import Resume
from .selectors import get_or_create_seeker_profile
from .serializers import (
    EducationSerializer,
    JobSeekerProfileSerializer,
    JobSeekerProfileUpdateSerializer,
    ProfileSkillsSyncSerializer,
    ResumeSerializer,
    ResumeUploadSerializer,
    WorkExperienceSerializer,
)
from .services import (
    create_education,
    create_experience,
    delete_education,
    delete_experience,
    delete_resume,
    set_primary_resume,
    sync_seeker_skills,
    update_education,
    update_experience,
    update_seeker_profile,
    upload_resume,
    remove_seeker_skill,
)


class MyProfileView(APIView):
    """Retrieve or update the authenticated Job Seeker's full profile."""

    permission_classes = (IsJobSeeker,)

    @extend_schema(tags=["Profile"], responses={200: JobSeekerProfileSerializer})
    def get(self, request):
        profile = get_or_create_seeker_profile(request.user)
        return success_response(
            data=JobSeekerProfileSerializer(profile).data,
            message="Profile fetched successfully.",
        )

    @extend_schema(tags=["Profile"], request=JobSeekerProfileUpdateSerializer, responses={200: JobSeekerProfileSerializer})
    def patch(self, request):
        serializer = JobSeekerProfileUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        profile = update_seeker_profile(
            user=request.user, validated_data=serializer.validated_data
        )
        return success_response(
            data=JobSeekerProfileSerializer(profile).data,
            message="Profile updated successfully.",
        )


class MySkillsView(APIView):
    """Replace/sync skills on Job Seeker profile."""

    permission_classes = (IsJobSeeker,)

    @extend_schema(tags=["Profile"], request=ProfileSkillsSyncSerializer, responses={200: JobSeekerProfileSerializer})
    def put(self, request):
        serializer = ProfileSkillsSyncSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = get_or_create_seeker_profile(request.user)
        sync_seeker_skills(
            profile=profile, skill_names=serializer.validated_data["skills"]
        )
        profile = get_or_create_seeker_profile(request.user)
        return success_response(
            data=JobSeekerProfileSerializer(profile).data,
            message="Skills updated successfully.",
        )


class MySkillDeleteView(APIView):
    """Remove a single skill from Job Seeker profile."""

    permission_classes = (IsJobSeeker,)

    @extend_schema(tags=["Profile"], responses={200: OpenApiTypes.OBJECT})
    def delete(self, request, skill_id: int):
        profile = get_or_create_seeker_profile(request.user)
        remove_seeker_skill(profile=profile, skill_id=skill_id)
        return success_response(data={}, message="Skill removed from profile.")


class EducationListCreateView(APIView):
    """List or create education records for authenticated Job Seeker."""

    permission_classes = (IsJobSeeker,)

    @extend_schema(tags=["Profile"], responses={200: EducationSerializer(many=True)})
    def get(self, request):
        profile = get_or_create_seeker_profile(request.user)
        data = EducationSerializer(profile.educations.all(), many=True).data
        return success_response(data=data, message="Education records fetched.")

    @extend_schema(tags=["Profile"], request=EducationSerializer, responses={201: EducationSerializer})
    def post(self, request):
        serializer = EducationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = get_or_create_seeker_profile(request.user)
        edu = create_education(
            profile=profile, validated_data=serializer.validated_data
        )
        return success_response(
            data=EducationSerializer(edu).data,
            message="Education entry added.",
            status_code=status.HTTP_201_CREATED,
        )


class EducationDetailView(APIView):
    """Update or delete a specific education record owned by authenticated Job Seeker."""

    permission_classes = (IsJobSeeker,)

    @extend_schema(tags=["Profile"], request=EducationSerializer, responses={200: EducationSerializer})
    def patch(self, request, pk: int):
        profile = get_or_create_seeker_profile(request.user)
        edu = get_object_or_404(profile.educations, pk=pk)
        serializer = EducationSerializer(edu, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        updated = update_education(
            profile=profile, edu_id=pk, validated_data=serializer.validated_data
        )
        return success_response(
            data=EducationSerializer(updated).data,
            message="Education entry updated.",
        )

    @extend_schema(tags=["Profile"], responses={200: OpenApiTypes.OBJECT})
    def delete(self, request, pk: int):
        profile = get_or_create_seeker_profile(request.user)
        delete_education(profile=profile, edu_id=pk)
        return success_response(data={}, message="Education entry deleted.")


class ExperienceListCreateView(APIView):
    """List or create work experience records for authenticated Job Seeker."""

    permission_classes = (IsJobSeeker,)

    @extend_schema(tags=["Profile"], responses={200: WorkExperienceSerializer(many=True)})
    def get(self, request):
        profile = get_or_create_seeker_profile(request.user)
        data = WorkExperienceSerializer(profile.experiences.all(), many=True).data
        return success_response(data=data, message="Work experience records fetched.")

    @extend_schema(tags=["Profile"], request=WorkExperienceSerializer, responses={201: WorkExperienceSerializer})
    def post(self, request):
        serializer = WorkExperienceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = get_or_create_seeker_profile(request.user)
        exp = create_experience(
            profile=profile, validated_data=serializer.validated_data
        )
        return success_response(
            data=WorkExperienceSerializer(exp).data,
            message="Work experience added.",
            status_code=status.HTTP_201_CREATED,
        )


class ExperienceDetailView(APIView):
    """Update or delete a specific work experience record owned by Job Seeker."""

    permission_classes = (IsJobSeeker,)

    @extend_schema(tags=["Profile"], request=WorkExperienceSerializer, responses={200: WorkExperienceSerializer})
    def patch(self, request, pk: int):
        profile = get_or_create_seeker_profile(request.user)
        exp = get_object_or_404(profile.experiences, pk=pk)
        serializer = WorkExperienceSerializer(exp, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        updated = update_experience(
            profile=profile, exp_id=pk, validated_data=serializer.validated_data
        )
        return success_response(
            data=WorkExperienceSerializer(updated).data,
            message="Work experience updated.",
        )

    @extend_schema(tags=["Profile"], responses={200: OpenApiTypes.OBJECT})
    def delete(self, request, pk: int):
        profile = get_or_create_seeker_profile(request.user)
        delete_experience(profile=profile, exp_id=pk)
        return success_response(data={}, message="Work experience deleted.")


class ResumeListUploadView(APIView):
    """List resumes or upload a validated PDF/DOC/DOCX resume (max 5 MB)."""

    permission_classes = (IsJobSeeker,)
    parser_classes = (MultiPartParser, FormParser)

    @extend_schema(tags=["Profile"], responses={200: ResumeSerializer(many=True)})
    def get(self, request):
        profile = get_or_create_seeker_profile(request.user)
        data = ResumeSerializer(profile.resumes.all(), many=True).data
        return success_response(data=data, message="Resumes fetched.")

    @extend_schema(tags=["Profile"], request=ResumeUploadSerializer, responses={201: ResumeSerializer})
    def post(self, request):
        serializer = ResumeUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = get_or_create_seeker_profile(request.user)
        resume = upload_resume(
            profile=profile,
            uploaded_file=serializer.validated_data["file"],
            title=serializer.validated_data.get("title", ""),
            is_primary=serializer.validated_data.get("is_primary", True),
        )
        return success_response(
            data=ResumeSerializer(resume).data,
            message="Resume uploaded successfully.",
            status_code=status.HTTP_201_CREATED,
        )


class ResumeSetPrimaryView(APIView):
    """Mark one of the seeker's resumes as primary."""

    permission_classes = (IsJobSeeker,)

    @extend_schema(tags=["Profile"], request=None, responses={200: ResumeSerializer})
    def post(self, request, pk: int):
        profile = get_or_create_seeker_profile(request.user)
        resume = set_primary_resume(profile=profile, resume_id=pk)
        return success_response(
            data=ResumeSerializer(resume).data,
            message="Primary resume updated.",
        )


class ResumeDeleteView(APIView):
    """Soft-delete a resume owned by the Job Seeker."""

    permission_classes = (IsJobSeeker,)

    @extend_schema(tags=["Profile"], responses={200: OpenApiTypes.OBJECT})
    def delete(self, request, pk: int):
        profile = get_or_create_seeker_profile(request.user)
        delete_resume(profile=profile, resume_id=pk)
        return success_response(data={}, message="Resume deleted.")


class ResumeDownloadView(APIView):
    """Securely download a resume file owned by the seeker."""

    permission_classes = (IsJobSeeker,)

    @extend_schema(tags=["Profile"], responses={200: OpenApiTypes.BINARY})
    def get(self, request, pk: int):
        profile = get_or_create_seeker_profile(request.user)
        resume = get_object_or_404(Resume, pk=pk, profile=profile)
        return FileResponse(
            resume.file.open("rb"),
            as_attachment=True,
            filename=resume.original_filename,
            content_type=resume.mime_type,
        )
