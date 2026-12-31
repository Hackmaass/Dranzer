"""Extension 1: new rules and new questions while the system runs.

``activate`` takes four files, refuses them as a whole when one row is wrong, and otherwise makes them the active policy in
one step. Then every open case is looked at again: same case ID, same first date, same history. A case that a server stop
left out is found by the next check, because each case remembers the fingerprint of the rules that it was judged by.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import hashlib
import json
import logging
from pathlib import Path
import time
from typing import Any
import uuid

from app.config import Settings
from app.db import DatabaseRepository
from app.extensions import clock, policy_link, policy_rules, store
from app.extensions.escalation import FIRST, hides_words
from app.extensions.hooks import on
from app.extensions.policy import words
from app.extensions.policy_link import ACTIVE, NOW, SNAPSHOT
from app.extensions.policy_rules import ORIGINAL, Snapshot
from app.security import scrub_pii
from app.services import ai_log, chat_words
from app.services.audit_service import record_audit_event, record_audit_events
from app.services.event_bus import get_event_bus
from app.services.field_work import NOBODY
from app.services.geo_service import resolve_location_with_privacy
from app.services.local_names import department_name
from app.services.roles import EVERYTHING, Scope
from app.services.stages import FIXED_STATUSES, due_of
from app.services.webhook_service import ACTIVE as SENT
from app.services.webhook_service import HELD, REPLACED, dispatch_department_work_order

LOG, CASE, ANSWERS, PLAN = "policy_log", "policy_case", "policy_answers", "policy_plan"
ASKS = "policy_"  # ``case_notes.question`` of such a question: policy_landmark.
UPDATE_REVIEW = "POLICY_UPDATE_REVIEW"
FINISHED = FIXED_STATUSES | {"Closed"}
_AI_STARTED = "AUTO_WORKFLOW_APPROVED"
_SECONDS = 25  # The longest an activation looks at cases. The regular check does the others.
_ANSWER_LENGTH = 200
logger = logging.getLogger(__name__)


class PolicyError(ValueError):
    """The update is not possible. ``faults``: file, row and reason, without any words from the files."""

    def __init__(self, says: str, faults: list[dict[str, Any]] | None = None, code: int = 422) -> None:
        super().__init__(says)
        self.faults, self.code = faults or [], code


# ------------------------------------------------------------------ versions
def folder(cfg: Settings) -> Path:
    return Path(cfg.data_dir) / "policy_updates"


def supplied(cfg: Settings) -> list[str]:
    found = [path.name for path in folder(cfg).glob("V*") if path.is_dir() and policy_rules.VERSION.fullmatch(path.name)]
    return [ORIGINAL, *sorted(found, key=lambda name: int(name[1:]))]


def bad_masters(cfg: Settings) -> dict[str, list[str]]:
    """The faulty masters of the organisers, for each version, to show that nothing of them is taken over."""
    return {
        path.name.removeprefix("invalid_"): sorted(file.stem for file in path.glob("*.csv"))
        for path in folder(cfg).glob("invalid_V*")
    }


def supplied_files(cfg: Settings, version: str, bad_master: str | None = None) -> dict[str, bytes]:
    """The files of a supplied version. ``bad_master``: in this copy one faulty file takes the place of the master."""
    if version not in supplied(cfg):
        raise PolicyError("There is no such version.", code=404)
    files = {name: (folder(cfg) / version / name).read_bytes() for name in policy_rules.FILES}
    if bad_master:
        if bad_master not in bad_masters(cfg).get(version, []):
            raise PolicyError("There is no such faulty file.", code=404)
        files[policy_rules.CATEGORIES] = (folder(cfg) / f"invalid_{version}" / f"{bad_master}.csv").read_bytes()
    return files


def current(repo: DatabaseRepository) -> Snapshot:
    return policy_link.active(repo) or policy_link.original(repo)


def _write_log(repo: DatabaseRepository, who: str, version: str, result: str, **more: Any) -> dict[str, Any]:
    line = {"at": clock.now(repo).isoformat(), "by": who, "version": version, "result": result, "active": current(repo)["version"], **more}
    store.put_once(repo, LOG, uuid.uuid4().hex, line)
    return line


def log_of(repo: DatabaseRepository) -> list[dict[str, Any]]:
    return [row["data"] for row in store.find(repo, LOG)][::-1]


def _candidate(repo: DatabaseRepository, version: str, files: dict[str, bytes] | None) -> tuple[Snapshot | None, list[dict[str, Any]]]:
    """The checked snapshot, or its faults. ``files=None``: the original rules (V1). The preview and the update both start here."""
    first = policy_link.original(repo)
    snapshot, faults = (first, []) if files is None else policy_rules.read(version, files, first)
    if snapshot and files is not None and version == ORIGINAL:
        raise PolicyError("V1 is the name of the original rules. Give the update another version.")
    return snapshot, faults


def _refuse_other_content(repo: DatabaseRepository, version: str, digest: str) -> None:
    if any(row["data"]["version"] == version and row["key"] != digest for row in store.find(repo, SNAPSHOT)):
        raise PolicyError(f"{version} was used before with other content. Give the new files another version.", code=409)


def activate(
    repo: DatabaseRepository, cfg: Settings, version: str, files: dict[str, bytes] | None, *, who: str, plan: str | None = None
) -> dict[str, Any]:
    """Make this snapshot the active policy, all of it or nothing. ``files=None``: back to the original rules (V1).

    ``plan``: the fingerprint of the preview that was approved. When anything it was made from is different now, nothing changes."""
    first = policy_link.original(repo)
    snapshot, faults = _candidate(repo, version, files)
    if not snapshot:
        known = version if policy_rules.VERSION.fullmatch(version) else "unknown"
        _write_log(repo, who, known, "refused", faults=faults)
        raise PolicyError(f"Nothing was changed. {current(repo)['version']} stays active.", faults)
    digest, planned = snapshot["digest"], None
    with repo.transaction():
        # The first caller makes the record, everybody else waits for the lock on it.
        store.put_once(repo, ACTIVE, NOW, {"version": ORIGINAL, "digest": first["digest"], "since": clock.now(repo).isoformat()})
        before = store.change(repo, ACTIVE, NOW, lambda data: data)["data"]
        again = before["digest"] == digest
        if not again:
            _refuse_other_content(repo, version, digest)
            if plan:
                fresh = _forecast(repo, snapshot, _open_now(repo))
                if fresh["plan"] != plan:
                    raise PolicyError("The open complaints or the rules changed after this preview. Nothing was changed. Preview again.", code=409)
                planned = {row["grievance_id"]: _outcome(row) for row in fresh["rows"] if row["changes"]}
            store.put(repo, PLAN, NOW, {"version": version, "digest": digest, "planned": planned})
            if files is not None:
                store.put_once(repo, SNAPSHOT, digest, snapshot)
            repo.replace_policy(list(snapshot["departments"].values()), list(snapshot["categories"].values()))
            store.put(repo, ACTIVE, NOW, {"version": version, "digest": digest, "since": clock.now(repo).isoformat()})
        _write_log(repo, who, version, "repeated" if again else "activated", before=before["version"])
    looked = review_open_cases(repo, until=time.monotonic() + _SECONDS)
    if not again:
        get_event_bus().publish("policy_changed", {"version": version, "message": f"Policy {version} is active now."})
    return {
        "version": version, "before": before["version"], "result": "repeated" if again else "activated",
        "types": len(snapshot["categories"]), "departments": len(snapshot["departments"]),
        "local_rules": len(snapshot["rules"]), "questions": len(snapshot["fields"]), **looked,
        "reconciled": reconcile(repo),
    }


# ------------------------------------------------------------------ the preview: the same planner, and nothing is saved
def _open_now(repo: DatabaseRepository, scope: Scope = EVERYTHING) -> list[dict[str, Any]]:
    return [case for case in repo.list_grievances(scope=scope, limit=None) if case["status"] not in FINISHED]


def _outcome(row: dict[str, Any]) -> list[Any]:
    return [row["department"][1], row["due_at"][1]]


def _forecast(repo: DatabaseRepository, snapshot: Snapshot, cases: list[dict[str, Any]]) -> dict[str, Any]:
    """What ``_review`` would do to each of these cases at one moment. ``plan`` is the fingerprint of everything it read."""
    now, active, first = clock.now(repo), current(repo), policy_link.original(repo)
    known = {row["key"]: row["data"] for row in store.find(repo, CASE)}
    answers = {row["key"]: row["data"] for row in store.find(repo, ANSWERS)}
    rows, read = [], []
    for case in sorted(cases, key=lambda one: one["grievance_id"]):
        gid = case["grievance_id"]
        old = known.get(gid) or {"digest": first["digest"], "steps": []}
        said = answers.get(gid, {})
        read.append([gid, *(str(case.get(name)) for name in _PLANNED_FROM), old["digest"], old.get("rules_department"), said])
        rules = policy_rules.effective(snapshot, case["category_id"], case["broad_location_taluka"])
        row = {
            "grievance_id": gid, "category_id": case["category_id"], "status": case["status"], "filed_at": _filed_at(case).isoformat(),
            "department": [case["department_id"]] * 2, "due_at": [due_of(case).isoformat()] * 2, "sla_days": [int(case["sla_days"])] * 2,
            "private": hides_words(case), "changes": [], "asks": [], "newly_overdue": False, "kept_by_officer": False,
        }
        rows.append(row)
        if not rules:
            row["withdrawn"] = True  # The type is not in the new rules. The case goes on under the rules it had.
            continue
        if (old["digest"], old.get("category_id")) == (snapshot["digest"], case["category_id"]):
            continue
        before = policy_rules.effective(policy_link.by_digest(repo, old["digest"]), case["category_id"], case["broad_location_taluka"])
        changes = planned_changes(case, old, before, rules, snapshot["categories"][case["category_id"]], now)
        due_at = changes.get("due_at", due_of(case))
        row["department"][1], row["due_at"][1] = changes.get("department_id", case["department_id"]), due_at.isoformat()
        row["sla_days"][1] = changes.get("sla_days", int(case["sla_days"]))
        row["newly_overdue"] = due_of(case) > now >= due_at
        row["private"] = row["private"] or bool(rules["protected"])
        row["kept_by_officer"] = "department_id" not in changes and rules["department_id"] != case["department_id"]
        open_before = _open_questions(active, case["category_id"], said)
        row["asks"] = [
            {"field_id": name, "question": snapshot["fields"][name]["prompt"]}
            for name in _open_questions(snapshot, case["category_id"], said) if name not in open_before
        ]
        row["changes"] = [name for name, true in (
            ("moves", "department_id" in changes),
            ("shorter", due_at < due_of(case) and "due_at" in changes), ("longer", due_at > due_of(case) and "due_at" in changes),
            ("review", "status" in changes), ("protected", bool(changes.get("identity_hiding") or changes.get("sensitive"))),
            ("no_auto_close", "auto_resolution_allowed" in changes),
        ) if true]
    plan = hashlib.sha256(json.dumps([active["digest"], snapshot["digest"], read], sort_keys=True, default=str).encode()).hexdigest()
    return {"plan": plan, "as_of": now.isoformat(), "rows": rows}


def preview(
    repo: DatabaseRepository, version: str, files: dict[str, bytes] | None, *, scope: Scope = EVERYTHING, offset: int = 0, limit: int = 50
) -> dict[str, Any]:
    """What this update would do to the open complaints if it were approved now. Reads only: no log line, no message, no order."""
    snapshot, faults = _candidate(repo, version, files)
    active = current(repo)
    if not snapshot:
        raise PolicyError(f"These files would be refused. {active['version']} stays active.", faults)
    _refuse_other_content(repo, version, snapshot["digest"])
    seen = _forecast(repo, snapshot, _open_now(repo, scope))
    rows = seen["rows"]
    shown = [row for row in rows if row["changes"] or row["asks"]]
    shown.sort(key=lambda row: (not row["newly_overdue"], row["due_at"][1], row["grievance_id"]))
    counted = lambda name: sum(name in row["changes"] for row in rows)  # noqa: E731
    return {
        "active": active["version"], "version": version, "digest": snapshot["digest"], "same": snapshot["digest"] == active["digest"],
        "plan": seen["plan"], "as_of": seen["as_of"], "scope": "district" if scope.everything else "part",
        "checked": len(rows), "affected": len(shown),
        "counts": {
            "moves": counted("moves"), "shorter": counted("shorter"), "longer": counted("longer"),
            "newly_overdue": sum(row["newly_overdue"] for row in rows), "new_questions": sum(bool(row["asks"]) for row in rows),
            "review": counted("review"), "protected": counted("protected"),
            "kept_by_officer": sum(row["kept_by_officer"] for row in rows), "withdrawn": sum(bool(row.get("withdrawn")) for row in rows),
        },
        "offset": offset, "rows": shown[offset:offset + limit],
        "departments": {key: item["department_name"] for key, item in {**active["departments"], **snapshot["departments"]}.items()},
    }


def reconcile(repo: DatabaseRepository) -> dict[str, Any] | None:
    """The approved preview against what happened, also when the regular check did the last cases. None: nobody approved a preview."""
    row = store.get(repo, PLAN, NOW)
    if not row or row["data"]["planned"] is None:
        return None
    data, count = row["data"], {"applied": 0, "pending": 0, "changed_since": 0}
    known = {line["key"]: line["data"] for line in store.find(repo, CASE)}
    for gid, outcome in data["planned"].items():
        seen = known.get(gid) or {}
        step = next((s for s in reversed(seen.get("steps", [])) if s["version"] == data["version"]), None)
        if seen.get("digest") == data["digest"]:
            count["applied" if step and [step["department"][1], step["due_at"][1]] == outcome else "changed_since"] += 1
        else:
            case = repo.get_grievance(gid)
            count["changed_since" if not case or case["status"] in FINISHED else "pending"] += 1
    return {"version": data["version"], "planned": len(data["planned"]), **count}


# ------------------------------------------------------------------ the open cases
def review_open_cases(repo: DatabaseRepository, *, until: float | None = None) -> dict[str, Any]:
    """Look again at every open case that was judged by older rules. A finished case keeps its history as it is."""
    snapshot = policy_link.active(repo)
    if not snapshot:
        return {"cases_checked": 0, "cases_changed": [], "cases_waiting": 0}
    known = {row["key"]: row["data"] for row in store.find(repo, CASE)}
    left = [
        case for case in repo.list_open_grievances(set(FINISHED))
        if (seen := known.get(case["grievance_id"])) is None
        or (seen["digest"], seen["category_id"]) != (snapshot["digest"], case["category_id"])
    ]
    checked, changed = 0, []
    for case in left:
        if until and time.monotonic() > until:
            break
        try:
            if _review(repo, case["grievance_id"], snapshot):
                changed.append(case["grievance_id"])
        except Exception as exc:  # One broken case never keeps the others on old rules. The next check tries it again.
            logger.error("A case could not be checked against the new policy (%s)", type(exc).__name__)
            continue
        checked += 1
    return {"cases_checked": checked, "cases_changed": changed, "cases_waiting": len(left) - checked}


def look_again(repo: DatabaseRepository, case: dict[str, Any]) -> None:
    snapshot = policy_link.active(repo)
    if snapshot:
        _review(repo, case["grievance_id"], snapshot)


def _review(repo: DatabaseRepository, gid: str, snapshot: Snapshot) -> bool:
    """One case under the active rules, saved together with its log. True: something about the case is different now."""
    with repo.transaction():
        case = repo.get_grievance(gid)
        if not case or case["status"] in FINISHED:
            return False
        row = store.get(repo, CASE, gid)
        old = row["data"] if row else {"digest": policy_link.original(repo)["digest"], "steps": []}
        rules = policy_rules.effective(snapshot, case["category_id"], case["broad_location_taluka"])
        if not rules:  # The type was taken back. The case goes on under the rules it had.
            store.put(repo, CASE, gid, {**old, "digest": snapshot["digest"], "category_id": case["category_id"]}, grievance_id=gid)
            return False
        same_rules = row and (old["digest"], old["category_id"]) == (snapshot["digest"], case["category_id"])
        changes = {} if same_rules else _changes(repo, case, old, rules, snapshot)
        facts = {}
        if changes:
            due_at = changes.get("due_at", due_of(case))
            facts = {
                "at": clock.now(repo).isoformat(), "version": snapshot["version"],
                "department": [case["department_id"], changes.get("department_id", case["department_id"])],
                "due_at": [due_of(case).isoformat(), due_at.isoformat()],
                "sla_days": [int(case["sla_days"]), changes.get("sla_days", int(case["sla_days"]))],
                "review_added": "status" in changes,
                "protected": bool(changes.get("identity_hiding") or changes.get("sensitive")),
            }
            store.put_once(repo, FIRST, gid, {"due_at": due_of(case).isoformat()}, grievance_id=gid)
            updated = repo.update_grievance(
                gid, changes, only_if={"status": case["status"], "department_id": case["department_id"], "category_id": case["category_id"]}
            )
            if not updated:
                raise RuntimeError("The case changed at the same moment.")
            _move_order(repo, case, updated)
            _tell(repo, case, updated, facts)
            case = updated
        store.put(repo, CASE, gid, {
            "digest": snapshot["digest"], "version": snapshot["version"], "category_id": case["category_id"],
            "rules_department": rules["department_id"], "review": rules["review"], "steps": [*old["steps"], *([facts] if facts else [])],
        }, grievance_id=gid)
        _ask_next(repo, case, snapshot)
    return bool(changes)


def _changes(
    repo: DatabaseRepository, case: dict[str, Any], old: dict[str, Any], rules: dict[str, Any], snapshot: Snapshot
) -> dict[str, Any]:
    before = policy_rules.effective(policy_link.by_digest(repo, old["digest"]), case["category_id"], case["broad_location_taluka"])
    return planned_changes(case, old, before, rules, snapshot["categories"][case["category_id"]], clock.now(repo))


# Every field of a case that the planner reads. The deadline check changes ``sla_alert_status`` by itself, so it is left out.
_PLANNED_FROM = (
    "category_id", "department_id", "broad_location_taluka", "status", "policy_gate_reason", "due_at", "sla_days", "sensitive",
    "identity_hiding", "auto_resolution_allowed", "dispute_count",
)


def _filed_at(case: dict[str, Any]) -> datetime:
    return case["created_at"] if isinstance(case["created_at"], datetime) else datetime.fromisoformat(case["created_at"])


def planned_changes(
    case: dict[str, Any], old: dict[str, Any], before: dict[str, Any] | None, rules: dict[str, Any], kind: dict[str, Any], now: datetime
) -> dict[str, Any]:
    """What the new rules change about one case. No database: the preview and the update both use it, so they agree.

    ``old``: what the last update wrote down about the case. ``before``: the rules it was judged by. ``kind``: the type in the new rules."""
    changes: dict[str, Any] = {}
    # A person who moved the case knew more than a table: that decision stays, and the deadline still follows the rules.
    was = old.get("rules_department") if old.get("category_id") == case["category_id"] else None
    if not was:
        was = before["department_id"] if before else case["department_id"]
    if case["department_id"] == was != rules["department_id"]:
        changes.update(department_id=rules["department_id"], assigned_officer=rules["assignee"], **NOBODY)
    due_at = policy_rules.due(_filed_at(case), rules["sla_days"])
    if abs(due_at - due_of(case)) > timedelta(minutes=5):  # The two times were taken a moment apart when it was filed.
        changes.update(sla_days=rules["sla_days"], due_at=due_at)
        if due_at > max(due_of(case), now) and case["sla_alert_status"] != "NONE" and not case.get("dispute_count"):
            changes["sla_alert_status"] = "NONE"  # There is more time now. The next check looks at it fresh.
    # Protection only ever grows. A later update that is less strict never uncovers a person.
    for name in ("sensitive", "identity_hiding"):
        if kind.get(name) and not case[name]:
            changes[name] = True
    if not kind.get("auto_resolution_allowed") and case["auto_resolution_allowed"]:
        changes["auto_resolution_allowed"] = False
    if changes.get("identity_hiding") or changes.get("sensitive"):
        place = resolve_location_with_privacy(
            taluka=case["broad_location_taluka"], locality=case["broad_location_locality"], geo_lat=case.get("geo_lat"),
            geo_lng=case.get("geo_lng"), hide_identity=True,
        )
        changes.update(geo_lat=place.geo_lat, geo_lng=place.geo_lng, location_precision="TALUKA_CENTROID")
        if changes.get("sensitive"):
            changes["duplicate_group_id"] = None  # A private case never stays in a group that other officers review.
    # Only work that the AI started alone goes back to a person. What an officer has decided stays decided.
    if rules["review"] and case["status"] in ("In Progress", "Submitted") and str(case["policy_gate_reason"]).startswith(_AI_STARTED):
        changes.update(status="In Review", policy_gate_reason=(
            f"{UPDATE_REVIEW} ({case['category_id']}): Policy {rules['version']} asks an officer to look at this case."))
    return changes


def _move_order(repo: DatabaseRepository, before: dict[str, Any], case: dict[str, Any]) -> None:
    """The open work order goes to the new department. There is never more than one that counts."""
    moved = before["department_id"] != case["department_id"]
    if not moved and before["status"] == case["status"]:
        return
    open_orders = [order for order in repo.list_work_orders(case["grievance_id"]) if order["dispatch_status"] in SENT | {HELD}]
    for order in open_orders:
        repo.update_work_order_status(str(order["work_order_id"]), REPLACED, only_from=order["dispatch_status"])
    department = repo.get_department(case["department_id"])
    if open_orders and department:
        dispatch_department_work_order(
            repo, grievance_id=case["grievance_id"], department=department, category_id=case["category_id"],
            priority=case["priority"], taluka=case["broad_location_taluka"], locality=case["broad_location_locality"],
            policy_gate_reason=case["policy_gate_reason"], sla_alert_status=case["sla_alert_status"],
            ask=open_orders[0]["webhook_payload"].get("ask"),
            hold_for_officer=case["status"] != "In Progress" or all(order["dispatch_status"] == HELD for order in open_orders),
            settings=repo.settings,
        )


def _tell(repo: DatabaseRepository, before: dict[str, Any], case: dict[str, Any], facts: dict[str, Any]) -> None:
    gid, version = case["grievance_id"], facts["version"]
    department = repo.get_department(case["department_id"]) or {}
    says = [f"Policy {version} is active, so I looked at this open case again."]
    if facts["department"][0] != facts["department"][1]:
        says.append(f"It moves from {facts['department'][0]} to {department.get('department_name')} ({case['department_id']}).")
    if facts["due_at"][0] != facts["due_at"][1]:
        says.append(f"The deadline is {facts['sla_days'][1]} days after the first day of the complaint: {due_of(case).date().isoformat()}.")
    if facts["protected"]:
        says.append("The new rules protect this type, so the identity and the exact place are hidden.")
    if facts["review_added"]:
        says.append("An officer has to look at it first.")
    record_audit_events(repo, gid, [ai_log.line(
        ai_log.POLICY, "POLICY_UPDATED_CASE", " ".join(says), model=ai_log.RULES, rule=f"POLICY_{version}",
        old_department=facts["department"][0], new_department=facts["department"][1],
        old_due_at=facts["due_at"][0], new_due_at=facts["due_at"][1],
    )])
    language = words.language_of(case.get("original_language"))
    if case.get("vault_id") and facts["due_at"][0] != facts["due_at"][1] and not hides_words(case):
        repo.create_notification(
            grievance_id=gid, channel="PUSH", recipient_masked="in the app", status="IN_APP",
            dedupe_key=f"policy:{gid}:{version}:{facts['due_at'][1]}",
            message_body=words.CHANGED[language].format(
                ref=gid, department=department_name(department, language), due=chat_words.day(due_of(case), language)),
        )
    repo.after_commit(lambda: get_event_bus().publish_grievance_event("grievance_updated", case, f"{gid} follows policy {version} now."))


# ------------------------------------------------------------------ the questions
def answers_of(repo: DatabaseRepository, gid: str) -> dict[str, Any]:
    row = store.get(repo, ANSWERS, gid)
    return row["data"] if row else {}


def needed(repo: DatabaseRepository, case: dict[str, Any], snapshot: Snapshot) -> dict[str, str]:
    return _missing(snapshot, case["category_id"], answers_of(repo, case["grievance_id"]))


def _missing(snapshot: Snapshot, category_id: str, answers: dict[str, Any]) -> dict[str, str]:
    return policy_rules.still_needed(snapshot, category_id, {name: said["value"] for name, said in answers.items() if "value" in said})


def _open_questions(snapshot: Snapshot, category_id: str, answers: dict[str, Any]) -> list[str]:
    """A person who said "I do not know" is not asked the same thing again."""
    return [name for name in _missing(snapshot, category_id, answers) if not answers.get(name, {}).get("unknown")]


def _to_ask(repo: DatabaseRepository, case: dict[str, Any], snapshot: Snapshot) -> list[str]:
    return _open_questions(snapshot, case["category_id"], answers_of(repo, case["grievance_id"]))


def _ask_next(repo: DatabaseRepository, case: dict[str, Any], snapshot: Snapshot) -> None:
    """Put the next open question on the case. The chat of the citizen shows it at the next look."""
    from app.extensions import silence

    notes, open_ones = dict(case.get("case_notes") or {}), _to_ask(repo, case, snapshot)
    now = str(notes.get("question") or "")
    if now and not now.startswith(ASKS):
        return  # An officer asked something. That comes first; this one follows after the answer.
    new = f"{ASKS}{open_ones[0]}" if open_ones else ""
    if new != now:
        notes.pop("question", None)
        repo.update_grievance(case["grievance_id"], {"case_notes": {**notes, **({"question": new} if new else {})}})
    if new:
        silence.start_waiting(
            repo, target_id=case["grievance_id"], question="missing_detail", grievance_id=case["grievance_id"],
            language=case.get("original_language") or "en", urgent=case["priority"] == "CRITICAL", protected=hides_words(case),
            prompt=words.question(open_ones[0], snapshot["fields"][open_ones[0]], words.language_of(case.get("original_language"))),
        )
    elif now:
        silence.mark_answered(repo, case["grievance_id"], question="missing_detail")


def ask_next(repo: DatabaseRepository, gid: str) -> None:
    snapshot = policy_link.active(repo)
    case = repo.get_grievance(gid) if snapshot else None
    if case and case["status"] not in FINISHED:
        with repo.transaction():
            _ask_next(repo, case, snapshot)


def open_question(repo: DatabaseRepository, case: dict[str, Any], language: str) -> dict[str, Any] | None:
    """The question that this citizen should answer now, with the buttons for it."""
    name = str((case.get("case_notes") or {}).get("question") or "")
    snapshot = policy_link.active(repo) if name.startswith(ASKS) else None
    field = snapshot["fields"].get(name.removeprefix(ASKS)) if snapshot else None
    if not field:
        return None
    return shown_field(name.removeprefix(ASKS), field, language)


def shown_field(name: str, field: dict[str, Any], language: str) -> dict[str, Any]:
    return {
        "field_id": name, "question": words.question(name, field, language), "type": field["type"],
        "constraint": field["constraint"], "choices": words.choices(field, language),
    }


def _kept(field: dict[str, Any], value: Any) -> Any:
    return scrub_pii(" ".join(value.split()))[:_ANSWER_LENGTH] if isinstance(value, str) and field["type"] == "text" else value


def keep_answers(repo: DatabaseRepository, case: dict[str, Any], details: dict[str, Any] | None) -> None:
    """Answers that came with a new complaint. A wrong one is left out and asked later: it never stops the complaint."""
    snapshot = policy_link.active(repo) if details else None
    if not snapshot:
        return
    good = {
        name: {"value": _kept(field, details[name]), "at": clock.now(repo).isoformat()}
        for name, field in snapshot["fields"].items() if name in details and not policy_rules.wrong(field, details[name])
    }
    if good:
        store.put(repo, ANSWERS, case["grievance_id"], good, grievance_id=case["grievance_id"])


def answer(repo: DatabaseRepository, gid: str, given: dict[str, Any], *, who: str, actor: str = "CITIZEN") -> dict[str, str]:
    """Save the answers that fit and return the reason for each other one. ``None`` means: the person does not know."""
    snapshot = policy_link.active(repo)
    if not snapshot:
        raise PolicyError("There is nothing to answer.", code=409)
    refused: dict[str, str] = {}
    with repo.transaction():
        case = repo.get_grievance(gid)
        if not case or case["status"] in FINISHED:
            raise PolicyError("This case is finished.", code=409)
        asked = snapshot["categories"].get(case["category_id"], {}).get("required_fields") or []
        said, told = answers_of(repo, gid), []
        for name, value in given.items():
            if name not in asked:
                refused[name[:40]] = "This is not asked for this case."
                continue
            field = snapshot["fields"][name]
            if value is not None and (why := policy_rules.wrong(field, value)):
                refused[name] = why
                continue
            value = _kept(field, value)
            said[name] = {"at": clock.now(repo).isoformat(), **({"unknown": True} if value is None else {"value": value})}
            told.append((name, value))
        if told:
            store.put(repo, ANSWERS, gid, said, grievance_id=gid)
            hidden, notes = hides_words(case), dict(case.get("case_notes") or {})
            lines = [
                {"question": snapshot["fields"][name]["prompt"],
                 "answer": "The citizen does not know." if value is None else "Told. It is kept private." if hidden else _plain(value)}
                for name, value in told
            ]
            notes["asked"] = [*notes.get("asked", []), *lines]
            case = repo.update_grievance(gid, {"case_notes": notes}) or case
            for line in lines:
                record_audit_event(
                    repo, grievance_id=gid, actor=actor, agent_or_user_name=who, action="POLICY_DETAIL_TOLD",
                    policy_rule_applied=f"POLICY_{snapshot['version']}", decision_summary=f"{line['question']} {line['answer']}",
                )
            _ask_next(repo, case, snapshot)
    if told:
        get_event_bus().publish_grievance_event("grievance_updated", case, f"The citizen answered about {gid}.")
    return refused


def _plain(value: Any) -> str:
    return {True: "Yes", False: "No"}[value] if isinstance(value, bool) else str(value)


def answer_in_words(repo: DatabaseRepository, case: dict[str, Any], text: str, *, who: str, language: str) -> str | None:
    """The chat: what the person typed, said or tapped. Returns how to ask again, or None when it was saved."""
    question = open_question(repo, case, language)
    if not question:
        return None
    field = {"type": question["type"], "constraint": question["constraint"]}
    value = words.value_of(field, text) if text else None
    return words.again(field, language) if answer(repo, case["grievance_id"], {question["field_id"]: value}, who=who) else None


# ------------------------------------------------------------------ when something happens
@on("case_filed")
def _filed(repo: DatabaseRepository, cfg: Settings, case: dict[str, Any]) -> None:
    look_again(repo, case)


@on("disputed")
def _reopened(repo: DatabaseRepository, cfg: Settings, case: dict[str, Any]) -> None:
    look_again(repo, case)  # It was finished when the rules changed.


@on("sweep")
def _sweep(repo: DatabaseRepository, cfg: Settings, now: datetime) -> None:
    review_open_cases(repo)
