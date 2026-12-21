"""Read-only database selectors for accounts and platform statistics."""
from django.db.models import Count, Q, QuerySet

from core.choices import ApprovalStatus, JobStatus, UserRole

from .models import AuditLog, User


def get_user_by_email(email: str) -> User | None:
    """Fetch active/non-deleted user case-insensitively by email."""
    return User.objects.filter(email__iexact=(email or "").strip()).first()


def list_users_for_admin(*, role: str | None = None, search: str | None = None, is_active: bool | None = None) -> QuerySet[User]:
    """Query users for admin management."""
    qs = User.objects.all().order_by("-created_at")
    if role:
        qs = qs.filter(role=role)
    if is_active is not None:
        qs = qs.filter(is_active=is_active)
    if search:
        term = search.strip()
        qs = qs.filter(
            Q(email__icontains=term)
            | Q(full_name__icontains=term)
            | Q(first_name__icontains=term)
            | Q(last_name__icontains=term)
            | Q(mobile__icontains=term)
            | Q(phone__icontains=term)
        )
    return qs


def get_public_platform_stats() -> dict:
    """Return aggregated platform totals for homepage counters."""
    from companies.models import Company
    from jobs.models import Job
    from applications.models import Application

    total_active_jobs = Job.objects.filter(status=JobStatus.ACTIVE, is_approved=True).count()
    total_companies = Company.objects.filter(approval_status=ApprovalStatus.APPROVED).count()
    total_users = User.objects.filter(is_active=True).count()
    total_applications = Application.objects.count()
    return {
        "total_active_jobs": total_active_jobs,
        "total_companies": total_companies,
        "total_users": total_users,
        "total_applications": total_applications,
    }


def get_admin_platform_stats() -> dict:
    """Return detailed platform breakdown for Admin dashboard."""
    from companies.models import Company
    from jobs.models import Job
    from applications.models import Application

    role_counts = {
        row["role"]: row["count"]
        for row in User.objects.values("role").annotate(count=Count("id"))
    }
    job_status_counts = {
        row["status"]: row["count"]
        for row in Job.objects.values("status").annotate(count=Count("id"))
    }
    company_status_counts = {
        row["approval_status"]: row["count"]
        for row in Company.objects.values("approval_status").annotate(count=Count("id"))
    }
    recent_audits = list(
        AuditLog.objects.select_related("actor")
        .values("id", "action", "target_type", "target_id", "actor__email", "ip_address", "created_at")[:15]
    )
    return {
        "users": {
            "total": User.objects.count(),
            "verified": User.objects.filter(is_email_verified=True).count(),
            "by_role": role_counts,
        },
        "companies": {
            "total": Company.objects.count(),
            "by_status": company_status_counts,
        },
        "jobs": {
            "total": Job.objects.count(),
            "pending_moderation": Job.objects.filter(is_approved=False).count(),
            "by_status": job_status_counts,
        },
        "applications": {
            "total": Application.objects.count(),
        },
        "recent_audit_logs": recent_audits,
    }
