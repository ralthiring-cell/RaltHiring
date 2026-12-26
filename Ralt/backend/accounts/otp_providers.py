"""Pluggable phone OTP delivery providers: Console, MSG91 (India DLT), and Twilio."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod

import requests
from django.conf import settings

from core.logging_utils import mask_pii

logger = logging.getLogger("hirehub.otp")


class BaseOTPProvider(ABC):
    """Abstract interface for SMS/OTP delivery backends."""

    @abstractmethod
    def send_otp(self, phone: str, otp_code: str) -> bool:
        """Deliver a one-time passcode to the given E.164 phone number."""


class ConsoleOTPProvider(BaseOTPProvider):
    """Safe development provider that logs masked delivery status without leaking codes."""

    def send_otp(self, phone: str, otp_code: str) -> bool:
        logger.info("OTP queued via console provider for %s (digits=%d)", mask_pii(phone), len(otp_code))
        return True


class MSG91OTPProvider(BaseOTPProvider):
    """MSG91 v5 SMS OTP gateway adapter (India DLT ready)."""

    def __init__(self, api_key: str, template_id: str = "") -> None:
        self.api_key = api_key
        self.template_id = template_id

    def send_otp(self, phone: str, otp_code: str) -> bool:
        if not self.api_key:
            logger.error("MSG91 OTP provider configured without OTP_PROVIDER_API_KEY.")
            return False
        mobile = phone.lstrip("+")
        try:
            resp = requests.post(
                "https://control.msg91.com/api/v5/otp",
                headers={"authkey": self.api_key, "Content-Type": "application/json"},
                params={"mobile": mobile, "otp": otp_code, "template_id": self.template_id},
                timeout=10,
            )
            ok = 200 <= resp.status_code < 300
            if not ok:
                logger.warning("MSG91 OTP failed status=%d for %s", resp.status_code, mask_pii(phone))
            return ok
        except Exception:
            logger.exception("MSG91 OTP dispatch error for %s", mask_pii(phone))
            return False


class TwilioOTPProvider(BaseOTPProvider):
    """Twilio Programmable Messaging OTP adapter."""

    def __init__(self, account_sid: str, auth_token: str, from_number: str) -> None:
        self.account_sid = account_sid
        self.auth_token = auth_token
        self.from_number = from_number

    def send_otp(self, phone: str, otp_code: str) -> bool:
        if not (self.account_sid and self.auth_token and self.from_number):
            logger.error("Twilio OTP provider missing TWILIO_ACCOUNT_SID/AUTH_TOKEN/FROM_NUMBER.")
            return False
        expiry_mins = int(getattr(settings, "OTP_EXPIRY_MINUTES", 5))
        body = f"Your RALT Hiring verification code is {otp_code}. Valid for {expiry_mins} minutes."
        try:
            resp = requests.post(
                f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/Messages.json",
                auth=(self.account_sid, self.auth_token),
                data={"From": self.from_number, "To": phone, "Body": body},
                timeout=10,
            )
            ok = 200 <= resp.status_code < 300
            if not ok:
                logger.warning("Twilio OTP failed status=%d for %s", resp.status_code, mask_pii(phone))
            return ok
        except Exception:
            logger.exception("Twilio OTP dispatch error for %s", mask_pii(phone))
            return False


def get_otp_provider() -> BaseOTPProvider:
    """Resolve the active OTP provider from settings."""
    provider_name = (getattr(settings, "OTP_PROVIDER", "console") or "console").strip().lower()
    if provider_name == "msg91":
        return MSG91OTPProvider(
            api_key=getattr(settings, "OTP_PROVIDER_API_KEY", ""),
            template_id=getattr(settings, "MSG91_TEMPLATE_ID", ""),
        )
    if provider_name == "twilio":
        return TwilioOTPProvider(
            account_sid=getattr(settings, "TWILIO_ACCOUNT_SID", ""),
            auth_token=getattr(settings, "TWILIO_AUTH_TOKEN", ""),
            from_number=getattr(settings, "TWILIO_FROM_NUMBER", ""),
        )
    return ConsoleOTPProvider()
