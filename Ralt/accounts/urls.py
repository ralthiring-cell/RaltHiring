"""Accounts URL routing."""
from django.urls import path

from .views import (
    ChangePasswordView,
    CheckEmailAvailabilityView,
    CustomTokenRefreshView,
    EmployerRegisterView,
    ForgotPasswordView,
    GoogleLoginView,
    JobSeekerRegisterView,
    LoginView,
    LogoutView,
    MeView,
    ResendVerificationEmailView,
    ResetPasswordView,
    UnifiedRegisterView,
    VerifiedUserStatusView,
    VerifyEmailView,
)

urlpatterns = [
    path("register/", UnifiedRegisterView.as_view(), name="register"),
    path("register/seeker/", JobSeekerRegisterView.as_view(), name="register-seeker"),
    path("register/employer/", EmployerRegisterView.as_view(), name="register-employer"),
    path("login/", LoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("token/refresh/", CustomTokenRefreshView.as_view(), name="token-refresh"),
    path("verify-email/", VerifyEmailView.as_view(), name="verify-email"),
    path("resend-verification/", ResendVerificationEmailView.as_view(), name="resend-verification"),
    path("forgot-password/", ForgotPasswordView.as_view(), name="forgot-password"),
    path("reset-password/", ResetPasswordView.as_view(), name="reset-password"),
    path("change-password/", ChangePasswordView.as_view(), name="change-password"),
    path("google/", GoogleLoginView.as_view(), name="google-login"),
    path("me/", MeView.as_view(), name="auth-me"),
    path("check-email/", CheckEmailAvailabilityView.as_view(), name="auth-check-email"),
    path("verified-status/", VerifiedUserStatusView.as_view(), name="auth-verified-status"),
]
