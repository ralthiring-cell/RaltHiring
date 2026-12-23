"""Consistent API response builders matching RaltHiring JSON envelope."""
from typing import Any

from rest_framework import status
from rest_framework.response import Response


def success_response(
    data: Any = None,
    message: str = "Success",
    status_code: int = status.HTTP_200_OK,
) -> Response:
    """Return standardized success envelope."""
    payload = {
        "success": True,
        "message": message,
        "data": {} if data is None else data,
    }
    return Response(payload, status=status_code)


def error_response(
    message: str = "Request failed.",
    errors: dict[str, list[str]] | None = None,
    code: str = "BAD_REQUEST",
    status_code: int = status.HTTP_400_BAD_REQUEST,
) -> Response:
    """Return standardized error envelope."""
    payload = {
        "success": False,
        "message": message,
        "code": code,
        "errors": errors or {"detail": [message]},
    }
    return Response(payload, status=status_code)
