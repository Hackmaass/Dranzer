"""Who has an escalated case, and its whole story under one ID."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends

from app.db import DatabaseRepository, get_repo
from app.extensions import clock, store
from app.extensions.escalation import FINISHED, FIRST, LEVELS, STATE, STEP, TITLES, hides_words, state_of
from app.security import AuthenticatedUser, require_officer
from app.services.access import can_open, officer_case
from app.services.stages import due_of

router = APIRouter(tags=["extensions"])
_PROOF = {"DEPARTMENT_REPORTED_COMPLETE", "FIELD_DONE", "REPAIR_PHOTO_COMPARED", "PHOTO_USED_BEFORE", "PHOTO_NEEDS_REVIEW", "PHOTO_DETAILS_MISSING", "STATUS_UPDATED_RESOLVED", "TASK_PROGRESS", "TASK_DONE"}


def _owner(repo: DatabaseRepository, case: dict[str, Any], level: int) -> dict[str, Any]:
    role = LEVELS[level]
    department = repo.get_department(case["department_id"]) if level == 0 else None
    return {"role": role, "title": TITLES[role], "department": department["department_name"] if department else None}


@router.get("")
def escalated_cases(
    mine: bool = False,
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> list[dict]:
    """The open escalated cases that this officer may see, the nearest deadline first. ``mine``: only the own level."""
    rows, records = [], store.find(repo, STATE)
    cases = repo.get_grievances(record["key"] for record in records)
    for record in records:
        case, state = cases.get(record["key"]), record["data"]
        if not case or case["status"] in FINISHED or not can_open(officer, case):
            continue
        if mine and LEVELS[state["level"]] != officer.officer_role:
            continue
        rows.append({
            "grievance_id": case["grievance_id"], "status": case["status"], "level": state["level"],
            "owner": _owner(repo, case, state["level"]), "due_at": state["due_at"], "needs_person": bool(state["needs_person"]),
        })
    return sorted(rows, key=lambda row: (not row["needs_person"], row["due_at"]))


@router.get("/{grievance_id}/timeline")
def timeline(
    grievance_id: str,
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Filing, decisions, proof, every deadline, owner and reason. The words of a protected case stay on the case page."""
    case = officer_case(repo, grievance_id, officer)
    hidden, state = hides_words(case), state_of(repo, case)
    first = store.get(repo, FIRST, grievance_id)
    original = first["data"]["due_at"] if first else due_of(case).isoformat()
    shown = clock.shown(repo)
    filed_at = case["created_at"] if isinstance(case["created_at"], datetime) else datetime.fromisoformat(case["created_at"])
    items: list[tuple[datetime, dict[str, Any]]] = []
    for line in repo.list_audit_logs(grievance_id, limit=1000):
        if line["action"] in {"ESCALATED_ONE_LEVEL", "NEEDS_A_PERSON", "DEADLINE_IS_NEAR"}:
            continue  # The step itself says more.
        items.append((line["created_at"], {
            "at": max(shown(line["created_at"]), filed_at).isoformat(),
            "kind": "proof" if line["action"] in _PROOF else "decision",
            "who": line["actor"], "action": line["action"], "rule": line["policy_rule_applied"],
            "text": "Protected case: read the words on the case page." if hidden else line["decision_summary"],
        }))
    for record in store.find(repo, STEP, grievance_id=grievance_id):
        step = record["data"]
        if step["trigger"] == "needs_person":
            items.append((record["created_at"], {"at": step["at"], "kind": "needs_person", "reason": step["reason"]}))
            continue
        if step["trigger"] == "due_soon":
            items.append((record["created_at"], {
                "at": step["at"], "kind": "warning", "reason": step["reason"], "owner": _owner(repo, case, step["level"]), "due_at": step["due_at"],
            }))
            continue
        items.append((record["created_at"], {
            "at": step["at"], "kind": "escalation", "trigger": step["trigger"], "reason": step["reason"],
            "from": _owner(repo, case, step["from_level"]), "owner": _owner(repo, case, step["level"]),
            "old_due_at": step["old_due_at"], "due_at": step["due_at"],
        }))
    items.sort(key=lambda item: item[0])
    return {
        "grievance_id": grievance_id,
        "status": case["status"],
        "filed_at": filed_at.isoformat(),
        "age_hours": round((clock.now(repo) - filed_at).total_seconds() / 3600, 1),
        "original_due_at": original,
        "level": state["level"],
        "owner": _owner(repo, case, state["level"]),
        "due_at": state["due_at"],
        "needs_person": state["needs_person"],
        "items": [{"at": filed_at.isoformat(), "kind": "filed", "due_at": original}, *(item for _, item in items)],
    }
