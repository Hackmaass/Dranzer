"""The mock department: on a developer's computer it receives the signed work orders and events over HTTP.

Organisers: "trigger a department work-order or escalation via mock Webhook or API".
"""

from __future__ import annotations

from datetime import datetime, timezone
import json

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.extensions import store
from app.extensions.messages import EVENT, _listed, can_mail, can_sms, can_whatsapp
from app.security import AuthenticatedUser, mask_contact, require_officer
from app.services.access import officer_case, require_supervisor
from app.services.webhook_service import webhook_signature_valid

router = APIRouter(tags=["extensions"])
INBOX = "mock_department"


def _developer(cfg: Settings = Depends(get_settings)) -> Settings:
    if not cfg.is_development_env():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    return cfg


@router.post("/mock-department")
async def receive(request: Request, cfg: Settings = Depends(_developer), repo: DatabaseRepository = Depends(get_repo)) -> dict:
    body = await request.body()
    signature, sent_at = request.headers.get("X-Nivaran-Signature", ""), request.headers.get("X-Nivaran-Timestamp", "")
    if not webhook_signature_valid(body, sent_at, signature, cfg.work_order_webhook_secret):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="The signature is not right.")
    order = json.loads(body)
    new = store.put_once(
        repo, INBOX, request.headers.get("Idempotency-Key", "") or order["work_order_id"],
        {"at": datetime.now(timezone.utc).isoformat(), "kind": order.get("kind", "work_order"), "order": order},
    )
    return {"received": True, "repeat": not new}


@router.get("/mock-department")
def inbox(
    officer: AuthenticatedUser = Depends(require_officer), _cfg: Settings = Depends(_developer), repo: DatabaseRepository = Depends(get_repo)
) -> list[dict]:
    """What the mock department has received, newest first."""
    require_supervisor(officer)
    return [row["data"] for row in reversed(store.find(repo, INBOX))][:200]


@router.get("/channels")
def channels(officer: AuthenticatedUser = Depends(require_officer), cfg: Settings = Depends(get_settings)) -> dict:
    """What would really go out now, and to whom. No key and no whole number."""
    require_supervisor(officer)
    return {
        "live": cfg.is_live, "whatsapp": can_whatsapp(cfg), "sms": can_sms(cfg), "mail": can_mail(cfg),
        "department": "webhook" if cfg.has_work_order_webhook else "mail" if cfg.has_work_order_email else "simulated",
        "supervisors": [mask_contact(to) for to in _listed(cfg.supervisor_phones) + _listed(cfg.supervisor_emails)],
    }


@router.get("/department/{grievance_id}")
def events(
    grievance_id: str, officer: AuthenticatedUser = Depends(require_officer), repo: DatabaseRepository = Depends(get_repo)
) -> list[dict]:
    """The events of one case to its department: resolved and escalated, with their delivery."""
    officer_case(repo, grievance_id, officer)
    return [row["data"] for row in store.find(repo, EVENT, grievance_id=grievance_id)]
