"""How an officer reaches somebody from a case: Gmail and WhatsApp (they only open the other program, the officer sends),
the call with the computer voice, and a question that appears in the citizen's chat."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.extensions import clock
from app.routers.grievances import CHANGED
from app.schemas import CallMade, DetailQuestion, GmailRequest, OpenLink
from app.security import AuthenticatedUser, require_officer
from app.services import missing_detail, update_calls
from app.services.access import officer_case, require_may
from app.services.audit_service import record_audit_event
from app.services.holds import waits_for_supervisor
from app.services.open_links import contact_of, email_text, gmail_link, one_address, whatsapp_link

router = APIRouter(prefix="/api/admin/grievances", tags=["admin"])


def _opened(repo: DatabaseRepository, case: dict[str, Any], officer: AuthenticatedUser, action: str, what: str) -> None:
    record_audit_event(
        repo,
        grievance_id=case["grievance_id"],
        actor="HUMAN_OFFICER",
        agent_or_user_name=officer.signature,
        action=action,
        policy_rule_applied="OPENED_OUTSIDE",
        decision_summary=f"{what} The dashboard cannot see whether it left.",
    )


@router.post("/{grievance_id}/gmail", response_model=OpenLink)
def open_in_gmail(
    grievance_id: str,
    body: GmailRequest,
    officer: AuthenticatedUser = Depends(require_officer),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict[str, str]:
    """An email to the department, ready to send from the officer's own Gmail."""
    case = officer_case(repo, grievance_id, officer)
    require_may(officer, "order")
    if waits_for_supervisor(case):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This case alleges bribery. Start it or give it to a department first.",
        )
    to = (body.to or cfg.work_order_email_to).strip()
    if not one_address(to):
        raise HTTPException(status_code=422, detail="Write one email address, for example roads@example.org.")
    category, department = repo.get_category(case["category_id"]), repo.get_department(case["department_id"])
    subject, text = email_text(cfg, case, category, department, body.kind, now=clock.now(repo))
    names = {"work_order": "a work order", "reminder": "a reminder", "question": "a question"}
    _opened(repo, case, officer, "OPENED_IN_GMAIL", f"Opened {names[body.kind]} in Gmail.")
    return {"url": gmail_link(to, subject, text)}


@router.post("/{grievance_id}/whatsapp", response_model=OpenLink)
def open_in_whatsapp(
    grievance_id: str,
    officer: AuthenticatedUser = Depends(require_officer),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict[str, str]:
    """A ready message for the citizen in their language. This is the only answer that holds the number."""
    case = officer_case(repo, grievance_id, officer)
    require_may(officer, "contact")
    vault = repo.get_citizen_vault(str(case["vault_id"])) if case.get("vault_id") else None
    if not contact_of(repo, case, vault)["whatsapp"]:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="WhatsApp is only for a number that was checked with a code, and never for a private case or a hidden name.",
        )
    category, department = repo.get_category(case["category_id"]), repo.get_department(case["department_id"])
    link = whatsapp_link(cfg, case, category, department, vault["phone"], now=clock.now(repo))
    _opened(repo, case, officer, "OPENED_IN_WHATSAPP", "Opened a ready message for the citizen in WhatsApp.")
    return {"url": link}


@router.post("/{grievance_id}/call", response_model=CallMade)
def call_the_citizen(
    grievance_id: str,
    officer: AuthenticatedUser = Depends(require_officer),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict[str, str]:
    """A computer voice tells the newest change and asks one question. Never twice about the same change."""
    case = officer_case(repo, grievance_id, officer)
    require_may(officer, "contact")
    try:
        row = update_calls.call(repo, cfg, case)
    except update_calls.CallRefused as reason:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(reason)) from None
    return {"status": row["status"], "words": row["message_body"]}


@router.post("/{grievance_id}/ask", status_code=status.HTTP_204_NO_CONTENT)
def ask_for_a_detail(
    grievance_id: str,
    body: DetailQuestion,
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> None:
    """The question appears in the citizen's chat, in their language. The answer comes back onto the case."""
    case = officer_case(repo, grievance_id, officer)
    require_may(officer, "contact")
    if case["sensitive"] or case["identity_hiding"] or not case.get("vault_id") or case["status"] in ("Closed", "Auto-Resolved"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A question is only for an open complaint of a citizen, and never for a private case.",
        )
    if not missing_detail.ask(repo, case, body.about, who=officer.signature):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=CHANGED)
