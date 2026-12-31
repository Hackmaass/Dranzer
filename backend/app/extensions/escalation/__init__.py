"""Extension 7: a dispute or a missed deadline moves the case one level up, with a new owner and a new deadline.

The case itself keeps its first date and its first deadline. The present level stands in the record ``escalation``, and every
step in ``escalation_step``: its key is the trigger, so one trigger counts once.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from app.config import Settings
from app.db import DatabaseRepository
from app.extensions import clock, policy_link, store
from app.extensions.hooks import on
from app.services import ai_log
from app.services.audit_service import record_audit_events
from app.services.event_bus import get_event_bus
from app.services.holds import is_private, waits_for_supervisor
from app.services.stages import FIXED_STATUSES, due_of

LEVELS = ("department_officer", "grievance_officer", "district_head")
TITLES = {"department_officer": "Duty officer", "grievance_officer": "Supervisor", "district_head": "Senior officer"}
TOP = len(LEVELS) - 1
FINISHED = FIXED_STATUSES | {"Closed"}
WARN_AT = 0.75  # When this part of the time of a level is gone, its owner hears about it, before the deadline is missed.
STATE, STEP, FIRST = "escalation", "escalation_step", "first_deadline"


def hides_words(case: dict[str, Any]) -> bool:
    return bool(is_private(case) or case.get("identity_hiding") or waits_for_supervisor(case))


def state_of(repo: DatabaseRepository, case: dict[str, Any]) -> dict[str, Any]:
    """The present level, owner and deadline. Nobody escalated it: the duty officer has it until the first deadline."""
    row = store.get(repo, STATE, case["grievance_id"])
    if row:
        return row["data"]
    # A complaint about bribery never belongs to the accused desk, so it starts with the supervisor.
    return {"level": 1 if waits_for_supervisor(case) else 0, "due_at": due_of(case).isoformat(), "needs_person": None}


def for_citizen(repo: DatabaseRepository, case: dict[str, Any]) -> dict[str, Any]:
    """The case with ``appeal``: who has the open appeal now, and until when. The level only, never a name."""
    if case["status"] in FINISHED or not int(case.get("dispute_count") or 0):
        return {**case, "appeal": None}
    state = state_of(repo, case)
    return {**case, "appeal": {"role": LEVELS[state["level"]], "due_at": state["due_at"]}}


def raise_level(
    repo: DatabaseRepository, cfg: Settings, case: dict[str, Any], *, trigger_key: str, reason: str,
    trigger: str = "other", to_top: bool = False,
) -> bool:
    """One level up, once for each ``trigger_key``. False: this trigger was used before, or the work is finished.

    The senior officer has nobody above. A dispute gives them a new deadline; a missed one asks for a person.
    ``to_top``: give it to the senior officer at once.
    """
    with repo.transaction():
        case = repo.get_grievance(case["grievance_id"])
        if not case or case["status"] in FINISHED:
            return False
        gid, now, old = case["grievance_id"], clock.now(repo), state_of(repo, case)
        level = TOP if to_top else min(old["level"] + 1, TOP)
        stuck = trigger == "missed" and old["level"] == TOP
        hours = policy_link.rules_for(repo, case)["escalation_hours"]
        due_at = old["due_at"] if stuck else (now + timedelta(hours=hours[level - 1])).isoformat()
        step = {
            "at": now.isoformat(), "trigger": trigger, "reason": reason, "from_level": old["level"], "level": level,
            "owner_role": LEVELS[level], "old_due_at": old["due_at"], "due_at": due_at,
        }
        if stuck:  # Nothing moves, so there is no step. ``needs_person`` remembers the trigger.
            return needs_person(repo, case, trigger_key=trigger_key, reason=reason)
        if not store.put_once(repo, STEP, trigger_key, step, grievance_id=gid):
            return False
        store.put(repo, STATE, gid, {**old, "level": level, "due_at": due_at, "since": now.isoformat()}, grievance_id=gid)
        if trigger != "dispute":  # The log line of a dispute already says that the case was escalated.
            record_audit_events(repo, gid, [ai_log.line(
                ai_log.DEADLINE, "ESCALATED_ONE_LEVEL",
                f"{'The deadline was missed. ' if trigger == 'missed' else ''}The {TITLES[LEVELS[level]].lower()} is responsible now.",
                model=ai_log.RULES, rule="ESCALATION_LEVELS", level=level, trigger=trigger, due_at=due_at,
            )])
        _tell(repo, case, f"{gid} is now with the {TITLES[LEVELS[level]].lower()}.")
    return True


def _warn(repo: DatabaseRepository, case: dict[str, Any], state: dict[str, Any], now: datetime) -> None:
    """The time is nearly over. Once for each deadline, and nothing moves: the owner can still make it."""
    gid, role, due_at = case["grievance_id"], LEVELS[state["level"]], state["due_at"]
    with repo.transaction():
        if not store.put_once(repo, STEP, f"{gid}|soon|{due_at}", {
            "at": now.isoformat(), "trigger": "due_soon", "owner_role": role, "level": state["level"], "due_at": due_at,
            "reason": f"Three quarters of the time are gone. The {TITLES[role].lower()} was reminded.",
        }, grievance_id=gid):
            return
        record_audit_events(repo, gid, [ai_log.line(
            ai_log.DEADLINE, "DEADLINE_IS_NEAR", f"The deadline is near. I reminded the {TITLES[role].lower()}.",
            model=ai_log.RULES, rule="ESCALATION_LEVELS", level=state["level"], due_at=due_at,
        )])
        repo.after_commit(lambda: get_event_bus().publish(
            "supervisor_alert", {"grievance_id": gid, "level": "ESCALATED", "message": f"{gid}: the deadline of the {TITLES[role].lower()} is near."}
        ))


def needs_person(repo: DatabaseRepository, case: dict[str, Any], *, trigger_key: str, reason: str) -> bool:
    """The rules have no further step: somebody has to act. Once for each trigger; the first time stays."""
    gid = case["grievance_id"]
    with repo.transaction():
        now = clock.now(repo).isoformat()
        if not store.put_once(
            repo, STEP, trigger_key, {"at": now, "trigger": "needs_person", "reason": reason}, grievance_id=gid
        ):
            return False
        state = state_of(repo, case)
        if not state["needs_person"]:
            store.put(repo, STATE, gid, {**state, "needs_person": {"at": now, "reason": reason}}, grievance_id=gid)
        record_audit_events(repo, gid, [ai_log.line(
            ai_log.DEADLINE, "NEEDS_A_PERSON", "The rules have no further step for this case. A person has to decide now.",
            model=ai_log.RULES, rule="ESCALATION_LEVELS",
        )])
        _tell(repo, case, f"{gid} needs a person now.")
    return True


def _tell(repo: DatabaseRepository, case: dict[str, Any], message: str) -> None:
    """The list of alerts and the live screen of the supervisors. Never a word of the complaint."""
    gid = case["grievance_id"]
    late = case["sla_alert_status"] == "BREACHED" or due_of(case) <= clock.now(repo)
    level = "BREACHED" if late else "ESCALATED"
    repo.create_supervisor_alert(gid, level, int(case.get("dispute_count") or 0), again=True)
    repo.after_commit(lambda: get_event_bus().publish(
        "supervisor_alert", {"grievance_id": gid, "level": level, "message": message}
    ))


def _dispute(repo: DatabaseRepository, cfg: Settings, case: dict[str, Any]) -> None:
    from app.services.case_lifecycle import MAX_DISPUTES

    gid, count = case["grievance_id"], int(case.get("dispute_count") or 0)
    said = "" if hides_words(case) or not case.get("dispute_reason") else f" They wrote: \"{case['dispute_reason']}\""
    raise_level(
        repo, cfg, case, trigger="dispute", trigger_key=f"{gid}|dispute|{count}",
        reason=f"The citizen says that it is not fixed.{said}",
    )
    if count >= MAX_DISPUTES:
        needs_person(
            repo, case, trigger_key=f"{gid}|disputes|{MAX_DISPUTES}",
            reason=f"The citizen said {count} times that it is not fixed.",
        )


def refused_dispute(repo: DatabaseRepository, case: dict[str, Any], reason: str) -> None:
    """The citizen may not reopen it again. The words are kept, and a person has to look."""
    gid, said = case["grievance_id"], "" if hides_words(case) else f" They wrote: \"{reason}\""
    needs_person(
        repo, case, trigger_key=f"{gid}|refused|{case.get('resolved_at')}",
        reason=f"The citizen says again that it is not fixed, after the last possible reopening.{said}",
    )


@on("case_filed")
def _keep_first_deadline(repo: DatabaseRepository, cfg: Settings, case: dict[str, Any]) -> None:
    store.put_once(repo, FIRST, case["grievance_id"], {"due_at": due_of(case).isoformat()}, grievance_id=case["grievance_id"])


on("disputed")(_dispute)


@on("sweep")
def _check(repo: DatabaseRepository, cfg: Settings, now: datetime) -> None:
    """Disputes that a restart cut off, and missed deadlines. One level at most for each case."""
    states = {row["key"]: row["data"] for row in store.find(repo, STATE)}
    used = {row["key"] for row in store.find(repo, STEP)}
    for row in repo.list_open_grievances(set(FINISHED)):
        gid = row["grievance_id"]
        reopened = row["status"] == "Disputed" and f"{gid}|dispute|{int(row.get('dispute_count') or 0)}" not in used
        due_at = datetime.fromisoformat(states[gid]["due_at"]) if gid in states else due_of(row)
        state = states.get(gid) or {}
        if not reopened and state.get("since") and due_at > now and f"{gid}|soon|{state['due_at']}" not in used:
            since = datetime.fromisoformat(state["since"])
            if now >= since + WARN_AT * (due_at - since):
                _warn(repo, row, state, now)
                continue
        if not reopened and (due_at > now or f"{gid}|missed|{due_at.isoformat()}" in used):
            continue
        with repo.transaction():  # Look again: a person or another check may have been faster.
            case = repo.get_grievance(gid)
            if case["status"] in FINISHED:
                continue
            if reopened:
                _dispute(repo, cfg, case)
                continue
            due_at = datetime.fromisoformat(state_of(repo, case)["due_at"])
            if due_at <= now:
                raise_level(
                    repo, cfg, case, trigger="missed", trigger_key=f"{gid}|missed|{due_at.isoformat()}",
                    reason="The deadline passed and the case is still open.",
                )
