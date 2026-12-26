"""Strict server-side validators, XSS HTML sanitizer, and unknown-field serializer mixin."""

from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from django.conf import settings
from django.utils import timezone
from rest_framework import serializers

try:
    import nh3

    _HAS_NH3 = True
except ImportError:  # pragma: no cover
    import bleach

    _HAS_NH3 = False

try:
    import magic as _python_magic

    _HAS_MAGIC = True
except ImportError:  # pragma: no cover
    _HAS_MAGIC = False

INDIAN_PHONE_RE = re.compile(r"^\+91[6-9]\d{9}$")
PERSON_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z\s.'-]{1,119}$")
PASSWORD_HAS_LETTER_RE = re.compile(r"[A-Za-z]")
PASSWORD_HAS_DIGIT_RE = re.compile(r"\d")

ALLOWED_HTML_TAGS = {
    "p",
    "br",
    "strong",
    "em",
    "b",
    "i",
    "u",
    "ul",
    "ol",
    "li",
    "h2",
    "h3",
    "h4",
    "blockquote",
    "code",
    "pre",
    "a",
}
ALLOWED_HTML_ATTRS: dict[str, set[str]] = {
    "a": {"href", "title"},
}

ALLOWED_RESUME_EXTENSIONS = {".pdf", ".docx"}
ALLOWED_RESUME_MIMES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_IMAGE_MIMES = {"image/jpeg", "image/png", "image/webp"}

PDF_MAGIC = b"%PDF-"
ZIP_MAGIC = b"PK\x03\x04"  # DOCX is a ZIP container


def normalize_whitespace(value: str) -> str:
    """Collapse repeated whitespace and strip ends."""
    return " ".join((value or "").split())


def escape_like_wildcards(value: str) -> str:
    """Escape SQL LIKE wildcard characters so user input cannot widen matches."""
    return value.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")


def sanitize_html(raw_html: str) -> str:
    """Sanitize rich text against stored XSS using a strict tag/attribute allow-list."""
    if not raw_html:
        return ""
    if _HAS_NH3:
        return nh3.clean(
            raw_html,
            tags=ALLOWED_HTML_TAGS,
            attributes=ALLOWED_HTML_ATTRS,
            url_schemes={"http", "https", "mailto"},
            link_rel="noopener noreferrer nofollow",
        )
    return bleach.clean(
        raw_html,
        tags=list(ALLOWED_HTML_TAGS),
        attributes={k: list(v) for k, v in ALLOWED_HTML_ATTRS.items()},
        protocols=["http", "https", "mailto"],
        strip=True,
    )


def validate_indian_phone(value: str) -> str:
    """Normalize and validate an Indian mobile number (+91XXXXXXXXXX)."""
    cleaned = re.sub(r"[\s-]", "", (value or "").strip())
    if not cleaned:
        return ""
    if re.fullmatch(r"[6-9]\d{9}", cleaned):
        cleaned = f"+91{cleaned}"
    elif re.fullmatch(r"91[6-9]\d{9}", cleaned):
        cleaned = f"+{cleaned}"
    if not INDIAN_PHONE_RE.fullmatch(cleaned):
        raise serializers.ValidationError(
            "Enter a valid Indian mobile number (+91 followed by 10 digits starting with 6-9)."
        )
    return cleaned


def validate_person_name(value: str) -> str:
    """Validate and normalize human names."""
    normalized = normalize_whitespace(value)
    if len(normalized) < 2:
        raise serializers.ValidationError("Name must be at least 2 characters long.")
    if not PERSON_NAME_RE.fullmatch(normalized):
        raise serializers.ValidationError(
            "Name may contain only letters, spaces, apostrophes, dots, and hyphens."
        )
    return normalized


def validate_safe_url(value: str) -> str:
    """Allow only absolute http(s) URLs with a valid hostname."""
    cleaned = (value or "").strip()
    if not cleaned:
        return ""
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise serializers.ValidationError("URL must start with http:// or https://.")
    return cleaned


def validate_linkedin_url(value: str) -> str:
    """Validate that a LinkedIn URL points to linkedin.com over http(s)."""
    cleaned = validate_safe_url(value)
    if not cleaned:
        return ""
    host = urlparse(cleaned).netloc.lower()
    if host not in {"linkedin.com", "www.linkedin.com", "in.linkedin.com"}:
        raise serializers.ValidationError("LinkedIn URL must belong to linkedin.com.")
    return cleaned


