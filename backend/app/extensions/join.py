"""Where the extensions meet: what still keeps a reported repair from counting.

A photo of a repair goes through ``evidence.review`` (extension 4). A doubtful photo proves nothing against anybody, but the
case stays open until a supervisor looked at it. Without extension 4 nothing changes here.
"""

from __future__ import annotations

from collections.abc import Callable
from importlib import import_module
from importlib.util import find_spec
import logging
from typing import Any

from app.db import DatabaseRepository
from app.extensions import clock, store
from app.extensions.tasks import refusal
from app.services import ai_log
from app.services.audit_service import record_audit_events

REVIEW = "evidence_review"
VERDICTS = {"plausible", "needs_review", "more_evidence"}
LISTS = ("matched", "suspicious", "uncertain")
DOUBT = "The photo of the repair needs a second look. A supervisor has to check it first, or send a new photo."
logger = logging.getLogger(__name__)


def reviewer() -> Callable[..., dict[str, Any]] | None:
    """``evidence.review``, once extension 4 is merged."""
    return import_module("app.extensions.evidence").review if find_spec("app.extensions.evidence") else None


def review_photo(repo: DatabaseRepository, case: dict[str, Any], photo_id: Any) -> bool:
    """Review a new photo of a repair and keep the answer. True: a person has to look. Call it outside of a transaction.

    ``before`` and ``after`` are the saved rows of the photos, as ``repo.get_media_attachment`` gives them. ``before`` can be None.
    """
    review = reviewer() if photo_id else None
    if not review:
        return False
    gid, photo_id = case["grievance_id"], str(photo_id)
    try:
        answer = review(
            repo, case, repo.get_grievance_media_attachment(gid, "before"), repo.get_media_attachment(photo_id)
        )
        verdict = answer["verdict"] if answer["verdict"] in VERDICTS else "needs_review"
        found = {name: [str(item) for item in answer.get(name) or []] for name in LISTS}
    except Exception as exc:  # A check that failed is no proof.
        logger.error("The review of a photo failed (%s)", type(exc).__name__)
        verdict, found = "needs_review", {"matched": [], "suspicious": [], "uncertain": ["The photo could not be checked."]}
    store.put(repo, REVIEW, photo_id, {"at": clock.now(repo).isoformat(), "verdict": verdict, **found}, grievance_id=gid)
    if verdict == "plausible":
        return False
    with repo.transaction():
        record_audit_events(repo, gid, [ai_log.line(
            ai_log.ACTION, "PHOTO_NEEDS_REVIEW", "The photo of the repair is not clear enough. I ask a person to look at it.",
            model=ai_log.RULES, rule="DOUBTFUL_PHOTO_IS_NO_PROOF", verdict=verdict,
        )])
        late = case["sla_alert_status"] == "BREACHED"
        repo.create_supervisor_alert(gid, "BREACHED" if late else "ESCALATED", int(case.get("dispute_count") or 0), again=True)
    return True


def doubtful(repo: DatabaseRepository, grievance_id: str) -> bool:
    """Is the photo that counts now a doubtful one? A newer photo takes its place."""
    photo = repo.get_grievance_media_attachment(grievance_id, "after") if store.find(repo, REVIEW, grievance_id=grievance_id) else None
    review = store.get(repo, REVIEW, str(photo["attachment_id"])) if photo else None
    return bool(review and review["data"]["verdict"] != "plausible")


def must_wait(repo: DatabaseRepository, grievance_id: str, *, supervisor: bool = False) -> str | None:
    """Why this case cannot be reported as resolved yet, or None. A supervisor is the person who checks a doubtful photo."""
    return refusal(repo, grievance_id) or (DOUBT if not supervisor and doubtful(repo, grievance_id) else None)
