"""For everybody who does not want to take our word for it: change a copy of the log, or a copy of the rules, and look.

Nothing here writes. The log is read once and changed on its way to the check. The rules are asked again with what the
sealed log says about each case, by the same function that decided it.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable, Iterator
import re
from typing import Any

from app.agents.nodes.policy_gate import RULES_VERSION, evaluate_policy_gate, policy_rule
from app.config import Settings
from app.db import DatabaseRepository
from app.services.audit_service import code_for, find_break

SHOWN = 8  # So many lines of the log stand on the page.
_SEAL = 16  # So many signs of the newest code are enough to write down.


def _bare(code: str) -> str:
    return code.rpartition(":")[2]


def look(repo: DatabaseRepository, before: int | None = None) -> dict[str, Any]:
    """The real log: is it as it was written, its seal, and its newest lines or those before ``before``."""
    lines, newest, shown = 0, None, deque(maxlen=SHOWN)

    def reading() -> Iterator[dict[str, Any]]:
        nonlocal lines, newest
        for row in repo.audit_chain():
            lines, newest = lines + 1, row
            if before is None or row["id"] < before:
                shown.append(row)
            yield row

    chain = reading()
    broken = find_break(chain)
    broken_id = newest["id"] if broken else None
    for _ in chain:  # Count the lines after a broken one too.
        pass
    return {
        "lines": lines,
        "intact": broken is None,
        "broken_entry_id": broken_id,
        "seal": newest and {
            "code": _bare(newest["entry_hash"])[:_SEAL], "entry_id": newest["id"], "entry_number": lines,
            "created_at": newest["created_at"],
        },
        "newest_lines": [
            {key: row[key] for key in ("id", "grievance_id", "agent_or_user_name", "decision_summary", "created_at", "entry_hash")}
            for row in shown
        ],
        "rules_version": RULES_VERSION,
    }


def find_seal(repo: DatabaseRepository, code: str) -> dict[str, Any]:
    """Is the line with this noted code still in the log? A line that was changed, or taken out at the end, is not."""
    code = re.sub(r"\s", "", code).lower()
    found, since = None, 0

    def reading() -> Iterator[dict[str, Any]]:
        nonlocal found, since
        for row in repo.audit_chain():
            since += 1
            if _bare(row["entry_hash"])[:_SEAL] == code:
                found, since = row, 0
            yield row

    chain = reading()
    intact = find_break(chain) is None
    for _ in chain:
        pass
    if not found:
        return {"known": False}
    return {"known": True, "entry_id": found["id"], "created_at": found["created_at"], "lines_since": since, "intact": intact}


# ------------------------------------------------------------------ changing the log, on a copy
def _attacked(chain: Iterable[dict[str, Any]], entry_id: int, how: str, words: str) -> Iterator[dict[str, Any]]:
    for row in chain:
        if row["id"] == entry_id:
            if how == "remove":
                continue
            row = {**row, "decision_summary": words}
            if how == "words_and_code":
                row["entry_hash"] = code_for(row)
        yield row


def tamper(repo: DatabaseRepository, entry_id: int, how: str, words: str) -> dict[str, Any] | None:
    """What the check says after this change. None when there is no such line."""
    seal = repo.get_latest_audit_hash()
    now: dict[str, Any] = {}
    there = left = 0
    codes: deque[str] = deque(maxlen=1)

    def original() -> Iterator[dict[str, Any]]:
        nonlocal there
        for row in repo.audit_chain():
            there += row["id"] == entry_id
            yield row

    def reading() -> Iterator[dict[str, Any]]:
        nonlocal now, left
        for row in _attacked(original(), entry_id, how, words):
            now, left = row, left + 1
            codes.append(row["entry_hash"])
            yield row

    chain = reading()
    broken = find_break(chain)
    line = dict(now)
    for _ in chain:
        pass
    if not there:
        return None
    result = {"found": broken is not None, "seal_still_there": bool(codes) and codes[-1] == seal}
    if broken:
        result.update(
            entry_id=line["id"], why=broken["why"], after_it=left - broken["at"] - 1,
            code_in_the_log=line["entry_hash"], code_of_these_words=code_for(line),
        )
    return result


# ------------------------------------------------------------------ changing a rule, on a copy
def _decided(repo: DatabaseRepository) -> dict[str, dict[str, Any]]:
    """What the sealed log says about the decision on each case: the type, how sure the AI was, linked reports."""
    found: dict[str, dict[str, Any]] = {}
    linked: set[str] = set()
    for row in repo.audit_chain():
        gid, more = row["grievance_id"], row.get("metadata") or {}
        if row["action"] == "DUPLICATE_SUGGESTED":
            linked.add(gid)
        elif row["action"] == "TRIAGE_AND_ROUTE" and gid not in found:
            found[gid] = {"rule": row["policy_rule_applied"], "sure": float(row["confidence_score"] or 0), "linked": gid in linked}
        elif row["action"] == "CATEGORY_CORRECTED" and gid in found:
            found[gid].setdefault("first_type", more.get("from_category"))
    return found


def _ask(category: dict[str, Any], case: dict[str, Any], was: dict[str, Any], sure_from: float) -> dict[str, Any]:
    rule, _, text = was["rule"].partition("): ")
    held = rule.startswith("MANDATORY_HUMAN_REVIEW") and not (category["sensitive"] or category["identity_hiding"])
    return evaluate_policy_gate(
        category_row=category,
        confidence_score=was["sure"],
        confidence_threshold=sure_from,
        duplicate_cluster_size=2 if was["linked"] else 1,
        citizen_anonymous=False,
        safety_hold_reason=text if held else None,
        official_answer="yes" if rule.startswith("INFORMATION_ANSWERED") else None,
        urgent="now" in ((case.get("case_notes") or {}).get("danger") or []),
    )


def replay(repo: DatabaseRepository, settings: Settings, *, sure_from: float | None = None, person_first: str = "") -> dict[str, Any]:
    """Ask the rules again about every saved case: once as they are, and once with the change."""
    today = settings.auto_resolve_confidence_threshold
    types = {row["category_id"]: row for row in repo.get_categories()}
    decided = _decided(repo)
    same = protected = released = 0
    different, changed = [], []
    cases = [case for case in repo.list_grievances(limit=None) if case["grievance_id"] in decided]
    for case in cases:
        was = decided[case["grievance_id"]]
        category = types[was.get("first_type") or case["category_id"]]
        before = _ask(category, case, was, today)
        strict = {**category, "auto_resolution_allowed": False} if category["category_id"] == person_first else category
        after = _ask(strict, case, was, today if sure_from is None else sure_from)
        now, then = policy_rule(before["policy_gate_reason"]), policy_rule(after["policy_gate_reason"])
        row = {"grievance_id": case["grievance_id"], "problem": category["subcategory"], "sure": round(was["sure"] * 100)}
        if now == policy_rule(was["rule"]):
            same += 1
        else:
            different.append({**row, "before": policy_rule(was["rule"]), "after": now})
        if now == "MANDATORY_HUMAN_REVIEW":
            protected += 1
            released += not after["human_review_required"]
        if now != then:
            changed.append({**row, "before": now, "after": then, "status_before": before["status"], "status_after": after["status"]})
    return {
        "cases": len(cases), "same": same, "different": different, "changed": changed,
        "protected": protected, "protected_released": released, "sure_from_today": round(today * 100),
        "rules_version": RULES_VERSION,
    }
