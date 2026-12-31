"""The tasks of a case. A department sees its own task and what it waits for, and nothing else of a foreign case."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.extensions import clock, store, tasks
from app.extensions.join import review_photo
from app.extensions.escalation import FINISHED, TITLES, hides_words
from app.security import AuthenticatedUser, require_officer, scrub_pii
from app.services.access import can_open, officer_case, require_may, require_supervisor
from app.services.stages import due_of

router = APIRouter(tags=["extensions"])
Name = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_-]{1,30}$")]
Words = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]
_PROTECTED = "Protected case: read it on the case page."


class NewTask(BaseModel):
    task_id: Name
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=120)]
    department_id: str
    days: int = Field(default=5, ge=1, le=90)
    waits_for: list[Name] = Field(default=[], max_length=tasks.MOST_TASKS)
    required: bool = True


class Plan(BaseModel):
    """A template, the proposal, or the officer's own tasks."""

    template: str | None = None
    accept_proposal: bool = False
    tasks: list[NewTask] = Field(default=[], max_length=tasks.MOST_TASKS)

    @model_validator(mode="after")
    def _one_way(self) -> "Plan":
        if [bool(self.template), self.accept_proposal, bool(self.tasks)].count(True) != 1:
            raise ValueError("Give a template, accept_proposal or tasks.")
        return self


class Progress(BaseModel):
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""
    attachment_id: str | None = None

    @model_validator(mode="after")
    def _something(self) -> "Progress":
        if len(self.note) < 3 and not self.attachment_id:
            raise ValueError("Write a note or add a photo.")
        return self


class Done(BaseModel):
    note: Words
    attachment_id: str | None = None


class Transfer(BaseModel):
    department_id: str
    reason: Words


class Decision(BaseModel):
    reason: Words
    department_id: str | None = None  # Empty: the task is not needed.


@contextmanager
def _rules() -> Iterator[None]:
    try:
        yield
    except tasks.TaskError as exc:
        raise HTTPException(status_code=exc.code, detail=str(exc)) from exc


def _department(repo: DatabaseRepository, department_id: str) -> dict[str, str]:
    row = repo.get_department(department_id) or {}
    return {"department_id": department_id, "department": row.get("department_name", department_id)}


def _is_theirs(officer: AuthenticatedUser, task: dict[str, Any]) -> bool:
    """Of the desk that has the task now, or of somebody for the whole district."""
    return officer.scope.everything or (
        officer.scope.department_id is not None and officer.scope.department_id == task["department_id"]
    )


def _show(repo: DatabaseRepository, task: dict[str, Any], *, hidden: bool, full: bool) -> dict[str, Any]:
    out = {
        "task_id": task["task_id"], "status": task["status"], "due_at": task["due_at"], "required": task["required"],
        **_department(repo, task["department_id"]),
        "late": tasks.is_open(task) and task["due_at"] <= clock.now(repo).isoformat(),
    }
    if not full:  # Something that another desk only waits for.
        return out if hidden else {**out, "title": task["title"]}
    stopped = task["stopped"]
    return {
        **out,
        "title": task["title"], "waits_for": task["waits_for"], "started_at": task["started_at"], "done_at": task["done_at"],
        "stopped": {**stopped, "responsible_title": TITLES[stopped["responsible"]]} if stopped else None,
        "transfers": [
            {
                "at": move["at"], "from": _department(repo, move["from"]), "to": _department(repo, move["to"]),
                "reason": _PROTECTED if hidden else move["reason"],
            }
            for move in task["transfers"]
        ],
        "progress": [
            {"at": entry["at"], **_department(repo, entry["department_id"]), "photo": bool(entry["photo"]),
             "note": _PROTECTED if hidden else entry["note"]}
            for entry in task["progress"]
        ],
    }


def _case(repo: DatabaseRepository, grievance_id: str) -> dict[str, Any]:
    case = repo.get_grievance(grievance_id)
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grievance not found")
    return case


