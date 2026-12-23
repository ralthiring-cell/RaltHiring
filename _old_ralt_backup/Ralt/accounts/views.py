"""Authentication, email check, user profile summary, and Admin user management views."""
from django.contrib import messages
from django.contrib.auth import login as django_login, logout as django_logout
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer

from core.permissions import IsAdminRole, IsVerified
from core.responses import success_response
from core.throttling import (
    LoginRateThrottle,
    PasswordResetRateThrottle,
    RegisterRateThrottle,
)
from core.validators import validate_email_address

from .models import User
from .selectors import (
    get_admin_platform_stats,
    get_public_platform_stats,
    list_users_for_admin,
)
from .serializers import (
    AdminUserManageSerializer,
    ChangePasswordSerializer,
    EmployerRegisterSerializer,
    ForgotPasswordSerializer,
    GoogleLoginSerializer,
    JobSeekerRegisterSerializer,
    LoginSerializer,
    LogoutSerializer,
    MeUpdateSerializer,
    ResendVerificationSerializer,
    ResetPasswordSerializer,
    UnifiedRegisterSerializer,
    UserPublicSerializer,
    VerifyEmailSerializer,
)
from .services import (
    _split_full_name,
    authenticate_user,
    authenticate_with_google,
    change_user_password,
    logout_user,
    record_audit_log,
    register_employer,
    register_job_seeker,
    register_user_unified,
    request_password_reset,
    resend_verification_email,
    reset_password_with_token,
    verify_email_token,
)


def _sync_browser_session(request, user, remember_me: bool = True) -> None:
    """Establish Django session cookie alongside JWT and clear any stale flash messages."""
    http_req = getattr(request, "_request", request)
    if hasattr(http_req, "session"):
        list(messages.get_messages(http_req))
        django_login(http_req, user, backend="django.contrib.auth.backends.ModelBackend")
        http_req.session.set_expiry(30 * 86400 if remember_me else 0)


class UnifiedRegisterView(APIView):
    """Unified Naukri-style registration endpoint for Job Seekers and Employers."""

    permission_classes = (AllowAny,)
    throttle_classes = (RegisterRateThrottle,)

    @extend_schema(tags=["Auth"], request=UnifiedRegisterSerializer, responses={201: OpenApiTypes.OBJECT})
    def post(self, request):
        serializer = UnifiedRegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, tokens = register_user_unified(
            validated_data=serializer.validated_data,
            request=request,
        )
        _sync_browser_session(request, user, remember_me=True)
        return success_response(
            data={
                "access": tokens["access"],
                "refresh": tokens["refresh"],
                "tokens": tokens,
                "user": UserPublicSerializer(user).data,
            },
            message="Account created successfully. Please verify your email.",
            status_code=status.HTTP_201_CREATED,
        )


class JobSeekerRegisterView(APIView):
    """Register a new Job Seeker account."""

    permission_classes = (AllowAny,)
    throttle_classes = (RegisterRateThrottle,)

    @extend_schema(tags=["Auth"], request=JobSeekerRegisterSerializer, responses={201: OpenApiTypes.OBJECT})
    def post(self, request):
        serializer = JobSeekerRegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, tokens = register_job_seeker(
            validated_data=serializer.validated_data,
            request=request,
        )
        _sync_browser_session(request, user, remember_me=True)
        return success_response(
            data={
                "access": tokens["access"],
                "refresh": tokens["refresh"],
                "tokens": tokens,
                "user": UserPublicSerializer(user).data,
            },
            message="Job seeker account created. Please verify your email.",
            status_code=status.HTTP_201_CREATED,
        )


