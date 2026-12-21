"""Strict server-side validators for RaltHiring."""
import os
import re
from urllib.parse import urlparse
import zipfile
from io import BytesIO

from django.conf import settings
from django.contrib.auth.password_validation import validate_password as django_validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import EmailValidator, URLValidator
from django.utils import timezone
from PIL import Image, UnidentifiedImageError
from rest_framework import serializers

INDIAN_PHONE_REGEX = re.compile(r"^[6-9]\d{9}$")
PERSON_NAME_REGEX = re.compile(r"^[A-Za-z][A-Za-z .]{0,48}[A-Za-z.]$")
PERSON_NAME_LETTERS_ONLY_REGEX = re.compile(r"^[A-Za-z][A-Za-z ]{0,48}[A-Za-z]$")
UPPER_RE = re.compile(r"[A-Z]")
LOWER_RE = re.compile(r"[a-z]")
DIGIT_RE = re.compile(r"\d")
SPECIAL_RE = re.compile(r"[!@#$%^&*(),.?\":{}|<>_\-+=\[\]\\\/~`';]")

DISPOSABLE_EMAIL_DOMAINS = frozenset({
    "10minutemail.com",
    "10minutemail.net",
    "burnermail.io",
    "dispostable.com",
    "dropmail.me",
    "fakeinbox.com",
    "getnada.com",
    "guerrillamail.biz",
    "guerrillamail.com",
    "guerrillamail.net",
    "guerrillamail.org",
    "mailcatch.com",
    "maildrop.cc",
    "mailinator.com",
    "mailnesia.com",
    "mintemail.com",
    "mohmal.com",
    "mytemp.email",
    "sharklasers.com",
    "spam4.me",
    "temp-mail.io",
    "temp-mail.org",
    "tempail.com",
    "tempmail.com",
    "tempmail.net",
    "tempmailo.com",
    "throwawaymail.com",
    "trashmail.com",
    "trashmail.net",
    "yopmail.com",
    "yopmail.fr",
    "yopmail.net",
})

ALLOWED_RESUME_EXTENSIONS = {
    ".pdf": {"application/pdf"},
    ".doc": {"application/msword"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    },
}

_email_format_validator = EmailValidator(message="Enter a valid email address.")


class StrongPasswordValidator:
    """Django AUTH_PASSWORD_VALIDATORS plugin enforcing complexity requirements."""

    def validate(self, password: str, user=None) -> None:
        errors: list[str] = []
        if len(password) < 8:
            errors.append("Password must be at least 8 characters long.")
        if len(password) > 64:
            errors.append("Password must not exceed 64 characters.")
        if not UPPER_RE.search(password):
            errors.append("Password must contain at least one uppercase letter.")
        if not LOWER_RE.search(password):
            errors.append("Password must contain at least one lowercase letter.")
        if not DIGIT_RE.search(password):
            errors.append("Password must contain at least one digit.")
        if not SPECIAL_RE.search(password):
            errors.append("Password must contain at least one special character.")
        if user is not None:
            pw_lower = password.lower()
            email_val = (getattr(user, "email", "") or "").strip().lower()
            email_local = email_val.split("@", 1)[0] if "@" in email_val else ""
            if email_local and len(email_local) >= 3 and email_local in pw_lower:
                errors.append("Password must not contain your email address.")
            name_parts = [
                getattr(user, "full_name", "") or "",
                getattr(user, "first_name", "") or "",
                getattr(user, "last_name", "") or "",
            ]
            for part in " ".join(name_parts).replace(".", " ").split():
                if len(part) >= 3 and part.lower() in pw_lower:
                    errors.append("Password must not contain parts of your name.")
                    break
        if errors:
            raise DjangoValidationError(errors, code="password_weak")

    def get_help_text(self) -> str:
        return (
            "Your password must be 8-64 characters and include uppercase, "
            "lowercase, numeric, and special characters."
        )


