"""Structured JSON logging formatter and PII masking helpers."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any

EMAIL_RE = re.compile(r"([A-Za-z0-9._%+-]{1,2})[A-Za-z0-9._%+-]*(@[A-Za-z0-9.-]+\.[A-Za-z]{2,})")
PHONE_RE = re.compile(r"(\+91)?([6-9]\d{2})\d{4}(\d{3})")


def mask_pii(text: str) -> str:
    """Mask email addresses and Indian mobile numbers before logging."""
    if not text:
        return ""
    masked = EMAIL_RE.sub(r"\1***\2", str(text))
    masked = PHONE_RE.sub(r"\1\2****\3", masked)
    return masked


def mask_email(email: str) -> str:
    """Mask a single email address for audit/log output."""
    if "@" not in email:
        return "***"
    local, domain = email.split("@", 1)
    prefix = local[:2] if len(local) >= 2 else local[:1]
    return f"{prefix}***@{domain}"


class JSONLogFormatter(logging.Formatter):
    """Compact structured JSON log formatter with automatic PII masking."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": mask_pii(record.getMessage()),
        }
        request_id = getattr(record, "request_id", None)
        if request_id:
            payload["request_id"] = request_id
        if record.exc_info:
            payload["exc"] = mask_pii(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False)
