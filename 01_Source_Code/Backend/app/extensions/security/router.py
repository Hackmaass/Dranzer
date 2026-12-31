"""The security log for officers: what was asked, what did not happen, and which rule it was."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.db import DatabaseRepository, get_repo
from app.extensions import security, store
from app.security import AuthenticatedUser, require_officer
from app.services.access import can_open

router = APIRouter(tags=["extensions"])


@router.get("/log")
def security_log(
    grievance_id: str | None = None,
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> list[dict]:
    """The newest first. An officer sees only the lines of cases that they may open."""
    rows, records = [], store.find(repo, security.LOG, grievance_id=grievance_id)
    everything = officer.scope.everything
    cases = {} if everything else repo.get_grievances(record["grievance_id"] for record in records)
    for record in reversed(records):
        case = cases.get(record["grievance_id"])
        if not everything and not (case and can_open(officer, case)):
            continue
        data = record["data"]
        rows.append({
            "at": data["at"], "grievance_id": record["grievance_id"], "source": data["source"],
            "source_title": security.SOURCES[data["source"]],
            "found": [{"rule": rule, "asked": security.RULES[rule][0], "blocked": security.RULES[rule][1]} for rule in data["rules"]],
            "complaint_kept": True,
        })
    return rows[:200]
