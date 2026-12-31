"""Who is calling: a citizen with a signed token, or an officer with an open session."""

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

from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.services import officer_accounts
from app.services.holds import is_private
from app.services.phone_numbers import normalize_e164_phone as normalize_e164_phone
from app.services.roles import FIELD_WORKER, ROLES, Scope, scope_of

ALGORITHM = "HS256"
bearer_scheme = HTTPBearer(auto_error=False)


# "unverified": the person gave a number, but nobody checked that it is theirs.
AuthType = Literal["registered", "unverified", "anonymous", "officer"]
_CITIZEN_TYPES = {"registered", "unverified", "anonymous"}


@dataclass(frozen=True)
class AuthenticatedUser:
    """The checked caller: a citizen from the signed token, or an officer from the open session."""

    user_id: str
    role: Literal["citizen", "officer"]
    display_name: str
    phone: str | None = None
    department_id: str | None = None
    auth_type: AuthType | None = None
    is_anonymous: bool = False
    contact_phone: str | None = None  # Told by the person, not checked. Never opens anything and is never messaged.
    officer_role: str | None = None  # One of ``roles.ROLES``.
    taluka: str | None = None
    session: str = ""  # The hash that names an officer's open session.
    opened_by: str | None = None  # The head of the district, who looks at the page of this officer.

    def __post_init__(self) -> None:
        resolved = self.auth_type
        if resolved is None:
            if self.role == "officer":
                resolved = "officer"
                object.__setattr__(self, "auth_type", resolved)
            else:
                raise ValueError("Citizen AuthenticatedUser must explicitly specify auth_type.")
        if self.role == "officer":
            if resolved != "officer" or self.is_anonymous:
                raise ValueError("Officer identity must have auth_type='officer' and is_anonymous=False.")
            role = ROLES.get(self.officer_role or "")
            if not role or role.limited_to and not getattr(self, role.limited_to):
                raise ValueError("An officer needs a role, and the taluka or department that belongs to it.")
        elif resolved not in _CITIZEN_TYPES:
            raise ValueError("Citizen identity must use a citizen auth_type.")
        elif self.is_anonymous != (resolved == "anonymous"):
            raise ValueError("Citizen is_anonymous flag must match auth_type.")
        if resolved in {"anonymous", "unverified"} and self.phone is not None:
            raise ValueError("Anonymous and unverified identities cannot carry a verified phone number.")
        if self.contact_phone is not None and resolved != "unverified":
            raise ValueError("Only an unverified identity carries an unchecked number.")

    @property
    def scope(self) -> Scope:
        """The cases this officer may see."""
        if self.role != "officer" or not self.officer_role:
            raise ValueError("A citizen has no part of the district.")
        return scope_of(self.officer_role, officer_id=self.user_id, department_id=self.department_id, taluka=self.taluka)

    def may(self, action: str) -> bool:
        return self.role == "officer" and action in ROLES[self.officer_role or ""].may

    @property
    def signature(self) -> str:
        """How the log names this officer."""
        who = f"{self.display_name}, opened by {self.opened_by}" if self.opened_by else self.display_name
        return f"{who} ({ROLES[self.officer_role or ''].title})"


def create_access_token(
    *,
    user_id: str,
    role: Literal["citizen"],
    display_name: str,
    auth_type: AuthType,
    phone: str | None = None,
    contact_phone: str | None = None,
    settings: Settings | None = None,
    expires_hours: int = 24,
) -> str:
    """A signed token for a citizen. Officers get an open session instead, see ``officer_accounts``."""
    cfg = settings or get_settings()
    if role != "citizen" or auth_type not in _CITIZEN_TYPES:
        raise ValueError("Only citizens get a signed token.")
    is_anon = auth_type == "anonymous"
    if auth_type == "registered" and (not phone or not phone.strip()):
        raise ValueError("Registered citizen tokens require a verified phone number.")

    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "role": role,
        "auth_type": auth_type,
        "is_anonymous": is_anon,
        "name": display_name,
        "phone": phone if auth_type == "registered" else None,
        **({"contact_phone": contact_phone} if auth_type == "unverified" and contact_phone else {}),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=expires_hours)).timestamp()),
    }
    return jwt.encode(payload, cfg.jwt_secret, algorithm=ALGORITHM)


