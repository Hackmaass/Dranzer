"""The proof page: try to change the log or a rule on a copy. Nothing here writes anything."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import Field

from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.schemas import Incoming
from app.security import AuthenticatedUser, require_officer
from app.services import proof
from app.services.access import require_supervisor


def supervisor(officer: AuthenticatedUser = Depends(require_officer)) -> AuthenticatedUser:
    require_supervisor(officer)
    return officer


router = APIRouter(prefix="/api/admin/proof", tags=["proof"], dependencies=[Depends(supervisor)])


class TamperRequest(Incoming):
    entry_id: int
    how: Literal["words", "words_and_code", "remove"]
    words: str = Field(default="", max_length=2000)


class RulesRequest(Incoming):
    sure_from: int | None = Field(default=None, ge=0, le=100, description="How sure the AI must be, in percent.")
    person_first: str = Field(default="", max_length=20, description="A type of problem that a person must see first.")


@router.get("")
def show_proof(before: int | None = Query(default=None), repo: DatabaseRepository = Depends(get_repo)) -> dict:
    return proof.look(repo, before)


@router.get("/seal")
def check_seal(code: str = Query(max_length=100), repo: DatabaseRepository = Depends(get_repo)) -> dict:
    return proof.find_seal(repo, code)


@router.post("/tamper")
def try_to_tamper(body: TamperRequest, repo: DatabaseRepository = Depends(get_repo)) -> dict:
    result = proof.tamper(repo, body.entry_id, body.how, body.words)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="There is no such line in the log.")
    return result


@router.post("/rules")
def try_other_rules(
    body: RulesRequest, cfg: Settings = Depends(get_settings), repo: DatabaseRepository = Depends(get_repo)
) -> dict:
    if body.person_first and not repo.get_category(body.person_first):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="There is no such type of problem.")
    sure = None if body.sure_from is None else body.sure_from / 100
    return proof.replay(repo, cfg, sure_from=sure, person_first=body.person_first)
