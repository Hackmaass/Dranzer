"""JWT authentication and role-based access control (RBAC)."""

from __future__ import annotations

import base64
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import math
import re
from threading import Lock
import time
from typing import Any, Literal
import uuid

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from app.config import Settings, get_settings, is_placeholder_secret

ALGORITHM = "HS256"
bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthenticatedUser:
    """Represents the verified caller extracted from a JWT token."""

    user_id: str
    role: Literal["citizen", "officer"]
    display_name: str
    phone: str | None = None
    department_id: str | None = None


def create_access_token(
    *,
    user_id: str,
    role: Literal["citizen", "officer"],
    display_name: str,
    phone: str | None = None,
    department_id: str | None = None,
    settings: Settings | None = None,
    expires_hours: int = 24,
) -> str:
    """Create a signed HS256 JWT token."""
    cfg = settings or get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "role": role,
        "name": display_name,
        "phone": phone,
        "department_id": department_id,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=expires_hours)).timestamp()),
    }
    return jwt.encode(payload, cfg.jwt_secret, algorithm=ALGORITHM)


def decode_access_token(token: str, settings: Settings | None = None) -> AuthenticatedUser:
    """Verify and decode a JWT token into AuthenticatedUser."""
    cfg = settings or get_settings()
    try:
        payload = jwt.decode(token, cfg.jwt_secret, algorithms=[ALGORITHM])
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
        ) from exc

    role = payload.get("role")
    sub = payload.get("sub")
    exp = payload.get("exp")
    iat = payload.get("iat")
    if (
        role not in {"citizen", "officer"}
        or not isinstance(sub, str)
        or not sub.strip()
        or not isinstance(exp, (int, float))
        or not isinstance(iat, (int, float))
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed authentication claims",
        )
    return AuthenticatedUser(
        user_id=sub.strip(),
        role=role,
        display_name=str(payload.get("name") or sub),
        phone=payload.get("phone"),
        department_id=payload.get("department_id"),
    )


def verify_officer_passcode(submitted: str, settings: Settings) -> bool:
    """Verify the shared demo officer passcode using constant-time comparison."""
    expected = settings.demo_officer_passcode.strip()
    if not expected or not submitted or is_placeholder_secret(expected):
        return False
    return hmac.compare_digest(submitted.encode("utf-8"), expected.encode("utf-8"))


def twilio_signature(url: str, params: dict[str, Any], auth_token: str) -> str:
    """Twilio request signature: HMAC-SHA1 of the URL followed by sorted form fields."""
    payload = url + "".join(f"{key}{params[key]}" for key in sorted(params))
    digest = hmac.new(auth_token.encode(), payload.encode(), hashlib.sha1).digest()
    return base64.b64encode(digest).decode()


def extract_client_ip(request: Request, settings: Settings) -> str:
    """Resolve client IP without blindly trusting spoofable X-Forwarded-For headers."""
    peer_ip = request.client.host if request.client else "unknown"
    trusted = settings.trusted_proxy_ip_set
    if peer_ip in trusted:
        raw_xff = request.headers.get("x-forwarded-for", "")
        hops = [h.strip() for h in raw_xff.split(",") if h.strip()]
        for hop in reversed(hops):
            if hop not in trusted:
                return hop
    return peer_ip