def decode_access_token(token: str, settings: Settings | None = None) -> AuthenticatedUser:
    """The citizen a signed token belongs to. A signed officer token opens nothing, whoever signed it."""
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
        role != "citizen"
        or not isinstance(sub, str)
        or not sub.strip()
        or not isinstance(exp, (int, float))
        or not isinstance(iat, (int, float))
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed authentication claims",
        )

    raw_auth_type = payload.get("auth_type")
    raw_anon = payload.get("is_anonymous")
    raw_phone = payload.get("phone")

    if raw_auth_type not in _CITIZEN_TYPES or not isinstance(raw_anon, bool):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed citizen authentication claims",
        )
    if (raw_auth_type == "anonymous") != raw_anon:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Inconsistent citizen authentication claims",
        )
    if raw_auth_type != "registered" and raw_phone is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Only a verified citizen token can contain a phone claim",
        )
    if raw_auth_type == "registered" and (not isinstance(raw_phone, str) or not raw_phone.strip()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Registered citizen token missing verified phone claim",
        )

    return AuthenticatedUser(
        user_id=sub.strip(),
        role=role,
        display_name=str(payload.get("name") or sub),
        phone=str(raw_phone).strip() if raw_phone is not None else None,
        auth_type=raw_auth_type,
        is_anonymous=raw_anon,
        contact_phone=str(payload["contact_phone"]) if raw_auth_type == "unverified" and payload.get("contact_phone") else None,
    )


def hash_citizen_phone(e164_phone: str, settings: Settings) -> str:
    """Compute a keyed HMAC-SHA256 digest of a normalized E.164 phone number."""
    pepper = settings.effective_citizen_pepper().encode("utf-8")
    return hmac.new(pepper, e164_phone.encode("utf-8"), hashlib.sha256).hexdigest()


def citizen_account_of(repo: Any, e164_phone: str, settings: Settings) -> str:
    """The lasting account of a checked number: the same one in the app, on WhatsApp and by SMS."""
    older = [to_auth_uuid(f"citizen-{e164_phone}")]
    if e164_phone.startswith("+91") and len(e164_phone) == 13:
        older.append(to_auth_uuid(f"citizen-{e164_phone.removeprefix('+91')}"))
    return repo.get_or_create_citizen_account(
        phone_lookup_hash=hash_citizen_phone(e164_phone, settings), verified_e164_phone=e164_phone, legacy_candidate_ids=tuple(older)
    )


def to_auth_uuid(user_id: str) -> str:
    """Resolve an identity subject cleanly to a canonical UUID string."""
    try:
        return str(uuid.UUID(user_id))
    except ValueError:
        return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"nivaran:{user_id}"))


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

    def _check_allowed_locked(self, key: str, now: float) -> tuple[bool, int]:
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

    def _record_locked(self, key: str, now: float) -> None:
        if key not in self._failures and len(self._failures) >= self._max_tracked_keys:
            self._cleanup_expired_locked(now)
            if len(self._failures) >= self._max_tracked_keys:
                # Preserve active lockouts rather than letting flood traffic push them out.
                return
        bucket = self._failures.setdefault(key, deque())
        self._prune(bucket, now)
        bucket.append(now)

    def check_allowed(self, key: str) -> tuple[bool, int]:
        now = time.monotonic()
        with self._lock:
            return self._check_allowed_locked(key, now)

    def record_failure(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            self._record_locked(key, now)

    def consume_attempt(self, key: str) -> tuple[bool, int]:
        """Atomically check allowance and record an attempt inside a single lock acquisition."""
        now = time.monotonic()
        with self._lock:
            allowed, retry_after = self._check_allowed_locked(key, now)
            if not allowed:
                return False, retry_after
            self._record_locked(key, now)
            return True, 0

    @classmethod
    def check_and_record_pair(
        cls,
        first: "OfficerLoginRateLimiter",
        first_key: str,
        second: "OfficerLoginRateLimiter",
        second_key: str,
    ) -> tuple[bool, int]:
        """Atomically reserve one attempt across two limiters in consistent lock order."""
        now = time.monotonic()
        with first._lock, second._lock:
            ok1, retry1 = first._check_allowed_locked(first_key, now)
            ok2, retry2 = second._check_allowed_locked(second_key, now)
            if not ok1 or not ok2:
                return False, max(retry1 if not ok1 else 0, retry2 if not ok2 else 0, 1)
            first._record_locked(first_key, now)
            second._record_locked(second_key, now)
            return True, 0

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)


