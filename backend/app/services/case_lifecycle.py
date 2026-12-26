"""The only place that closes or reopens a case. The app and the phone call share these rules."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.db import DatabaseRepository
from app.services.audit_service import record_audit_event
from app.services.event_bus import get_event_bus
from app.services.webhook_service import COMPLETED, active_work_orders

FIXED_STATUSES = frozenset({"Resolved", "Auto-Resolved"})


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
