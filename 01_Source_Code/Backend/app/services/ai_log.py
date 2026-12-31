"""What the agents did for a case: one line for each action, with who, which model, how sure, and why.

The lines are fixed sentences made from official names, codes and numbers, never from the citizen's words. So the same
sentence can stand in the log, on the case page as the talk between the agents, and in the public trace.
"""

from __future__ import annotations

from typing import Any

from app.services import chat_words
from app.services.routing_service import RULES as RULES
from app.services.sorting_service import Danger

INTAKE, SAFETY, MEMORY = "Intake Agent", "Safety Agent", "Memory Agent"
POLICY, DEADLINE, ACTION, EXPLAINER = "Policy Agent", "Deadline Agent", "Action Agent", "Explaining Agent"
CALLER = "Voice Agent"
CASE_OFFICER = "Case Officer Agent"

_DANGERS = {
    "self_harm": "somebody may hurt themselves",
    "harm": "somebody may be hurt or threatened",
    "electric": "there may be an open electric wire",
    "medical": "private medical information may be exposed",
    "now": "somebody may need help right now",
    "rules": "the words belong to a protected topic",
}


def line(
    agent: str, action: str, says: str, *, model: str, sure: float | None = None, rule: str = "AI_SUGGESTION", **facts: Any
) -> dict[str, Any]:
    """One entry for ``audit_service.record_audit_events``. ``sure`` stays empty when the model gives no number."""
    return {
        "actor": "AI_SYSTEM", "agent_or_user_name": agent, "model_name": model, "confidence_score": sure,
        "action": action, "policy_rule_applied": rule, "decision_summary": says, "metadata": facts,
    }


def talk(steps: list[dict[str, Any]], *, to: str) -> str:
    """The same lines as one message to the next agent, for the public trace."""
    return " ".join([*(step["decision_summary"] for step in steps if step["action"] != "QUESTION_CHOSEN"), to])


def dangers_in_words(kinds: list[str] | tuple[str, ...]) -> str:
    return "; ".join(_DANGERS.get(kind, kind) for kind in kinds)


def _plural(count: int, one: str) -> str:
    return f"{count} {one}{'' if count == 1 else 's'}"


# ------------------------------------------------------------------ before the case is saved
def heard(models: list[str]) -> dict[str, Any]:
    says = f"The citizen spoke. I wrote down {_plural(len(models), 'voice message')}."
    return line(INTAKE, "VOICE_HEARD", says, model=", ".join(dict.fromkeys(models)), messages=len(models))


def photo_described(model: str, *, agreed: bool) -> dict[str, Any]:
    says = "I looked at the photo and said what it shows." + (" The citizen agreed with it." if agreed else "")
    return line(INTAKE, "PHOTO_DESCRIBED", says, model=model)


def question_chosen(question: str, model: str) -> dict[str, Any]:
    says = f"I asked one question of my own, because the answer helps the officer: \"{question}\""
    return line(INTAKE, "QUESTION_CHOSEN", says, model=model)


def danger_checked(danger: Danger, *, has_model: bool) -> dict[str, Any]:
    model = f"{RULES}, sarvam-prism" if has_model else RULES
    if danger:
        says = f"Careful: {dangers_in_words(danger.kinds)}. A person must look at this case."
    else:
        says = "I found no danger and no protected topic in the words."
    return line(SAFETY, "DANGER_CHECKED", says, model=model, sure=danger.sure, rule="SAFETY_FIRST", kinds=list(danger.kinds))


def type_suggested(category: dict[str, Any], *, model: str, sure: float, joke: bool) -> dict[str, Any]:
    says = f"I think this is \"{category['subcategory']}\" ({category['category_id']}). I am {sure:.0%} sure."
    if joke:
        says += " It may not be a real complaint. Only an officer decides that."
    return line(INTAKE, "TYPE_SUGGESTED", says, model=model, sure=sure, category_id=category["category_id"])


# ------------------------------------------------------------------ the steps of the pipeline
def similar_cases(refs: list[dict[str, Any]], *, model: str, private: bool) -> dict[str, Any]:
    if private:
        says, sure = "This case is private, so I did not compare it with other cases.", None
    elif not refs:
        says, sure = "I found no similar case from the past.", None
    else:
        best = max(refs, key=lambda ref: ref["similarity"])
        sure = min(1.0, max(0.0, float(best["similarity"])))
        says = (
            f"I found {_plural(len(refs), 'similar case')} from the past. The closest is {best['grievance_id']} "
            f"({sure:.0%} alike). They only help the officer, they decide nothing."
        )
    return line(
        MEMORY, "SIMILAR_CASES_FOUND", says, model=RULES if private else model, sure=sure,
        rule="SUPPORT_NOT_DECISION", cases=[ref["grievance_id"] for ref in refs],
    )


