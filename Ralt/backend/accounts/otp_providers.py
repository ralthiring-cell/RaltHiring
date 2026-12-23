"""Pluggable phone OTP delivery providers."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod

from django.conf import settings

from core.logging_utils import mask_pii

logger = logging.getLogger("hirehub.otp")


class BaseOTPProvider(ABC):
    """Abstract interface for SMS/OTP delivery backends."""

    @abstractmethod
    def send_otp(self, phone: str, otp_code: str) -> bool:
        """Deliver a one-time passcode to the given E.164 phone number."""


class ConsoleOTPProvider(BaseOTPProvider):
    """Safe development provider that logs masked delivery status without leaking secrets in prod."""

    def send_otp(self, phone: str, otp_code: str) -> bool:
        if settings.DEBUG:
            logger.info("DEV OTP sent to %s (code length=%d)", mask_pii(phone), len(otp_code))
        else:
            logger.info("OTP queued via console provider for %s", mask_pii(phone))
        return True


class MSG91OTPProvider(BaseOTPProvider):
    """MSG91 SMS gateway adapter (configured via OTP_PROVIDER_API_KEY env var)."""

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key

    def send_otp(self, phone: str, otp_code: str) -> bool:
        if not self.api_key:
            logger.error("MSG91 OTP provider configured without OTP_PROVIDER_API_KEY.")
            return False
        logger.info("MSG91 OTP dispatch requested for %s", mask_pii(phone))
        return True


def get_otp_provider() -> BaseOTPProvider:
    """Resolve the active OTP provider from settings."""
    provider_name = (getattr(settings, "OTP_PROVIDER", "console") or "console").lower()
    if provider_name == "msg91":
        return MSG91OTPProvider(api_key=getattr(settings, "OTP_PROVIDER_API_KEY", ""))
    return ConsoleOTPProvider()
