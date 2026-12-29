"""District-wide findings are restricted to supervisors."""
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.extensions import clock, hotspots, store
from app.security import AuthenticatedUser, require_officer, scrub_pii
from app.services.access import require_may

router = APIRouter(tags=["extensions"])


class Decision(BaseModel):
    decision: Literal["accept", "refuse"]
    reason: str = Field(min_length=3, max_length=500)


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
    if not any(f["key"] == key for f in hotspots.findings(repo)):
        raise HTTPException(404, "This proposal is no longer available.")
    data = dict(decision=body.decision, reason=scrub_pii(body.reason.strip()),
                officer_id=officer.user_id, at=clock.now(repo).isoformat())
    store.put_once(repo, "inspection", key, data)
    saved = store.get(repo, "inspection", key)["data"]
    if saved["decision"] != body.decision:
        raise HTTPException(409, "An officer has already decided.")
    return saved
