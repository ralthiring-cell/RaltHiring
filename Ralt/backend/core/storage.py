"""Abstract storage layer supporting local disk (dev) and S3-compatible buckets (prod).

Private bucket (resumes, KYC docs) uses presigned URLs with short TTL.
Public bucket / CDN (company logos, avatars) serves immutable cacheable assets.
"""

from __future__ import annotations

import logging
from typing import Any

from django.conf import settings
from django.core.files.storage import FileSystemStorage, Storage

logger = logging.getLogger("hirehub.storage")


def use_s3_storage() -> bool:
    return bool(
        getattr(settings, "FEATURE_S3_STORAGE", False)
        and getattr(settings, "AWS_STORAGE_BUCKET_NAME", "")
    )


def get_private_storage() -> Storage:
    """Return private S3 storage when enabled, otherwise local non-public disk storage."""
    if use_s3_storage():
        from storages.backends.s3 import S3Storage

        return S3Storage(
            bucket_name=getattr(settings, "AWS_PRIVATE_BUCKET_NAME", "")
            or settings.AWS_STORAGE_BUCKET_NAME,
            access_key=getattr(settings, "AWS_ACCESS_KEY_ID", None) or None,
            secret_key=getattr(settings, "AWS_SECRET_ACCESS_KEY", None) or None,
            region_name=getattr(settings, "AWS_S3_REGION_NAME", "ap-south-1"),
            endpoint_url=getattr(settings, "AWS_S3_ENDPOINT_URL", None) or None,
            default_acl="private",
            querystring_auth=True,
            querystring_expire=int(getattr(settings, "SIGNED_URL_EXPIRY_SECONDS", 300)),
            file_overwrite=False,
            custom_domain=None,
        )
    return FileSystemStorage(location=settings.PRIVATE_MEDIA_ROOT, base_url=None)


def get_public_storage() -> Storage:
    """Return public/CDN S3 storage when enabled, otherwise local MEDIA_ROOT storage."""
    if use_s3_storage():
        from storages.backends.s3 import S3Storage

        cdn_domain = getattr(settings, "AWS_PUBLIC_CDN_DOMAIN", "") or None
        return S3Storage(
            bucket_name=settings.AWS_STORAGE_BUCKET_NAME,
            access_key=getattr(settings, "AWS_ACCESS_KEY_ID", None) or None,
            secret_key=getattr(settings, "AWS_SECRET_ACCESS_KEY", None) or None,
            region_name=getattr(settings, "AWS_S3_REGION_NAME", "ap-south-1"),
            endpoint_url=getattr(settings, "AWS_S3_ENDPOINT_URL", None) or None,
            default_acl="public-read",
            querystring_auth=False,
            file_overwrite=False,
            custom_domain=cdn_domain,
            object_parameters={"CacheControl": "public, max-age=604800"},
        )
    return FileSystemStorage(location=settings.MEDIA_ROOT, base_url=settings.MEDIA_URL)


def generate_presigned_private_url(file_field: Any, expires_seconds: int | None = None) -> str | None:
    """Return a short-lived presigned URL for a private S3 object, or None for local disk."""
    if not file_field or not use_s3_storage():
        return None
    ttl = int(expires_seconds or getattr(settings, "SIGNED_URL_EXPIRY_SECONDS", 300))
    storage = get_private_storage()
    try:
        return storage.url(file_field.name, expire=ttl)
    except TypeError:
        return storage.url(file_field.name)
    except Exception:
        logger.exception("Failed generating presigned URL for %s", file_field.name)
        return None
