"""Messages that go out by themselves: to the citizen, to the supervisors, and to the department.

- The citizen hears about every change by WhatsApp or SMS, and by mail when there is an address. Only a number that was
  checked with a code, never about a protected case.
- The supervisors hear on their own phones and mail about a case that is close to its deadline, late, or one level up.
- The department gets a signed event when a case is resolved or escalated. The work order itself is ``webhook_service``.

Every message is one row with an own key, saved before it is sent, so nothing goes out twice. Outside of live mode the row
says ``SIMULATED_SENT``. The sweep looks again, so a restart loses no alert and no event.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import logging
import re
import smtplib
import threading
from typing import Any

import httpx

from app.config import Settings
from app.db import DatabaseRepository
from app.extensions import clock, store
from app.extensions.escalation import STEP, TITLES, hides_words
from app.extensions.hooks import on
from app.security import mask_contact
from app.services import chat_words, webhook_service
from app.services.notification_service import PENDING, UNKNOWN
from app.services.open_links import contact_of, in_words, update_text
from app.services.phone_numbers import normalize_e164_phone

logger = logging.getLogger(__name__)
SIMULATED, SENT, FAILED = "SIMULATED_SENT", "LIVE_SENT", "FAILED"
ALERT, EVENT = "supervisor_message", "department_event"
WHATSAPP, SMS, MAIL = "WHATSAPP_DEMO", "PUSH", "EMAIL_DEMO"  # The names that the table allows.
MOST_AT_ONCE = 3  # More alerts than this in one moment become one message.
OLD = timedelta(hours=24)  # Switching messages on does not send the alerts of last week.
_sender = ThreadPoolExecutor(max_workers=2, thread_name_prefix="messages")


# ------------------------------------------------------------------ the three ways out
def can_whatsapp(cfg: Settings) -> bool:
    return bool(cfg.twilio_account_sid and cfg.twilio_auth_token and cfg.twilio_whatsapp_from)


def can_sms(cfg: Settings) -> bool:
    return bool(cfg.textbee_api_key.strip()) or bool(cfg.twilio_account_sid and cfg.twilio_auth_token and cfg.twilio_from_number)


def can_mail(cfg: Settings) -> bool:
    return bool(cfg.gmail_address.strip() and cfg.gmail_app_password.strip())


def _night() -> bool:
    return not 8 <= datetime.now(chat_words.INDIA).hour < 21


def _twilio(cfg: Settings, channel: str, phone: str, text: str) -> str:
    """WhatsApp and SMS are the same request (https://www.twilio.com/docs/messaging/api/message-resource)."""
    to, sender = normalize_e164_phone(phone), cfg.twilio_from_number.strip()
    if channel == WHATSAPP:
        to, sender = f"whatsapp:{to}", f"whatsapp:{cfg.twilio_whatsapp_from.strip().removeprefix('whatsapp:')}"
    try:
        answer = httpx.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{cfg.twilio_account_sid}/Messages.json",
            data={"From": sender, "To": to, "Body": text}, auth=(cfg.twilio_account_sid, cfg.twilio_auth_token), timeout=10.0,
        )
    except (httpx.ConnectError, httpx.ConnectTimeout):
        return FAILED  # It never reached Twilio.
    except httpx.HTTPError:
        return UNKNOWN
    return SENT if answer.is_success else f"LIVE_FALLBACK_{answer.status_code}" if answer.is_client_error else UNKNOWN


def _textbee(cfg: Settings, phone: str, text: str) -> str:
    """An own Android phone sends it with its SIM (https://textbee.dev/docs/sending-sms). Success means: the phone was told."""
    try:
        answer = httpx.post(
            "https://api.textbee.dev/api/v1/gateway/send-sms", headers={"x-api-key": cfg.textbee_api_key.strip()},
            json={"recipients": [normalize_e164_phone(phone)], "message": text}, timeout=10.0,
        )
    except (httpx.ConnectError, httpx.ConnectTimeout):
        return FAILED
    except httpx.HTTPError:
        return UNKNOWN
    return SENT if answer.is_success else f"LIVE_FALLBACK_{answer.status_code}" if answer.is_client_error else UNKNOWN


