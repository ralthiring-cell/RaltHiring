"""Security and request-size enforcement middleware."""
import json

from django.conf import settings
from django.http import HttpResponse


class RequestSizeLimitMiddleware:
    """Reject excessively large HTTP payloads early before body parsing."""

    def __init__(self, get_response):
        self.get_response = get_response
        self.max_bytes = getattr(settings, "DATA_UPLOAD_MAX_MEMORY_SIZE", 10 * 1024 * 1024)

    def __call__(self, request):
        content_length = request.META.get("CONTENT_LENGTH")
        if content_length:
            try:
                if int(content_length) > self.max_bytes:
                    payload = json.dumps({
                        "success": False,
                        "message": "Request payload exceeds maximum allowed size.",
                        "code": "PAYLOAD_TOO_LARGE",
                        "errors": {"request": ["Payload size exceeds limit."]},
                    })
                    return HttpResponse(payload, status=413, content_type="application/json")
            except (TypeError, ValueError):
                pass
        return self.get_response(request)


class SecurityHeadersMiddleware:
    """Attach defensive HTTP security headers to all responses."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault("X-Content-Type-Options", "nosniff")
        response.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
        if request.path.startswith("/api/"):
            response.setdefault("Cache-Control", "no-store")
        return response
