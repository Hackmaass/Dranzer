"""The Department Drill. Only on a computer for tests."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import Field

from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.schemas import Incoming
from app.security import AuthenticatedUser, require_officer
from app.services import department_drill
from app.services.access import require_supervisor

router = APIRouter(prefix="/api/admin/drill", tags=["drill"])


class DrillRequest(Incoming):
    cases: int = Field(default=40, ge=1, le=60)
    unrepaired: int = Field(default=40, ge=0, le=100, description="How many of 100 reported repairs were never done.")
    own_report: str = Field(default="", max_length=1000)
    with_ai: bool = False


@router.get("")
def show_drill(officer: AuthenticatedUser = Depends(require_officer), cfg: Settings = Depends(get_settings)) -> dict:
    require_supervisor(officer)
    return department_drill.now(cfg)


@router.post("", status_code=status.HTTP_202_ACCEPTED)
def start_drill(
    body: DrillRequest,
    officer: AuthenticatedUser = Depends(require_officer),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    require_supervisor(officer)
    if why := department_drill.not_here(cfg):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=why)
    own = body.own_report.strip()
    if own and len(own) < 3:
        raise HTTPException(status_code=422, detail="Write at least three letters.")
    try:
        department_drill.start(
            repo, cfg, cases=body.cases, unrepaired=body.unrepaired, own_report=own, with_ai=body.with_ai
        )
    except department_drill.DrillRefused as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return department_drill.now(cfg)
