"""The steps of a case. The app, the phone call and the officers share these rules."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.config import Settings
from app.db import DatabaseRepository
from app.services.audit_service import record_audit_event
from app.services.event_bus import get_event_bus
from app.services.field_work import NOBODY
from app.services.notification_service import dispatch_citizen_notification
from app.services.stages import FIXED_STATUSES as FIXED_STATUSES
from app.services.update_calls import call_by_itself
from app.services.webhook_service import COMPLETED, HELD, REPLACED, active_work_orders, dispatch_department_work_order

MAX_DISPUTES = 5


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


def pass_claim(repo: DatabaseRepository, case: dict[str, Any], note: str) -> dict[str, Any] | None:
    """The department's report counts: the citizen is asked to confirm. None when the case has changed since.
    Run it in a transaction."""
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
            identity_hiding=False,
            department_name=department["department_name"] if department else case["department_id"],
        )
    return updated


def _take_prepared_ask(repo: DatabaseRepository, grievance_id: str) -> str | None:
    """What the Case Officer agent wrote into the order that waits for the officer. The order that is sent now says it."""
    newest = next(iter(repo.list_work_orders(grievance_id)), None)
    ask = newest["webhook_payload"].get("ask") if newest else None
    return ask if ask and repo.update_work_order_status(str(newest["work_order_id"]), REPLACED, only_from=HELD) else None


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
        raise LifecycleError(
            f"This case has already been reopened {MAX_DISPUTES} times. Please wait for an officer to review it directly."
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
    get_event_bus().publish_grievance_event(
        "grievance_disputed",
        updated,
        f"Citizen disputed {grievance_id}{via} (#{count}) — reopened & escalated.",
    )
    return updated
