"""Server-side HTML/XSS sanitization helpers powered by nh3."""
import html
import re

import nh3

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")


def sanitize_plain_text(value: str | None) -> str:
    """Strip all HTML tags, dangerous attributes, and control chars from single-line text."""
    if value is None:
        return ""
    cleaned = nh3.clean(str(value), tags=set())
    cleaned = html.unescape(cleaned)
    # Strip any tags introduced after unescaping entity-encoded markup
    cleaned = nh3.clean(cleaned, tags=set())
    cleaned = _CONTROL_CHARS_RE.sub("", cleaned)
    cleaned = _MULTI_SPACE_RE.sub(" ", cleaned)
    return cleaned.strip()


def sanitize_multiline_text(value: str | None) -> str:
    """Strip all HTML tags/XSS vectors while preserving line breaks."""
    if value is None:
        return ""
    cleaned = nh3.clean(str(value), tags=set())
    cleaned = html.unescape(cleaned)
    cleaned = nh3.clean(cleaned, tags=set())
    cleaned = _CONTROL_CHARS_RE.sub("", cleaned)
    lines = [line.strip() for line in cleaned.splitlines()]
    return "\n".join(lines).strip()