class EmployerRegisterView(APIView):
    """Register a new Employer/Recruiter account and company."""

    permission_classes = (AllowAny,)
    throttle_classes = (RegisterRateThrottle,)

    @extend_schema(tags=["Auth"], request=EmployerRegisterSerializer, responses={201: OpenApiTypes.OBJECT})
    def post(self, request):
        serializer = EmployerRegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, tokens = register_employer(
            validated_data=serializer.validated_data,
            request=request,
        )
        _sync_browser_session(request, user, remember_me=True)
        return success_response(
            data={
                "access": tokens["access"],
                "refresh": tokens["refresh"],
                "tokens": tokens,
                "user": UserPublicSerializer(user).data,
            },
            message="Employer account created. Please verify your email.",
            status_code=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    """Authenticate by email or mobile and return JWT access + refresh tokens."""

    permission_classes = (AllowAny,)
    throttle_classes = (LoginRateThrottle,)

    @extend_schema(tags=["Auth"], request=LoginSerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        remember_me = serializer.validated_data.get("remember_me", False)
        user, tokens = authenticate_user(
            identifier=serializer.validated_data["identifier"],
            password=serializer.validated_data["password"],
            remember_me=remember_me,
            expected_role=serializer.validated_data.get("role") or None,
            request=request,
        )
        _sync_browser_session(request, user, remember_me=remember_me)
        return success_response(
            data={
                "access": tokens["access"],
                "refresh": tokens["refresh"],
                "tokens": tokens,
                "user": UserPublicSerializer(user).data,
            },
            message="Login successful.",
        )


class LogoutView(APIView):
    """Blacklist JWT refresh token on logout."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(tags=["Auth"], request=LogoutSerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        logout_user(
            refresh_token=serializer.validated_data["refresh"],
            user=request.user,
            request=request,
        )
        http_req = getattr(request, "_request", request)
        if hasattr(http_req, "session"):
            django_logout(http_req)
        return success_response(data={}, message="Logged out successfully.")


class CustomTokenRefreshView(APIView):
    """Refresh JWT access token with unified envelope."""

    permission_classes = (AllowAny,)

    @extend_schema(tags=["Auth"], request=TokenRefreshSerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request):
        serializer = TokenRefreshSerializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
        except TokenError as exc:
            raise InvalidToken(exc.args[0] if exc.args else "Token is invalid or expired.")
        return success_response(
            data=serializer.validated_data,
            message="Token refreshed successfully.",
        )


class VerifyEmailView(APIView):
    """Verify account email using one-time token link or 6-digit OTP."""

    permission_classes = (AllowAny,)

    @extend_schema(tags=["Auth"], request=VerifyEmailSerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request):
        serializer = VerifyEmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = verify_email_token(
            raw_token=serializer.validated_data.get("token", ""),
            email=serializer.validated_data.get("email", ""),
            otp=serializer.validated_data.get("otp", ""),
            request=request,
        )
        return success_response(
            data={"user": UserPublicSerializer(user).data},
            message="Email verified successfully.",
        )


class ResendVerificationEmailView(APIView):
    """Resend email verification link and OTP."""

    permission_classes = (AllowAny,)
    throttle_classes = (PasswordResetRateThrottle,)

    @extend_schema(tags=["Auth"], request=ResendVerificationSerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request):
        if request.user and request.user.is_authenticated:
            resend_verification_email(user=request.user)
        else:
            serializer = ResendVerificationSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            resend_verification_email(email=serializer.validated_data.get("email", ""))
        return success_response(
            data={},
            message="If the account exists and is unverified, a verification email has been sent.",
        )


class ForgotPasswordView(APIView):
    """Request password reset email."""

    permission_classes = (AllowAny,)
    throttle_classes = (PasswordResetRateThrottle,)

    @extend_schema(tags=["Auth"], request=ForgotPasswordSerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request):
        serializer = ForgotPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        request_password_reset(
            email=serializer.validated_data["email"],
            request=request,
        )
        return success_response(
            data={},
            message="If an account matches that email, a password reset link has been sent.",
        )


class ResetPasswordView(APIView):
    """Complete password reset using single-use 15-minute token."""

    permission_classes = (AllowAny,)

    @extend_schema(tags=["Auth"], request=ResetPasswordSerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request):
        serializer = ResetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reset_password_with_token(
            raw_token=serializer.validated_data["token"],
            new_password=serializer.validated_data["new_password"],
            request=request,
        )
        return success_response(
            data={},
            message="Password has been reset successfully. You can now log in.",
        )


class ChangePasswordView(APIView):
    """Change password for authenticated user."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(tags=["Auth"], request=ChangePasswordSerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request):
        serializer = ChangePasswordSerializer(
            data=request.data, context={"user": request.user}
        )
        serializer.is_valid(raise_exception=True)
        change_user_password(
            user=request.user,
            current_password=serializer.validated_data["current_password"],
            new_password=serializer.validated_data["new_password"],
            request=request,
        )
        return success_response(data={}, message="Password changed successfully.")


class GoogleLoginView(APIView):
    """Optional Google OAuth2 ID token sign-in."""

    permission_classes = (AllowAny,)
    throttle_classes = (LoginRateThrottle,)

    @extend_schema(tags=["Auth"], request=GoogleLoginSerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request):
        serializer = GoogleLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, tokens = authenticate_with_google(
            id_token_str=serializer.validated_data["id_token"],
            request=request,
        )
        _sync_browser_session(request, user, remember_me=True)
        return success_response(
            data={
                "access": tokens["access"],
                "refresh": tokens["refresh"],
                "tokens": tokens,
                "user": UserPublicSerializer(user).data,
            },
            message="Google authentication successful.",
        )


class MeView(APIView):
    """Get or update authenticated user summary."""

    permission_classes = (IsAuthenticated,)
    serializer_class = UserPublicSerializer

    @extend_schema(tags=["Auth"], responses={200: UserPublicSerializer})
    def get(self, request):
        return success_response(
            data=UserPublicSerializer(request.user).data,
            message="Current user profile fetched.",
        )

    @extend_schema(tags=["Auth"], request=MeUpdateSerializer, responses={200: UserPublicSerializer})
    def patch(self, request):
        serializer = MeUpdateSerializer(
            data=request.data, partial=True, context={"user": request.user}
        )
        serializer.is_valid(raise_exception=True)
        user = request.user
        update_fields = []
        if "full_name" in serializer.validated_data:
            fn = serializer.validated_data["full_name"]
            first, last = _split_full_name(fn)
            user.full_name = fn
            user.first_name = first
            user.last_name = last
            update_fields.extend(["full_name", "first_name", "last_name"])
        if "mobile" in serializer.validated_data:
            mob = serializer.validated_data["mobile"]
            user.mobile = mob
            user.phone = mob
            update_fields.extend(["mobile", "phone"])
        if update_fields:
            user.save(update_fields=[*update_fields, "updated_at"])
        return success_response(
            data=UserPublicSerializer(user).data,
            message="User account updated.",
        )


class CheckEmailAvailabilityView(APIView):
    """Live email format, disposable-domain, and availability check."""

    permission_classes = (AllowAny,)
    serializer_class = UserPublicSerializer

    @extend_schema(
        tags=["Auth"],
        parameters=[OpenApiParameter(name="email", type=str, required=True)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request):
        raw_email = (request.query_params.get("email") or "").strip()
        try:
            normalized = validate_email_address(raw_email)
        except serializers.ValidationError as exc:
            msg = str(exc.detail[0]) if isinstance(exc.detail, list) else str(exc.detail)
            return success_response(
                data={"available": False, "valid": False, "email": raw_email},
                message=msg,
            )
        exists = User.all_objects.filter(email__iexact=normalized).exists()
        return success_response(
            data={"available": not exists, "valid": True, "email": normalized},
            message="Email is already registered." if exists else "Email is available.",
        )


class VerifiedUserStatusView(APIView):
    """Example protected endpoint enforcing email verification (IsVerified)."""

    permission_classes = (IsAuthenticated, IsVerified)
    serializer_class = UserPublicSerializer

    @extend_schema(tags=["Auth"], responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        return success_response(
            data={"verified": True, "email": request.user.email},
            message="Verified user check passed.",
        )


class PublicPlatformStatsView(APIView):
    """Public platform counters for homepage chips (total jobs, companies, users)."""

    permission_classes = (AllowAny,)
    serializer_class = UserPublicSerializer

    @extend_schema(tags=["Platform"], responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        return success_response(
            data=get_public_platform_stats(),
            message="Platform statistics fetched.",
        )


class AdminUserListView(generics.ListAPIView):
    """Admin endpoint to list and filter platform users."""

    serializer_class = AdminUserManageSerializer
    permission_classes = (IsAdminRole,)

    @extend_schema(tags=["Admin"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        role = self.request.query_params.get("role")
        search = self.request.query_params.get("q")
        is_active_param = self.request.query_params.get("is_active")
        is_active = None
        if is_active_param in ("true", "1"):
            is_active = True
        elif is_active_param in ("false", "0"):
            is_active = False
        return list_users_for_admin(role=role, search=search, is_active=is_active)


class AdminUserDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Admin endpoint to inspect, update status/role, or soft-delete a user."""

    serializer_class = AdminUserManageSerializer
    permission_classes = (IsAdminRole,)
    queryset = User.objects.all()

    @extend_schema(tags=["Admin"])
    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        return success_response(
            data=self.get_serializer(instance).data,
            message="User details fetched.",
        )

    @extend_schema(tags=["Admin"])
    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        record_audit_log(
            action="ADMIN_USER_UPDATED",
            actor=request.user,
            target_type="User",
            target_id=instance.id,
            request=request,
            metadata=serializer.validated_data,
        )
        return success_response(data=serializer.data, message="User updated.")

    @extend_schema(tags=["Admin"])
    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at"])
        instance.delete()
        record_audit_log(
            action="ADMIN_USER_SOFT_DELETED",
            actor=request.user,
            target_type="User",
            target_id=instance.id,
            request=request,
        )
        return success_response(data={}, message="User deactivated and archived.")


class AdminPlatformStatsView(APIView):
    """Admin platform overview metrics and audit summary."""

    permission_classes = (IsAdminRole,)
    serializer_class = AdminUserManageSerializer

    @extend_schema(tags=["Admin"], responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        return success_response(
            data=get_admin_platform_stats(),
            message="Admin platform statistics fetched.",
        )
