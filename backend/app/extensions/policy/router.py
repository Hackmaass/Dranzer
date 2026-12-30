"""Extension 1: the active rules, an update, the log of versions, and the questions for one case."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.extensions import policy, policy_link, policy_rules, store
from app.extensions.escalation import hides_words
from app.extensions.policy import words
from app.extensions.policy_rules import CATEGORIES, DEPARTMENTS, FIELDS, MOST_BYTES, ORIGINAL, RULES
from app.security import AuthenticatedUser, get_current_user, require_officer, to_auth_uuid
from app.services.access import officer_case, require_supervisor
from app.services.audit_service import record_audit_event
from app.services.stages import due_of

router = APIRouter(tags=["extensions"])


class Update(BaseModel):
    version: str = Field(max_length=10)
    # Only to show a refusal: this faulty file of the organisers takes the place of the master in a copy.
    bad_master: str | None = Field(default=None, max_length=60)
    # The fingerprint of the approved preview. Without it the update goes ahead unchecked, as before.
    plan: str | None = Field(default=None, max_length=64)


class Answers(BaseModel):
    answers: dict[str, Any] = Field(min_length=1, max_length=30)
    language: str = Field(default="en", max_length=2)


def _run(repo: DatabaseRepository, work: Any) -> Any:
    try:
        return work()
    except policy.PolicyError as exc:
        return JSONResponse(status_code=exc.code, content={
            "detail": str(exc), "faults": exc.faults, "active": policy.current(repo)["version"]})


@router.get("")
def overview(
    officer: AuthenticatedUser = Depends(require_officer), cfg: Settings = Depends(get_settings), repo: DatabaseRepository = Depends(get_repo)
) -> dict:
    """What counts now, since when, and what can be activated."""
    now, row = policy.current(repo), store.get(repo, policy_link.ACTIVE, policy_link.NOW)
    return {
        "active": now["version"], "since": row["data"]["since"] if row else None, "types": len(now["categories"]),
        "departments": len(now["departments"]), "local_rules": len(now["rules"]),
        "questions": [policy.shown_field(name, field, "en") for name, field in now["fields"].items()],
        "supplied": policy.supplied(cfg), "bad_masters": policy.bad_masters(cfg), "may_activate": officer.may("supervise"),
    }


@router.get("/log")
def versions(_officer: AuthenticatedUser = Depends(require_officer), repo: DatabaseRepository = Depends(get_repo)) -> list[dict]:
    """Every try, newest first: activated, repeated, or refused with the row and the reason."""
    return policy.log_of(repo)


@router.post("/activate")
def activate_supplied(
    body: Update,
    officer: AuthenticatedUser = Depends(require_officer),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> Any:
    """One of the versions in ``data/policy_updates``, or V1 for the original rules. The same one again changes nothing."""
    require_supervisor(officer)
    return _run(repo, lambda: policy.activate(repo, cfg, body.version, _supplied(cfg, body), who=officer.signature, plan=body.plan))


def _supplied(cfg: Settings, body: Update) -> dict[str, bytes] | None:
    return None if body.version == ORIGINAL and not body.bad_master else policy.supplied_files(cfg, body.version, body.bad_master)


@router.post("/preview")
def preview_supplied(
    body: Update,
    offset: int = Query(default=0, ge=0), limit: int = Query(default=50, ge=1, le=200),
    officer: AuthenticatedUser = Depends(require_officer),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> Any:
    """What a supplied version would do to the open complaints now. Saves nothing. ``plan`` goes back with ``/activate``."""
    require_supervisor(officer)
    return _run(repo, lambda: policy.preview(repo, body.version, _supplied(cfg, body), scope=officer.scope, offset=offset, limit=limit))


@router.post("/preview/upload")
def preview_upload(
    version: str = Form(max_length=10),
    departments: UploadFile = File(),
    categories: UploadFile = File(),
    local_rules: UploadFile = File(),
    fields: UploadFile = File(),
    offset: int = Query(default=0, ge=0), limit: int = Query(default=50, ge=1, le=200),
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> Any:
    """The same for four files that nobody has seen before."""
    require_supervisor(officer)
    files = _uploaded(departments, categories, local_rules, fields)
    return _run(repo, lambda: policy.preview(repo, version, files, scope=officer.scope, offset=offset, limit=limit))


@router.get("/reconcile")
def reconciled(officer: AuthenticatedUser = Depends(require_officer), repo: DatabaseRepository = Depends(get_repo)) -> dict:
    """The approved preview against what really happened, also for the cases that the regular check did later."""
    require_supervisor(officer)
    return {"reconciled": policy.reconcile(repo)}


def _uploaded(departments: UploadFile, categories: UploadFile, local_rules: UploadFile, fields: UploadFile) -> dict[str, bytes]:
    given = {DEPARTMENTS: departments, CATEGORIES: categories, RULES: local_rules, FIELDS: fields}
    return {name: file.file.read(MOST_BYTES + 1) for name, file in given.items()}


@router.post("/upload")
def activate_upload(
    version: str = Form(max_length=10),
    departments: UploadFile = File(),
    categories: UploadFile = File(),
    local_rules: UploadFile = File(),
    fields: UploadFile = File(),
    plan: str | None = Form(default=None, max_length=64),
    officer: AuthenticatedUser = Depends(require_officer),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> Any:
    """A new version that nobody has seen before. The four files count together or not at all."""
    require_supervisor(officer)
    files = _uploaded(departments, categories, local_rules, fields)
    return _run(repo, lambda: policy.activate(repo, cfg, version, files, who=officer.signature, plan=plan))


@router.get("/questions")
def questions(category_id: str, taluka: str = "", language: str = "en", repo: DatabaseRepository = Depends(get_repo)) -> dict:
    """For the form of a new complaint: what the active rules ask for this type. Open to everybody, like the list of types."""
    now = policy.current(repo)
    rules = policy_rules.effective(now, category_id, taluka)
    if not rules:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="There is no such type.")
    speaks = words.language_of(language)
    return {
        "version": now["version"], "department": rules["department"], "sla_days": rules["sla_days"],
        "questions": [policy.shown_field(name, now["fields"][name], speaks) for name in rules["required_fields"]],
    }


def _own_case(repo: DatabaseRepository, grievance_id: str, user: AuthenticatedUser) -> dict[str, Any]:
    case = repo.get_grievance(grievance_id)
    vault = repo.get_citizen_vault(str(case["vault_id"])) if case and case.get("vault_id") else None
    if not vault or user.role == "officer" or str(vault.get("auth_user_id")) != str(to_auth_uuid(user.user_id)):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grievance not found")
    return case


@router.get("/mine/{grievance_id}")
def my_questions(
    grievance_id: str, language: str = "en", user: AuthenticatedUser = Depends(get_current_user), repo: DatabaseRepository = Depends(get_repo)
) -> dict:
    """The citizen: which details are still missing, and the next question."""
    case, now, speaks = _own_case(repo, grievance_id, user), policy.current(repo), words.language_of(language)
    finished = case["status"] in policy.FINISHED
    missing = {} if finished else policy.needed(repo, case, now)
    return {
        "grievance_id": grievance_id, "version": now["version"], "department_id": case["department_id"],
        "due_at": due_of(case).isoformat(), "next": None if finished else policy.open_question(repo, case, speaks),
        "missing": [policy.shown_field(name, now["fields"][name], speaks) for name in missing],
    }


@router.post("/mine/{grievance_id}")
def answer_my_questions(
    grievance_id: str, body: Answers, user: AuthenticatedUser = Depends(get_current_user), repo: DatabaseRepository = Depends(get_repo)
) -> dict:
    """``{"answers": {"landmark": "City library"}}``. ``null`` means: I do not know. A wrong answer is named in ``refused``."""
    case = _own_case(repo, grievance_id, user)
    vault = repo.get_citizen_vault(str(case["vault_id"])) or {}
    try:
        refused = policy.answer(repo, grievance_id, body.answers, who=vault.get("anonymized_alias") or "citizen")
    except policy.PolicyError as exc:
        raise HTTPException(status_code=exc.code, detail=str(exc)) from exc
    return {**my_questions(grievance_id, body.language, user, repo), "refused": refused}


@router.get("/cases/{grievance_id}")
def case_rules(
    grievance_id: str, reveal: bool = False, officer: AuthenticatedUser = Depends(require_officer), repo: DatabaseRepository = Depends(get_repo)
) -> dict:
    """The officer: the rules of this case now, what every update changed, and the answers.

    The answers of a protected case are hidden. ``reveal=true`` shows them for the work, and the log says who looked."""
    case, now = officer_case(repo, grievance_id, officer), policy.current(repo)
    rules = policy_rules.effective(now, case["category_id"], case["broad_location_taluka"])
    row, hidden = store.get(repo, policy.CASE, grievance_id), hides_words(case)
    if hidden and reveal:
        record_audit_event(
            repo, grievance_id=grievance_id, actor="HUMAN_OFFICER", agent_or_user_name=officer.signature, action="PROTECTED_ANSWERS_READ",
            policy_rule_applied="OFFICER_WORKFLOW", decision_summary="Opened the private answers of this case.",
        )
    said = policy.answers_of(repo, grievance_id)
    finished, shown = case["status"] in policy.FINISHED, reveal or not hidden
    orders = [order for order in repo.list_work_orders(grievance_id) if order["dispatch_status"] not in {"REPLACED"}]
    filed = case["created_at"] if hasattr(case["created_at"], "isoformat") else datetime.fromisoformat(case["created_at"])
    return {
        "grievance_id": grievance_id, "status": case["status"], "version": now["version"], "filed_at": filed.isoformat(),
        "department_id": case["department_id"], "department": (repo.get_department(case["department_id"]) or {}).get("department_name"),
        "sla_days": case["sla_days"], "due_at": due_of(case).isoformat(), "human_review": bool(rules and rules["review"]),
        "protected": hidden, "evidence_mode": rules["evidence_mode"] if rules else None,
        "escalation_hours": list(rules["escalation_hours"]) if rules else list(policy_rules.DEFAULT_HOURS),
        "missing": {} if finished else {name: {"question": now["fields"][name]["prompt"], "why": why} for name, why in policy.needed(repo, case, now).items()},
        "answers": {
            name: ("The citizen does not know." if item.get("unknown") else item["value"] if shown else "Told. It is kept private.")
            for name, item in said.items()
        },
        "steps": row["data"]["steps"] if row else [],
        "open_work_orders": [
            {"work_order_id": str(order["work_order_id"]), "department_id": order["department_id"], "status": order["dispatch_status"]}
            for order in orders
        ],
    }
