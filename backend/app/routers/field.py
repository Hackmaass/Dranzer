"""Work in the field: an officer gives it, and the field worker sees only what they were given."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status

from app.agents import case_officer
from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.extensions import clock
from app.extensions.join import review_photo
from app.routers.grievances import CHANGED, add_before_photo, after_photo, as_read
from app.schemas import BeforePhoto, FieldCase, FieldDone, FieldWorkerRequest, OfficerCaseOut
from app.security import AuthenticatedUser, require_field_worker, require_officer, scrub_pii
from app.services.access import officer_case, require_may
from app.services.audit_service import record_audit_event
from app.services.case_lifecycle import after_officer_change
from app.services.event_bus import get_event_bus
from app.services.field_work import FINISHED, NOBODY, for_worker, state_of
from app.services.holds import waits_for_supervisor
from app.services.office_view import for_office
from app.services.roles import FIELD_WORKER

router = APIRouter(prefix="/api", tags=["field"])
Language = Literal["mr", "hi", "en"]


@router.patch("/grievances/{grievance_id}/field-worker", response_model=OfficerCaseOut)
def give_work(
    grievance_id: str,
    body: FieldWorkerRequest,
    officer: AuthenticatedUser = Depends(require_officer),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Give the case to one field worker of its department, or take it back. Giving it also starts the work."""
    case = officer_case(repo, grievance_id, officer)
    require_may(officer, "field")
    if waits_for_supervisor(case):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This case alleges bribery. Start it or give it to a department first.",
        )
    if case["status"] in FINISHED:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This work is finished.")
    worker = repo.get_officer(officer_id=body.officer_id) if body.officer_id else None
    if body.officer_id and not (
        worker and worker["active"] and worker["role"] == FIELD_WORKER and worker["department_id"] == case["department_id"]
    ):
        raise HTTPException(status_code=422, detail="Choose a field worker of this department.")
    if not worker and not case.get("assigned_officer_id"):
        return for_office(repo, [case], officer.scope)[0]  # Nobody has it, so there is nothing to take back.

    order = scrub_pii(body.instruction.strip())
    changes: dict[str, Any] = dict(NOBODY)
    if worker:
        changes = {
            "assigned_officer_id": worker["officer_id"],
            "field_work": {
                "instruction": order, "given_by": officer.signature, "given_at": datetime.now(timezone.utc).isoformat()
            },
        }
        if case["status"] not in {"In Progress", "Escalated"}:
            changes["status"] = "In Progress"
    with repo.transaction():
        updated = repo.update_grievance(grievance_id, changes, only_if=as_read(case))
        if not updated:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=CHANGED)
        if "status" in changes:
            after_officer_change(repo, cfg, updated, who=officer.signature, note=None)
        record_audit_event(
            repo,
            grievance_id=grievance_id,
            actor="HUMAN_OFFICER",
            agent_or_user_name=officer.signature,
            action="FIELD_GIVEN" if worker else "FIELD_TAKEN_BACK",
            policy_rule_applied="OFFICER_WORKFLOW",
            decision_summary=(
                f"Given to {worker['full_name']}." + (f" Order: {order}" if order else "") if worker else "Taken back."
            ),
        )
    told = f"given to {worker['full_name']}" if worker else "taken back from the field"
    get_event_bus().publish_grievance_event("grievance_updated", updated, f"{grievance_id} was {told}.")
    return for_office(repo, [updated], officer.scope)[0]


@router.get("/field/cases", response_model=list[FieldCase])
def my_work(
    language: Language = "mr",
    worker: AuthenticatedUser = Depends(require_field_worker),
    repo: DatabaseRepository = Depends(get_repo),
) -> list[dict]:
    """The open work of this person, the most urgent first."""
    cases = repo.list_grievances(scope=worker.scope, limit=None)
    now = clock.now(repo)
    return [for_worker(repo, case, language, now) for case in cases if case["status"] not in FINISHED]


def _my_case(repo: DatabaseRepository, grievance_id: str, worker: AuthenticatedUser) -> dict[str, Any]:
    case = officer_case(repo, grievance_id, worker)
    if case["status"] in FINISHED:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This work is finished.")
    return case


def _save(
    repo: DatabaseRepository, case: dict[str, Any], worker: AuthenticatedUser, news: dict[str, Any], *,
    action: str, summary: str, message: str, photo_id: str | None = None, photo: dict[str, Any] | None = None,
) -> dict[str, Any]:
    with repo.transaction():
        updated = repo.update_grievance(
            case["grievance_id"],
            {"field_work": {**(case.get("field_work") or {}), **news}, **(photo or {})},
            after_attachment_id=photo_id,
            only_if={"assigned_officer_id": worker.user_id, "status": case["status"]},
        )
        if not updated:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=CHANGED)
        record_audit_event(
            repo,
            grievance_id=case["grievance_id"],
            actor="HUMAN_OFFICER",
            agent_or_user_name=worker.signature,
            action=action,
            policy_rule_applied="OFFICER_CHECK_REQUIRED",
            decision_summary=summary,
        )
    get_event_bus().publish_grievance_event("grievance_updated", updated, message)
    return updated


@router.post("/field/cases/{grievance_id}/start", response_model=FieldCase)
def start_work(
    grievance_id: str,
    language: Language = "mr",
    worker: AuthenticatedUser = Depends(require_field_worker),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    case = _my_case(repo, grievance_id, worker)
    if state_of(case) == "given":
        case = _save(
            repo, case, worker, {"started_at": datetime.now(timezone.utc).isoformat()},
            action="FIELD_STARTED", summary="Went to do the work.", message=f"{worker.display_name} started {grievance_id}.",
        )
    return for_worker(repo, case, language, clock.now(repo))


@router.post("/field/cases/{grievance_id}/before-photo", response_model=FieldCase)
def photo_before_the_work(
    grievance_id: str,
    body: BeforePhoto,
    language: Language = "mr",
    worker: AuthenticatedUser = Depends(require_field_worker),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    case = _my_case(repo, grievance_id, worker)
    return for_worker(repo, add_before_photo(repo, case, body.attachment_id, worker, language), language, clock.now(repo))


@router.post("/field/cases/{grievance_id}/done", response_model=FieldCase)
def report_done(
    grievance_id: str,
    body: FieldDone,
    language: Language = "mr",
    worker: AuthenticatedUser = Depends(require_field_worker),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """The worker says that the work is done. The case stays open until the office has checked it."""
    case = _my_case(repo, grievance_id, worker)
    if state_of(case) == "done":
        return for_worker(repo, case, language, clock.now(repo))  # Pressed twice, or sent again after a lost connection.
    now, note = datetime.now(timezone.utc).isoformat(), scrub_pii(body.note)
    started = (case.get("field_work") or {}).get("started_at") or now
    with after_photo(repo, cfg, case, body.after_attachment_id, worker, language) as (photo_id, photo):
        review_photo(repo, case, photo_id)
        case = _save(
            repo, case, worker, {"started_at": started, "done_at": now, "note": note},
            action="FIELD_DONE", summary=note, message=f"{worker.display_name} says the work on {grievance_id} is done.",
            photo_id=photo_id, photo=photo,
        )
    if photo_id:
        case_officer.wake(repo, cfg, grievance_id, case_officer.PHOTO)
    return for_worker(repo, case, language, clock.now(repo))
