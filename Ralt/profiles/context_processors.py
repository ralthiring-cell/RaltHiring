"""Template context processor exposing live user profile, initials, sidebar counts, and cached site counters."""
from django.core.cache import cache
from django.utils import timezone

from core.choices import ApplicationStatus, ApprovalStatus, JobStatus, UserRole


def _get_site_counters() -> dict:
    """Return cached (5-min TTL) site-wide public counters."""
    cached = cache.get("ralt_site_counters")
    if cached is not None:
        return cached

    from accounts.models import User
    from companies.models import Company
    from jobs.models import Job

    now = timezone.now()
    counters = {
        "site_active_jobs_count": Job.objects.filter(
            status=JobStatus.ACTIVE,
            is_approved=True,
            expires_at__gt=now,
        ).count(),
        "site_companies_count": Company.objects.filter(
            approval_status=ApprovalStatus.APPROVED,
        ).count(),
        "site_candidates_count": User.objects.filter(
            role=UserRole.JOB_SEEKER,
            is_active=True,
        ).count(),
    }
    cache.set("ralt_site_counters", counters, timeout=300)
    return counters


def _compute_initials(name: str, email: str = "") -> str:
    parts = (name or "").strip().split()
    if len(parts) >= 2:
        return f"{parts[0][0]}{parts[-1][0]}".upper()
    if parts:
        return parts[0][:2].upper()
    return (email[:2] or "U").upper()


def ralt_user_context(request) -> dict:
    """Provide authenticated user's real profile data and sidebar badge counts."""
    site_counters = _get_site_counters()
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return {
            **site_counters,
            "nav_user_name": "",
            "nav_user_email": "",
            "nav_user_initials": "",
            "nav_user_photo_url": "",
            "candidate_apps_count": 0,
            "candidate_saved_count": 0,
            "candidate_unread_notifs_count": 0,
            "candidate_profile_completion": 0,
            "candidate_recent_notifs": [],
            "candidate_resume": None,
            "employer_company": None,
            "employer_designation": "",
            "employer_jobs_count": 0,
            "employer_unviewed_applicants_count": 0,
            "employer_unread_notifs_count": 0,
            "employer_recent_notifs": [],
            "employer_plan_name": "Free",
            "employer_job_limit": 3,
            "employer_jobs_used": 0,
            "employer_company_completion": 0,
        }

    display_name = (user.full_name or f"{user.first_name} {user.last_name}").strip() or user.email
    initials = _compute_initials(display_name, user.email)
    photo_url = ""
    apps_count = 0
    saved_count = 0
    unread_notifs = 0
    profile_completion = 0
    recent_notifs = []
    candidate_resume = None

    employer_company = None
    employer_designation = ""
    employer_jobs_count = 0
    employer_unviewed_applicants_count = 0
    employer_unread_notifs_count = 0
    employer_recent_notifs = []
    employer_plan_name = "Free"
    employer_job_limit = 3
    employer_jobs_used = 0
    employer_company_completion = 0

    if user.role == UserRole.JOB_SEEKER:
        from applications.models import Application
        from jobs.models import SavedJob
        from notifications.models import Notification
        from profiles.models import JobSeekerProfile, Resume

        profile, _ = JobSeekerProfile.objects.get_or_create(user=user)
        if profile.photo:
            photo_url = profile.photo.url
        profile_completion = profile.profile_completion
        candidate_resume = Resume.objects.filter(profile=profile).first()
        apps_count = Application.objects.filter(applicant=user).count()
        saved_count = SavedJob.objects.filter(user=user, job__is_deleted=False).count()
        unread_notifs = Notification.objects.filter(recipient=user, is_read=False).count()
        recent_notifs = list(
            Notification.objects.filter(recipient=user).order_by("-created_at")[:5]
        )
    elif user.role == UserRole.EMPLOYER:
        from applications.models import Application
        from companies.selectors import get_or_create_employer_profile
        from jobs.models import Job
        from notifications.models import Notification

        emp_profile = get_or_create_employer_profile(user)
        employer_company = emp_profile.company
        employer_designation = emp_profile.designation or ""
        if emp_profile.photo:
            photo_url = emp_profile.photo.url
        employer_jobs_count = Job.objects.filter(company=employer_company).count()
        employer_jobs_used = employer_jobs_count
        employer_unviewed_applicants_count = (
            Application.objects.filter(job__company=employer_company, viewed_at__isnull=True)
            .exclude(status=ApplicationStatus.WITHDRAWN)
            .count()
        )
        employer_unread_notifs_count = Notification.objects.filter(
            recipient=user, is_read=False
        ).count()
        employer_recent_notifs = list(
            Notification.objects.filter(recipient=user).order_by("-created_at")[:5]
        )
        employer_plan_name = employer_company.plan_name
        employer_job_limit = employer_company.job_limit
        employer_company_completion = employer_company.profile_completion

    return {
        **site_counters,
        "nav_user_name": display_name,
        "nav_user_email": user.email,
        "nav_user_initials": initials,
        "nav_user_photo_url": photo_url,
        "candidate_apps_count": apps_count,
        "candidate_saved_count": saved_count,
        "candidate_unread_notifs_count": unread_notifs,
        "candidate_profile_completion": profile_completion,
        "candidate_recent_notifs": recent_notifs,
        "candidate_resume": candidate_resume,
        "employer_company": employer_company,
        "employer_designation": employer_designation,
        "employer_jobs_count": employer_jobs_count,
        "employer_unviewed_applicants_count": employer_unviewed_applicants_count,
        "employer_unread_notifs_count": employer_unread_notifs_count,
        "employer_recent_notifs": employer_recent_notifs,
        "employer_plan_name": employer_plan_name,
        "employer_job_limit": employer_job_limit,
        "employer_jobs_used": employer_jobs_used,
        "employer_company_completion": employer_company_completion,
    }