def _view(repo: DatabaseRepository, case: dict[str, Any], officer: AuthenticatedUser) -> dict[str, Any]:
    gid, hidden, plan = case["grievance_id"], hides_words(case), tasks.plan_of(repo, case["grievance_id"])
    confirmed = tasks.tasks_of(repo, gid)
    whole = can_open(officer, case)
    mine = confirmed if whole else [task for task in confirmed if _is_theirs(officer, task)]
    if not whole and not mine:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This case belongs to somebody else.")
    needed = {name for task in mine for name in task["waits_for"]} - {task["task_id"] for task in mine}
    return {
        "grievance_id": gid,
        "status": case["status"],
        "protected": hidden,
        "place": None if hidden else {"taluka": case["broad_location_taluka"], "locality": case["broad_location_locality"]},
        "state": plan["state"] if plan else "none",
        "proposal": plan["tasks"] if whole and plan and plan["state"] == "proposed" else None,
        "tasks": [_show(repo, task, hidden=hidden, full=True) for task in mine],
        "waits_for": [_show(repo, task, hidden=hidden, full=False) for task in confirmed if task["task_id"] in needed],
        "can_be_resolved": not any(tasks.is_open(task) for task in confirmed) if whole else None,
        "outlook": tasks.outlook(confirmed, clock.now(repo), due_of(case)) if whole else None,
    }


@router.get("/templates")
def templates(_officer: AuthenticatedUser = Depends(require_officer)) -> dict:
    return {name: tasks.from_template(name) for name in tasks.TEMPLATES}


@router.get("")
def my_tasks(officer: AuthenticatedUser = Depends(require_officer), repo: DatabaseRepository = Depends(get_repo)) -> list[dict]:
    """The open tasks of this desk, or of the whole district, the nearest deadline first."""
    rows, own = [], {}
    for record in store.find(repo, tasks.PLAN):
        if record["data"]["state"] == "confirmed":
            own[record["key"]] = [task for task in record["data"]["tasks"] if tasks.is_open(task) and _is_theirs(officer, task)]
    cases = repo.get_grievances(gid for gid, mine in own.items() if mine)
    for gid, mine in own.items():
        case = cases.get(gid)
        if not case or case["status"] in FINISHED:
            continue
        hidden = hides_words(case)
        rows += [
            {"grievance_id": case["grievance_id"], "protected": hidden, "waits_for": task["waits_for"],
             **_show(repo, task, hidden=hidden, full=False)}
            for task in mine
        ]
    return sorted(rows, key=lambda row: row["due_at"])


@router.get("/{grievance_id}")
def tasks_of_case(
    grievance_id: str, officer: AuthenticatedUser = Depends(require_officer), repo: DatabaseRepository = Depends(get_repo)
) -> dict:
    return _view(repo, _case(repo, grievance_id), officer)


@router.post("/{grievance_id}")
def confirm_tasks(
    grievance_id: str, body: Plan, officer: AuthenticatedUser = Depends(require_officer), repo: DatabaseRepository = Depends(get_repo)
) -> dict:
    """An officer of the case confirms the proposal, takes a template or writes own tasks. Later calls add tasks."""
    case = officer_case(repo, grievance_id, officer)
    require_may(officer, "move")
    if hides_words(case):
        require_supervisor(officer)  # Other departments would learn of it.
    with _rules():
        if body.template and body.template not in tasks.TEMPLATES:
            raise tasks.TaskError(f"Templates: {', '.join(tasks.TEMPLATES)}.", 422)
        wanted = [{**task.model_dump(), "title": scrub_pii(task.title)} for task in body.tasks]
        if body.template:
            wanted = tasks.from_template(body.template)
        elif body.accept_proposal:
            plan = tasks.plan_of(repo, grievance_id)
            if not plan or plan["state"] != "proposed":
                raise tasks.TaskError("There is no open proposal.")
            wanted = plan["tasks"]
        tasks.confirm(repo, grievance_id, wanted, who=officer.signature)
    return _view(repo, _case(repo, grievance_id), officer)


