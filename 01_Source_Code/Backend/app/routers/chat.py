"""The citizen's conversation with the helper."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, status

from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.schemas import ChatHistory, ChatRequest, ChatTurn
from app.security import AuthenticatedUser, limit_ai_use, require_citizen
from app.services import chat_service

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("", response_model=ChatTurn, dependencies=[Depends(limit_ai_use)])
def send_message(
    body: ChatRequest,
    citizen: AuthenticatedUser = Depends(require_citizen),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict[str, Any]:
    """One message in, one short reply out. The same ``message_id`` again gives the same reply."""
    return chat_service.answer(body, citizen, cfg, repo)


@router.get("", response_model=ChatHistory)
def read_conversation(
    language: Literal["en", "mr", "hi"] = "mr",
    citizen: AuthenticatedUser = Depends(require_citizen),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict[str, Any]:
    """The app asks for this every 20 seconds. News about a case is written into the conversation here."""
    return {"messages": chat_service.history(citizen, language, cfg, repo)}


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def erase_conversation(
    citizen: AuthenticatedUser = Depends(require_citizen), repo: DatabaseRepository = Depends(get_repo)
) -> None:
    chat_service.erase(citizen, repo)
