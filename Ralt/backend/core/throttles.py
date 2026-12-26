"""Scoped DRF throttle classes protecting sensitive and high-traffic endpoints."""

from __future__ import annotations

from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


class LoginRateThrottle(AnonRateThrottle):
    scope = "login"


class RegisterRateThrottle(AnonRateThrottle):
    scope = "register"


class OTPRateThrottle(UserRateThrottle):
    scope = "otp"


class ApplyRateThrottle(UserRateThrottle):
    scope = "apply"


class SearchRateThrottle(AnonRateThrottle):
    scope = "search"
