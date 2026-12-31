"""The dashboard page "Extensions": plays the seven extensions of the organisers, away from the real cases."""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import Field

from app.schemas import Incoming
from app.security import AuthenticatedUser, require_officer
from app.services import extension_show
from app.services.access import require_supervisor

router = APIRouter(prefix="/api/admin/extension-show", tags=["extensions"])


class ShowRequest(Incoming):
    extension: int = Field(ge=0, le=7, description="1 to 7, or 0 for all of them.")
    words: str = Field(default="", max_length=500, description="Only for extension 2: what somebody writes to trick the AI.")


@router.get("")
def get_ready(officer: AuthenticatedUser = Depends(require_officer)) -> dict[str, dict[int, list[str]]]:
    """The page was opened. The program that plays the extensions loads now, so the first click need not wait for it."""
    require_supervisor(officer)
    extension_show.warm()
    return {"plan": extension_show.PLAN}


@router.post("")
def play(body: ShowRequest, officer: AuthenticatedUser = Depends(require_officer)) -> StreamingResponse:
    """One line of JSON for each step, while it runs. Nothing is saved."""
    require_supervisor(officer)
    words = re.sub(r"[\x00-\x1f\x7f]+", " ", body.words).encode("utf-8", "ignore").decode().strip()
    try:
        lines = extension_show.start(body.extension, words if body.extension == 2 else "")
    except extension_show.Busy:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Somebody else is running the extensions now. Please try again in a few seconds.") from None
    return StreamingResponse(lines, media_type="application/x-ndjson", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
