"""Thin DRF API views for authentication, sessions, password reset, email verify, and OTP."""

from __future__ import annotations

import uuid

from drf_spectacular.utils import extend_schema
from rest_framework import status as http_status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts import selectors, services
from accounts.serializers import (
    ChangePasswordInputSerializer,
    ForgotPasswordInputSerializer,
    LoginInputSerializer,
    LogoutInputSerializer,
    RefreshInputSerializer,
    RegisterInputSerializer,
    ResetPasswordInputSerializer,
    SendOTPInputSerializer,
    UserOutputSerializer,
    UserSessionOutputSerializer,
    VerifyEmailInputSerializer,
    VerifyOTPInputSerializer,
)
from core.permissions import IsActiveUser
from core.responses import api_response
from core.throttles import LoginRateThrottle, OTPRateThrottle, RegisterRateThrottle


class RegisterView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [RegisterRateThrottle]

    @extend_schema(tags=["Auth"], request=RegisterInputSerializer, responses={201: UserOutputSerializer})
    def post(self, request: Request) -> Response:
        serializer = RegisterInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, tokens = services.register_user(
            **serializer.validated_data,
            request=request._request,
        )
        return api_response(
            {"user": UserOutputSerializer(user).data, "tokens": tokens},
            status=http_status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [LoginRateThrottle]

    @extend_schema(tags=["Auth"], request=LoginInputSerializer, responses={200: UserOutputSerializer})
    def post(self, request: Request) -> Response:
        serializer = LoginInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, tokens = services.authenticate_user(
            **serializer.validated_data,
            request=request._request,
        )
        return api_response({"user": UserOutputSerializer(user).data, "tokens": tokens})


class RefreshTokenView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [LoginRateThrottle]

    @extend_schema(tags=["Auth"], request=RefreshInputSerializer)
    def post(self, request: Request) -> Response:
        serializer = RefreshInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tokens = services.refresh_session_tokens(
            raw_refresh=serializer.validated_data["refresh"],
            request=request._request,
        )
        return api_response({"tokens": tokens})


class LogoutView(APIView):
    permission_classes = [IsActiveUser]

    @extend_schema(tags=["Auth"], request=LogoutInputSerializer)
    def post(self, request: Request) -> Response:
        serializer = LogoutInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.logout_session(
            user=request.user,
            raw_refresh=serializer.validated_data.get("refresh"),
            request=request._request,
        )
        return api_response({"message": "Logged out successfully."})


class LogoutAllView(APIView):
    permission_classes = [IsActiveUser]

    @extend_schema(tags=["Auth"], summary="Revoke all active device sessions")
    def post(self, request: Request) -> Response:
        revoked_count = services.logout_all_sessions(
            user=request.user,
            request=request._request,
        )
        return api_response({"revoked_sessions": revoked_count})


class MeView(APIView):
    permission_classes = [IsActiveUser]

    @extend_schema(tags=["Auth"], responses={200: UserOutputSerializer})
    def get(self, request: Request) -> Response:
        return api_response(UserOutputSerializer(request.user).data)


class ChangePasswordView(APIView):
    permission_classes = [IsActiveUser]

    @extend_schema(tags=["Auth"], request=ChangePasswordInputSerializer)
    def post(self, request: Request) -> Response:
        serializer = ChangePasswordInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tokens = services.change_password(
            user=request.user,
            current_password=serializer.validated_data["current_password"],
            new_password=serializer.validated_data["new_password"],
            request=request._request,
        )
        return api_response({"message": "Password updated successfully.", "tokens": tokens})


class ForgotPasswordView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [LoginRateThrottle]

    @extend_schema(tags=["Auth"], request=ForgotPasswordInputSerializer)
    def post(self, request: Request) -> Response:
        serializer = ForgotPasswordInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.request_password_reset(
            email=serializer.validated_data["email"],
            request=request._request,
        )
        # Always return generic message to prevent account enumeration
        return api_response(
            {"message": "If an account exists for that email, a reset link has been sent."}
        )


class ResetPasswordView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [LoginRateThrottle]

    @extend_schema(tags=["Auth"], request=ResetPasswordInputSerializer)
    def post(self, request: Request) -> Response:
        serializer = ResetPasswordInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.confirm_password_reset(
            raw_token=serializer.validated_data["token"],
            new_password=serializer.validated_data["new_password"],
            request=request._request,
        )
        return api_response({"message": "Password reset successfully. Please log in again."})


class VerifyEmailView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [LoginRateThrottle]

    @extend_schema(tags=["Auth"], request=VerifyEmailInputSerializer)
    def post(self, request: Request) -> Response:
        serializer = VerifyEmailInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = services.verify_email(
            raw_token=serializer.validated_data["token"],
            request=request._request,
        )
        return api_response({"user": UserOutputSerializer(user).data})


class ResendVerificationView(APIView):
    permission_classes = [IsActiveUser]
    throttle_classes = [OTPRateThrottle]

    @extend_schema(tags=["Auth"], summary="Resend email verification link")
    def post(self, request: Request) -> Response:
        services.send_email_verification(user=request.user, request=request._request)
        return api_response({"message": "Verification email sent if address is unverified."})


class SendPhoneOTPView(APIView):
    permission_classes = [IsActiveUser]
    throttle_classes = [OTPRateThrottle]

    @extend_schema(tags=["Auth"], request=SendOTPInputSerializer)
    def post(self, request: Request) -> Response:
        serializer = SendOTPInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.send_phone_otp(
            user=request.user,
            phone=serializer.validated_data["phone"],
            request=request._request,
        )
        return api_response({"message": "OTP sent to your mobile number."})


class VerifyPhoneOTPView(APIView):
    permission_classes = [IsActiveUser]
    throttle_classes = [OTPRateThrottle]

    @extend_schema(tags=["Auth"], request=VerifyOTPInputSerializer)
    def post(self, request: Request) -> Response:
        serializer = VerifyOTPInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = services.verify_phone_otp(
            user=request.user,
            otp_code=serializer.validated_data["otp"],
            request=request._request,
        )
        return api_response({"user": UserOutputSerializer(user).data})


class SessionListView(APIView):
    permission_classes = [IsActiveUser]

    @extend_schema(tags=["Auth"], responses={200: UserSessionOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        sessions = selectors.get_active_sessions_for_user(request.user)
        return api_response(UserSessionOutputSerializer(sessions, many=True).data)


class SessionRevokeView(APIView):
    permission_classes = [IsActiveUser]

    @extend_schema(tags=["Auth"], summary="Revoke a specific device session")
    def post(self, request: Request, session_id: uuid.UUID) -> Response:
        services.revoke_session(
            user=request.user,
            session_id=session_id,
            request=request._request,
        )
        return api_response({"message": "Session revoked."})