class OfficerLoginRateLimiter:
    """Thread-safe bounded sliding-window failed-attempt limiter per client IP.

    shortcut: In-memory per worker process (`--workers 1`); use shared Redis if horizontally scaled.
    """

    def __init__(
        self,
        *,
        max_attempts: int = 5,
        window_seconds: int = 300,
        max_tracked_keys: int = 2048,
    ) -> None:
        self._max_attempts = max(1, int(max_attempts))
        self._window_seconds = max(1, int(window_seconds))
        self._max_tracked_keys = max(1, int(max_tracked_keys))
        self._lock = Lock()
        self._failures: dict[str, deque[float]] = {}

    def _prune(self, bucket: deque[float], now: float) -> None:
        cutoff = now - self._window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

    def _cleanup_expired_locked(self, now: float) -> None:
        stale_keys = []
        for k, bucket in self._failures.items():
            self._prune(bucket, now)
            if not bucket:
                stale_keys.append(k)
        for k in stale_keys:
            del self._failures[k]
        # Evict lowest-attempt non-locked entries first so multi-IP floods cannot flush active lockouts.
        while len(self._failures) >= self._max_tracked_keys:
            evictable = [
                k for k, bucket in self._failures.items() if len(bucket) < self._max_attempts
            ]
            if not evictable:
                break
            victim_key = min(evictable, key=lambda k: (len(self._failures[k]), self._failures[k][-1]))
            del self._failures[victim_key]

    def check_allowed(self, key: str) -> tuple[bool, int]:
        now = time.monotonic()
        with self._lock:
            bucket = self._failures.get(key)
            if not bucket:
                if len(self._failures) >= self._max_tracked_keys:
                    self._cleanup_expired_locked(now)
                    if len(self._failures) >= self._max_tracked_keys:
                        # Table saturated exclusively with active lockouts; fail safe briefly.
                        earliest_unlock = min((b[0] for b in self._failures.values() if b), default=now)
                        retry_after = max(1, math.ceil(self._window_seconds - (now - earliest_unlock)))
                        return False, retry_after
                return True, 0
            self._prune(bucket, now)
            if not bucket:
                del self._failures[key]
                return True, 0
            if len(bucket) < self._max_attempts:
                return True, 0
            retry_after = max(1, math.ceil(self._window_seconds - (now - bucket[0])))
            return False, retry_after

    def record_failure(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            if key not in self._failures and len(self._failures) >= self._max_tracked_keys:
                self._cleanup_expired_locked(now)
                if len(self._failures) >= self._max_tracked_keys:
                    # Preserve active lockouts rather than letting flood traffic push them out.
                    return
            bucket = self._failures.setdefault(key, deque())
            self._prune(bucket, now)
            bucket.append(now)

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedUser:
    """FastAPI dependency returning the authenticated user."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer authentication token",
        )
    return decode_access_token(credentials.credentials, settings=settings)


def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedUser | None:
    """FastAPI dependency returning AuthenticatedUser if provided, else None."""
    if credentials is None or not credentials.credentials:
        return None
    return decode_access_token(credentials.credentials, settings=settings)


def require_officer(user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
    """Enforce officer/admin role for Command Centre endpoints."""
    if user.role != "officer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Officer or administrator role required",
        )
    return user


_PHONE_RE = re.compile(r"(?:\+?91[\s-]?)?[6-9]\d{9}\b")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_AADHAAR_RE = re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")


def generate_anon_alias() -> str:
    """Generate a non-identifying complainant alias for masked displays."""
    return f"ANON-{uuid.uuid4().hex[:6].upper()}"


def scrub_pii(
    text: str,
    *,
    known_names: list[str] | None = None,
    known_phones: list[str] | None = None,
    known_emails: list[str] | None = None,
) -> str:
    """Redact personal identifiers from text before external LLM or Langfuse calls."""
    if not text:
        return ""
    cleaned = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    cleaned = _PHONE_RE.sub("[REDACTED_PHONE]", cleaned)
    cleaned = _AADHAAR_RE.sub("[REDACTED_ID]", cleaned)

    for value, tag in (
        [(e, "[REDACTED_EMAIL]") for e in (known_emails or [])]
        + [(p, "[REDACTED_PHONE]") for p in (known_phones or [])]
        + [(n, "[REDACTED_NAME]") for n in (known_names or [])]
    ):
        if value and len(value.strip()) >= 3:
            cleaned = re.sub(re.escape(value.strip()), tag, cleaned, flags=re.IGNORECASE)
    return cleaned


def mask_contact(contact: str | None) -> str:
    """Mask phone or email for audit logs and notification outbox."""
    if not contact:
        return "anonymous"
    val = contact.strip()
    if "@" in val:
        local, domain = val.split("@", 1)
        return f"{local[:2]}***@{domain}"
    if len(val) >= 4:
        return f"{'*' * (len(val) - 4)}{val[-4:]}"
    return "***"


def scrub_dict_for_trace(payload: dict[str, Any]) -> dict[str, Any]:
    """Recursively scrub string values inside a trace payload dictionary."""
    safe: dict[str, Any] = {}
    pii_keys = {"full_name", "citizen_name", "phone", "citizen_phone", "email", "citizen_email", "precise_address", "precise_lat", "precise_lng"}
    for key, val in payload.items():
        if key in pii_keys:
            safe[key] = "[REDACTED]"
        elif isinstance(val, str):
            safe[key] = scrub_pii(val)
        elif isinstance(val, dict):
            safe[key] = scrub_dict_for_trace(val)
        elif isinstance(val, list):
            safe[key] = [
                scrub_dict_for_trace(item)
                if isinstance(item, dict)
                else (scrub_pii(item) if isinstance(item, str) else item)
                for item in val
            ]
        else:
            safe[key] = val
    return safe

