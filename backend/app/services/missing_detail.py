"""One missing detail: the officer asks, the citizen answers in the chat or on the phone, and the answer stands on the case."""

from __future__ import annotations

from typing import Any

from app.db import DatabaseRepository
from app.extensions import policy
from app.services import case_brief
from app.services.audit_service import record_audit_event
from app.services.event_bus import get_event_bus
from app.services.geo_service import PLACE_NOT_TOLD, PLACE_ON_MAP

QUESTIONS = {"place": "Where exactly is it?", "since": "Since when is it like this?"}


def open_question(repo: DatabaseRepository, case: dict[str, Any], about: str) -> dict[str, Any] | None:
    notes = {**(case.get("case_notes") or {}), "question": about}
    return repo.update_grievance(case["grievance_id"], {"case_notes": notes}, only_if={"status": case["status"]})


def ask(repo: DatabaseRepository, case: dict[str, Any], about: str, *, who: str) -> dict[str, Any] | None:
    """Open the question. The chat shows it at the citizen's next look. None: the case changed in the meantime."""
    if (case.get("case_notes") or {}).get("question") == about:
        return case
    with repo.transaction():
        updated = open_question(repo, case, about)
        if updated:
            record_audit_event(
                repo, grievance_id=case["grievance_id"], actor="HUMAN_OFFICER", agent_or_user_name=who, action="DETAIL_ASKED",
                policy_rule_applied="MISSING_DETAIL", decision_summary=f"Asked the citizen: {QUESTIONS[about]}",
            )
    return updated


def save(repo: DatabaseRepository, case: dict[str, Any], answer: str, *, who: str, action: str) -> dict[str, Any] | None:
    """The citizen's answer. An empty one means that they do not know. None: nothing was asked any more."""
    notes = dict(case.get("case_notes") or {})
    about = notes.pop("question", None)
    if about not in QUESTIONS:
        return None
    answer = " ".join(answer.split())[:190]
    changes: dict[str, Any] = {}
    if answer:
        brief = dict(notes.get("brief") or {})
        known = case_brief.NAMES[about]
        if brief:
            brief["missing"] = [name for name in brief.get("missing", []) if name != known]
            notes["brief"] = {**brief, "since": answer} if about == "since" else brief
        notes["missing"] = [name for name in notes.get("missing", []) if name != about]
        if about == "since":
            notes["since"] = answer
        elif case["broad_location_locality"] in (PLACE_NOT_TOLD, PLACE_ON_MAP):
            changes["broad_location_locality"] = answer
        else:
            changes["broad_location_locality"] = f"{answer}, {case['broad_location_locality']}"[:190]
    said = answer or "The citizen does not know."
    notes["asked"] = [*notes.get("asked", []), {"question": QUESTIONS[about], "answer": said}]
    with repo.transaction():
        updated = repo.update_grievance(
            case["grievance_id"], {**changes, "case_notes": notes}, only_if={"status": case["status"]}
        )
        if updated:
            record_audit_event(
                repo, grievance_id=case["grievance_id"], actor="CITIZEN", agent_or_user_name=who, action=action,
                policy_rule_applied="MISSING_DETAIL", decision_summary=said,
            )
    if updated:
        policy.ask_next(repo, case["grievance_id"])  # The new rules may have waited for this answer.
        get_event_bus().publish_grievance_event("grievance_updated", updated, f"The citizen answered about {case['grievance_id']}.")
    return updated
