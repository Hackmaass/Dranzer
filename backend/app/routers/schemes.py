"""Government schemes: the list, what may fit, and the helper. Nothing that a person says about themselves is saved."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.schemas import Incoming
from app.security import AuthenticatedUser, limit_ai_use, require_citizen
from app.services import sarvam_service, scheme_helper, scheme_watch, schemes
from app.services.ai_client import first_answer
from app.services.gemini_service import GeminiService
from app.services.media_service import decode_audio_payload
from app.services.schemes import About

router = APIRouter(prefix="/api/schemes", tags=["schemes"])
Language = Literal["en", "mr", "hi"]
_SHOWN = ("id", "icon", "group", "name", "gives", "who", "how", "source_url", "apply_url")


class Said(BaseModel):
    model_config = ConfigDict(extra="forbid")

    who: Literal["me", "helper"]
    text: str = Field(max_length=1000)


class SchemeQuestion(Incoming):
    question: str = Field(default="", max_length=600)
    audio_base64: str | None = Field(default=None, max_length=8_000_000)
    audio_mime_type: str | None = Field(default=None, max_length=100)
    audio_seconds: float | None = Field(default=None, ge=0, le=70)
    language: Language = "mr"
    about: About = Field(default_factory=About)
    history: list[Said] = Field(default_factory=list, max_length=8)
    scheme_id: str | None = Field(default=None, max_length=60)


@router.get("")
def list_schemes(repo: DatabaseRepository = Depends(get_repo)) -> dict[str, Any]:
    """Public facts, so no login is needed."""
    news = scheme_watch.news(repo)
    return {
        "checked_on": schemes.checked_on(),
        "read_at": news["read_at"],
        "new": news["new"],
        "schemes": [
            {**{name: one[name] for name in _SHOWN}, "changed_at": news["changed"].get(one["id"])} for one in schemes.all_schemes()
        ],
    }


@router.post("/match")
def match_schemes(about: About, _citizen: AuthenticatedUser = Depends(require_citizen)) -> dict[str, Any]:
    return schemes.match(about)


def _heard(body: SchemeQuestion, cfg: Settings) -> str:
    clip = decode_audio_payload(body.audio_base64, body.audio_mime_type)
    if not clip:
        raise HTTPException(422, "This recording could not be read.")

    def sarvam() -> str | None:
        heard = sarvam_service.transcribe(cfg, *clip, body.language, seconds=body.audio_seconds)
        return heard.text if heard else None

    text = first_answer([sarvam, lambda: GeminiService(cfg).listen(*clip, body.language)], patience=4, seconds=20)
    if not text or not text.strip():
        raise HTTPException(422, "Nothing was heard. Please say it again or type it.")
    return text.strip()[:600]


@router.post("/ask", dependencies=[Depends(limit_ai_use)])
def ask_helper(
    body: SchemeQuestion,
    _citizen: AuthenticatedUser = Depends(require_citizen),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict[str, Any]:
    question = _heard(body, cfg) if body.audio_base64 else body.question.strip()
    if not question:
        raise HTTPException(422, "Please ask a question.")
    history = [("Person" if one.who == "me" else "You", one.text) for one in body.history]
    return {"question": question, **scheme_helper.ask(question, body.language, body.about, history, body.scheme_id, cfg, repo)}
