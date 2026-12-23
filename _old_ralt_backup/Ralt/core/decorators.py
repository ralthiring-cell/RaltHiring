"""Role-based decorators for Django SSR views."""
from functools import wraps

from django.http import HttpResponseForbidden

from core.choices import UserRole


def candidate_required(view_func):
    """Allow only authenticated Job Seekers; return 403 Forbidden otherwise."""

    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated or request.user.role != UserRole.JOB_SEEKER:
            return HttpResponseForbidden("Forbidden: Candidate access only.")
        return view_func(request, *args, **kwargs)

    return _wrapped


def employer_required(view_func):
    """Allow only authenticated Employers; return 403 Forbidden otherwise."""

    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated or request.user.role != UserRole.EMPLOYER:
            return HttpResponseForbidden("Forbidden: Employer access only.")
        return view_func(request, *args, **kwargs)

    return _wrapped
