"""District-wide findings are restricted to supervisors."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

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
