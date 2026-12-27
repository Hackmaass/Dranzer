"""A case in a few short answers for the officer: what, where, since when, who, danger, what is missing, first step.

The fixed rules always give all of them. For an ordinary case Gemini then says "what" and "first step" in plain words, and
fills in what only the citizen's sentence tells. The place, the danger and the missing things never come from a model.
"""

from __future__ import annotations

import re
from typing import Any

from app.security import scrub_pii
from app.services import ai_log, chat_words
from app.services.chat_rules import time_in
from app.services.geo_service import NO_PLACE_NEEDED, PLACE_NOT_TOLD, PLACE_ON_MAP
from app.services.holds import is_private, waits_for_supervisor
from app.services.priority_service import explain_priority
from app.services.stages import due_of

NOT_TOLD = "Not told"
NAMES = {"place": "the exact place", "since": "since when"}
WIRE = "Exposed wire / electrical hazard"  # The one protected type where a thing is dangerous, not a person.


def where(case: dict[str, Any]) -> str:
    place, taluka = str(case["broad_location_locality"]), str(case["broad_location_taluka"])
    if place == NO_PLACE_NEEDED:
        return f"{taluka} taluka. Only a question, so no exact place is needed."
    if place in (PLACE_NOT_TOLD, PLACE_ON_MAP):
        return f"{taluka} taluka. {'The exact place is on the map.' if place == PLACE_ON_MAP else 'The exact place was not told.'}"
    return f"{place}, {taluka}"


def _affected(category: dict[str, Any], text: str) -> str:
    factors = {f["name"]: f for f in explain_priority(category=category, text=text)["factors"]}
    people, groups = factors["people_affected"], factors["vulnerable_people"]
    known = [f["reason"] for f in (people, groups) if f["value"] or f["points"]]
    return " ".join(known) or NOT_TOLD


def _first_step(case: dict[str, Any], category: dict[str, Any], missing: list[str]) -> str:
    reason, status = str(case["policy_gate_reason"]), case["status"]
    if status in {"Closed", "Resolved", "Auto-Resolved"}:
        return "Nothing to do now. If the citizen says that it is not solved, the case opens again."
    if status == "Disputed":
        return "The citizen says that it is not fixed. Check on site what is still wrong."
    if waits_for_supervisor(case):
        return "The words speak of a bribe. Read it yourself, and decide who may look into it."
    if is_private(case) and category["subcategory"] == WIRE:
        return "Phone the electricity department now, so that the power there is switched off. Then start the work."
    if is_private(case):
        return "Read it yourself and decide who helps. Contact the person only in a safe way. Do not forward it."
    if reason.startswith("URGENT_REVIEW") or (case.get("case_notes") or {}).get("danger"):
        return "Find out at once whether somebody is in danger, and send help."
    if NAMES["place"] in missing:
        return "Ask the citizen for the exact place. Then start the work."
    if reason.startswith("DUPLICATE_CLUSTER_ALERT"):
        return "Compare it with the linked report. If it is the same problem, one work order is enough."
    if status in {"In Progress", "Escalated"}:
        return "The department goes to the place, repairs it and reports back with a note and a photo."
    return "Check the type and the department. If both are right, start the work."


def by_rules(case: dict[str, Any], category: dict[str, Any]) -> dict[str, Any]:
    """``case`` is a saved case, or the state of the pipeline just before it is saved."""
    notes = case.get("case_notes") or {}
    question = case["broad_location_locality"] == NO_PLACE_NEEDED
    since = notes.get("since") or time_in(str(case["raw_complaint_text"])) or NOT_TOLD
    kinds = notes.get("danger") or []
    lacks = {
        "place": "place" in notes.get("missing", []) or case["broad_location_locality"] == PLACE_NOT_TOLD,
        "since": since == NOT_TOLD and not question and not is_private(case),
    }
    missing = [NAMES[name] for name, is_missing in lacks.items() if is_missing]
    if category["subcategory"] == WIRE:
        kinds = ["electric"]
    danger = f"{ai_log.dangers_in_words(kinds)} (not checked)" if kinds else "Protected topic" if is_private(case) else "None found"
    return {
        "what": f"A question about: {category['subcategory']}" if question else str(category["subcategory"]),
        "where": where(case),
        "since": since,
        "affected": _affected(category, f"{case['raw_complaint_text']}\n{case['english_complaint_text']}"),
        "danger": danger[0].upper() + danger[1:],
        "missing": missing,
        "first_step": _first_step(case, category, missing),
        "by": ai_log.RULES,
    }


def of(case: dict[str, Any], category: dict[str, Any] | None) -> dict[str, Any]:
    """The explanation of a saved case. The first step follows the status, because it changes while the case lives."""
    saved = (case.get("case_notes") or {}).get("brief")
    now = by_rules(case, category or {"subcategory": case["category_id"], "default_priority": "MEDIUM", "sla_days": 7,
                                      "sensitive": case["sensitive"], "identity_hiding": case["identity_hiding"]})
    if not saved:
        return now
    # What the model advised for this case stays true while somebody works on it. The rules' advice depends on the status.
    keeps = saved["by"] != ai_log.RULES and case["status"] in {"In Progress", "In Review", "Submitted", "Escalated"}
    return {**saved, "where": now["where"], **({} if keeps else {"first_step": now["first_step"]})}


_PRACTICE = re.compile(r"\b(?:mock|demo|sample|queue|backend)\b", re.IGNORECASE)
_A_PLACE = re.compile(r"(?:near|at|in|on|opposite|behind|beside|outside)\b", re.IGNORECASE)


def read_lines(text: str) -> dict[str, str]:
    """The model's four lines, each one checked. Empty when the form is broken, a number or name slipped in, or the first
    step only repeats the practice data ("added to the mock work queue")."""
    lines: dict[str, str] = {}
    for name, value in re.findall(r"^\W*(WHAT|SINCE|AFFECTED|FIRST STEP)\W*?:[ \t]*(.*)$", text, re.MULTILINE):
        value = " ".join(value.strip(" *\"“”").split())
        if value.strip(" -–."):
            lines.setdefault(name.lower().replace(" ", "_"), value)
    if _PRACTICE.search(lines.get("first_step", "")):
        return {}
    if _A_PLACE.match(lines.get("affected", "")):
        del lines["affected"]  # "Near the old school" does not say who is affected.
    good = {name: value for name, value in lines.items() if len(value) <= 220 and scrub_pii(value) == value}
    return good if {"what", "first_step"} <= good.keys() else {}


def with_ai(brief: dict[str, Any], lines: dict[str, str], model: str) -> dict[str, Any]:
    """The model's words, but only where the rules know nothing better."""
    unknown = {name: lines[name] for name in ("since", "affected") if name in lines and brief[name] == NOT_TOLD}
    missing = [name for name in brief["missing"] if not (name == NAMES["since"] and "since" in unknown)]
    return {**brief, **unknown, "what": lines["what"], "first_step": lines["first_step"], "missing": missing, "by": model}


def due_day(case: dict[str, Any], language: str = "en") -> str:
    return chat_words.day(due_of(case), language)