def _sms(cfg: Settings, phone: str, text: str) -> str:
    return _textbee(cfg, phone, text) if cfg.textbee_api_key.strip() else _twilio(cfg, SMS, phone, text)


def _mail(cfg: Settings, to: str, subject: str, text: str, key: str, headers: dict[str, str] | None = None) -> str:
    mail = EmailMessage()
    mail["From"], mail["To"], mail["Subject"] = cfg.gmail_address.strip(), to, subject
    mail["Message-ID"] = f"<{re.sub(r'[^A-Za-z0-9.-]', '-', key)}@takrarsathi>"
    for name, value in (headers or {}).items():
        mail[name] = value
    mail.set_content(text)
    outcome = FAILED
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15) as gmail:
            gmail.login(cfg.gmail_address.strip(), cfg.gmail_app_password.replace(" ", ""))
            outcome = UNKNOWN  # From here on Gmail may have it.
            gmail.send_message(mail)
            outcome = SENT
    except (smtplib.SMTPRecipientsRefused, smtplib.SMTPResponseException):
        outcome = FAILED
    except (OSError, smtplib.SMTPException) as exc:
        logger.warning("A mail did not go out (%s)", type(exc).__name__)
    return outcome


def _send(
    repo: DatabaseRepository, cfg: Settings, *, gid: str, channel: str, to: str, text: str, key: str,
    subject: str = "", allowed: bool = True,
) -> bool:
    """One row, then one message. False: this key was used before."""
    ready = {WHATSAPP: can_whatsapp, SMS: can_sms, MAIL: can_mail}[channel](cfg)
    really = cfg.is_live and ready and allowed
    with repo.transaction():
        row = repo.create_notification(
            grievance_id=gid, channel=channel, recipient_masked=mask_contact(to),
            message_body=f"[SMS] {text}" if channel == SMS else text, status=PENDING if really else SIMULATED, dedupe_key=key,
        )
        if row and really:
            repo.after_commit(lambda: _sender.submit(_deliver, repo, cfg, str(row["id"]), channel, to, subject, text, key))
    return bool(row)


def _deliver(repo: DatabaseRepository, cfg: Settings, row_id: str, channel: str, to: str, subject: str, text: str, key: str) -> None:
    try:
        outcome = (
            _mail(cfg, to, subject, text, key) if channel == MAIL else _sms(cfg, to, text) if channel == SMS else _twilio(cfg, channel, to, text))
        if channel == WHATSAPP and outcome.startswith("LIVE_FALLBACK_4") and can_sms(cfg):
            outcome = _sms(cfg, to, text)  # WhatsApp said no, so nothing arrived there.
    except Exception as exc:
        logger.error("A message could not be sent (%s)", type(exc).__name__)
        outcome = UNKNOWN
    repo.update_notification_status(row_id, outcome, only_from=PENDING)


# ------------------------------------------------------------------ the citizen
def tell_citizen(repo: DatabaseRepository, cfg: Settings, case: dict[str, Any]) -> int:
    """How many messages. The words are the fixed sentence of the chat, in the language of the case."""
    if not (cfg.simulate_updates or can_whatsapp(cfg) or can_sms(cfg) or can_mail(cfg)):
        return 0  # Nobody has set up a way out. WhatsApp stays the officer's button, and the app shows every update.
    if hides_words(case) or case.get("sensitive") or case.get("ai_auto_closed") or not case.get("vault_id"):
        return 0
    vault = repo.get_citizen_vault(str(case["vault_id"]))
    category, department = repo.get_category(case["category_id"]), repo.get_department(case["department_id"])
    if not vault or not category or not department:
        return 0
    if store.get(repo, "channel", str(vault["auth_user_id"])):
        return 0  # They write to us on WhatsApp, by SMS or by email: ``channels`` tells the news there.
    text = update_text(cfg, case, category, department, now=clock.now(repo))
    key = f"{case['grievance_id']}:SEND:{case['status']}:{int(case.get('dispute_count') or 0)}"
    count = 0
    if contact_of(repo, case, vault)["checked"]:
        phone = vault["phone"]
        count += _send(
            repo, cfg, gid=case["grievance_id"], channel=SMS if can_sms(cfg) and not can_whatsapp(cfg) else WHATSAPP,
            to=phone, text=text, key=f"{key}:PHONE", allowed=cfg.may_contact(phone) and not (cfg.contacts_everyone and _night()),
        )
        if vault.get("email"):
            count += _send(
                repo, cfg, gid=case["grievance_id"], channel=MAIL, to=vault["email"], text=text, key=f"{key}:MAIL",
                subject=f"Takrarsathi {case['grievance_id']}", allowed=cfg.may_contact(phone),
            )
    return count


