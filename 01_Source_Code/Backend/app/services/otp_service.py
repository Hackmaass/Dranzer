"""Twilio Verify REST OTP provider for server-controlled citizen authentication."""

from __future__ import annotations

import hmac
import re
import threading
import time
from typing import Protocol

from fastapi import Depends, HTTPException, status
import httpx

from app.config import Settings, get_settings, is_placeholder_secret
from app.security import hash_citizen_phone

_TWILIO_TIMEOUT = httpx.Timeout(connect=5.0, read=10.0, write=5.0, pool=5.0)
_SERVICE_SID_RE = re.compile(r"^VA[0-9a-fA-F]{32}$")


class CitizenOtpProvider(Protocol):
    """Abstraction over SMS OTP verification to allow deterministic test injection."""

    def is_ready(self) -> bool:
        ...

    def start_verification(self, phone_e164: str) -> None:
        ...

    def check_verification(self, phone_e164: str, code: str) -> bool:
        ...


class TwilioVerifyProvider:
    """Twilio Verify v2 REST client authenticating via dedicated API Key credentials."""

    def __init__(self, settings: Settings) -> None:
        self._api_key_sid = settings.twilio_api_key_sid.strip()
        self._api_key_secret = settings.twilio_api_key_secret.strip()
        self._service_sid = settings.twilio_verify_service_sid.strip()

    def _require_configured(self) -> None:
        values = (self._api_key_sid, self._api_key_secret, self._service_sid)
        if any(not v or is_placeholder_secret(v) for v in values):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Citizen OTP verification provider is not configured on the server.",
            )
        if not _SERVICE_SID_RE.fullmatch(self._service_sid):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Citizen OTP verification provider configuration is invalid.",
            )

    def is_ready(self) -> bool:
        try:
            self._require_configured()
        except HTTPException:
            return False
        return True

    def start_verification(self, phone_e164: str) -> None:
        self._require_configured()
        url = f"https://verify.twilio.com/v2/Services/{self._service_sid}/Verifications"
        try:
            resp = httpx.post(
                url,
                data={"To": phone_e164, "Channel": "sms"},
                auth=(self._api_key_sid, self._api_key_secret),
                timeout=_TWILIO_TIMEOUT,
            )
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="SMS verification service is temporarily unavailable.",
            ) from exc

        if resp.status_code == 429:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many OTP requests. Please try again later.",
            )
        if resp.status_code == 400:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unable to send verification code to the provided phone number.",
            )
        if not resp.is_success:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="SMS verification service is temporarily unavailable.",
            )

        try:
            payload = resp.json()
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="SMS verification service returned an invalid response.",
            ) from exc
        if str(payload.get("status", "")).lower() not in {"pending", "approved"}:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="SMS verification challenge could not be initiated.",
            )

    def check_verification(self, phone_e164: str, code: str) -> bool:
        self._require_configured()
        url = f"https://verify.twilio.com/v2/Services/{self._service_sid}/VerificationCheck"
        try:
            resp = httpx.post(
                url,
                data={"To": phone_e164, "Code": code},
                auth=(self._api_key_sid, self._api_key_secret),
                timeout=_TWILIO_TIMEOUT,
            )
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="SMS verification service is temporarily unavailable.",
            ) from exc

        # Twilio Verify returns 404 when no active verification session exists (e.g. expired).
        if resp.status_code == 404:
            return False
        if resp.status_code == 429:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many verification attempts. Please wait before retrying.",
            )
        if resp.status_code == 400:
            return False
        if not resp.is_success:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="SMS verification service is temporarily unavailable.",
            )

        try:
            payload = resp.json()
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="SMS verification service returned an invalid response.",
            ) from exc
        return str(payload.get("status", "")).lower() == "approved"


_DEV_MOCK_LOCK = threading.RLock()
_DEV_MOCK_CHALLENGES: dict[tuple[str, str], float] = {}
_MAX_DEV_MOCK_CHALLENGES = 2048


class DevMockOtpProvider:
    """Explicit local-development-only mock OTP verifier (forbidden outside dev mode)."""

    def __init__(self, settings: Settings) -> None:
        if not settings.is_development_env():
            raise RuntimeError("DevMockOtpProvider cannot be instantiated outside development.")
        self._settings = settings
        self._expected_code = settings.dev_citizen_mock_otp.strip()
        self._ttl_seconds = max(1, int(settings.citizen_otp_window_seconds))

    def _ensure_ready(self) -> None:
        if not self._expected_code or len(self._expected_code) < 4 or is_placeholder_secret(self._expected_code):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Development mock OTP code is not configured.",
            )

    def is_ready(self) -> bool:
        return True

    @staticmethod
    def _prune_expired_locked(now: float) -> None:
        expired = [k for k, exp in _DEV_MOCK_CHALLENGES.items() if exp <= now]
        for k in expired:
            del _DEV_MOCK_CHALLENGES[k]

    def start_verification(self, phone_e164: str) -> None:
        self._ensure_ready()
        key = (hash_citizen_phone(phone_e164, self._settings), self._expected_code)
        with _DEV_MOCK_LOCK:
            now = time.monotonic()
            self._prune_expired_locked(now)
            if key not in _DEV_MOCK_CHALLENGES and len(_DEV_MOCK_CHALLENGES) >= _MAX_DEV_MOCK_CHALLENGES:
                oldest_key = min(_DEV_MOCK_CHALLENGES, key=lambda k: _DEV_MOCK_CHALLENGES[k])
                _DEV_MOCK_CHALLENGES.pop(oldest_key, None)
            _DEV_MOCK_CHALLENGES[key] = now + self._ttl_seconds

    def check_verification(self, phone_e164: str, code: str) -> bool:
        self._ensure_ready()
        key = (hash_citizen_phone(phone_e164, self._settings), self._expected_code)
        submitted = code.strip().encode("utf-8")
        expected = self._expected_code.encode("utf-8")
        # Acquire monotonic timestamp inside the lock immediately before expiry checks.
        with _DEV_MOCK_LOCK:
            now = time.monotonic()
            self._prune_expired_locked(now)
            expires_at = _DEV_MOCK_CHALLENGES.get(key)
            if expires_at is None or expires_at <= now:
                _DEV_MOCK_CHALLENGES.pop(key, None)
                return False
            if not hmac.compare_digest(submitted, expected):
                return False
            _DEV_MOCK_CHALLENGES.pop(key, None)
            return True


def get_otp_provider(cfg: Settings = Depends(get_settings)) -> CitizenOtpProvider:
    """Resolve active OTP verification provider (fails closed unless dev mock explicitly set)."""
    if cfg.is_development_env() and (cfg.citizen_otp_provider or "").strip().lower() == "mock":
        return DevMockOtpProvider(cfg)
    return TwilioVerifyProvider(cfg)
