"""Read-only selectors for job seeker profiles (optimized with prefetch_related)."""

from __future__ import annotations

from django.db.models import Prefetch, QuerySet

from accounts.models import User
from profiles.models import (
    CandidateSkill,
    Education,
    JobSeekerProfile,
    Resume,
    WorkExperience,
)


def get_or_create_profile_with_details(user: User) -> JobSeekerProfile:
    """Fetch a job seeker profile with all nested relations in minimal queries (zero N+1)."""
    profile, _ = JobSeekerProfile.objects.get_or_create(user=user)
    return (
        JobSeekerProfile.objects.select_related("user", "location")
        .prefetch_related(
            Prefetch("skill_entries", queryset=CandidateSkill.objects.select_related("skill")),
            Prefetch(
                "education_entries",
                queryset=Education.objects.select_related("education_level"),
            ),
            Prefetch("experience_entries", queryset=WorkExperience.objects.all()),
            Prefetch("resumes", queryset=Resume.objects.all()),
        )
        .get(pk=profile.pk)
    )


def get_user_resumes(profile: JobSeekerProfile) -> QuerySet[Resume]:
    return Resume.objects.filter(profile=profile).order_by("-is_default", "-created_at")


def get_resume_for_profile(profile: JobSeekerProfile, resume_id: int) -> Resume | None:
    return Resume.objects.filter(profile=profile, pk=resume_id).first()