@on("case_filed")
def _filed(repo: DatabaseRepository, cfg: Settings, case: dict[str, Any]) -> None:
    tell_citizen(repo, cfg, case)


@on("status_changed")
def _changed(repo: DatabaseRepository, cfg: Settings, case: dict[str, Any], before: str) -> None:
    if case["status"] == before:
        return
    tell_citizen(repo, cfg, case)
    if case["status"] in ("Resolved", "Auto-Resolved") and not case.get("ai_auto_closed"):
        tell_department(repo, cfg, case, "resolved", f"{case['grievance_id']}|resolved|{int(case.get('dispute_count') or 0)}")


# ------------------------------------------------------------------ the supervisors
def _listed(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"[,;\n]", text) if part.strip()]


def _news(repo: DatabaseRepository) -> list[tuple[str, str, str]]:
    """(key, case, sentence) of everything that a supervisor should hear, oldest first. Never a word of the complaint."""
    since, found = datetime.now(timezone.utc) - OLD, []
    for alert in repo.list_supervisor_alerts():
        if alert["created_at"] >= since:
            gid, level = alert["grievance_id"], alert["level"]
            says = "is late" if level == "BREACHED" else "may miss its deadline"
            found.append((alert["created_at"], f"{gid}|{level}|{alert['reopened_count']}", gid, f"{gid} {says}."))
    for step in store.find(repo, STEP):
        if step["created_at"] >= since:
            gid, data = step["grievance_id"], step["data"]
            says = (
                f"{gid} needs a person now." if data["trigger"] == "needs_person"
                else f"{gid}: the deadline of the {TITLES[data['owner_role']].lower()} is near." if data["trigger"] == "due_soon"
                else f"{gid} is now with the {TITLES[data['owner_role']].lower()}."
            )
            found.append((step["created_at"], f"step|{step['key']}", gid, says))
    return [(key, gid, says) for _, key, gid, says in sorted(found)]


def tell_supervisors(repo: DatabaseRepository, cfg: Settings) -> int:
    """How many alerts are new. Each one is told once, on every phone and mail address of the setting."""
    with repo.transaction():
        new = [item for item in _news(repo) if store.put_once(repo, ALERT, item[0], {"says": item[2]}, grievance_id=item[1])]
        if not new:
            return 0
        if len(new) > MOST_AT_ONCE:
            cases = list(dict.fromkeys(gid for _, gid, _ in new))
            shown = ", ".join(cases[:5]) + (f" and {len(cases) - 5} more" if len(cases) > 5 else "")
            batches = [(new[0][0], cases[0], f"{len(cases)} complaints need you: {shown}.")]
        else:
            batches = new
        for key, gid, says in batches:
            page = f"{cfg.dashboard_url.rstrip('/')}/" + (f"#/case/{gid}" if len(batches) == len(new) else "")
            text = f"Takrarsathi: {says} {page}"
            for phone in _listed(cfg.supervisor_phones):
                channel = SMS if can_sms(cfg) and not can_whatsapp(cfg) else WHATSAPP
                _send(repo, cfg, gid=gid, channel=channel, to=phone, text=text, key=f"ALERT:{key}:{phone}", allowed=cfg.may_contact(phone))
            for address in _listed(cfg.supervisor_emails):
                _send(repo, cfg, gid=gid, channel=MAIL, to=address, text=text, key=f"ALERT:{key}:{address}", subject=f"Takrarsathi: {says}")
    return len(new)


