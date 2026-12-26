"""Typed application exceptions and global DRF exception handler."""

from __future__ import annotations

import logging
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.http import Http404
from rest_framework import exceptions as drf_exceptions
from rest_framework import status as http_status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from core.responses import api_error

logger = logging.getLogger("hirehub.exceptions")


class AppError(Exception):
    """Base domain exception converted cleanly into the standard error envelope."""

    default_code = "APP_ERROR"
    default_message = "An unexpected application error occurred."
    status_code = http_status.HTTP_400_BAD_REQUEST

    def __init__(
        self,
        message: str | None = None,
        code: str | None = None,
        details: list[dict[str, Any]] | None = None,
        status_code: int | None = None,
    ) -> None:
        self.message = message or self.default_message
        self.code = code or self.default_code
        self.details = details or []
        if status_code is not None:
            self.status_code = status_code
        super().__init__(self.message)


class ValidationAppError(AppError):
    default_code = "VALIDATION_ERROR"
    default_message = "Invalid input data."
    status_code = http_status.HTTP_400_BAD_REQUEST


class AuthAppError(AppError):
    default_code = "AUTHENTICATION_FAILED"
    default_message = "Invalid credentials or expired token."
    status_code = http_status.HTTP_401_UNAUTHORIZED


class AccountLockedError(AppError):
    default_code = "ACCOUNT_LOCKED"
    default_message = "Account is temporarily locked due to repeated failed attempts."
    status_code = http_status.HTTP_423_LOCKED


class ForbiddenAppError(AppError):
    default_code = "PERMISSION_DENIED"
    default_message = "You do not have permission to perform this action."
    status_code = http_status.HTTP_403_FORBIDDEN


class NotFoundAppError(AppError):
    default_code = "NOT_FOUND"
    default_message = "Requested resource was not found."
    status_code = http_status.HTTP_404_NOT_FOUND


class ConflictAppError(AppError):
    default_code = "CONFLICT"
    default_message = "Resource already exists or conflicts with current state."
    status_code = http_status.HTTP_409_CONFLICT


class RateLimitAppError(AppError):
    default_code = "RATE_LIMITED"
    default_message = "Too many requests. Please try again later."
    status_code = http_status.HTTP_429_TOO_MANY_REQUESTS


def _flatten_drf_errors(data: Any, prefix: str = "") -> list[dict[str, Any]]:
    """Flatten nested DRF serializer errors into [{field, message}, ...]."""
    items: list[dict[str, Any]] = []
    if isinstance(data, dict):
        for key, value in data.items():
            field_name = f"{prefix}.{key}" if prefix else str(key)
            if key == "non_field_errors":
                field_name = prefix or ""
            items.extend(_flatten_drf_errors(value, field_name))
    elif isinstance(data, list):
        for entry in data:
            if isinstance(entry, (dict, list)):
                items.extend(_flatten_drf_errors(entry, prefix))
            else:
                item: dict[str, Any] = {"message": str(entry)}
                if prefix:
                    item["field"] = prefix
                items.append(item)
    else:
        item = {"message": str(data)}
        if prefix:
            item["field"] = prefix
        items.append(item)
    return items


def _get_request_id(context: dict[str, Any]) -> str | None:
    request = context.get("request")
    return getattr(request, "request_id", None) if request is not None else None


def custom_exception_handler(exc: Exception, context: dict[str, Any]) -> Response:
    """Convert every exception into the HireHub error envelope without leaking internals."""
    request_id = _get_request_id(context)

    if isinstance(exc, AppError):
        return api_error(
            code=exc.code,
            message=exc.message,
            details=exc.details,
            status=exc.status_code,
            request_id=request_id,
        )

    if isinstance(exc, DjangoValidationError):
        details = _flatten_drf_errors(
            exc.message_dict if hasattr(exc, "message_dict") else exc.messages
        )
        return api_error(
            code="VALIDATION_ERROR",
            message="Validation failed.",
            details=details,
            status=http_status.HTTP_400_BAD_REQUEST,
            request_id=request_id,
        )

    if isinstance(exc, IntegrityError):
        logger.warning("Database integrity conflict (request_id=%s)", request_id)
        return api_error(
            code="CONFLICT",
            message="The request conflicts with existing data.",
            details=[],
            status=http_status.HTTP_409_CONFLICT,
            request_id=request_id,
        )

    if isinstance(exc, Http404):
        return api_error(
            code="NOT_FOUND",
            message="Requested resource was not found.",
            status=http_status.HTTP_404_NOT_FOUND,
            request_id=request_id,
        )

    response = drf_exception_handler(exc, context)
    if response is not None:
        code_map = {
            drf_exceptions.ValidationError: ("VALIDATION_ERROR", "Validation failed."),
            drf_exceptions.NotAuthenticated: ("NOT_AUTHENTICATED", "Authentication required."),
            drf_exceptions.AuthenticationFailed: ("AUTHENTICATION_FAILED", "Authentication failed."),
            drf_exceptions.PermissionDenied: ("PERMISSION_DENIED", "Permission denied."),
            drf_exceptions.NotFound: ("NOT_FOUND", "Requested resource was not found."),
            drf_exceptions.MethodNotAllowed: ("METHOD_NOT_ALLOWED", "HTTP method not allowed."),
            drf_exceptions.Throttled: ("RATE_LIMITED", "Too many requests. Please try again later."),
            drf_exceptions.ParseError: ("PARSE_ERROR", "Malformed request payload."),
        }
        code, default_msg = "API_ERROR", "Request could not be completed."
        for exc_cls, mapped in code_map.items():
            if isinstance(exc, exc_cls):
                code, default_msg = mapped
                break

        details = _flatten_drf_errors(response.data)
        message = default_msg
        if isinstance(exc, drf_exceptions.Throttled) and exc.wait is not None:
            message = f"Too many requests. Retry after {int(exc.wait) + 1} seconds."
        elif len(details) == 1 and "field" not in details[0]:
            message = details[0]["message"]

        return api_error(
            code=code,
            message=message,
            details=details,
            status=response.status_code,
            request_id=request_id,
            headers={"Retry-After": response["Retry-After"]} if "Retry-After" in response else None,
        )

    logger.exception("Unhandled server exception (request_id=%s)", request_id)
    return api_error(
        code="INTERNAL_SERVER_ERROR",
        message="An unexpected error occurred. Please try again later.",
        details=[],
        status=http_status.HTTP_500_INTERNAL_SERVER_ERROR,
        request_id=request_id,
    )
