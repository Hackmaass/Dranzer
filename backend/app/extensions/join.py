"""Where the extensions meet: what still keeps a reported repair from counting.

A photo of a repair goes through ``evidence.review`` (extension 4). A doubtful photo proves nothing against anybody, but the
case stays open until a supervisor looked at it. Without extension 4 nothing changes here.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from importlib import import_module
from importlib.util import find_spec
import logging
from typing import Any

from app.db import DatabaseRepository
from app.extensions import clock, policy_link, store
from app.extensions.tasks import refusal
from app.services import ai_log
from app.services.audit_service import record_audit_events
from app.services.media_service import ProcessedImage

REVIEW = "evidence_review"
DETAILS = "photo_details"
VERDICTS = {"plausible", "needs_review", "more_evidence"}
LISTS = ("matched", "suspicious", "uncertain")
DOUBT = "The photo of the repair needs a second look. A supervisor has to check it first, or send a new photo."
logger = logging.getLogger(__name__)


def reviewer() -> Callable[..., dict[str, Any]] | None:
    """``evidence.review``, once extension 4 is merged."""
    return import_module("app.extensions.evidence").review if find_spec("app.extensions.evidence") else None


def keep_details(repo: DatabaseRepository, photo_id: Any, photo: ProcessedImage) -> None:
    """Time and place of a repair photo, private, until its review. The picture itself is saved without them."""
    if photo_id and (photo.taken_at or photo.place):
        store.put(repo, DETAILS, str(photo_id), {
            "taken_at": photo.taken_at.isoformat() if photo.taken_at else None, "place": photo.place})


def forget_details(repo: DatabaseRepository, photo_id: Any) -> None:
    if store.get(repo, DETAILS, str(photo_id)):
        store.put(repo, DETAILS, str(photo_id), {})


def _known(repo: DatabaseRepository, photo_id: str) -> dict[str, Any]:
    row = store.get(repo, DETAILS, photo_id)
    known = {name: value for name, value in (row["data"] if row else {}).items() if value}
    if "taken_at" in known:
        known["taken_at"] = clock.shown(repo)(datetime.fromisoformat(known["taken_at"]))
    return known


def review_photo(repo: DatabaseRepository, case: dict[str, Any], photo_id: Any) -> bool:
    """Review a new photo of a repair and keep the answer. True: a person has to look. Call it outside of a transaction.

    A photo that only lacks its time or place holds nothing: many phones and apps remove both. It asks for more evidence.

    ``before`` and ``after`` are the saved rows of the photos, as ``repo.get_media_attachment`` gives them. ``before`` can be None.
    """
    review = reviewer() if photo_id else None
    if not review:
        return False
    gid, photo_id = case["grievance_id"], str(photo_id)
    try:
        answer = review(
            repo, case, repo.get_grievance_media_attachment(gid, "before"), repo.get_media_attachment(photo_id),
            **_known(repo, photo_id),
        )
        verdict = answer["verdict"] if answer["verdict"] in VERDICTS else "needs_review"
        held = "doubt" if answer.get("holds", verdict != "plausible") else "unclear" if answer.get("unclear") else None
        found = {name: [str(item) for item in answer.get(name) or []] for name in LISTS}
    except Exception as exc:  # A check that failed is no proof.
        logger.error("The review of a photo failed (%s)", type(exc).__name__)
        verdict, held, answer, found = "needs_review", "doubt", {}, {"matched": [], "suspicious": [], "uncertain": ["The photo could not be checked."]}
    store.put(repo, REVIEW, photo_id, {
        "at": clock.now(repo).isoformat(), "verdict": verdict, "held": held, "pair": answer.get("pair"), **found}, grievance_id=gid)
    forget_details(repo, photo_id)  # Used once, then gone.
    if verdict == "plausible":
        return False
    if held != "doubt":
        lacks = "The photo of the repair is dark, blurred or empty." if held else "I cannot check when or where the photo of the repair was taken."
        record_audit_events(repo, gid, [ai_log.line(
            ai_log.ACTION, "PHOTO_DETAILS_MISSING", f"{lacks} That is no sign of cheating. Another photo would help.",
            model=ai_log.RULES, rule="MISSING_DETAILS_ASK_FOR_MORE", verdict=verdict,
        )])
        return bool(held)
    with repo.transaction():
        record_audit_events(repo, gid, [ai_log.line(
            ai_log.ACTION, "PHOTO_NEEDS_REVIEW", "The photo of the repair is not clear enough. I ask a person to look at it.",
            model=ai_log.RULES, rule="DOUBTFUL_PHOTO_IS_NO_PROOF", verdict=verdict,
        )])
        late = case["sla_alert_status"] == "BREACHED"
        repo.create_supervisor_alert(gid, "BREACHED" if late else "ESCALATED", int(case.get("dispute_count") or 0), again=True)
    return True


def doubtful(repo: DatabaseRepository, grievance_id: str, *, person: bool = False) -> bool:
    """Is the photo that counts now a doubtful one? A newer photo takes its place.

    ``person``: an officer decides, who can have checked on the spot. Then a picture that is only unclear holds nothing.
    """
    photo = repo.get_grievance_media_attachment(grievance_id, "after") if store.find(repo, REVIEW, grievance_id=grievance_id) else None
    review = store.get(repo, REVIEW, str(photo["attachment_id"])) if photo else None
    if not review:
        return False
    pair = review["data"].get("pair")
    decided = store.get(repo, "evidence", f"{grievance_id}|{pair}") if pair else None
    decision = decided and decided["data"]["decision"]
    return decision["decision"] != "accept" if decision else review["data"].get("held") in ({"doubt"} if person else {"doubt", "unclear"})


def must_wait(
    repo: DatabaseRepository, grievance_id: str, *, person: bool = False, supervisor: bool = False, own_work: bool = True
) -> str | None:
    """Why this case cannot be reported as resolved yet, or None. A supervisor is the person who checks a doubtful photo.
    ``own_work=False``: the work was proved on a linked case, so this one needs no photo of its own."""
    if (why := refusal(repo, grievance_id)) or supervisor:
        return why
    if doubtful(repo, grievance_id, person=person):
        return DOUBT
    return policy_link.lacks_proof(repo, grievance_id) if own_work else None