# ------------------------------------------------------------------ the department
def tell_department(repo: DatabaseRepository, cfg: Settings, case: dict[str, Any], event: str, key: str, **more: Any) -> bool:
    """An event beside the work order. It holds only the number and fixed facts, so it is safe for every case."""
    department = repo.get_department(case["department_id"])
    if not department or case["status"] == "Submitted":
        return False
    data = {
        "event": event, "grievance_id": case["grievance_id"], "department_id": case["department_id"],
        "department_name": department["department_name"], "mock_webhook_id": department["mock_webhook_id"],
        "case_status": case["status"], "priority": case["priority"], **more,
    }
    with repo.transaction():
        status = PENDING if cfg.sends_work_orders else SIMULATED
        if not store.put_once(repo, EVENT, key, {**data, "delivery": status}, grievance_id=case["grievance_id"]):
            return False
        if cfg.sends_work_orders:
            repo.after_commit(lambda: _sender.submit(_deliver_event, repo, cfg, key, data))
    return True


def _deliver_event(repo: DatabaseRepository, cfg: Settings, key: str, data: dict[str, Any]) -> None:
    try:
        if cfg.has_work_order_webhook:
            order = {"work_order_id": key, "webhook_payload": {**data, "kind": data["event"]}}
            outcome = webhook_service._post_order(order, cfg, None, webhook_service._RETRY_DELAYS)
        else:
            gid = data["grievance_id"]
            says = "is reported as resolved" if data["event"] == "resolved" else "went one level up and needs work now"
            text = f"Complaint {gid} {says}.\nDepartment: {data['department_name']}\n\n{cfg.dashboard_url.rstrip('/')}/#/case/{gid}"
            sent = _mail(cfg, cfg.work_order_email_to.strip(), f"Complaint {gid} {says}", text, key)
            outcome = webhook_service.DELIVERED if sent == SENT else sent
    except Exception as exc:
        logger.error("A department event was not delivered (%s)", type(exc).__name__)
        outcome = webhook_service.UNKNOWN
    store.change(repo, EVENT, key, lambda row: {**row, "delivery": outcome} if row["delivery"] == PENDING else row)


def _escalations(repo: DatabaseRepository, cfg: Settings) -> None:
    since = datetime.now(timezone.utc) - OLD
    told = {row["key"] for row in store.find(repo, EVENT)}
    for step in store.find(repo, STEP):
        key = f"{step['key']}|escalated"
        if step["created_at"] < since or key in told or step["data"]["trigger"] in {"needs_person", "due_soon"}:
            continue
        case = repo.get_grievance(step["grievance_id"])
        if case:
            tell_department(repo, cfg, case, "escalated", key, level=step["data"]["level"], due_at=step["data"]["due_at"])


@on("disputed")
def _disputed(repo: DatabaseRepository, cfg: Settings, _case: dict[str, Any]) -> None:
    _look(repo, cfg)


@on("sweep")
def _sweep(repo: DatabaseRepository, cfg: Settings, _now: datetime) -> None:
    _look(repo, cfg)


def _look(repo: DatabaseRepository, cfg: Settings) -> None:
    tell_supervisors(repo, cfg)
    _escalations(repo, cfg)


def wait_for(pool: ThreadPoolExecutor, workers: int) -> None:
    """For tests: every worker has to be free at the same moment. Twice, for the work that the last job started."""
    for _ in range(2):
        together = threading.Barrier(workers)
        for job in [pool.submit(together.wait, 20) for _ in range(workers)]:
            job.result(timeout=25)


def finish() -> None:
    """For tests: wait until everything that was started has been sent."""
    wait_for(_sender, 2)