def duplicate_suggested(linked: list[dict[str, Any]], *, model: str) -> dict[str, Any]:
    ids = [case["grievance_id"] for case in linked]
    sure = max((float(case.get("similarity") or 0.0) for case in linked), default=0.0)
    says = (
        f"{', '.join(ids[:3])}{' and more' if len(ids) > 3 else ''}: probably the same problem at the same place. "
        "I linked them. Every report keeps its own number, and an officer confirms the link."
    )
    return line(
        MEMORY, "DUPLICATE_SUGGESTED", says, model=model, sure=min(1.0, max(0.0, sure)), rule="NO_SILENT_MERGE", cases=ids
    )


_WHY = {
    "MANDATORY_HUMAN_REVIEW": "This type or its words are protected. I stop all automatic work, an officer must decide.",
    "URGENT_REVIEW": "Somebody may need help right now. An officer must look at it first.",
    "INFORMATION_ANSWERED": "It is only a question, and the official list has the answer. I close it as answered. The citizen can object.",
    "LOW_CONFIDENCE_HOLD": "The intake is not sure enough for automatic work. An officer checks it first.",
    "DUPLICATE_CLUSTER_ALERT": "It may be the same problem as another report. An officer checks that before anybody is sent.",
    "AUTO_WORKFLOW_APPROVED": "Ordinary type, sure enough, and no similar open report. The department may start without waiting.",
}


def decided(rule: str, department: dict[str, Any], priority: str) -> str:
    """The words of the Policy Agent. The exact rule with its numbers stands next to them."""
    return f"{_WHY.get(rule, 'An officer must decide.')} Responsible: {department['department_name']}. Priority: {priority}."


def deadline(state: dict[str, Any], *, model: str) -> dict[str, Any]:
    alert, risk = str(state["sla_alert_status"]), float(state["sla_risk_score"])
    warned = alert in {"AT_RISK", "BREACHED", "ESCALATED"}
    says = (
        f"The official time limit is {_plural(int(state['sla_days']), 'day')}, until {chat_words.day(state['due_at'], 'en')}. "
        f"Risk of delay, from old cases of this type: {risk:.0%}."
        + (" I raise an early alert." if warned else "")
    )
    return line(
        DEADLINE, f"SLA_{alert}_ALERT" if warned else "DEADLINE_SET", says, model=model, sure=risk,
        rule=f"SLA_DAYS={state['sla_days']}", rationale=state["sla_rationale"],
    )


def work_order(order: dict[str, Any], department: dict[str, Any]) -> dict[str, Any]:
    status, name = order["dispatch_status"], department["department_name"]
    says = {
        "HELD_FOR_OFFICER": f"I prepared the work order for {name}. It waits until an officer starts the work.",
        "SIMULATED_SENT": f"I made the work order for {name}. Sending is simulated: no real department was contacted.",
    }.get(status, f"I am sending the work order to {name}.")
    return line(ACTION, f"WORK_ORDER_{status}", says, model=RULES, sure=1.0, rule="WORK_ORDER", work_order_id=str(order["work_order_id"]))


def citizen_told(messages: list[dict[str, Any]]) -> dict[str, Any]:
    held_back = any(m.get("status") == "WITHHELD_SAFETY_LOCK" for m in messages)
    says = "The citizen sees the case and every change in the app." + (
        " Nothing goes to the phone from outside, because other people may see it." if held_back else ""
    )
    return line(ACTION, "CITIZEN_TOLD", says, model=RULES, sure=1.0, rule="UPDATES_IN_THE_APP")


def update_call(ask: str, *, live: bool) -> dict[str, Any]:
    """``ask``: fixed, place, since, or nothing."""
    question = {
        "fixed": " and ask whether it is really fixed", "place": " and ask where exactly it is", "since": " and ask since when it is like this",
    }.get(ask, "")
    says = (
        f"I call the citizen with a computer voice, tell the news{question}." if live
        else f"I would call the citizen, tell the news{question}. Calls are simulated: nobody was called."
    )
    return line(CALLER, "UPDATE_CALL_STARTED" if live else "UPDATE_CALL_SIMULATED", says, model=RULES, rule="ONE_CALL_FOR_ONE_CHANGE")


# ------------------------------------------------------------------ later
def explanation_written(model: str, sure: float, rule: str, cases: list[str]) -> dict[str, Any]:
    says = "I wrote a short explanation and a first step for the officer, with help of the similar cases. A suggestion, not a fact."
    return line(EXPLAINER, "EXPLANATION_WRITTEN", says, model=model, sure=sure, rule=rule, retrieved_cases=cases)


def photos_compared(model: str) -> dict[str, Any]:
    says = "I compared the photos before and after the repair. A suggestion. The officer and the citizen decide."
    return line(EXPLAINER, "REPAIR_PHOTO_COMPARED", says, model=model, rule="CUSTOMER_CONFIRMATION_GATE")
