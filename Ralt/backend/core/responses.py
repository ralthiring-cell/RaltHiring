"""Standardized JSON response envelope helpers for HireHub API."""

from __future__ import annotations

from typing import Any

from rest_framework import status as http_status
from rest_framework.response import Response


def api_response(
    data: Any = None,
    meta: dict[str, Any] | None = None,
    status: int = http_status.HTTP_200_OK,
    headers: dict[str, str] | None = None,
) -> Response:
    """Return a success envelope: {"success": true, "data": ..., "meta": {...}}."""
    return Response(
        {
            "success": True,
            "data": data,
            "meta": meta if meta is not None else {},
        },
        status=status,
        headers=headers,
    )


def api_error(
    code: str,
    message: str,
    details: list[dict[str, Any]] | None = None,
    status: int = http_status.HTTP_400_BAD_REQUEST,
    request_id: str | None = None,
    headers: dict[str, str] | None = None,
) -> Response:
    """Return an error envelope: {"success": false, "error": {...}}."""
    payload: dict[str, Any] = {
        "code": code,
        "message": message,
        "details": details if details is not None else [],
    }
    if request_id:
        payload["request_id"] = request_id
    return Response(
        {"success": False, "error": payload},
        status=status,
        headers=headers,
    )
