"""Work given to a field worker: the order, the start, and "the work is done". The office still checks and resolves."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.db import DatabaseRepository
from app.services import chat_words
from app.services.holds import is_private
from app.services.local_names import service_name, taluka_name

FINISHED = frozenset({"Resolved", "Auto-Resolved", "Closed"})
NOBODY = {"assigned_officer_id": None, "field_work": {}}  # The case leaves the field worker.


def state_of(case: dict[str, Any]) -> str:
    work = case.get("field_work") or {}
    return "done" if work.get("done_at") else "started" if work.get("started_at") else "given"


def add_field_workers(repo: DatabaseRepository, cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """For the office: who has each case, and how far the work is."""
    given = [case for case in cases if case.get("assigned_officer_id")]
    names = {o["officer_id"]: o["full_name"] for o in repo.list_officers()} if given else {}
    for case in given:
        officer_id, work = str(case["assigned_officer_id"]), case.get("field_work") or {}
        case["field"] = {
            "officer_id": officer_id,
            "name": names.get(officer_id, "Field worker"),
            "state": state_of(case),
            **{key: work.get(key) for key in ("instruction", "note", "given_at", "started_at", "done_at")},
        }
    return cases


def for_worker(repo: DatabaseRepository, case: dict[str, Any], language: str) -> dict[str, Any]:
    """Only what the work needs. Of a private case: the type, the place and the officer's order, nothing else."""
    work, private = case.get("field_work") or {}, is_private(case)
    due = case["due_at"] if isinstance(case["due_at"], datetime) else datetime.fromisoformat(case["due_at"])
    return {
        "grievance_id": case["grievance_id"],
        "state": state_of(case),
        "service": service_name(repo.get_category(case["category_id"]) or {"subcategory": case["category_id"]}, language),
        "place": case["broad_location_locality"],
        "taluka": taluka_name(case["broad_location_taluka"], language),
        "due": chat_words.day(due, language),
        "late": due < datetime.now(timezone.utc),
        "urgent": case["priority"] in {"HIGH", "CRITICAL"},
        "private": private,
        "words": "" if private else case["raw_complaint_text"],
        "photo": bool(case.get("image_url")) and not private,
        "after_photo": bool(case.get("after_image_url")) and not private,
        "instruction": work.get("instruction") or "",
        "note": work.get("note") or "",
    }
