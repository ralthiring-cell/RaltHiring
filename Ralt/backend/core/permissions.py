"""RBAC and object-level permission classes enforcing least-privilege access."""

from __future__ import annotations

from typing import Any

from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

STAFF_ROLES = {"moderator", "super_admin"}
ADMIN_PANEL_ROLES = {"recruiter", "moderator", "super_admin"}


def _is_active_unblocked(request: Request) -> bool:
    user = request.user
    return bool(
        user
        and user.is_authenticated
        and getattr(user, "is_active", False)
        and not getattr(user, "is_blocked", False)
        and not getattr(user, "is_deleted", False)
    )


class IsActiveUser(BasePermission):
    """Require an authenticated, active, non-blocked, non-deleted account."""

    message = "Your account is inactive or blocked."

    def has_permission(self, request: Request, view: APIView) -> bool:
        return _is_active_unblocked(request)


class IsJobSeeker(BasePermission):
    message = "This action is restricted to job seeker accounts."

    def has_permission(self, request: Request, view: APIView) -> bool:
        return _is_active_unblocked(request) and request.user.role == "job_seeker"


class IsRecruiter(BasePermission):
    message = "This action is restricted to recruiter accounts."

    def has_permission(self, request: Request, view: APIView) -> bool:
        return _is_active_unblocked(request) and request.user.role == "recruiter"


class IsModerator(BasePermission):
    message = "This action is restricted to moderators and super admins."

    def has_permission(self, request: Request, view: APIView) -> bool:
        return _is_active_unblocked(request) and request.user.role in STAFF_ROLES


class IsSuperAdmin(BasePermission):
    message = "This action is restricted to super admins."

    def has_permission(self, request: Request, view: APIView) -> bool:
        return _is_active_unblocked(request) and request.user.role == "super_admin"


class IsRecruiterOrStaff(BasePermission):
    """Allow recruiters, moderators, and super admins into the admin panel."""

    message = "Admin or recruiter privileges are required."

    def has_permission(self, request: Request, view: APIView) -> bool:
        return _is_active_unblocked(request) and request.user.role in ADMIN_PANEL_ROLES


class IsOwnerOrStaff(BasePermission):
    """Object-level check restricting access to the owning user or staff roles."""

    def has_permission(self, request: Request, view: APIView) -> bool:
        return _is_active_unblocked(request)

    def has_object_permission(self, request: Request, view: APIView, obj: Any) -> bool:
        if request.user.role in STAFF_ROLES:
            return True
        owner = getattr(obj, "user", None) or getattr(obj, "candidate", None)
        if owner is not None:
            return owner == request.user
        profile = getattr(obj, "profile", None)
        if profile is not None:
            return getattr(profile, "user_id", None) == request.user.id
        return obj == request.user


class IsCompanyScopedRecruiterOrStaff(BasePermission):
    """Ensure recruiters can only access objects belonging to their own company (IDOR defense)."""

    message = "You can only manage records belonging to your company."

    def has_permission(self, request: Request, view: APIView) -> bool:
        if not _is_active_unblocked(request):
            return False
        if request.user.role in STAFF_ROLES:
            return True
        return request.user.role == "recruiter" and hasattr(request.user, "recruiter_profile")

    def has_object_permission(self, request: Request, view: APIView, obj: Any) -> bool:
        if request.user.role in STAFF_ROLES:
            return True
        rec_profile = getattr(request.user, "recruiter_profile", None)
        if rec_profile is None:
            return False
        # Support Company, Job, or Application objects cleanly
        if hasattr(obj, "company_id"):
            return obj.company_id == rec_profile.company_id
        if hasattr(obj, "job") and hasattr(obj.job, "company_id"):
            return obj.job.company_id == rec_profile.company_id
        return obj.pk == rec_profile.company_id
