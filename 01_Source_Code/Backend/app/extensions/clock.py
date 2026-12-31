"""The only clock for deadlines, reminders and hotspots: real time plus the shift of the demo."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, model_validator

from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.extensions import store
from app.security import AuthenticatedUser, require_officer
from app.services.access import require_may

_KIND, _KEY = "clock", "demo"
MOST_HOURS = 24 * 366  # One year ahead. Enough for "months apart", and no date overflows.
router = APIRouter(prefix="/clock", tags=["extensions"])


def shift(repo: DatabaseRepository) -> timedelta:
    if not repo.settings.is_development_env():
        return timedelta(0)  # A shift that was left in the database moves no real deadline.
    row = store.get(repo, _KIND, _KEY)
    return timedelta(hours=row["data"]["hours"]) if row else timedelta(0)


def now(repo: DatabaseRepository) -> datetime:
    return datetime.now(timezone.utc) + shift(repo)


def shown(repo: DatabaseRepository) -> Callable[[datetime], datetime]:
    """The demo time of something that was saved in real time, such as a line of the log."""
    row = store.get(repo, _KIND, _KEY) if repo.settings.is_development_env() else None
    moves = [(datetime.fromisoformat(move["at"]), timedelta(hours=move["hours"])) for move in (row["data"]["moves"] if row else [])]

    def at(moment: datetime) -> datetime:
        return moment + next((hours for since, hours in reversed(moves) if since <= moment), timedelta(0))

    return at


class ClockChange(BaseModel):
    advance_hours: float | None = Field(default=None, gt=0, le=MOST_HOURS)
    reset: bool = False

    @model_validator(mode="after")
    def _one_of_both(self) -> "ClockChange":
        if self.reset == (self.advance_hours is not None):
            raise ValueError("Give advance_hours or reset.")
        return self


def _show(repo: DatabaseRepository) -> dict[str, Any]:
    return {"now": now(repo).isoformat(), "shifted_hours": shift(repo).total_seconds() / 3600}


@router.get("")
def read_clock(_officer: AuthenticatedUser = Depends(require_officer), repo: DatabaseRepository = Depends(get_repo)) -> dict:
    return _show(repo)


@router.post("")
def move_clock(
    body: ClockChange,
    officer: AuthenticatedUser = Depends(require_officer),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Move the demo clock and check every deadline at once. Never on the live system."""
    if not cfg.is_development_env():
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="The demo clock works only in development.")
    require_may(officer, "accounts")  # The district head.
    from app.extensions.sweep import run_checks

    with repo.transaction():
        hours = 0.0 if body.reset else shift(repo).total_seconds() / 3600 + body.advance_hours
        if hours > MOST_HOURS:
            raise HTTPException(status_code=422, detail="The demo clock goes at most one year ahead. Reset it first.")
        row = store.get(repo, _KIND, _KEY)
        moves = [*(row["data"]["moves"] if row else []), {"at": datetime.now(timezone.utc).isoformat(), "hours": hours}]
        store.put(repo, _KIND, _KEY, {"hours": hours, "moves": moves})
    checked = run_checks(repo, cfg)
    return {**_show(repo), "escalated_ids": checked["escalated_ids"]}
