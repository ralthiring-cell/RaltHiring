"""Template context processor exposing live user profile, initials, and sidebar counts."""
from core.choices import UserRole


def _compute_initials(name: str, email: str = "") -> str:
    parts = (name or "").strip().split()
    if len(parts) >= 2:
        return f"{parts[0][0]}{parts[-1][0]}".upper()
    if parts:
        return parts[0][:2].upper()
    return (email[:2] or "U").upper()


def ralt_user_context(request) -> dict:
    """Provide authenticated user's real profile data and sidebar badge counts."""
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return {
            "nav_user_name": "",
            "nav_user_email": "",
            "nav_user_initials": "",
            "nav_user_photo_url": "",
            "candidate_apps_count": 0,
            "candidate_saved_count": 0,
            "candidate_unread_notifs_count": 0,
            "candidate_profile_completion": 0,
            "candidate_recent_notifs": [],
        }

    display_name = (user.full_name or f"{user.first_name} {user.last_name}").strip() or user.email
    initials = _compute_initials(display_name, user.email)
    photo_url = ""
    apps_count = 0
    saved_count = 0
    unread_notifs = 0
    profile_completion = 0
    recent_notifs = []

    if user.role == UserRole.JOB_SEEKER:
        from applications.models import Application
        from jobs.models import SavedJob
        from notifications.models import Notification
        from profiles.models import JobSeekerProfile

        profile, _ = JobSeekerProfile.objects.get_or_create(user=user)
        if profile.photo:
            photo_url = profile.photo.url
        profile_completion = profile.profile_completion
        apps_count = Application.objects.filter(applicant=user).count()
        saved_count = SavedJob.objects.filter(user=user, job__is_deleted=False).count()
        unread_notifs = Notification.objects.filter(recipient=user, is_read=False).count()
        recent_notifs = list(
            Notification.objects.filter(recipient=user).order_by("-created_at")[:5]
        )

    return {
        "nav_user_name": display_name,
        "nav_user_email": user.email,
        "nav_user_initials": initials,
        "nav_user_photo_url": photo_url,
        "candidate_apps_count": apps_count,
        "candidate_saved_count": saved_count,
        "candidate_unread_notifs_count": unread_notifs,
        "candidate_profile_completion": profile_completion,
        "candidate_recent_notifs": recent_notifs,
    }
