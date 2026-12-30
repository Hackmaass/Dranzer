"""The steps of a case. The app, the phone call and the officers share these rules."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.config import Settings
from app.db import DatabaseRepository
from app.extensions import hooks
from app.services import ai_log
from app.services.audit_service import record_audit_event, record_audit_events
from app.services.event_bus import get_event_bus
from app.services.field_work import NOBODY
from app.services.holds import is_private, waits_for_supervisor
from app.services.notification_service import dispatch_citizen_notification
from app.services.stages import FIXED_STATUSES as FIXED_STATUSES
from app.services.update_calls import call_by_itself
from app.services.webhook_service import COMPLETED, HELD, REPLACED, active_work_orders, dispatch_department_work_order

MAX_DISPUTES = 5
# Why a citizen appeals, in the words that the office reads. The app and the chat have them in three languages.
APPEAL_REASONS = {
    "not_done": "Work not done",
    "partly": "Only partly fixed",
    "wrong_note": "The officer's note is wrong",
    "came_back": "The problem came back",
}
NO_REASON = "Issue remains unresolved per citizen feedback."
# What another person who reported the same problem reads. Never the note itself: it can name somebody.
ALSO_REPAIRED = {
    "en": "Another person reported the same problem near you. The work there is reported as done. Please check your place too.",
    "mr": "तुमच्या जवळची हीच समस्या दुसऱ्या व्यक्तीनेही नोंदवली होती. तिथले काम झाल्याचे कळवले आहे. कृपया तुमच्या ठिकाणीही पाहा.",
    "hi": "आपके पास की यही समस्या किसी और ने भी दर्ज कराई थी। वहाँ का काम पूरा होने की सूचना मिली है। कृपया अपनी जगह भी देख लें।",
}


class LifecycleError(ValueError):
    """The change would break a rule. The message is safe to show to the person."""


def check_officer_change(new_status: str, resolution_text: str | None) -> None:
    """An officer may say the work is done, with a note. Only the citizen may close the case."""
    if new_status == "Closed":
        raise LifecycleError(
            "Only the citizen can close a case. Mark it as resolved and they will be asked to confirm."
        )
    if new_status == "Resolved" and len((resolution_text or "").strip()) < 3:
        raise LifecycleError("Write what was done before marking the case as resolved.")


def _linked(repo: DatabaseRepository, case: dict[str, Any]) -> list[dict[str, Any]]:
    """The other reports of the same problem, unless an officer said that they are separate problems."""
    group_id = str(case.get("duplicate_group_id") or "")
    group = next((g for g in repo.list_duplicate_groups() if str(g["group_id"]) == group_id), None) if group_id else None
    if not group or group["status"] == "DISMISSED":
        return []
    return [
        other for row in group["tickets"]
        if row["grievance_id"] != case["grievance_id"] and (other := repo.get_grievance(row["grievance_id"]))
    ]


def said_by_reporters(repo: DatabaseRepository, case: dict[str, Any]) -> dict[str, int]:
    """How the people who reported this problem answered "Is it really fixed?"."""
    status = [row["status"] for row in (case, *_linked(repo, case))]
    return {"reports": len(status), "fixed": status.count("Closed"), "not_fixed": status.count("Disputed")}


def _ask_the_others(repo: DatabaseRepository, case: dict[str, Any]) -> None:
    """The work is reported as done, so everybody who reported the problem is asked whether it is really fixed.
    Each case stays its own: one answer never closes or reopens another. Run it in the same transaction."""
    if is_private(case) or waits_for_supervisor(case):
        return
    for other in _linked(repo, case):
        if (
            other["status"] in FIXED_STATUSES | {"Closed", "Disputed"}  # Asked already, or waiting for an officer.
            or other["department_id"] != case["department_id"] or is_private(other) or waits_for_supervisor(other)
        ):
            continue
        language = str(other.get("original_language") or "en")
        updated = pass_claim(repo, other, ALSO_REPAIRED.get(language, ALSO_REPAIRED["en"]), others=False)
        if not updated:
            continue  # Its own tasks are not finished.
        record_audit_events(repo, other["grievance_id"], [ai_log.line(
            ai_log.ACTION, "LINKED_REPORTER_ASKED",
            f"The work on {case['grievance_id']} is reported as done. This is a report of the same problem, so I ask this "
            "citizen too whether it is really fixed. Only they can close this case.",
            model=ai_log.RULES, rule="EVERY_REPORTER_IS_ASKED",
        )])
        repo.after_commit(lambda now=updated: get_event_bus().publish_grievance_event(
            "grievance_updated", now, f"The citizen of {now['grievance_id']} is asked too whether it is really fixed."
        ))


def pass_claim(repo: DatabaseRepository, case: dict[str, Any], note: str, *, others: bool = True) -> dict[str, Any] | None:
    """The department's report counts: the citizen is asked to confirm. None when the case has changed since.
    Run it in a transaction. Also None while a required task is open or the photo is doubtful."""
    from app.extensions.join import must_wait

    if must_wait(repo, case["grievance_id"], own_work=others):
        return None
    updated = repo.update_grievance(
        case["grievance_id"],
        {
            "status": "Resolved",
            "resolution_text": note,
            "resolution_actor": "HUMAN_OFFICER",
            "resolved_at": datetime.now(timezone.utc),
        },
        only_if={"status": case["status"]},
    )
    if updated and case.get("vault_id"):
        department = repo.get_department(case["department_id"])
        dispatch_citizen_notification(
            repo,
            grievance_id=case["grievance_id"],
            status="Resolved",
            identity_hiding=bool(case["identity_hiding"]),
            department_name=department["department_name"] if department else case["department_id"],
        )
    if updated and others:
        _ask_the_others(repo, updated)
    return updated


def _take_prepared_ask(repo: DatabaseRepository, grievance_id: str) -> str | None:
    """What the Case Officer agent wrote into the order that waits for the officer. The order that is sent now says it."""
    newest = next(iter(repo.list_work_orders(grievance_id)), None)
    ask = newest["webhook_payload"].get("ask") if newest else None
    return ask if ask and repo.update_work_order_status(str(newest["work_order_id"]), REPLACED, only_from=HELD) else None


SAME_PERSON = "The citizen said that it is not fixed. Another officer, or the head of the district, has to check it this time."


def appeal_words(code: str, note: str = "") -> str:
    return f"{APPEAL_REASONS[code]}: {note}" if note else APPEAL_REASONS[code]


def add_appeal_reason(repo: DatabaseRepository, case: dict[str, Any], code: str, *, who: str) -> dict[str, Any] | None:
    """The reason for an appeal that is open already. The first answer stays. It is no new appeal, so nothing moves up."""
    said = str(case.get("dispute_reason") or "")
    if case["status"] != "Disputed" or said.startswith(tuple(APPEAL_REASONS.values())):
        return None
    with repo.transaction():
        updated = repo.update_grievance(
            case["grievance_id"],
            {"dispute_reason": appeal_words(code, "" if said == NO_REASON else said)},
            only_if={"status": case["status"], "dispute_count": case["dispute_count"], "dispute_reason": case["dispute_reason"]},
        )
        if updated:
            record_audit_event(
                repo,
                grievance_id=case["grievance_id"],
                actor="CITIZEN",
                agent_or_user_name=who,
                action="CITIZEN_APPEAL_REASON",
                policy_rule_applied="DISPUTE_AUTO_REOPEN",
                decision_summary=f"The citizen says why: {APPEAL_REASONS[code]}.",
            )
    if updated:
        get_event_bus().publish_grievance_event("grievance_updated", updated, f"The citizen gave a reason for {case['grievance_id']}.")
    return updated


def closed_it_before(repo: DatabaseRepository, case: dict[str, Any], who: str) -> bool:
    """After "not fixed", the person who reported the work as done does not judge their own work again."""
    if not int(case.get("dispute_count") or 0):
        return False
    done = [r for r in repo.list_audit_logs(case["grievance_id"], limit=1000) if r["action"] == "STATUS_UPDATED_RESOLVED"]
    return bool(done) and done[-1]["agent_or_user_name"] == who


def after_officer_change(repo: DatabaseRepository, cfg: Settings, case: dict[str, Any], *, who: str, note: str | None) -> None:
    """The officer changed the status of ``case``. Run it in the same transaction: the citizen is told, a department
    that starts gets its work order, and the log gets a line."""
    grievance_id, new_status = case["grievance_id"], case["status"]
    dept = repo.get_department(case["department_id"])
    vault = repo.get_citizen_vault(str(case["vault_id"])) if case.get("vault_id") else None
    if vault:
        dispatch_citizen_notification(
            repo,
            grievance_id=grievance_id,
            status=new_status,
            identity_hiding=bool(case["identity_hiding"]),
            department_name=dept["department_name"] if dept else case["department_id"],
        )
    told = {w["department_id"] for w in active_work_orders(repo, grievance_id)}
    if dept and new_status == "In Progress" and dept["department_id"] not in told:
        # The officer has checked a held case, so the department may now start.
        dispatch_department_work_order(
            repo,
            grievance_id=grievance_id,
            department=dept,
            category_id=case["category_id"],
            priority=case["priority"],
            taluka=case["broad_location_taluka"],
            locality=case["broad_location_locality"],
            policy_gate_reason=case["policy_gate_reason"],
            sla_alert_status=case["sla_alert_status"],
            created_by="HUMAN_OFFICER",
            notes=note or None,
            ask=_take_prepared_ask(repo, grievance_id),
            settings=cfg,
        )
    record_audit_event(
        repo,
        grievance_id=grievance_id,
        actor="HUMAN_OFFICER",
        agent_or_user_name=who,
        action=f"STATUS_UPDATED_{new_status.upper()}",
        policy_rule_applied="OFFICER_WORKFLOW",
        decision_summary=note or f"Status updated to {new_status}.",
    )
    if new_status == "Resolved":
        _ask_the_others(repo, case)
        repo.after_commit(lambda: call_by_itself(repo, cfg, case))  # "Is it really fixed?"


def confirm_fixed(
    repo: DatabaseRepository, case: dict[str, Any], *, who: str, action: str, summary: str, via: str = ""
) -> dict[str, Any]:
    """The citizen says it is fixed. Allowed only after someone reported the work as done."""
    if case["status"] not in FIXED_STATUSES:
        raise LifecycleError("Only a case marked resolved can be confirmed as fixed.")
    grievance_id = case["grievance_id"]
    with repo.transaction():
        updated = repo.update_grievance(
            grievance_id,
            {"status": "Closed", "resolved_at": datetime.now(timezone.utc)},
            only_if={"status": case["status"]},
        )
        if not updated:
            raise LifecycleError("This case has just changed. Please open it again.")
        record_audit_event(
            repo,
            grievance_id=grievance_id,
            actor="CITIZEN",
            agent_or_user_name=who,
            action=action,
            policy_rule_applied="CUSTOMER_CONFIRMATION_GATE",
            decision_summary=summary,
        )
    get_event_bus().publish_grievance_event(
        "grievance_updated", updated, f"Citizen confirmed closure for {grievance_id}{via}."
    )
    return updated


def reopen_for_citizen(
    repo: DatabaseRepository, case: dict[str, Any], *, who: str, action: str, reason: str, via: str = ""
) -> dict[str, Any]:
    """The citizen says it is not fixed. The same case goes back to a person, escalated."""
    grievance_id = case["grievance_id"]
    if case["status"] == "Disputed" and case.get("dispute_reason") == reason:
        return case  # The same request again, for example after a lost connection.
    if int(case.get("dispute_count") or 0) >= MAX_DISPUTES:
        from app.extensions.escalation import refused_dispute

        refused_dispute(repo, case, reason)
        raise LifecycleError(
            f"This case has already been reopened {MAX_DISPUTES} times. A person has been asked to look at it."
        )
    count = int(case.get("dispute_count") or 0) + 1
    with repo.transaction():
        updated = repo.update_grievance(
            grievance_id,
            {
                "status": "Disputed",
                "ai_auto_closed": False,
                "resolution_actor": "NOT_RESOLVED",
                "dispute_reason": reason,
                "dispute_count": count,
                "sla_alert_status": "ESCALATED",
                **NOBODY,  # An officer decides again who goes there.
            },
            only_if={"status": case["status"], "dispute_count": case.get("dispute_count") or 0},
        )
        if not updated:
            raise LifecycleError("This case has just changed. Please open it again.")
        record_audit_event(
            repo,
            grievance_id=grievance_id,
            actor="CITIZEN",
            agent_or_user_name=who,
            action=action,
            policy_rule_applied="DISPUTE_AUTO_REOPEN",
            decision_summary=f"Ticket reopened automatically after citizen dispute #{count}: {reason}",
        )
        if case["status"] in FIXED_STATUSES:
            # That work was reported as done. Starting again needs a new order, and an old report changes nothing.
            for order in active_work_orders(repo, grievance_id):
                repo.update_work_order_status(str(order["work_order_id"]), COMPLETED)
        repo.after_commit(lambda: hooks.fire("disputed", repo, repo.settings, updated))
    get_event_bus().publish_grievance_event(
        "grievance_disputed",
        updated,
        f"Citizen disputed {grievance_id}{via} (#{count}) — reopened & escalated.",
    )
    return updated