def _officer(account: dict[str, Any]) -> AuthenticatedUser:
    return AuthenticatedUser(
        user_id=account["officer_id"],
        role="officer",
        display_name=account["full_name"],
        officer_role=account["role"],
        department_id=account["department_id"],
        taluka=account["taluka"],
        session=account["session"],
        opened_by=account.get("opened_by"),
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> AuthenticatedUser:
    """Any signed-in person. Use ``require_officer``, ``require_field_worker`` or ``require_citizen`` where one is meant."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer authentication token",
        )
    token = credentials.credentials
    if not token.startswith(officer_accounts.TOKEN_PREFIX):
        return decode_access_token(token, settings=settings)
    account = officer_accounts.account_of(repo, token)
    if not account:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Please sign in again.")
    return _officer(account)


def _refuse(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


def require_any_officer(user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
    if user.role != "officer":
        raise _refuse("Only officers can do this.")
    return user


def require_officer(user: AuthenticatedUser = Depends(require_any_officer)) -> AuthenticatedUser:
    """An officer who works in an office. Field workers have their own pages under ``/api/field``."""
    if user.officer_role == FIELD_WORKER:
        raise _refuse("Field workers see only their own work.")
    return user


def require_field_worker(user: AuthenticatedUser = Depends(require_any_officer)) -> AuthenticatedUser:
    if user.officer_role != FIELD_WORKER:
        raise _refuse("This page is for field workers.")
    return user


def require_citizen(user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
    """Enforce citizen role for citizen-only endpoints such as self-tracking and disputes."""
    if user.role != "citizen":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Citizen role required",
        )
    return user


def is_grievance_owner(user: AuthenticatedUser, vault: dict[str, Any] | None) -> bool:
    """Return True only when the authenticated citizen's server UUID owns the grievance vault."""
    if user.role != "citizen" or not vault or not vault.get("auth_user_id"):
        return False
    return str(vault["auth_user_id"]) == to_auth_uuid(user.user_id)


def require_grievance_reader(
    user: AuthenticatedUser, vault: dict[str, Any] | None, case: dict[str, Any], *, photo: bool = False
) -> None:
    """The owning citizen, or an officer who may see this case. A field worker sees only the photo of an ordinary case."""
    if user.role == "officer" and user.scope.allows(case):
        if user.officer_role != FIELD_WORKER or photo and not is_private(case):
            return
    if is_grievance_owner(user, vault):
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")


def require_grievance_owner(citizen: AuthenticatedUser, vault: dict[str, Any] | None) -> None:
    """Allow citizen-only mutations exclusively for the owning citizen."""
    if not is_grievance_owner(citizen, vault):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")


# People write a number as 98765 43210, +91-98765-43210 or ९८७६५ ४३२१०.
_GAP = r"[ \t\u00a0.\-\u2010-\u2013]"
_PHONE_RE = re.compile(
    rf"(?<!\d)(?:\+?(?:91|९१){_GAP}{{0,2}}|[0०]{_GAP}?)?[6-9६-९](?:{_GAP}?\d){{9}}(?!\d)"
)
# Every part has a maximum length: without one, a long text without an @ takes minutes to check.
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63}){1,8}")
_AADHAAR_RE = re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")

