"""Read-only selectors and profile completion calculator for job seekers."""
from .models import JobSeekerProfile


def get_or_create_seeker_profile(user) -> JobSeekerProfile:
    """Return the user's JobSeekerProfile with related data preloaded."""
    profile, _ = JobSeekerProfile.objects.get_or_create(user=user)
    return (
        JobSeekerProfile.objects.select_related("user")
        .prefetch_related("skills", "educations", "experiences", "resumes")
        .get(pk=profile.pk)
    )


def calculate_profile_completion_breakdown(profile: JobSeekerProfile) -> tuple[int, dict[str, bool]]:
    """Delegate completion score and section map to JobSeekerProfile model method."""
    score, status_map, _ = profile.get_completion_details()
    return score, status_map


def calculate_profile_completion(profile: JobSeekerProfile) -> int:
    """Compute completion percentage integer (0-100)."""
    return profile.calculate_completion()
