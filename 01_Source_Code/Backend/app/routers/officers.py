"""Officers sign in here. The head of the district makes the logins."""

from __future__ import annotations

from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.schemas import NewOfficer, OfficerChange, OfficerLogin, PasswordChange, RoleChoice
from app.security import AuthenticatedUser, OfficerLoginRateLimiter, extract_client_ip, require_any_officer, require_officer
from app.services import officer_accounts
from app.services.access import require_may
from app.services.field_work import FINISHED
from app.services.officer_accounts import AccountError
from app.services.roles import FIELD_WORKER

router = APIRouter(prefix="/api", tags=["officers"])


def _wait(retry_after: int) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail="Too many wrong tries. Please wait a few minutes.",
        headers={"Retry-After": str(retry_after)},
    )


def _account(repo: DatabaseRepository, officer_id: str) -> dict:
    account = repo.get_officer(officer_id=officer_id)
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="There is no such login.")
    return account


# ------------------------------------------------------------------ for every officer
@router.post("/auth/officer/login")
def sign_in(
    body: OfficerLogin,
    request: Request,
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """An own name and password. A wrong name, a wrong password and a stopped login get the same answer."""
    names: OfficerLoginRateLimiter = request.app.state.officer_name_limiter
    networks: OfficerLoginRateLimiter = request.app.state.officer_network_limiter
    name, network = officer_accounts.clean_username(body.username), extract_client_ip(request, cfg)
    allowed, retry_after = OfficerLoginRateLimiter.check_and_record_pair(networks, network, names, name)
    if not allowed:
        raise _wait(retry_after)
    signed_in = officer_accounts.sign_in(repo, cfg, name, body.password)
    if not signed_in:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=officer_accounts.WRONG)
    names.reset(name)
    networks.reset(network)
    return _session(repo, *signed_in)


def _session(repo: DatabaseRepository, token: str, account: dict) -> dict:
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_at": account["expires_at"],
        "officer": officer_accounts.shown(repo, account),
    }


def _developer(cfg: Settings = Depends(get_settings)) -> Settings:
    if not cfg.opens_roles:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    return cfg


@router.get("/auth/officer/demo")
def offered_roles(_cfg: Settings = Depends(_developer), repo: DatabaseRepository = Depends(get_repo)) -> dict:
    """On a developer's computer the sign-in page offers every role. 404 on every other server."""
    return officer_accounts.demo_offer(repo)


@router.post("/auth/officer/demo")
def open_role(body: RoleChoice, cfg: Settings = Depends(_developer), repo: DatabaseRepository = Depends(get_repo)) -> dict:
    try:
        return _session(repo, *officer_accounts.demo_sign_in(repo, cfg, **body.model_dump()))
    except AccountError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.get("/auth/officer/me")
def who_am_i(
    officer: AuthenticatedUser = Depends(require_any_officer), repo: DatabaseRepository = Depends(get_repo)
) -> dict:
    account = _account(repo, officer.user_id)
    if officer.opened_by:  # The office that is open, not the person who opened it.
        account |= {
            "full_name": officer.display_name, "role": officer.officer_role, "department_id": officer.department_id,
            "taluka": officer.taluka, "must_change_password": False,
        }
    return officer_accounts.shown(repo, account)


@router.post("/auth/officer/logout", status_code=status.HTTP_204_NO_CONTENT)
def sign_out(officer: AuthenticatedUser = Depends(require_any_officer), repo: DatabaseRepository = Depends(get_repo)) -> Response:
    repo.close_officer_session(officer.session)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/auth/officer/password")
