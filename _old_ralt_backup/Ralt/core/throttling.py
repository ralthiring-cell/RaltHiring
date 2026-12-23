"""Scoped rate-limiting throttle classes."""
from rest_framework.throttling import SimpleRateThrottle


class _IPOrUserThrottle(SimpleRateThrottle):
    """Rate limit authenticated users by ID and anonymous users by IP."""

    def get_cache_key(self, request, view):
        if request.user and request.user.is_authenticated:
            ident = f"user:{request.user.pk}"
        else:
            ident = f"ip:{self.get_ident(request)}"
        return self.cache_format % {"scope": self.scope, "ident": ident}


class LoginRateThrottle(SimpleRateThrottle):
    """Strictly limit login attempts to 5/min per IP."""

    scope = "login"

    def get_cache_key(self, request, view):
        ident = self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}


class RegisterRateThrottle(SimpleRateThrottle):
    scope = "register"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class ApplyRateThrottle(_IPOrUserThrottle):
    scope = "apply"


class ResumeUploadRateThrottle(_IPOrUserThrottle):
    scope = "resume_upload"


class SearchRateThrottle(_IPOrUserThrottle):
    scope = "search"


class PasswordResetRateThrottle(SimpleRateThrottle):
    scope = "password_reset"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}
