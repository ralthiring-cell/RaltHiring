"""Role-based and object-level permission classes for RaltHiring."""
from rest_framework.permissions import SAFE_METHODS, BasePermission

from core.choices import UserRole


class IsJobSeeker(BasePermission):
    message = "Only job seekers can perform this action."

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(user and user.is_authenticated and user.role == UserRole.JOB_SEEKER)


class IsEmployer(BasePermission):
    message = "Only employers/recruiters can perform this action."

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(user and user.is_authenticated and user.role == UserRole.EMPLOYER)


class IsAdminRole(BasePermission):
    message = "Administrator privileges are required."

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (user.role == UserRole.ADMIN or user.is_superuser)
        )


class IsEmployerOrAdmin(BasePermission):
    message = "Only employers or administrators can perform this action."

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (user.role in (UserRole.EMPLOYER, UserRole.ADMIN) or user.is_superuser)
        )


class IsVerifiedUser(BasePermission):
    message = "Email verification is required to perform this action."

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and getattr(user, "is_email_verified", False)
        )


# Convenient aliases matching RBAC naming conventions
IsAdmin = IsAdminRole
IsVerified = IsVerifiedUser


class IsOwnerOrReadOnly(BasePermission):
    """Allow safe methods to all, mutations only to object owner or admin."""

    def has_object_permission(self, request, view, obj) -> bool:
        if request.method in SAFE_METHODS:
            return True
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.role == UserRole.ADMIN or user.is_superuser:
            return True
        owner = getattr(obj, "user", None) or getattr(obj, "posted_by", None) or getattr(obj, "reviewer", None)
        if owner is not None:
            return owner == user
        profile = getattr(obj, "profile", None)
        if profile is not None:
            return profile.user == user
        return False


class IsJobCompanyOwner(BasePermission):
    """Object-level check ensuring an employer owns the job's company."""

    message = "You do not have permission to manage jobs for this company."

    def has_object_permission(self, request, view, obj) -> bool:
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.role == UserRole.ADMIN or user.is_superuser:
            return True
        if user.role != UserRole.EMPLOYER:
            return False
        employer_profile = getattr(user, "employer_profile", None)
        if employer_profile is None:
            return False
        return obj.company_id == employer_profile.company_id


class IsCompanyEmployerOwner(BasePermission):
    """Object-level check ensuring an employer belongs to the target company."""

    message = "You do not have permission to modify this company."

    def has_object_permission(self, request, view, obj) -> bool:
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.role == UserRole.ADMIN or user.is_superuser:
            return True
        employer_profile = getattr(user, "employer_profile", None)
        return bool(employer_profile and employer_profile.company_id == obj.id)