def choose_password(
    body: PasswordChange,
    request: Request,
    officer: AuthenticatedUser = Depends(require_any_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    if officer.opened_by:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Go back to your own page to change your password.")
    names: OfficerLoginRateLimiter = request.app.state.officer_name_limiter
    tries = f"password:{officer.user_id}"
    allowed, retry_after = names.consume_attempt(tries)
    if not allowed:
        raise _wait(retry_after)
    account = {**_account(repo, officer.user_id), "session": officer.session}
    if not officer_accounts.password_matches(body.current_password, account["password_hash"]):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="The old password is not right.")
    names.reset(tries)
    try:
        officer_accounts.choose_password(repo, account, body.new_password)
    except AccountError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"changed": True}


# ------------------------------------------------------------------ for the head of the district
def head_of_district(officer: AuthenticatedUser = Depends(require_officer)) -> AuthenticatedUser:
    require_may(officer, "accounts")
    return officer


@router.get("/auth/officer/offices")
def list_offices(_head: AuthenticatedUser = Depends(head_of_district), repo: DatabaseRepository = Depends(get_repo)) -> dict:
    """Whose page the head of the district can open without another password."""
    return officer_accounts.offices(repo)


@router.get("/admin/officers")
def list_logins(_head: AuthenticatedUser = Depends(head_of_district), repo: DatabaseRepository = Depends(get_repo)) -> list[dict]:
    return [officer_accounts.shown_to_head(repo, account) for account in repo.list_officers()]


@router.post("/admin/officers", status_code=status.HTTP_201_CREATED)
def make_login(
    body: NewOfficer, head: AuthenticatedUser = Depends(head_of_district), repo: DatabaseRepository = Depends(get_repo)
) -> dict:
    """The password is in this answer and nowhere else."""
    try:
        made = officer_accounts.make(repo, **body.model_dump(), created_by=head.signature)
    except AccountError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not made:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This login name is taken.")
    account, password = made
    return {"officer": officer_accounts.shown_to_head(repo, account), "password": password}


@router.post("/admin/officers/starter-team", status_code=status.HTTP_201_CREATED)
def make_starter_team(head: AuthenticatedUser = Depends(head_of_district), repo: DatabaseRepository = Depends(get_repo)) -> list[dict]:
    """One login of each other role. The passwords are in this answer and nowhere else."""
    return [
        {"officer": officer_accounts.shown_to_head(repo, account), "password": password}
        for account, password in officer_accounts.starter_team(repo, created_by=head.signature)
    ]


@router.patch("/admin/officers/{officer_id}")
def change_login(
    officer_id: str,
    body: OfficerChange,
    head: AuthenticatedUser = Depends(head_of_district),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    account, changes = _account(repo, officer_id), body.model_dump(exclude_unset=True)
    if officer_id == head.user_id and (changes.get("active") is False or changes.get("role", account["role"]) != account["role"]):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="You cannot stop or change your own login.")
    try:
        changed = officer_accounts.change(repo, account, changes)
    except AccountError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return officer_accounts.shown_to_head(repo, changed)


@router.post("/admin/officers/{officer_id}/password")
def give_new_password(
    officer_id: str, _head: AuthenticatedUser = Depends(head_of_district), repo: DatabaseRepository = Depends(get_repo)
) -> dict:
    """For a forgotten password. The old one stops working and every open session ends."""
    return {"password": officer_accounts.reset_password(repo, _account(repo, officer_id))}


# ------------------------------------------------------------------ for giving work
@router.get("/admin/field-workers")
def list_field_workers(
    department_id: str, officer: AuthenticatedUser = Depends(require_officer), repo: DatabaseRepository = Depends(get_repo)
) -> list[dict]:
    """Who can get work of this department, and how many open cases each one has."""
    require_may(officer, "field")
    if officer.scope.department_id not in (None, department_id):
        return []
    busy = Counter(str(case["assigned_officer_id"]) for case in repo.list_open_grievances(set(FINISHED)))
    return [
        {"officer_id": o["officer_id"], "full_name": o["full_name"], "open_cases": busy[o["officer_id"]]}
        for o in repo.list_officers()
        if o["role"] == FIELD_WORKER and o["active"] and o["department_id"] == department_id
    ]