# "My name is ..." A complaint such as "my name is missing from the list" must keep its words.
_WORD = r"[\u0900-\u0963\u0970-\u097f]+"
_NOT_A_NAME_DEV = (
    r"(?:याद|सूच|लिस्ट|नाह|नही|नहीं|चुक|गलत|ग़लत|गहाळ|गायब|कट|काढ|काट|छूट|वगळ|राहिल|अजून|अभी|दुरुस्त|बदल|नोंद|दर्ज"
    r"|सातबार|राशन|रेशन|मतदार|मतदाता|में|मध्ये|पर|से|का|की|के)"
)
_END_DEV = r"(?:आहे|असून|है|और|आणि|हूँ|हूं)(?![\u0900-\u0963\u0970-\u097f])"
_NAME_DEV_RE = re.compile(
    rf"((?:माझ[ेंा]?|मेरा)\s+(?:नाव|नाम)\s+)((?!{_NOT_A_NAME_DEV}|{_END_DEV}){_WORD}"
    rf"(?:\s+(?!{_NOT_A_NAME_DEV}|{_END_DEV}){_WORD}){{0,2}})(?=\s+{_END_DEV}|\s*(?:[,.;।!\n]|$))"
)
_NOT_A_NAME_EN = (
    r"(?:missing|not|wrong|wrongly|incorrect\w*|mis\w*|spel\w*|in|on|absent|removed|deleted|cut|listed|registered"
    r"|written|printed|still|also|there|no|the|a|being|left|struck)\b"
)
_NAME_EN_RE = re.compile(
    rf"((?i:\bmy name is)\s+)((?!(?i:{_NOT_A_NAME_EN}))[^\W\d_]+"
    r"(?:\s+(?:[A-Z][^\W\d_]+|(?!and\b)[^\W\d_]+(?=\s+and\b|\s*[.,;!?\n]|\s*$))){0,2})"
)
# Another person: a name after a title, or "a man named ...". "Dr. Ambedkar Chowk" is a place and keeps its words.
_PLACE_EN = (
    r"(?i:mandir|temple|nagar|chowk|chauk|school|college|vidyalaya|road|marg|path|hospital|clinic|colony|putala|statue|garden|park"
    r"|hall|bhavan|bhawan|maidan|stadium|market|wadi|society|complex|ghat|math|library|station|stand|gate|lane|galli|peth|bridge)\b"
)
_PLACE_DEV = (
    r"(?:मंदिर|नगर|चौक|शाळ|स्कूल|विद्यालय|महाविद्यालय|कॉलेज|रोड|रस्ता|मार्ग|पथ|रुग्णालय|दवाखान|हॉस्पिटल|अस्पताल|कॉलनी|पुतळ|उद्यान|पार्क"
    r"|सभागृह|भवन|मैदान|बाजार|मार्केट|वाडी|सोसायटी|घाट|मठ|वाचनालय|स्टेशन|गेट|गल्ली|पेठ|पूल)"
)
_TITLED_EN_RE = re.compile(
    rf"(\b(?:(?:Mr|Mrs|Ms|Miss|Dr|Smt|Shri|Shrimati|Sri|Adv|Prof)\b\.?|[Nn]amed|[Cc]alled)\s+)"
    rf"(?!(?:[A-Z][\w.]*\s+){{0,4}}{_PLACE_EN})[A-Z][a-z]+(?:\s+[A-Z][a-z]+){{0,2}}"
)
_AFTER_NAME_DEV = r"(?:यांनी|यांना|यांच|यांचे|यां|हे|हा|ही|ने|नी|को|का|की|के|से|जी|आणि|और|व|हजर|नेहमी)(?![\u0900-\u0963\u0970-\u097f])"
_TITLED_DEV_RE = re.compile(
    rf"((?<![\u0900-\u097f])(?:श्रीमती|श्री|डॉ|सौ|कु|अ‍ॅड|प्रा)(?:\.\s*|\s+))"
    rf"(?!(?:(?!{_AFTER_NAME_DEV}){_WORD}\s+){{0,4}}{_PLACE_DEV}){_WORD}(?:\s+(?!{_AFTER_NAME_DEV}){_WORD})?"
)
_HOUSE_RE = re.compile(
    r"(?i)(?:\b(?:house|flat|plot|h)\b|घर|मकान|प्लॉट|फ्लॅट)[\s.]*(?:no|number|क्रमांक|क्र|नंबर|नं)?[\s.:#-]*\d+[A-Za-z]?\b[\s,]*"
)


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
    cleaned = _NAME_DEV_RE.sub(r"\1[REDACTED_NAME]", cleaned)
    cleaned = _NAME_EN_RE.sub(r"\1[REDACTED_NAME]", cleaned)
    cleaned = _TITLED_DEV_RE.sub(r"\1[REDACTED_NAME]", cleaned)
    cleaned = _TITLED_EN_RE.sub(r"\1[REDACTED_NAME]", cleaned)

    for value, tag in (
        [(e, "[REDACTED_EMAIL]") for e in (known_emails or [])]
        + [(p, "[REDACTED_PHONE]") for p in (known_phones or [])]
        + [(n, "[REDACTED_NAME]") for n in (known_names or [])]
    ):
        if value and len(value.strip()) >= 3:
            cleaned = re.sub(re.escape(value.strip()), tag, cleaned, flags=re.IGNORECASE)
    return cleaned


def clean_place(place: str | None, *, known_names: list[str] | None = None, private: bool = False) -> str:
    """A place name without people's names and numbers. A private case also loses the house number."""
    cleaned = re.sub(r"[\s,]*\[REDACTED_\w+\]", "", scrub_pii((place or "").strip(), known_names=known_names))
    if private:
        cleaned = _HOUSE_RE.sub("", cleaned)
    return cleaned.strip(" ,")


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
    # A trace can be opened by anyone with the link, and removing phone numbers does not make a story anonymous.
    own_words = {"raw_complaint_text", "english_complaint_text", "complaint_text", "transcript_text", "ai_summary", "broad_location_locality"}
    for key, val in payload.items():
        if key in pii_keys:
            safe[key] = "[REDACTED]"
        elif key in own_words:
            safe[key] = "[WITHHELD]"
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


def limit_ai_use(
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> None:
    """Cap the calls that cost money, per person and per network."""
    allowed, retry_after = OfficerLoginRateLimiter.check_and_record_pair(
        request.app.state.ai_network_limiter,
        extract_client_ip(request, settings),
        request.app.state.ai_user_limiter,
        user.user_id,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please wait a few minutes and try again.",
            headers={"Retry-After": str(retry_after)},
        )
