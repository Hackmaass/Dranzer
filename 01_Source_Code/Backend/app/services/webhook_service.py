"""Department work-orders: a signed message to another system, an email, or a clearly labelled simulation."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import hashlib
import hmac
import json
import logging
import smtplib
import time
from typing import Any

import httpx

from app.config import Settings, get_settings
from app.db import DatabaseRepository
from app.extensions import clock
from app.services.open_links import email_text

logger = logging.getLogger(__name__)

SIMULATED = "SIMULATED_SENT"
HELD = "HELD_FOR_OFFICER"
PENDING = "PENDING"
DELIVERED = "DELIVERED"
FAILED = "FAILED"  # It certainly did not arrive. An officer can send it again.
UNKNOWN = "UNKNOWN"  # It may have arrived, so it is never sent again.
COMPLETED = "COMPLETED"
REPLACED = "REPLACED"  # A newer order says the same and more. Nobody reported this one as done.

ACTIVE = frozenset({SIMULATED, PENDING, DELIVERED, UNKNOWN})

SIGNATURE_MAX_AGE_SECONDS = 300
_RETRY_DELAYS = (0.0, 1.0, 4.0)
_sender = ThreadPoolExecutor(max_workers=2, thread_name_prefix="work-order")


def sign_webhook(body: bytes, timestamp: str, secret: str) -> str:
    return hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()


def webhook_signature_valid(body: bytes, timestamp: str, signature: str, secret: str) -> bool:
    """Reject unsigned, altered and replayed-later requests. No secret means nothing is accepted."""
    if not secret or not timestamp.isdigit():
        return False
    if abs(time.time() - int(timestamp)) > SIGNATURE_MAX_AGE_SECONDS:
        return False
    return hmac.compare_digest(sign_webhook(body, timestamp, secret).encode(), signature.encode())


def deliver_work_order(
    repo: DatabaseRepository,
    work_order: dict[str, Any],
    settings: Settings,
    *,
    transport: httpx.BaseTransport | None = None,
    delays: tuple[float, ...] | None = None,
) -> str:
    """Send with retries. The work-order ID goes along, so the receiver can recognise a repeat."""
    waits = _RETRY_DELAYS if delays is None else delays
    if settings.has_work_order_webhook:
        result = _post_order(work_order, settings, transport, waits)
    else:
        result = _email_order(repo, work_order, settings, waits)
    # Never step back from COMPLETED if the department answered before we recorded delivery.
    repo.update_work_order_status(str(work_order["work_order_id"]), result, only_from=PENDING)
    return result


def _email_order(repo: DatabaseRepository, work_order: dict[str, Any], settings: Settings, waits: tuple[float, ...]) -> str:
    """The text names no citizen, and a private case gives only its number (``email_text``)."""
    case = repo.get_grievance(work_order["grievance_id"])
    category, department = repo.get_category(case["category_id"]), repo.get_department(work_order["department_id"])
    mail = EmailMessage()
    mail["From"], mail["To"] = settings.gmail_address.strip(), settings.work_order_email_to.strip()
    payload = work_order["webhook_payload"]
    mail["Subject"], text = email_text(settings, case, category, department, payload.get("kind", "work_order"), now=clock.now(repo))
    text = f"{payload['ask']}\n\n{text}" if payload.get("ask") else text
    mail["Message-ID"] = f"<{work_order.get('message_key') or work_order['work_order_id']}@takrarsathi>"
    mail.set_content(text)
    result = FAILED
    for wait in waits:
        time.sleep(wait)
        result = FAILED
        try:
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15) as gmail:
                gmail.login(settings.gmail_address.strip(), settings.gmail_app_password.replace(" ", ""))
                result = UNKNOWN  # From here on Gmail may have it, even if its answer gets lost.
                gmail.send_message(mail)
                result = DELIVERED
        except (OSError, smtplib.SMTPException) as exc:
            if result == UNKNOWN and isinstance(exc, (smtplib.SMTPRecipientsRefused, smtplib.SMTPResponseException)):
                result = FAILED  # Gmail answered no.
            logger.warning("Work order %s by email: %s", work_order["work_order_id"], type(exc).__name__)
            if isinstance(exc, smtplib.SMTPAuthenticationError):
                break  # The same password fails again, and Google locks accounts that keep trying.
        if result != FAILED:
            break
    return result


def _post_order(
    work_order: dict[str, Any], settings: Settings, transport: httpx.BaseTransport | None, waits: tuple[float, ...]
) -> str:
    work_order_id = str(work_order["work_order_id"])
    body = json.dumps(
        {**work_order["webhook_payload"], "work_order_id": work_order_id}, default=str
    ).encode()
    result = FAILED
    with httpx.Client(timeout=5.0, transport=transport) as client:
        for wait in waits:
            time.sleep(wait)
            timestamp = str(int(time.time()))
            try:
                response = client.post(
                    settings.work_order_webhook_url,
                    content=body,
                    headers={
                        "Content-Type": "application/json",
                        "Idempotency-Key": str(work_order.get("message_key") or work_order_id),
                        "X-Nivaran-Timestamp": timestamp,
                        "X-Nivaran-Signature": sign_webhook(
                            body, timestamp, settings.work_order_webhook_secret
                        ),
                    },
                )
                response.raise_for_status()
                result = DELIVERED
                break
            except httpx.HTTPError as exc:
                logger.warning("Work order %s not delivered (%s)", work_order_id, type(exc).__name__)
    return result


def resume_pending_work_orders(
    repo: DatabaseRepository,
    settings: Settings,
    *,
    transport: httpx.BaseTransport | None = None,
    older_than_seconds: int = 120,
) -> int:
    """Finish deliveries that a restart cut off. The key stays the same, so the receiver sees one order."""
    if not settings.sends_work_orders:
        return 0
    # Two minutes is longer than every normal retry, so an order that is still being sent is left alone.
    stuck = repo.list_stuck_work_orders(PENDING, datetime.now(timezone.utc) - timedelta(seconds=older_than_seconds))
    for work_order in stuck:
        deliver_work_order(repo, work_order, settings, transport=transport, delays=(0.0,))
    return len(stuck)


def retry_failed_work_order(repo: DatabaseRepository, settings: Settings, work_order: dict[str, Any]) -> str | None:
    """An officer sends a failed order again, with the same key. None when it is not a failed order."""
    if not settings.sends_work_orders:
        return None
    if not repo.update_work_order_status(str(work_order["work_order_id"]), PENDING, only_from=FAILED):
        return None
    return deliver_work_order(repo, work_order, settings, delays=(0.0,))


def as_reminder(work_order: dict[str, Any]) -> dict[str, Any]:
    """The same order as a reminder. It has its own key, or the receiver would drop it as a repeat."""
    return {
        **work_order,
        "webhook_payload": {**work_order["webhook_payload"], "kind": "reminder"},
        "message_key": f"{work_order['work_order_id']}-reminder-{datetime.now(timezone.utc):%Y%m%d%H%M}",
    }


def remind_department(repo: DatabaseRepository, settings: Settings, work_order: dict[str, Any]) -> bool:
    """Once the open transaction is saved. False: sending is only simulated."""
    if settings.sends_work_orders:
        reminder = as_reminder(work_order)
        repo.after_commit(lambda: _sender.submit(deliver_work_order, repo, reminder, settings))
    return settings.sends_work_orders


def active_work_orders(repo: DatabaseRepository, grievance_id: str) -> list[dict[str, Any]]:
    """Work a department was told to do and has not reported as finished, newest first."""
    return [w for w in repo.list_work_orders(grievance_id) if w["dispatch_status"] in ACTIVE]


def dispatch_department_work_order(
    repo: DatabaseRepository,
    *,
    grievance_id: str,
    department: dict[str, Any],
    category_id: str,
    priority: str,
    taluka: str,
    locality: str,
    policy_gate_reason: str,
    sla_alert_status: str,
    created_by: str = "AI_SYSTEM",
    notes: str | None = None,
    ask: str | None = None,
    hold_for_officer: bool = False,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Record a work-order. A held case is only prepared; an officer releases it. ``ask``: what is special this time."""
    cfg = settings or get_settings()
    live = cfg.sends_work_orders
    payload = {
        "sent_by": "webhook" if cfg.has_work_order_webhook else "email" if live else "simulation",
        "grievance_id": grievance_id,
        "department_id": department["department_id"],
        "department_name": department["department_name"],
        "mock_webhook_id": department["mock_webhook_id"],
        "category_id": category_id,
        "priority": priority,
        "broad_location_taluka": taluka,
        "broad_location_locality": locality,
        "policy_gate_reason": policy_gate_reason,
        "sla_alert_status": sla_alert_status,
        "notes": notes
        or ("Routed by Takrarsathi." if live else "Synthetic demo work-order; non-operational placeholder channel."),
        "is_real_contact": False,
        **({"ask": ask} if ask else {}),
    }
    work_order = repo.create_work_order(
        grievance_id=grievance_id,
        department_id=department["department_id"],
        mock_webhook_id=department["mock_webhook_id"],
        webhook_payload=payload,
        created_by=created_by,
        dispatch_status=HELD if hold_for_officer else PENDING if live else SIMULATED,
    )
    if live and not hold_for_officer:
        # A copy: the in-memory store would otherwise hand the sender a row that changes under it.
        order = dict(work_order)
        repo.after_commit(lambda: _sender.submit(deliver_work_order, repo, order, cfg))
    return work_order
