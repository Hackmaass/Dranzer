"""The addresses that Twilio opens during an outgoing update call (``services/update_calls.py``)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Form, HTTPException, Path, Query, Response, status

from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.routers.grievances import verify_twilio_request
from app.services import update_calls

router = APIRouter(prefix="/api/calls", tags=["calls"])


def _call(repo: DatabaseRepository, call_id: str) -> dict:
    row = repo.get_notification(notification_id=call_id)
    if not row or row["channel"] != update_calls.CHANNEL:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Call not found")
    return row


@router.get("/sounds/{name}.mp3")
def play(name: str = Path(pattern="^[0-9a-f]{20}$")) -> Response:
    """Sarvam's voice for one sentence. Only sentences of calls that were just made exist here."""
    sound = update_calls.sound(name)
    if not sound:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sound not found")
    return Response(content=sound, media_type="audio/mpeg")


@router.post("/{call_id}/answer", dependencies=[Depends(verify_twilio_request)])
def citizen_answers(
    call_id: str,
    ask: Literal["fixed", "place", "since"],
    language: Literal["mr", "hi", "en"],
    turn: int = Query(default=1, ge=1, le=5),
    Digits: str = Form(default="", max_length=10),
    SpeechResult: str = Form(default="", max_length=1000),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> Response:
    """The citizen pressed a key or spoke. Twilio's signature also covers what stands in the address."""
    words = update_calls.hear(
        repo, cfg, _call(repo, call_id), ask=ask, language=language, digits=Digits.strip(), speech=SpeechResult, turn=turn
    )
    return Response(content=words, media_type="application/xml")


@router.post("/{call_id}/ended", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(verify_twilio_request)])
def call_ended(call_id: str, CallStatus: str = Form(default=""), repo: DatabaseRepository = Depends(get_repo)) -> None:
    _call(repo, call_id)
    update_calls.ended(repo, call_id, CallStatus)
