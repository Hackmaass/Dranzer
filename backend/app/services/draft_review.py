"""Reconcile citizen edits with a short-lived, user-bound server preview."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
from typing import Any

from fastapi import HTTPException
from jose import JWTError, jwt

from app.services.geo_service import normalize_taluka
from app.services.routing import RoutingUnavailable, assess, directory_answer, validate_department

AUDIENCE = "nivaran-intake-preview"


def fingerprint(*values: str | None) -> str:
    return sha256(json.dumps(values, ensure_ascii=False).encode()).hexdigest()


@dataclass(frozen=True)
class Review:
    category: dict | None
    department: dict | None
    hidden: bool
    urgent: bool
    score: float
    hold: str | None
    answer: str | None


def read_preview(token: str | None, owner: str, key: str) -> dict:
    if not token:
        return {}
    try:
        claims = jwt.decode(token, key, algorithms=["HS256"], audience=AUDIENCE,
                            options={"require_exp": True, "require_aud": True})
    except JWTError:
        raise HTTPException(409, "Please refresh the complaint draft.") from None
    if claims.get("sub") != owner:
        raise HTTPException(403, "Draft does not belong to this user.")
    return claims


def seal_preview(review: Review, owner: str, key: str, raw: str, english: str) -> str:
    # Signed, not encrypted. Never embed complaint text, contacts, or coordinates.
    return jwt.encode({
        "sub": owner, "aud": AUDIENCE, "exp": int(datetime.now(timezone.utc).timestamp()) + 900,
        "digest": fingerprint(raw, english, review.answer),
        "category": (review.category or {}).get("category_id"),
        "private": review.hidden, "urgent": review.urgent, "hold": bool(review.hold),
    }, key, algorithm="HS256")


def review_route(repo: Any, categories: list[dict], *, raw: str, english: str,
                 hint: str, taluka: str | None, anonymous: bool,
                 previous: dict | None = None, original: str = "", attachment: bool = False,
                 model_score: float | None = None) -> Review:
    """A model or a client can add a concern. Neither can clear a prior hold."""
    previous = previous or {}
    by_id = {c["category_id"]: c for c in categories}
    signals = [assess(t, categories) for t in dict.fromkeys([original, raw, english]) if t]
    if any(s.source == "CATEGORY_UNAVAILABLE" for s in signals):
        raise RoutingUnavailable("Missing or ambiguous category")
    suggested = [s.category_id for s in signals if s.category_id]
    recognized = [s.category_id for s in signals if s.private and s.category_id]
    candidates = [*suggested, hint, previous.get("category")]
    strict = [key for key in candidates if key in by_id and
              (by_id[key]["sensitive"] or by_id[key]["identity_hiding"])]
    urgent = bool(previous.get("urgent") or any(s.urgent for s in signals))
    hidden = bool(anonymous or previous.get("private") or strict or urgent or any(s.private for s in signals))
    # Prioritize a direct safety signal over a harmless client category.
    hazards = [s.category_id for s in signals if s.urgent and s.category_id]
    choice = next((k for k in [*hazards, *strict, *recognized, *candidates] if k in by_id), None)
    if choice is None:
        return Review(None, None, True, urgent, 0.0, "CLARIFY_SERVICE", None)
    cat = by_id[choice]
    dept = repo.get_department(cat["responsible_department_id"])
    validate_department(cat, dept)
    area = normalize_taluka(taluka)
    hold = None
    if not suggested or not signals or not signals[0].category_id:
        hold = "VERIFY_SERVICE"
    elif len({k for k in candidates if k}) > 1 or any(not s.category_id for s in signals):
        hold = "CONFLICTING_SERVICE"
    elif not area or not covered(area, dept.get("jurisdiction_mapping", "")):
        hold = "VERIFY_LOCATION"
    elif previous.get("hold"):
        hold = "RECHECK_DRAFT"
    elif model_score is not None and model_score < repo.settings.auto_resolve_confidence_threshold:
        hold = "LOW_CONFIDENCE"
    if hold:
        hidden = True
    answer = None
    if not hidden and not attachment and cat["auto_resolution_allowed"] and cat["default_priority"] != "CRITICAL":
        answer = directory_answer(raw, english, cat, dept)
    if previous and previous["digest"] != fingerprint(raw, english, answer):
        hold, hidden, answer = "RECHECK_EDIT", True, None
    score = 0.0 if hold else min(s.score for s in signals)
    if model_score is not None:
        score = min(score, model_score)
    return Review(cat, dept, hidden, urgent, score, hold, answer)


def covered(taluka: str, mapping: str) -> bool:
    entries = mapping.split(":", 1)[-1].split(";")
    return any(normalize_taluka(s) == taluka for s in entries)
