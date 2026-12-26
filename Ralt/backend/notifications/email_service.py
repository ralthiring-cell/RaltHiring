"""Provider-agnostic EmailService (Console / SMTP / SendGrid / SES / Brevo) + unsubscribe tokens."""

from __future__ import annotations

import hmac
import hashlib
import logging
from abc import ABC, abstractmethod
from typing import Any

import requests
from django.conf import settings
from django.core import signing
from django.core.mail import EmailMultiAlternatives

from core.logging_utils import mask_email

logger = logging.getLogger("hirehub.emails")

UNSUBSCRIBE_SALT = "ralt.email.unsubscribe.v1"


def build_unsubscribe_token(email: str, category: str = "all") -> str:
    signer = signing.TimestampSigner(salt=UNSUBSCRIBE_SALT)
    return signer.sign_object({"email": email.strip().lower(), "category": category})


def verify_unsubscribe_token(token: str, max_age_days: int = 365) -> dict[str, str]:
    signer = signing.TimestampSigner(salt=UNSUBSCRIBE_SALT)
    return signer.unsign_object(token, max_age=max_age_days * 86400)


def build_unsubscribe_url(email: str, category: str = "all") -> str:
    token = build_unsubscribe_token(email, category=category)
    return f"{settings.FRONTEND_URL}/api/v1/notifications/unsubscribe/?token={token}"


def verify_email_webhook_signature(raw_body: bytes, signature: str) -> bool:
    """Verify HMAC-SHA256 signature for email provider bounce/complaint webhooks."""
    secret = (getattr(settings, "EMAIL_WEBHOOK_SECRET", "") or "").encode("utf-8")
    if not secret or not signature:
        return False
    expected = hmac.new(secret, raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip().lower())


class BaseEmailProvider(ABC):
    @abstractmethod
    def send(
        self,
        *,
        recipient: str,
        subject: str,
        text_body: str,
        html_body: str,
        headers: dict[str, str] | None = None,
    ) -> str:
        """Send email and return provider message ID (or empty string)."""


class DjangoMailProvider(BaseEmailProvider):
    """Uses Django's configured EMAIL_BACKEND (console or SMTP)."""

    def send(
        self,
        *,
        recipient: str,
        subject: str,
        text_body: str,
        html_body: str,
        headers: dict[str, str] | None = None,
    ) -> str:
        msg = EmailMultiAlternatives(
            subject=subject,
            body=text_body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[recipient],
            headers=headers or {},
        )
        msg.attach_alternative(html_body, "text/html")
        msg.send(fail_silently=False)
        return str(msg.extra_headers.get("Message-ID", ""))


class SendGridProvider(BaseEmailProvider):
    """SendGrid v3 HTTP API adapter."""

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key

    def send(
        self,
        *,
        recipient: str,
        subject: str,
        text_body: str,
        html_body: str,
        headers: dict[str, str] | None = None,
    ) -> str:
        if not self.api_key:
            raise RuntimeError("SENDGRID_API_KEY is not configured.")
        payload: dict[str, Any] = {
            "personalizations": [{"to": [{"email": recipient}]}],
            "from": {"email": settings.DEFAULT_FROM_EMAIL},
            "subject": subject,
            "content": [
                {"type": "text/plain", "value": text_body},
                {"type": "text/html", "value": html_body},
            ],
        }
        if headers:
            payload["headers"] = headers
        resp = requests.post(
            "https://api.sendgrid.com/v3/mail/send",
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            json=payload,
            timeout=15,
        )
        resp.raise_for_status()
        return resp.headers.get("X-Message-Id", "")


class BrevoProvider(BaseEmailProvider):
    """Brevo (formerly Sendinblue) transactional HTTP API adapter."""

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key

    def send(
        self,
        *,
        recipient: str,
        subject: str,
        text_body: str,
        html_body: str,
        headers: dict[str, str] | None = None,
    ) -> str:
        if not self.api_key:
            raise RuntimeError("BREVO_API_KEY is not configured.")
        payload: dict[str, Any] = {
            "sender": {"email": settings.DEFAULT_FROM_EMAIL},
            "to": [{"email": recipient}],
            "subject": subject,
            "textContent": text_body,
            "htmlContent": html_body,
        }
        if headers:
            payload["headers"] = headers
        resp = requests.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={"api-key": self.api_key, "Content-Type": "application/json"},
            json=payload,
            timeout=15,
        )
        resp.raise_for_status()
        return str(resp.json().get("messageId", ""))


class AmazonSESProvider(BaseEmailProvider):
    """Amazon SES adapter via boto3."""

    def send(
        self,
        *,
        recipient: str,
        subject: str,
        text_body: str,
        html_body: str,
        headers: dict[str, str] | None = None,
    ) -> str:
        import boto3

        client = boto3.client(
            "ses",
            region_name=getattr(settings, "AWS_S3_REGION_NAME", "ap-south-1"),
            aws_access_key_id=getattr(settings, "AWS_ACCESS_KEY_ID", None) or None,
            aws_secret_access_key=getattr(settings, "AWS_SECRET_ACCESS_KEY", None) or None,
        )
        result = client.send_email(
            Source=settings.DEFAULT_FROM_EMAIL,
            Destination={"ToAddresses": [recipient]},
            Message={
                "Subject": {"Data": subject, "Charset": "UTF-8"},
                "Body": {
                    "Text": {"Data": text_body, "Charset": "UTF-8"},
                    "Html": {"Data": html_body, "Charset": "UTF-8"},
                },
            },
        )
        return str(result.get("MessageId", ""))


class EmailService:
    """Facade resolving the active provider from EMAIL_PROVIDER setting."""

    @staticmethod
    def get_provider() -> BaseEmailProvider:
        name = (getattr(settings, "EMAIL_PROVIDER", "console") or "console").strip().lower()
        if name == "sendgrid":
            return SendGridProvider(getattr(settings, "SENDGRID_API_KEY", ""))
        if name == "brevo":
            return BrevoProvider(getattr(settings, "BREVO_API_KEY", ""))
        if name == "ses":
            return AmazonSESProvider()
        return DjangoMailProvider()

    @classmethod
    def send(
        cls,
        *,
        recipient: str,
        subject: str,
        text_body: str,
        html_body: str,
        unsubscribe_url: str = "",
    ) -> str:
        headers: dict[str, str] = {}
        if unsubscribe_url:
            headers["List-Unsubscribe"] = f"<{unsubscribe_url}>"
            headers["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
        provider = cls.get_provider()
        logger.info("Sending email via %s to %s", provider.__class__.__name__, mask_email(recipient))
        return provider.send(
            recipient=recipient,
            subject=subject,
            text_body=text_body,
            html_body=html_body,
            headers=headers or None,
        )
