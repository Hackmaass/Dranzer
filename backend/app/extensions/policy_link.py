"""The rules of a case under the active policy. The one place that the rest of the system asks about extension 1.

Before the first update there is no active policy: every function here gives the original rules, and nothing changes.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

from app.db import DatabaseRepository
from app.extensions import policy_rules, store
from app.extensions.policy_rules import Snapshot

SUPERVISOR_HOURS, SENIOR_HOURS = policy_rules.DEFAULT_HOURS
ACTIVE, SNAPSHOT = "policy_active", "policy_snapshot"
NOW = "now"
LOCAL_REVIEW = "LOCAL_RULE_REVIEW"
NO_BEFORE = (
    "The active policy asks for a photo before and after this repair, and there is no photo from before it. "
    "Add one, or a supervisor accepts the repair without it and gives a reason."
)
_seen: dict[str, Snapshot] = {}  # By the fingerprint of the content, so an entry can never be out of date.


@lru_cache(maxsize=4)
def _original(data_dir: Path) -> Snapshot:
    return policy_rules.original(data_dir)


def original(repo: DatabaseRepository) -> Snapshot:
    return _original(Path(repo.settings.data_dir))


def by_digest(repo: DatabaseRepository, digest: str) -> Snapshot:
    if digest == original(repo)["digest"]:
        return original(repo)
    if digest not in _seen:
        row = store.get(repo, SNAPSHOT, digest)
        if not row:
            raise KeyError("policy_snapshot")
        if len(_seen) > 20:
            _seen.clear()
        _seen[digest] = row["data"]
    return _seen[digest]


def active(repo: DatabaseRepository) -> Snapshot | None:
    """The snapshot that counts now, read fresh so that every server sees an update at once. None: never updated."""
    row = store.get(repo, ACTIVE, NOW)
    return by_digest(repo, row["data"]["digest"]) if row else None


def for_place(repo: DatabaseRepository, category: dict[str, Any], taluka: str | None) -> dict[str, Any]:
    """The row of the category master with the department, days and review of this taluka."""
    return all_for_place(repo, [category], taluka)[0]


def all_for_place(repo: DatabaseRepository, categories: list[dict[str, Any]], taluka: str | None) -> list[dict[str, Any]]:
    snapshot = active(repo)
    return [_at_place(snapshot, category, taluka) for category in categories]


def differs_by_place(repo: DatabaseRepository, category_id: str, taluka: str | None = None) -> bool:
    """Has this taluka a rule of its own for this type? Without ``taluka``: has any?"""
    rules = (active(repo) or {}).get("rules", {})
    return f"{category_id}|{taluka}" in rules if taluka is not None else any(key.startswith(f"{category_id}|") for key in rules)


def _at_place(snapshot: Snapshot | None, category: dict[str, Any], taluka: str | None) -> dict[str, Any]:
    rules = policy_rules.effective(snapshot, category["category_id"], taluka) if snapshot else None
    if not rules:
        return category
    return {
        **category,
        "responsible_department_id": rules["department_id"], "responsible_department": rules["department"],
        "default_assignee": rules["assignee"], "sla_days": rules["sla_days"], "local_review": rules["local_review"],
        "policy_version": rules["version"],
    }


def with_review(decision: dict[str, Any], category: dict[str, Any]) -> dict[str, Any]:
    """A rule of the taluka can add the review of a person. It never takes one away."""
    if not category.get("local_review") or decision["human_review_required"]:
        return decision
    return {
        **decision, "human_review_required": True, "ai_auto_closed": False, "status": "In Review",
        "resolution_actor": "NOT_RESOLVED", "resolution_text": None,
        "policy_gate_reason": (
            f"{LOCAL_REVIEW} ({category['category_id']}): Policy {category['policy_version']} asks an officer to look at this "
            "type in this taluka first."
        ),
    }


def rules_for(repo: DatabaseRepository, case: dict[str, Any]) -> dict[str, Any]:
    """evidence_mode: None means that no policy asks for a special proof. escalation_hours: supervisor, senior officer."""
    snapshot = active(repo)
    rules = policy_rules.effective(snapshot, case["category_id"], case.get("broad_location_taluka")) if snapshot else None
    return {
        "department_id": case["department_id"],
        "sla_days": int(case.get("sla_days") or 7),
        "evidence_mode": rules["evidence_mode"] if rules else None,
        "escalation_hours": rules["escalation_hours"] if rules else (SUPERVISOR_HOURS, SENIOR_HOURS),
    }


def lacks_proof(repo: DatabaseRepository, grievance_id: str, *, new_photo: bool = False) -> str | None:
    """Extension 4 with ``evidence_mode``. ``before_after`` asks for both photos. ``officer_note`` asks for the work note,
    which every report of finished work must have already. ``new_photo``: a photo of the repair comes with this report."""
    if not active(repo):
        return None
    case = repo.get_grievance(grievance_id)
    if not case or rules_for(repo, case)["evidence_mode"] != "before_after":
        return None
    if not repo.get_grievance_media_attachment(grievance_id, "before"):
        return NO_BEFORE
    photo = None if new_photo else repo.get_grievance_media_attachment(grievance_id, "after")
    last = case.get("resolved_at") if case.get("dispute_count") else None  # A photo from before the dispute proves nothing now.
    if new_photo or photo and (not last or str(photo["created_at"]) > str(last)):
        return None
    return "The active policy asks for a photo before and after this repair. Send a photo of the finished work."
