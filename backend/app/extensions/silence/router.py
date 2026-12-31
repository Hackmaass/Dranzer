"""HTTP routes for Extension 5 (silence and unfinished reports).

Mounted automatically at ``/api/extensions/silence`` by ``app.extensions.load``.
"""

from __future__ import annotations

import json
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.db import DatabaseRepository, get_repo
from app.extensions import clock, store
from app.extensions.silence import (
    REMINDER,
    WAIT,
    DraftError,
    complete_unfinished_report,
    get_unfinished_report,
    mark_answered,
    next_step,
    reminders_for,
    save_unfinished_report,
    start_waiting,
    waiting_for,
)
from app.security import AuthenticatedUser, require_citizen, require_officer, to_auth_uuid
from app.services.access import can_open, officer_case, require_may

router = APIRouter(tags=["extensions"])
MOST_LETTERS = 20_000


class AskRequest(BaseModel):
    prompt: str = Field(default="", max_length=240)
    language: Literal["mr", "hi", "en"] = "en"
    urgent: bool = False


class DraftRequest(BaseModel):
    draft_id: str = Field(min_length=4, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    language: Literal["mr", "hi", "en"] = "mr"
    resume_step: str = Field(min_length=1, max_length=64)
    prompt: str = Field(default="", max_length=240)
    answers: dict[str, Any] = Field(default_factory=dict)
    urgent: bool = False
    protected: bool = False


def _format_wait_for_officer(
    repo: DatabaseRepository, data: dict[str, Any], *, case: dict[str, Any] | None = None, sent: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    """``case`` and ``sent``, the reminders of this case: when a list has read them already."""
    gid = data["grievance_id"]
    case = case or (repo.get_grievance(gid) if gid else None)
    protected = bool(data.get("protected"))
    elapsed_hours = round((clock.now(repo) - _parse(data["since"])).total_seconds() / 3600, 1)
    return {
        "grievance_id": gid,
        "case_status": case["status"] if case else None,
        "question": data["question"],
        "language": data["language"],
        "waiting_since": data["since"],
        "waiting_hours": max(elapsed_hours, 0.0),
        "urgent": bool(data.get("urgent")),
        "protected": protected,
        "reminders_sent": int(data.get("reminders_sent") or 0),
        "status": data["status"],
        "stopped": data["status"] == "stopped",
        "escalated_for_person": bool(data.get("escalated_at")),
        "escalated_at": data.get("escalated_at"),
        "auto_closed": False,
        "next": next_step(data),
        "prompt": "" if protected else data.get("prompt", ""),
        "reminders": [
            {
                "number": r["number"],
                "after_hours": r["after_hours"],
                "sent_at": r["sent_at"],
                "channel": r["channel"],
                "language": r["language"],
                "text": r["text"],
            }
            for r in (reminders_for(repo, data["target_id"]) if sent is None else sent)
        ],
    }


def _parse(iso: str):
    from datetime import datetime

    return datetime.fromisoformat(iso)


@router.get("")
def list_silent_cases(
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict[str, Any]:
    """List cases waiting for the citizen that this officer may open. Never exposes drafts or protected words."""
    items: list[dict[str, Any]] = []
    unfinished = 0
    waits, sent = store.find(repo, WAIT), {}
    cases = repo.get_grievances(rec["grievance_id"] for rec in waits if not rec["data"].get("answered_at"))
    for row in store.find(repo, REMINDER):
        sent.setdefault(row["data"].get("target_id"), []).append(row["data"])
    for rec in waits:
        data = rec["data"]
        gid = rec["grievance_id"]
        # Only the number, for a supervisor: nobody reads an unfinished report of another person.
        unfinished += bool(not gid and data.get("escalated_at") and not data.get("answered_at") and officer.may("supervise"))
        if not gid or data.get("answered_at") or data.get("status") not in {"waiting", "stopped"}:
            continue
        case = cases.get(gid)
        if not case or case["status"] == "Closed" or not can_open(officer, case):
            continue
        items.append(_format_wait_for_officer(repo, data, case=case, sent=sent.get(data["target_id"], [])))
    items.sort(key=lambda row: (not row["escalated_for_person"], -row["waiting_hours"]))
    return {
        "items": items,
        "summary": {
            "waiting_count": len(items),
            "reminded_count": sum(1 for row in items if row["reminders_sent"] > 0),
            "flagged_for_person_count": sum(1 for row in items if row["escalated_for_person"]),
            "auto_closed_count": 0,
            "urgent_unfinished_count": unfinished,
        },
    }


@router.post("/drafts")
def save_draft(
    body: DraftRequest,
    citizen: AuthenticatedUser = Depends(require_citizen),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict[str, Any]:
    """Save an unfinished report so the citizen can reopen it at the exact same question."""
    if len(json.dumps(body.answers, ensure_ascii=False)) > MOST_LETTERS:
        raise HTTPException(status_code=422, detail="This report is too long to be saved here.")
    try:
        return save_unfinished_report(
            repo,
            draft_id=body.draft_id,
            owner_id=citizen.user_id,
            language=body.language,
            resume_step=body.resume_step,
            prompt=body.prompt,
            answers=body.answers,
            urgent=body.urgent,
            protected=body.protected,
        )
    except DraftError as exc:
        raise HTTPException(status_code=exc.code, detail=str(exc)) from exc


@router.get("/drafts/{draft_id}")
def read_draft(
    draft_id: str,
    citizen: AuthenticatedUser = Depends(require_citizen),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict[str, Any]:
    """Reopen an unfinished report at the same question (owner only)."""
    draft = get_unfinished_report(repo, draft_id=draft_id, owner_id=citizen.user_id)
    if not draft:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Draft not found.")
    return draft


@router.post("/drafts/{draft_id}/complete")
def finish_draft(
    draft_id: str,
    citizen: AuthenticatedUser = Depends(require_citizen),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict[str, Any]:
    """Mark an unfinished draft submitted and stop all reminders for it."""
    if not complete_unfinished_report(repo, draft_id=draft_id, owner_id=citizen.user_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Draft not found.")
    return {"draft_id": draft_id, "completed": True}


@router.get("/mine")
def my_open_questions(
    citizen: AuthenticatedUser = Depends(require_citizen),
    repo: DatabaseRepository = Depends(get_repo),
) -> list[dict[str, Any]]:
    """What the app shows its owner: the questions on their own cases, with the reminders."""
    rows = []
    for case in repo.list_grievances_by_auth_user(to_auth_uuid(citizen.user_id)):
        info = waiting_for(repo, case["grievance_id"])
        if info:
            rows.append({
                **{name: info[name] for name in ("grievance_id", "question", "language", "since", "prompt")},
                "reminders": [{"number": r["number"], "sent_at": r["sent_at"], "text": r["text"]} for r in reminders_for(repo, case["grievance_id"])],
            })
    return rows


@router.get("/{grievance_id}")
def get_case_silence(
    grievance_id: str,
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict[str, Any]:
    """Waiting status and reminder history for one case."""
    officer_case(repo, grievance_id, officer)
    info = waiting_for(repo, grievance_id)
    if not info:
        return {"grievance_id": grievance_id, "waiting": False, "auto_closed": False, "reminders": []}
    return {"waiting": True, **_format_wait_for_officer(repo, info)}


@router.post("/{grievance_id}/ask")
def ask_missing_detail(
    grievance_id: str,
    body: AskRequest,
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict[str, Any]:
    """Start waiting for a missing answer from the citizen."""
    require_may(officer, "resolve")
    case = officer_case(repo, grievance_id, officer)
    protected = bool(case.get("sensitive") or case.get("identity_hiding"))
    urgent = bool(body.urgent or case.get("priority") == "CRITICAL")
    data = start_waiting(
        repo,
        target_id=grievance_id,
        question="missing_detail",
        grievance_id=grievance_id,
        language=body.language or case.get("original_language") or "en",
        urgent=urgent,
        protected=protected,
        prompt=body.prompt,
    )
    return {"waiting": True, **_format_wait_for_officer(repo, data)}


@router.post("/{grievance_id}/answered")
def answer_missing_detail(
    grievance_id: str,
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict[str, Any]:
    """Stop missing-detail reminders when the answer arrived. Never closes a case or answers 'fixed'."""
    require_may(officer, "resolve")
    officer_case(repo, grievance_id, officer)
    stopped = mark_answered(repo, grievance_id, question="missing_detail")
    return {"grievance_id": grievance_id, "answered": stopped > 0, "auto_closed": False}
