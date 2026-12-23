"""Custom API exceptions and global DRF exception handler."""
import logging
from typing import Any

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import status
from rest_framework.exceptions import (
    APIException,
    AuthenticationFailed,
    MethodNotAllowed,
    NotAuthenticated,
    NotFound,
    ParseError,
    PermissionDenied,
    Throttled,
    ValidationError,
)
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError

logger = logging.getLogger(__name__)


class AppAPIException(APIException):
    """Base domain exception with structured machine-readable error code."""

    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "A business rule error occurred."
    default_code = "BUSINESS_RULE_ERROR"

    def __init__(
        self,
        detail: str | None = None,
        code: str | None = None,
        status_code: int | None = None,
        errors: dict[str, list[str]] | None = None,
    ):
        if status_code is not None:
            self.status_code = status_code
        self.error_code = code or self.default_code
        self.custom_errors = errors
        super().__init__(detail=detail or self.default_detail, code=self.error_code)


class AccountLockedException(AppAPIException):
    status_code = status.HTTP_423_LOCKED
    default_detail = "Account is temporarily locked due to repeated failed login attempts."
    default_code = "ACCOUNT_LOCKED"


class EmailNotVerifiedException(AppAPIException):
    status_code = status.HTTP_403_FORBIDDEN
    default_detail = "Please verify your email address before performing this action."
    default_code = "EMAIL_NOT_VERIFIED"


class DuplicateApplicationException(AppAPIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "You have already applied to this job."
    default_code = "DUPLICATE_APPLICATION"


class JobClosedException(AppAPIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "This job is no longer accepting applications."
    default_code = "JOB_NOT_ACTIVE"


class CompanyBannedException(AppAPIException):
    status_code = status.HTTP_403_FORBIDDEN
    default_detail = "Your company account is currently suspended or banned."
    default_code = "COMPANY_BANNED"


class InvalidTokenException(AppAPIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "Verification or reset token is invalid or has expired."
    default_code = "INVALID_OR_EXPIRED_TOKEN"


def _flatten_errors(detail: Any, prefix: str = "") -> dict[str, list[str]]:
    """Normalize arbitrary DRF error structures into {field: [str]}."""
    result: dict[str, list[str]] = {}

    if isinstance(detail, dict):
        for key, value in detail.items():
            field_key = f"{prefix}.{key}" if prefix else str(key)
            if isinstance(value, dict):
                result.update(_flatten_errors(value, field_key))
            elif isinstance(value, list):
                flat_msgs: list[str] = []
                for item in value:
                    if isinstance(item, dict):
                        result.update(_flatten_errors(item, field_key))
                    else:
                        flat_msgs.append(str(item))
                if flat_msgs:
                    result[field_key] = flat_msgs
            else:
                result[field_key] = [str(value)]
    elif isinstance(detail, list):
        msgs = [str(item) for item in detail]
        result[prefix or "non_field_errors"] = msgs
    else:
        result[prefix or "detail"] = [str(detail)]

    return result


def _first_message(errors: dict[str, list[str]], fallback: str) -> str:
    for field, msgs in errors.items():
        if msgs:
            if field in ("detail", "non_field_errors"):
                return msgs[0]
            return f"{field}: {msgs[0]}"
    return fallback


def custom_exception_handler(exc: Exception, context: dict[str, Any]) -> Response:
    """Global DRF exception handler returning standardized JSON errors."""
    if isinstance(exc, DjangoValidationError):
        detail = exc.message_dict if hasattr(exc, "message_dict") else exc.messages
        exc = ValidationError(detail=detail)
    elif isinstance(exc, Http404):
        exc = NotFound(detail="Requested resource was not found.")
    elif isinstance(exc, DjangoPermissionDenied):
        exc = PermissionDenied(detail="You do not have permission to perform this action.")
    elif isinstance(exc, TokenError):
        exc = InvalidToken(detail=str(exc) or "Token is invalid or expired.")

    response = drf_exception_handler(exc, context)

    if response is None:
        logger.exception("Unhandled API exception: %s", exc)
        return Response(
            {
                "success": False,
                "message": "An unexpected internal server error occurred.",
                "code": "INTERNAL_SERVER_ERROR",
                "errors": {"server": ["Internal server error."]},
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    if isinstance(exc, AppAPIException):
        errors = exc.custom_errors or {"detail": [str(exc.detail)]}
        code = exc.error_code
        message = str(exc.detail)
    elif isinstance(exc, ValidationError):
        errors = _flatten_errors(response.data)
        code = "VALIDATION_ERROR"
        message = _first_message(errors, "Validation failed.")
    elif isinstance(exc, (InvalidToken, TokenError)):
        errors = _flatten_errors(response.data)
        code = "INVALID_TOKEN"
        message = "Authentication token is invalid or expired."
    elif isinstance(exc, AuthenticationFailed):
        errors = _flatten_errors(response.data)
        code = "AUTHENTICATION_FAILED"
        message = _first_message(errors, "Authentication failed.")
    elif isinstance(exc, NotAuthenticated):
        errors = {"auth": ["Authentication credentials were not provided."]}
        code = "NOT_AUTHENTICATED"
        message = "Authentication credentials were not provided."
    elif isinstance(exc, PermissionDenied):
        errors = _flatten_errors(response.data)
        code = "PERMISSION_DENIED"
        message = _first_message(errors, "Permission denied.")
    elif isinstance(exc, NotFound):
        errors = _flatten_errors(response.data)
        code = "NOT_FOUND"
        message = _first_message(errors, "Resource not found.")
    elif isinstance(exc, Throttled):
        wait = int(exc.wait) if exc.wait else None
        msg = (
            f"Too many requests. Try again in {wait} seconds."
            if wait
            else "Too many requests. Please slow down."
        )
        errors = {"throttle": [msg]}
        code = "RATE_LIMIT_EXCEEDED"
        message = msg
    elif isinstance(exc, MethodNotAllowed):
        errors = {"method": [str(exc.detail)]}
        code = "METHOD_NOT_ALLOWED"
        message = str(exc.detail)
    elif isinstance(exc, ParseError):
        errors = {"body": [str(exc.detail)]}
        code = "PARSE_ERROR"
        message = "Malformed request payload."
    else:
        errors = _flatten_errors(response.data)
        code = getattr(exc, "default_code", "API_ERROR").upper()
        message = _first_message(errors, "Request failed.")

    response.data = {
        "success": False,
        "message": message,
        "code": code,
        "errors": errors,
    }
    return response