def validate_strong_password(password: str, user=None) -> str:
    """Run all configured Django password validators and raise DRF ValidationError on failure."""
    try:
        django_validate_password(password, user=user)
    except DjangoValidationError as exc:
        raise serializers.ValidationError(list(exc.messages))
    return password


def validate_email_address(email: str) -> str:
    """Normalize email, validate RFC syntax, and block disposable email providers."""
    normalized = (email or "").strip().lower()
    if not normalized:
        raise serializers.ValidationError("Email address is required.")
    try:
        _email_format_validator(normalized)
    except DjangoValidationError as exc:
        raise serializers.ValidationError(exc.message)

    domain = normalized.rsplit("@", 1)[-1]
    extra_blocked = set(getattr(settings, "DISPOSABLE_EMAIL_DOMAINS", ()))
    if domain in DISPOSABLE_EMAIL_DOMAINS or domain in extra_blocked:
        raise serializers.ValidationError(
            "Disposable or temporary email addresses are not permitted."
        )
    return normalized


def validate_indian_phone(phone: str) -> str:
    """Validate Indian 10-digit mobile number matching ^[6-9]\\d{9}$."""
    cleaned = (phone or "").strip()
    if not INDIAN_PHONE_REGEX.fullmatch(cleaned):
        raise serializers.ValidationError(
            "Enter a valid 10-digit Indian mobile number starting with 6, 7, 8, or 9."
        )
    return cleaned


def validate_person_name(
    name: str, field_label: str = "Name", allow_dots: bool = True
) -> str:
    """Validate that a person name contains only letters, spaces (and optional dots), 2-50 chars."""
    collapsed = re.sub(r"\s+", " ", (name or "").strip())
    alpha_count = sum(1 for ch in collapsed if ch.isalpha())
    pattern = PERSON_NAME_REGEX if allow_dots else PERSON_NAME_LETTERS_ONLY_REGEX
    if (
        not (2 <= len(collapsed) <= 50)
        or alpha_count < 2
        or not pattern.fullmatch(collapsed)
    ):
        allowed_desc = "letters, spaces, and dots" if allow_dots else "letters and spaces"
        raise serializers.ValidationError(
            f"{field_label} must be 2 to 50 characters and contain only {allowed_desc}."
        )
    return collapsed


def validate_linkedin_url(url: str) -> str:
    """Ensure LinkedIn URL is a valid http(s) URL pointing to linkedin.com."""
    cleaned = (url or "").strip()
    if not cleaned:
        return ""
    if not cleaned.startswith(("http://", "https://")):
        cleaned = f"https://{cleaned}"
    try:
        URLValidator(schemes=["http", "https"])(cleaned)
    except DjangoValidationError:
        raise serializers.ValidationError("Enter a valid LinkedIn URL.")
    host = (urlparse(cleaned).hostname or "").lower()
    if host != "linkedin.com" and not host.endswith(".linkedin.com"):
        raise serializers.ValidationError(
            "LinkedIn URL must belong to linkedin.com (e.g., https://www.linkedin.com/in/username)."
        )
    return cleaned


ALLOWED_PHOTO_EXTENSIONS = {
    ".jpg": {"image/jpeg", "image/jpg"},
    ".jpeg": {"image/jpeg", "image/jpg"},
    ".png": {"image/png"},
    ".webp": {"image/webp"},
}