def validate_password_complexity(password: str) -> str:
    """Enforce min length, letter + number requirement (complementing Django validators)."""
    if len(password) < 8:
        raise serializers.ValidationError("Password must be at least 8 characters long.")
    if not PASSWORD_HAS_LETTER_RE.search(password) or not PASSWORD_HAS_DIGIT_RE.search(password):
        raise serializers.ValidationError("Password must contain at least one letter and one number.")
    return password


def validate_range_pair(
    min_val: Decimal | int | None,
    max_val: Decimal | int | None,
    min_field: str,
    max_field: str,
    label: str,
) -> None:
    """Ensure max >= min whenever both bounds are provided."""
    if min_val is not None and max_val is not None and max_val < min_val:
        raise serializers.ValidationError({max_field: f"{label} maximum must be >= minimum."})


def validate_future_datetime(value: datetime | None, field_name: str = "expires_at") -> datetime | None:
    """Ensure expiry dates are strictly in the future."""
    if value is not None and value <= timezone.now():
        raise serializers.ValidationError({field_name: "Expiry date must be in the future."})
    return value


def validate_resume_upload(uploaded_file: Any) -> str:
    """Validate resume extension, size limit, and magic bytes. Returns detected MIME type."""
    max_bytes = getattr(settings, "MAX_RESUME_SIZE_MB", 5) * 1024 * 1024
    if uploaded_file.size > max_bytes:
        raise serializers.ValidationError(
            f"Resume file exceeds maximum allowed size of {settings.MAX_RESUME_SIZE_MB} MB."
        )
    if uploaded_file.size == 0:
        raise serializers.ValidationError("Uploaded resume file is empty.")

    ext = Path(uploaded_file.name).suffix.lower()
    if ext not in ALLOWED_RESUME_EXTENSIONS:
        raise serializers.ValidationError("Only PDF (.pdf) and Word (.docx) resumes are allowed.")

    pos = uploaded_file.tell()
    header = uploaded_file.read(2048)
    uploaded_file.seek(pos)

    if ext == ".pdf" and not header.startswith(PDF_MAGIC):
        raise serializers.ValidationError("File content does not match a valid PDF document.")
    if ext == ".docx" and not header.startswith(ZIP_MAGIC):
        raise serializers.ValidationError("File content does not match a valid DOCX document.")

    if _HAS_MAGIC:
        detected_mime = _python_magic.from_buffer(header, mime=True)
        # Some valid docx files report application/zip via libmagic
        if detected_mime == "application/zip" and ext == ".docx":
            detected_mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        if detected_mime not in ALLOWED_RESUME_MIMES:
            raise serializers.ValidationError(f"Unsupported file MIME type: {detected_mime}.")
        return detected_mime

    return (
        "application/pdf"
        if ext == ".pdf"
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )


def validate_image_upload(uploaded_file: Any) -> str:
    """Validate image extension, size limit, and magic bytes."""
    max_bytes = getattr(settings, "MAX_IMAGE_SIZE_MB", 2) * 1024 * 1024
    if uploaded_file.size > max_bytes:
        raise serializers.ValidationError(
            f"Image exceeds maximum allowed size of {settings.MAX_IMAGE_SIZE_MB} MB."
        )
    ext = Path(uploaded_file.name).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise serializers.ValidationError("Allowed image formats: JPG, JPEG, PNG, WEBP.")

    pos = uploaded_file.tell()
    header = uploaded_file.read(16)
    uploaded_file.seek(pos)

    is_jpeg = header.startswith(b"\xff\xd8\xff")
    is_png = header.startswith(b"\x89PNG\r\n\x1a\n")
    is_webp = len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP"
    if not (is_jpeg or is_png or is_webp):
        raise serializers.ValidationError("File content is not a valid image.")

    return "image/jpeg" if is_jpeg else "image/png" if is_png else "image/webp"


class StrictSerializerMixin:
    """Reject unknown input fields to prevent mass-assignment and typo bugs."""

    def to_internal_value(self, data: Any) -> Any:
        if isinstance(data, dict) and hasattr(self, "fields"):
            allowed = {
                name for name, field in self.fields.items() if not field.read_only
            }
            unknown = sorted(set(data.keys()) - allowed)
            if unknown:
                raise serializers.ValidationError(
                    {field: "Unknown or disallowed field." for field in unknown}
                )
        return super().to_internal_value(data)  # type: ignore[misc]
