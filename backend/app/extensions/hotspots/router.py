"""District-wide findings are restricted to supervisors."""
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.extensions import clock, hotspots, store
from app.extensions.hotspots import inspections
from app.security import AuthenticatedUser, require_field_worker, require_officer, scrub_pii
from app.services.access import require_may

router = APIRouter(tags=["extensions"])


class Decision(BaseModel):
    decision: Literal["accept", "refuse"]
    reason: str = Field(min_length=3, max_length=500)
    # Accepting with these two gives the inspection to somebody at once. They can also follow later, with the same decision.
    officer_id: str | None = Field(default=None, max_length=64)
    days: int = Field(default=7, ge=1, le=90)


class Note(BaseModel):
    note: str = Field(min_length=3, max_length=1000)


class Check(Note):
    result: Literal["verified", "returned"]


Language = Literal["mr", "hi", "en"]


@router.get("/")
def report(repo: DatabaseRepository = Depends(get_repo), officer: AuthenticatedUser = Depends(require_officer)):
    require_may(officer, "supervise")
    return {"notice": "Historical cases are synthetic. Live cases may also appear.",
            "findings": hotspots.findings(repo)}


@router.get("/demo")
def demo(repo: DatabaseRepository = Depends(get_repo), cfg: Settings = Depends(get_settings),
         officer: AuthenticatedUser = Depends(require_officer)):
    """Made-up reports, the real rules: five reports of one leak against three leaks that were each repaired. Saves nothing."""
    require_may(officer, "supervise")
    if not cfg.is_development_env():
        raise HTTPException(404)
    now = clock.now(repo)

    def leak(number, days_ago, place, repaired_after=None):
        at = now - timedelta(days=days_ago)
        return dict(
            grievance_id=f"DEMO-{number}", created_at=at.isoformat(), category_id="C003", department_id="D002",
            raw_complaint_text="Water pipe is leaking beside the market", broad_location_locality=place,
            broad_location_taluka="Nanded", status="Resolved" if repaired_after else "In Progress",
            resolved_at=(at + timedelta(days=repaired_after)).isoformat() if repaired_after else None)

    one = [leak(i + 1, 7 - i, "Itwara Market") for i in range(5)]
    returning = [leak(11, 190, "Vazirabad", 4), leak(12, 100, "Vazirabad", 6), leak(13, 9, "Vazirabad", 3)]
    return {"notice": "These reports are made up. The rules are the real ones.", **{
        name: {"place": rows[0]["broad_location_locality"], "reports": [{"id": r["grievance_id"], "date": r["created_at"][:10]} for r in rows],
               "findings": hotspots.analyse(rows, now)}
        for name, rows in (("one_leak", one), ("returning", returning))}}


@router.post("/{key}/decision")
def decide(key: str, body: Decision, repo: DatabaseRepository = Depends(get_repo),
           officer: AuthenticatedUser = Depends(require_officer)):
    require_may(officer, "supervise")
    if len(body.reason.strip()) < 3:
        raise HTTPException(422, "Give a reason.")
    finding = next((f for f in hotspots.findings(repo) if f["key"] == key), None)
    if not finding:
        raise HTTPException(404, "This proposal is no longer available.")
    if body.officer_id and body.decision == "refuse":
        raise HTTPException(422, "A refused proposal has no work to give.")
    data = dict(decision=body.decision, reason=scrub_pii(body.reason.strip()),
                officer_id=officer.user_id, at=clock.now(repo).isoformat())
    with repo.transaction():  # The decision and the work belong together: both are saved, or none.
        store.put_once(repo, "inspection", key, data)
        saved = store.get(repo, "inspection", key)["data"]
        if saved["decision"] != body.decision:
            raise HTTPException(409, "An officer has already decided.")
        if not body.officer_id:
            return saved
        return {**saved, "inspection": inspections.give(repo, finding, saved, body.officer_id, body.days, officer)}


@router.get("/lasting")
def lasting(repo: DatabaseRepository = Depends(get_repo), officer: AuthenticatedUser = Depends(require_officer)):
    """How often the same damage was reported again within 30, 60 and 90 days after a repair."""
    require_may(officer, "supervise")
    live = repo.list_grievances(limit=None)
    return {"notice": "Reported again is not the same as badly repaired, and silence does not prove that a repair holds.",
            **hotspots.lasting([*repo.list_historical_grievances(limit=800), *live], clock.now(repo), {r["grievance_id"] for r in live})}


@router.get("/inspections")
def all_inspections(repo: DatabaseRepository = Depends(get_repo), officer: AuthenticatedUser = Depends(require_officer)):
    require_may(officer, "supervise")
    now = clock.now(repo)
    return [inspections.shown(work, now) for work in inspections.all_of(repo)]


@router.post("/inspections/{number}/check")
def check(number: str, body: Check, repo: DatabaseRepository = Depends(get_repo), officer: AuthenticatedUser = Depends(require_officer)):
    """The supervisor looks at what the worker wrote. The person who did the work never checks it."""
    require_may(officer, "supervise")
    return inspections.move(repo, number, body.result, scrub_pii(body.note.strip()), officer)


@router.get("/my-inspections")
def mine(language: Language = "mr", repo: DatabaseRepository = Depends(get_repo),
         worker: AuthenticatedUser = Depends(require_field_worker)):
    now = clock.now(repo)
    return [inspections.for_worker(repo, work, language, now) for work in inspections.all_of(repo)
            if work["officer_id"] == worker.user_id and work["state"] != "verified"]


@router.post("/my-inspections/{number}/start")
def start(number: str, language: Language = "mr", repo: DatabaseRepository = Depends(get_repo),
          worker: AuthenticatedUser = Depends(require_field_worker)):
    work = inspections.move(repo, number, "started", "", worker)
    return inspections.for_worker(repo, work, language, clock.now(repo))


@router.post("/my-inspections/{number}/done")
def done(number: str, body: Note, language: Language = "mr", repo: DatabaseRepository = Depends(get_repo),
         worker: AuthenticatedUser = Depends(require_field_worker)):
    work = inspections.move(repo, number, "submitted", scrub_pii(body.note.strip()), worker)
    return inspections.for_worker(repo, work, language, clock.now(repo))