def validate_profile_photo(uploaded_file):
    """Validate profile photo extension, <= 2 MB size, MIME type, and Pillow integrity."""
    if uploaded_file is None:
        return None

    max_size = 2 * 1024 * 1024
    if uploaded_file.size <= 0:
        raise serializers.ValidationError("Uploaded photo cannot be empty.")
    if uploaded_file.size > max_size:
        raise serializers.ValidationError("Profile photo size must not exceed 2 MB.")

    filename = os.path.basename(uploaded_file.name or "")
    _, ext = os.path.splitext(filename.lower())
    if ext not in ALLOWED_PHOTO_EXTENSIONS:
        raise serializers.ValidationError(
            "Unsupported image extension. Only JPG, PNG, and WEBP files are allowed."
        )

    content_type = (getattr(uploaded_file, "content_type", "") or "").split(";")[0].strip().lower()
    if content_type and content_type not in ALLOWED_PHOTO_EXTENSIONS[ext]:
        raise serializers.ValidationError(
            f"Invalid MIME type '{content_type}' for {ext.upper()} image."
        )

    pos = uploaded_file.tell() if hasattr(uploaded_file, "tell") else 0
    uploaded_file.seek(0)
    try:
        with Image.open(uploaded_file) as img:
            img.verify()
    except (UnidentifiedImageError, Exception):
        uploaded_file.seek(pos)
        raise serializers.ValidationError("Uploaded file is not a valid image.")
    uploaded_file.seek(pos)
    return uploaded_file


def validate_job_title(title: str) -> str:
    """Validate job title length (5-150 chars)."""
    cleaned = re.sub(r"\s+", " ", (title or "").strip())
    if len(cleaned) < 5 or len(cleaned) > 150:
        raise serializers.ValidationError(
            "Job title must be between 5 and 150 characters."
        )
    return cleaned


def validate_future_datetime(dt):
    """Ensure expiration datetime is strictly in the future."""
    if dt <= timezone.now():
        raise serializers.ValidationError("Expiration date must be in the future.")
    return dt


def validate_resume_file(uploaded_file):
    """Strictly validate resume extension, max 5 MB size, MIME type, and file signature."""
    if uploaded_file is None:
        raise serializers.ValidationError("Resume file is required.")

    max_size = getattr(settings, "MAX_RESUME_SIZE_BYTES", 5 * 1024 * 1024)
    if uploaded_file.size <= 0:
        raise serializers.ValidationError("Uploaded resume file cannot be empty.")
    if uploaded_file.size > max_size:
        raise serializers.ValidationError("Resume file size must not exceed 5 MB.")

    filename = os.path.basename(uploaded_file.name or "")
    _, ext = os.path.splitext(filename.lower())
    if ext not in ALLOWED_RESUME_EXTENSIONS:
        raise serializers.ValidationError(
            "Unsupported file extension. Only PDF, DOC, and DOCX files are allowed."
        )

    content_type = (getattr(uploaded_file, "content_type", "") or "").split(";")[0].strip().lower()
    if content_type not in ALLOWED_RESUME_EXTENSIONS[ext]:
        raise serializers.ValidationError(
            f"Invalid MIME type '{content_type or 'unknown'}' for {ext.upper()} resume."
        )

    # Read magic bytes and verify container integrity
    current_pos = uploaded_file.tell() if hasattr(uploaded_file, "tell") else 0
    uploaded_file.seek(0)
    raw_bytes = uploaded_file.read()
    uploaded_file.seek(current_pos)

    if ext == ".pdf":
        if not raw_bytes.startswith(b"%PDF-"):
            raise serializers.ValidationError(
                "File content does not match a valid PDF document."
            )
    elif ext == ".doc":
        if not raw_bytes.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
            raise serializers.ValidationError(
                "File content does not match a valid legacy Word (.doc) document."
            )
    elif ext == ".docx":
        if not raw_bytes.startswith(b"PK\x03\x04"):
            raise serializers.ValidationError(
                "File content does not match a valid Word (.docx) archive."
            )
        try:
            with zipfile.ZipFile(BytesIO(raw_bytes)) as zf:
                names = set(zf.namelist())
                if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                    raise serializers.ValidationError(
                        "Invalid DOCX structure: missing required Word XML entries."
                    )
        except zipfile.BadZipFile:
            raise serializers.ValidationError("Corrupted DOCX archive.")

    return uploaded_file
