"""Extension 3: one complaint, several departments. Linked tasks under one case, and an end to hand-off loops.

All tasks of a case stand in one record ``task_plan``, so one change sees all of them. Fixed rules propose a plan from the
words of the complaint; it does nothing until an officer confirms it.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import datetime, timedelta
import re
from typing import Any

from app.config import Settings
from app.db import DatabaseRepository
from app.extensions import clock, escalation, policy_link, store
from app.extensions.hooks import on
from app.services.audit_service import record_audit_event
from app.services.event_bus import get_event_bus

PLAN = "task_plan"
WAITING, READY, WORKING, DONE, STOPPED = "waiting", "ready", "working", "done", "stopped"
MOST_TASKS = 20

# name: (what to do, the type of complaint that names the department and the days, what it waits for)
TEMPLATES: dict[str, dict[str, tuple[str, str, tuple[str, ...]]]] = {
    "burst_pipe": {
        "pipe": ("Repair the pipe", "C003", ()),
        "road": ("Repair the road", "C001", ("pipe",)),
        "light": ("Check and repair the streetlight", "C009", ()),
    },
    "road": {
        "pipe_check": ("Check that no pipe leaks under the road", "C003", ()),
        "road": ("Repair the road", "C001", ("pipe_check",)),
    },
    "streetlight": {
        "light": ("Check the power and repair the streetlight", "C009", ()),
        "footpath": ("Close the ground around the pole", "C002", ("light",)),
    },
}
_SAYS = {
    "pipe": re.compile(r"\bpipe(?:line|s)?\b|\bburst\b|पाईप|पाइप|जलवाहिनी|गळती|रिसाव", re.I),
    "road": re.compile(r"\broads?\b|\bpotholes?\b|रस्त|खड्ड|सड़क|सडक|गड्ढ", re.I),
    "light": re.compile(r"\bstreet ?lights?\b|\blamp ?posts?\b|पथदिव|स्ट्रीट ?ला[इई]ट|दिव्याचा खांब", re.I),
}


class TaskError(ValueError):
    """The change would break a rule. The message is safe to show. ``code``: 422 for a wrong plan, else 409."""

    def __init__(self, message: str, code: int = 409) -> None:
        super().__init__(message)
        self.code = code


# ------------------------------------------------------------------ reading
def plan_of(repo: DatabaseRepository, grievance_id: str) -> dict[str, Any] | None:
    row = store.get(repo, PLAN, grievance_id)
    return row["data"] if row else None


def tasks_of(repo: DatabaseRepository, grievance_id: str) -> list[dict[str, Any]]:
    """Only confirmed tasks. A proposal binds nobody."""
    plan = plan_of(repo, grievance_id)
    return plan["tasks"] if plan and plan["state"] == "confirmed" else []


def is_open(task: dict[str, Any]) -> bool:
    return bool(task["required"] and task["status"] != DONE)


def open_tasks(repo: DatabaseRepository, grievance_id: str) -> list[dict[str, Any]]:
    """The required tasks that are not done. While there is one, nobody may report the case as resolved."""
    return [task for task in tasks_of(repo, grievance_id) if is_open(task)]


def refusal(repo: DatabaseRepository, grievance_id: str) -> str | None:
    """Why the case cannot be resolved yet, or None."""
    still = open_tasks(repo, grievance_id)
    if not still:
        return None
    names = ", ".join(_department(repo, task["department_id"]) for task in still)
    return f"{len(still)} required task{'' if len(still) == 1 else 's'} of this case still open ({names}). Finish them first."


def outlook(tasks: list[dict[str, Any]], now: datetime, case_due: datetime) -> dict[str, Any] | None:
    """When all of it can be finished, and which task decides that (the critical path).

    Every open task gets the days that it was planned with, from the moment it can really start. ``spare_hours``: so much
    later a task can end before the whole case ends later. None: nothing is open."""
    def at(value: str) -> datetime:
        return datetime.fromisoformat(value)

    plan = {task["task_id"]: task for task in tasks if task["required"]}
    if not any(is_open(task) for task in plan.values()):
        return None
    starts, ends, before = {}, {}, {}
    while len(ends) < len(plan):  # ``check_order`` has refused every circle.
        for name, task in plan.items():
            waits = [other for other in task["waits_for"] if other in plan]
            if name in ends or any(other not in ends for other in waits):
                continue
            days = at(task["due_at"]) - max([at(task["created_at"]), *(at(plan[other]["due_at"]) for other in waits)])
            if task["status"] == DONE:
                starts[name], ends[name] = now, at(task["done_at"])
                continue
            before[name] = max(waits, key=lambda other: ends[other], default=None)
            since = task["started_at"] or task.get("ready_at")
            starts[name] = max([now, *(ends[other] for other in waits)]) if task["status"] == WAITING or not since else at(since)
            ends[name] = max(now, starts[name] + days)
    last = max((name for name in plan if is_open(plan[name])), key=lambda name: ends[name])
    path, step = [], last
    while step and is_open(plan[step]):
        path.append(step)
        step = before.get(step)
    path.reverse()
    latest = dict.fromkeys(plan, ends[last])
    for name in sorted(plan, key=lambda one: ends[one], reverse=True):
        for other in plan[name]["waits_for"]:
            if other in latest and is_open(plan[name]):
                latest[other] = min(latest[other], latest[name] - (ends[name] - starts[name]))
    late = ends[last] - case_due
    return {
        "expected_at": ends[last].isoformat(), "case_due_at": case_due.isoformat(),
        "late_hours": max(0, round(late.total_seconds() / 3600)), "path": path, "holds_up": path[0],
        "spare_hours": {name: max(0, round((latest[name] - ends[name]).total_seconds() / 3600)) for name in plan if is_open(plan[name])},
    }


def _department(repo: DatabaseRepository, department_id: str) -> str:
    return (repo.get_department(department_id) or {}).get("department_name", department_id)


# ------------------------------------------------------------------ making a plan
def check_order(tasks: list[dict[str, Any]], earlier: Iterable[str] = ()) -> None:
    """Refuse unknown tasks, two with one name, and circles."""
    names = [task["task_id"] for task in tasks]
    known = {*names, *earlier}
    if len(names) + len(set(earlier)) != len(known):
        raise TaskError("Two tasks have the same name.", 422)
    for task in tasks:
        unknown = [name for name in task["waits_for"] if name not in known]
        if unknown:
            raise TaskError(f"Task {task['task_id']} waits for a task that does not exist: {', '.join(unknown)}.", 422)
    left, free = {task["task_id"]: set(task["waits_for"]) - set(earlier) for task in tasks}, True
    while left and free:
        free = [name for name, waits in left.items() if not waits & set(left)]
        for name in free:
            del left[name]
    if left:
        raise TaskError(f"These tasks wait for each other in a circle: {', '.join(sorted(left))}.", 422)


def from_template(name: str, only: set[str] | None = None) -> list[dict[str, Any]]:
    return [
        {"task_id": task_id, "title": title, "category_id": category_id, "waits_for": [w for w in waits if not only or w in only]}
        for task_id, (title, category_id, waits) in TEMPLATES[name].items() if not only or task_id in only
    ]


def propose(text: str) -> list[dict[str, Any]]:
    """Fixed words only. One kind of damage needs no plan."""
    kinds = {kind for kind, words in _SAYS.items() if words.search(text)}
    return from_template("burst_pipe", kinds) if len(kinds) > 1 else []


def _built(
    repo: DatabaseRepository, wanted: list[dict[str, Any]], old: list[dict[str, Any]], now: datetime, taluka: str | None
) -> list[dict[str, Any]]:
    """Owner, days and deadline of each task, by the rules of this taluka. A task that waits gets its days after the ones before it."""
    check_order(wanted, [task["task_id"] for task in old])
    if len(wanted) + len(old) > MOST_TASKS:
        raise TaskError(f"A case has at most {MOST_TASKS} tasks.", 422)
    due = {task["task_id"]: datetime.fromisoformat(task["due_at"]) for task in old}
    made: dict[str, dict[str, Any]] = {}
    while len(made) < len(wanted):
        for item in wanted:
            if item["task_id"] in made or any(name not in due for name in item["waits_for"]):
                continue
            category = repo.get_category(item.get("category_id") or "") or {}
            category = policy_link.for_place(repo, category, taluka) if category else {}
            department_id = item.get("department_id") or category.get("responsible_department_id")
            if not department_id or not repo.get_department(department_id):
                raise TaskError(f"Task {item['task_id']} needs a department that exists.", 422)
            starts = max([now, *(due[name] for name in item["waits_for"])])
            due[item["task_id"]] = starts + timedelta(days=int(item.get("days") or category.get("sla_days") or 5))
            made[item["task_id"]] = {
                "task_id": item["task_id"], "title": item["title"], "department_id": department_id,
                "waits_for": list(dict.fromkeys(item["waits_for"])), "required": item.get("required", True),
                "status": WAITING, "due_at": due[item["task_id"]].isoformat(), "created_at": now.isoformat(),
                "started_at": None, "done_at": None, "transfers": [], "progress": [], "held_by": [department_id],
                "stopped": None,
            }
    return [made[item["task_id"]] for item in wanted]


def _free(tasks: list[dict[str, Any]], now: datetime) -> list[dict[str, Any]]:
    """Every task whose earlier work is finished can start. Returns the ones that can start only now."""
    finished = {task["task_id"] for task in tasks if task["status"] == DONE or task["status"] == STOPPED and not task["required"]}
    freed = [task for task in tasks if task["status"] == WAITING and set(task["waits_for"]) <= finished]
    for task in freed:
        task.update(status=READY, ready_at=now.isoformat())
    return freed


# ------------------------------------------------------------------ changing it
def _open_case(repo: DatabaseRepository, grievance_id: str) -> dict[str, Any]:
    case = repo.get_grievance(grievance_id)
    if not case or case["status"] in escalation.FINISHED:
        raise TaskError("This case is finished. The citizen can reopen it.")
    return case


def _log(repo: DatabaseRepository, case: dict[str, Any], who: str, action: str, says: str) -> None:
    record_audit_event(
        repo, grievance_id=case["grievance_id"], actor="HUMAN_OFFICER", agent_or_user_name=who, action=action,
        policy_rule_applied="LINKED_TASKS", decision_summary=says,
    )
    repo.after_commit(lambda: get_event_bus().publish_grievance_event(
        "grievance_updated", case, f"The tasks of {case['grievance_id']} changed."
    ))


def confirm(repo: DatabaseRepository, grievance_id: str, wanted: list[dict[str, Any]], *, who: str) -> dict[str, Any]:
    """An officer decides the plan. After that tasks can be added, but not taken away silently."""
    with repo.transaction():
        case, now = _open_case(repo, grievance_id), clock.now(repo)
        store.put_once(repo, PLAN, grievance_id, {"state": "proposed", "tasks": []}, grievance_id=grievance_id)

        def edit(plan: dict[str, Any]) -> dict[str, Any]:
            old = plan["tasks"] if plan["state"] == "confirmed" else []
            tasks = [*old, *_built(repo, wanted, old, now, case["broad_location_taluka"])]
            _free(tasks, now)
            return {"state": "confirmed", "tasks": tasks, "confirmed_by": who, "confirmed_at": now.isoformat()}

        plan = store.change(repo, PLAN, grievance_id, edit)["data"]
        names = "; ".join(f"{task['title']} ({_department(repo, task['department_id'])})" for task in plan["tasks"])
        _log(repo, case, who, "TASKS_CONFIRMED", f"Tasks of this case: {names}.")
        return plan


def change_task(
    repo: DatabaseRepository, grievance_id: str, task_id: str, *, who: str, action: str,
    edit: Callable[[dict[str, Any], datetime], str | None],
) -> dict[str, Any]:
    """Change one task. ``edit`` returns the line for the log, or None when there was nothing to do."""
    with repo.transaction():
        case, now, says = _open_case(repo, grievance_id), clock.now(repo), None

        def apply(plan: dict[str, Any]) -> dict[str, Any]:
            nonlocal says
            task = next((t for t in plan["tasks"] if t["task_id"] == task_id), None) if plan["state"] == "confirmed" else None
            if not task:
                raise TaskError("There is no such task.", 404)
            says = edit(task, now)
            if says and (freed := _free(plan["tasks"], now)):
                says += f" Can start now: {', '.join(t['title'] for t in freed)}."
            return plan

        try:
            plan = store.change(repo, PLAN, grievance_id, apply)["data"]
        except KeyError:
            raise TaskError("There is no such task.", 404) from None
        if says:
            _log(repo, case, who, action, says)
        return next(t for t in plan["tasks"] if t["task_id"] == task_id)


def _must_be_free(task: dict[str, Any]) -> None:
    if task["status"] == WAITING:
        raise TaskError(f"This task must wait for: {', '.join(task['waits_for'])}.")
    if task["status"] == STOPPED:
        raise TaskError("The transfers of this task were stopped. The senior officer decides now.")


def start(repo: DatabaseRepository, grievance_id: str, task_id: str, *, who: str) -> dict[str, Any]:
    def edit(task: dict[str, Any], now: datetime) -> str | None:
        _must_be_free(task)
        if task["status"] != READY:
            return None
        task.update(status=WORKING, started_at=now.isoformat())
        return f"Started: {task['title']}."

    return change_task(repo, grievance_id, task_id, who=who, action="TASK_STARTED", edit=edit)


def _add_progress(task: dict[str, Any], now: datetime, who: str, note: str, photo: str | None) -> bool:
    """New is a note that was not written before, or a new photo. Only that starts the count of transfers again."""
    def plain(text: str) -> str:
        return " ".join(re.findall(r"\w+", text.casefold()))

    if not photo and (not plain(note) or plain(note) in {plain(entry["note"]) for entry in task["progress"]}):
        return False
    task["progress"].append({"at": now.isoformat(), "by": who, "note": note, "photo": photo, "department_id": task["department_id"]})
    task["held_by"] = [task["department_id"]]
    return True


def add_progress(
    repo: DatabaseRepository, grievance_id: str, task_id: str, *, who: str, note: str, photo: str | None = None
) -> dict[str, Any]:
    def edit(task: dict[str, Any], now: datetime) -> str | None:
        _must_be_free(task)
        if task["status"] == DONE:
            raise TaskError("This task is done.")
        if not _add_progress(task, now, who, note, photo):
            return None
        return f"News on \"{task['title']}\": {note or 'a new photo'}."

    return change_task(repo, grievance_id, task_id, who=who, action="TASK_PROGRESS", edit=edit)


def finish(
    repo: DatabaseRepository, grievance_id: str, task_id: str, *, who: str, note: str, photo: str | None = None
) -> dict[str, Any]:
    def edit(task: dict[str, Any], now: datetime) -> str | None:
        _must_be_free(task)
        if task["status"] == DONE:
            return None  # Pressed twice.
        _add_progress(task, now, who, note, photo)
        task.update(status=DONE, done_at=now.isoformat(), done_note=note, started_at=task["started_at"] or now.isoformat())
        return f"Done: {task['title']}. {note}"

    return change_task(repo, grievance_id, task_id, who=who, action="TASK_DONE", edit=edit)


def transfer(
    repo: DatabaseRepository, cfg: Settings, grievance_id: str, task_id: str, department_id: str, *, who: str, reason: str
) -> dict[str, Any]:
    """Give the task to another department. When it comes back without anything new, the transfers stop for good and the
    senior officer is responsible. The reason of a transfer is not news: every loop has reasons."""
    if not repo.get_department(department_id):
        raise TaskError("There is no such department.", 422)
    looped = False

    def edit(task: dict[str, Any], now: datetime) -> str | None:
        nonlocal looped
        if task["status"] == DONE:
            raise TaskError("This task is done.")
        if task["status"] == STOPPED:
            raise TaskError("The transfers of this task were stopped. The senior officer decides now.")
        if department_id == task["department_id"]:
            return None
        looped = department_id in task["held_by"]
        before = task["department_id"]
        task["transfers"].append({"at": now.isoformat(), "from": before, "to": department_id, "by": who, "reason": reason})
        task["held_by"].append(department_id)
        task["department_id"] = department_id
        if task["status"] == WORKING:
            task["status"] = READY
        says = f"\"{task['title']}\" went from {_department(repo, before)} to {_department(repo, department_id)}: {reason}"
        if looped:
            task.update(status=STOPPED, stopped={
                "at": now.isoformat(), "responsible": escalation.LEVELS[-1],
                "reason": f"It came back to {_department(repo, department_id)} and nothing new was done.",
            })
            says += " It came back without anything new, so the transfers stop. The senior officer is responsible now."
        return says

    with repo.transaction():
        task = change_task(repo, grievance_id, task_id, who=who, action="TASK_TRANSFERRED", edit=edit)
        if looped:
            escalation.raise_level(
                repo, cfg, repo.get_grievance(grievance_id), trigger="loop", to_top=True,
                trigger_key=f"{grievance_id}|loop|{task_id}|{len(task['transfers'])}",
                reason="Departments handed a task back and forth and nothing new was done.",
            )
        return task


def decide(
    repo: DatabaseRepository, grievance_id: str, task_id: str, *, who: str, reason: str, department_id: str | None
) -> dict[str, Any]:
    """The way out for a stopped task: the senior officer names the department, or says that the task is not needed."""
    if department_id and not repo.get_department(department_id):
        raise TaskError("There is no such department.", 422)

    def edit(task: dict[str, Any], now: datetime) -> str | None:
        if task["status"] == DONE:
            raise TaskError("This task is done.")
        if not department_id:
            task.update(status=STOPPED, required=False)
            return f"Not needed: {task['title']}. {reason}"
        if department_id != task["department_id"]:
            task["transfers"].append(
                {"at": now.isoformat(), "from": task["department_id"], "to": department_id, "by": who, "reason": reason}
            )
        task.update(status=WAITING, department_id=department_id, held_by=[department_id], stopped=None, required=True)
        return f"Decided: {_department(repo, department_id)} does \"{task['title']}\". {reason}"

    return change_task(repo, grievance_id, task_id, who=who, action="TASK_DECIDED", edit=edit)


@on("case_filed")
def _propose(repo: DatabaseRepository, cfg: Settings, case: dict[str, Any]) -> None:
    if case["status"] in escalation.FINISHED or escalation.hides_words(case):
        return
    tasks = propose(f"{case['raw_complaint_text']}\n{case['english_complaint_text']}")
    if tasks:
        store.put_once(
            repo, PLAN, case["grievance_id"], {"state": "proposed", "tasks": tasks}, grievance_id=case["grievance_id"]
        )