def _change(
    repo: DatabaseRepository, grievance_id: str, task_id: str, officer: AuthenticatedUser, step: Callable[[], Any],
    may: str = "start",
) -> dict:
    case = _case(repo, grievance_id)
    task = next((t for t in tasks.tasks_of(repo, grievance_id) if t["task_id"] == task_id), None)
    if not task or not (_is_theirs(officer, task) or can_open(officer, case)):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="There is no such task.")
    if not _is_theirs(officer, task):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This task belongs to another department.")
    require_may(officer, may)
    with _rules():
        return _show(repo, step(), hidden=hides_words(case), full=True)


@router.post("/{grievance_id}/{task_id}/start")
def start_task(
    grievance_id: str, task_id: str, officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    return _change(
        repo, grievance_id, task_id, officer, lambda: tasks.start(repo, grievance_id, task_id, who=officer.signature)
    )


def _with_photo(
    repo: DatabaseRepository, cfg: Settings, grievance_id: str, officer: AuthenticatedUser, attachment_id: str | None,
    save: Callable[[str | None], dict[str, Any]],
) -> dict[str, Any]:
    """The photo becomes the "after" photo of the case. One that was used before is refused there."""
    from app.routers.grievances import after_photo

    case = _case(repo, grievance_id)
    with after_photo(repo, cfg, case, attachment_id, officer) as (photo_id, photo):
        review_photo(repo, case, photo_id)
        with repo.transaction():
            if photo_id:
                repo.update_grievance(grievance_id, photo, after_attachment_id=photo_id)
            return save(str(photo_id) if photo_id else None)


@router.post("/{grievance_id}/{task_id}/progress")
def add_progress(
    grievance_id: str, task_id: str, body: Progress, officer: AuthenticatedUser = Depends(require_officer),
    cfg: Settings = Depends(get_settings), repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    note = scrub_pii(body.note)
    return _change(repo, grievance_id, task_id, officer, lambda: _with_photo(
        repo, cfg, grievance_id, officer, body.attachment_id,
        lambda photo: tasks.add_progress(repo, grievance_id, task_id, who=officer.signature, note=note, photo=photo),
    ))


@router.post("/{grievance_id}/{task_id}/done")
def finish_task(
    grievance_id: str, task_id: str, body: Done, officer: AuthenticatedUser = Depends(require_officer),
    cfg: Settings = Depends(get_settings), repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    note = scrub_pii(body.note)
    return _change(repo, grievance_id, task_id, officer, lambda: _with_photo(
        repo, cfg, grievance_id, officer, body.attachment_id,
        lambda photo: tasks.finish(repo, grievance_id, task_id, who=officer.signature, note=note, photo=photo),
    ), may="resolve")


@router.post("/{grievance_id}/{task_id}/transfer")
def transfer_task(
    grievance_id: str, task_id: str, body: Transfer, officer: AuthenticatedUser = Depends(require_officer),
    cfg: Settings = Depends(get_settings), repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    if hides_words(_case(repo, grievance_id)):
        require_supervisor(officer)
    return _change(repo, grievance_id, task_id, officer, lambda: tasks.transfer(
        repo, cfg, grievance_id, task_id, body.department_id, who=officer.signature, reason=scrub_pii(body.reason)
    ), may="move")


@router.post("/{grievance_id}/{task_id}/decide")
def decide_task(
    grievance_id: str, task_id: str, body: Decision, officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Only the senior officer: who does a stopped task, or that it is not needed."""
    require_may(officer, "accounts")
    return _change(repo, grievance_id, task_id, officer, lambda: tasks.decide(
        repo, grievance_id, task_id, who=officer.signature, reason=scrub_pii(body.reason), department_id=body.department_id
    ))
