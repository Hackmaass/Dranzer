"""Officer logins: an own name and password for each person, and sessions that the server can end at once.

The password is kept as a slow one-way hash. The session token is a random number without any meaning; the database keeps
only its hash. So neither a copy of the database nor the signing secret of the citizen app lets anybody in as an officer.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import hashlib
import hmac
import logging
import re
import secrets
from typing import Any
import uuid

from app.config import Settings, is_placeholder_secret
from app.db import DatabaseRepository
from app.services.district import DISTRICT
from app.services.roles import FIELD_WORKER, ROLES

logger = logging.getLogger(__name__)

TOKEN_PREFIX = "ofs_"
OFFICE_MARK = "~"  # Never part of a token, so what stands behind it is the office that the head of the district opened.
FIRST_USERNAME = "collector"
WRONG = "The name or the password is wrong."
SHORTEST_PASSWORD = 10

# scrypt: rounds, block size, lanes. One of the settings that OWASP advises; each try costs 16 MB and about 0.2 seconds.
REAL_COST = (2**14, 8, 5)
COST = REAL_COST  # The tests make this cheap.
_LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"  # Without letters that look alike.
_USERNAME = re.compile(r"[a-z0-9][a-z0-9._-]{2,39}")


class AccountError(ValueError):
    """The login cannot be like this. The message is safe to show."""


def now() -> datetime:
    return datetime.now(timezone.utc)


# ------------------------------------------------------------------ passwords
def _scrypt(password: str, salt: bytes, rounds: int, block: int, lanes: int) -> bytes:
    return hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=rounds, r=block, p=lanes, dklen=32, maxmem=256 * rounds * block + 1024 * 1024
    )


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return "$".join(["scrypt", *map(str, COST), salt.hex(), _scrypt(password, salt, *COST).hex()])


def password_matches(password: str, stored: str) -> bool:
    try:
        name, rounds, block, lanes, salt, digest = stored.split("$")
        found = _scrypt(password, bytes.fromhex(salt), int(rounds), int(block), int(lanes)).hex()
    except ValueError:
        return False
    return name == "scrypt" and bool(password) and hmac.compare_digest(found, digest)


@lru_cache(maxsize=4)
def _nobody(_cost: tuple[int, int, int]) -> str:
    """Compared when the name does not exist, so that the time tells nothing."""
    return hash_password(secrets.token_hex(16))


def new_password() -> str:
    """Four groups that one person can read to another, for example ``k7mt-4pqa-xw9e-hr3c``."""
    return "-".join("".join(secrets.choice(_LETTERS) for _ in range(4)) for _ in range(4))


def check_new_password(account: dict[str, Any], password: str) -> None:
    if len(password) < SHORTEST_PASSWORD:
        raise AccountError(f"Use at least {SHORTEST_PASSWORD} characters.")
    if password.casefold() in {account["username"], account["full_name"].casefold()}:
        raise AccountError("Your name is easy to guess. Choose something else.")
    if password_matches(password, account["password_hash"]):
        raise AccountError("This is the old password. Choose a new one.")


# ------------------------------------------------------------------ signing in and out
def clean_username(username: str) -> str:
    return username.strip().casefold()


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def ensure_first_account(repo: DatabaseRepository, settings: Settings) -> None:
    """The first login comes from ``DEMO_OFFICER_PASSCODE``. A new value there also helps after a forgotten password."""
    passcode = settings.demo_officer_passcode.strip()
    if not passcode or is_placeholder_secret(passcode):
        return
    seen = _token_hash(passcode)
    if repo.first_account_checked == seen:
        return
    account = repo.get_officer(username=FIRST_USERNAME)
    if not account:
        hashed = hash_password(passcode)
        repo.create_officer(
            _new_account("District head", FIRST_USERNAME, "district_head", hashed, created_by="server setting")
            | {"seed_hash": hashed}
        )
        logger.info("The first officer login was made from the server's setting.")
    elif not password_matches(passcode, account["seed_hash"] or ""):
        hashed = hash_password(passcode)
        repo.update_officer(
            account["officer_id"],
            {
                "password_hash": hashed, "seed_hash": hashed, "must_change_password": True, "active": True,
                "role": "district_head", "department_id": None, "taluka": None,
            },
        )
        repo.close_officer_sessions(account["officer_id"])
        logger.warning("The server's setting has a new first password. It replaced the old one.")
    repo.first_account_checked = seen


def sign_in(repo: DatabaseRepository, settings: Settings, username: str, password: str) -> tuple[str, dict[str, Any]] | None:
    """(token, account), or None for a wrong name, a wrong password or a stopped login."""
    name = clean_username(username)
    if name == FIRST_USERNAME:
        ensure_first_account(repo, settings)
    account = repo.get_officer(username=name)
    matches = password_matches(password, account["password_hash"] if account else _nobody(COST))
    if not account or not matches or not account["active"]:
        return None
    return open_session(repo, settings, account)


def open_session(repo: DatabaseRepository, settings: Settings, account: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)
    expires_at = now() + timedelta(hours=settings.officer_session_hours)
    repo.open_officer_session(_token_hash(token), account["officer_id"], expires_at)
    repo.update_officer(account["officer_id"], {"last_login_at": now()})
    return token, {**account, "expires_at": expires_at}


def account_of(repo: DatabaseRepository, token: str) -> dict[str, Any] | None:
    """Whose session this is. None when it ended, ran out, or never existed."""
    token, mark, office = token.partition(OFFICE_MARK)
    session = _token_hash(token)
    account = _open_account(repo, session)
    if account and mark:
        account = _opened_office(repo, account, office)
    return {**account, "session": session} if account else None


def _opened_office(repo: DatabaseRepository, head: dict[str, Any], office: str) -> dict[str, Any] | None:
    """The page of another officer, for the head of the district only: ``department_officer~D005``, ``tahsildar~Nanded``,
    ``grievance_officer`` or ``field_worker~<the login of the worker>``. It can do what that office can, and no more."""
    role, _, place = office.partition(OFFICE_MARK)
    if "accounts" not in ROLES[head["role"]].may or role not in ROLES or role == head["role"]:
        return None
    ours = {"opened_by": head["full_name"], "expires_at": head["expires_at"], "must_change_password": False}
    if role == FIELD_WORKER:
        worker = repo.get_officer(officer_id=place) if place else None
        return {**worker, **ours} if worker and worker["active"] and worker["role"] == FIELD_WORKER else None
    try:
        limits = _limits(repo, role, place, place)
    except AccountError:
        return None
    if place and place not in limits.values():
        return None
    works_for = repo.get_department(place)["department_name"] if limits["department_id"] else place
    return {**head, **ours, **limits, "role": role, "full_name": f"{ROLES[role].title}{f', {works_for}' if works_for else ''}"}


def _open_account(repo: DatabaseRepository, session: str) -> dict[str, Any] | None:
    account = repo.officer_of_session(session)
    return account if account and account["active"] and account["expires_at"] > now() else None


def session_is_open(repo: DatabaseRepository, session: str) -> bool:
    """For the live updates: a stopped login must not keep listening."""
    return _open_account(repo, session) is not None


# ------------------------------------------------------------------ making and changing logins
def _new_account(full_name: str, username: str, role: str, password_hash: str, *, created_by: str, **limits: Any) -> dict[str, Any]:
    return {
        "officer_id": str(uuid.uuid4()),
        "username": username,
        "full_name": full_name,
        "role": role,
        "department_id": None,
        "taluka": None,
        "password_hash": password_hash,
        "seed_hash": None,
        "created_by": created_by,
        **limits,
    }


def _limits(repo: DatabaseRepository, role: str, department_id: str | None, taluka: str | None) -> dict[str, str | None]:
    """Only the limit that belongs to the role. A role without its limit would see too much."""
    if role not in ROLES:
        raise AccountError("There is no such role.")
    needs = ROLES[role].limited_to
    if needs == "department_id" and not (department_id and repo.get_department(department_id)):
        raise AccountError(f"Choose a department for a {ROLES[role].title.lower()}.")
    if needs == "taluka" and taluka not in DISTRICT.centroids:
        raise AccountError(f"Choose a taluka for a {ROLES[role].title}.")
    return {
        "department_id": department_id if needs == "department_id" else None,
        "taluka": taluka if needs == "taluka" else None,
    }


def make(
    repo: DatabaseRepository,
    *,
    full_name: str,
    username: str,
    role: str,
    created_by: str,
    department_id: str | None = None,
    taluka: str | None = None,
    secret: tuple[str, str] | None = None,
) -> tuple[dict[str, Any], str] | None:
    """(account, password). The password is shown once and never stored. None: the name is taken."""
    full_name, username = " ".join(full_name.split()), clean_username(username)
    if not 2 <= len(full_name) <= 80 or not full_name.isprintable():
        raise AccountError("Write the person's name.")
    if not _USERNAME.fullmatch(username):
        raise AccountError("The login name needs 3 to 40 small letters, numbers, dots or dashes, without spaces.")
    limits = _limits(repo, role, department_id, taluka)
    password, password_hash = secret or new_secret()
    account = repo.create_officer(
        _new_account(full_name, username, role, password_hash, created_by=created_by, **limits)
    )
    return (account, password) if account else None


def change(repo: DatabaseRepository, account: dict[str, Any], changes: dict[str, Any]) -> dict[str, Any]:
    """Another role, department or taluka ends the open sessions, and so does stopping the login."""
    role = changes.get("role", account["role"])
    limits = _limits(repo, role, changes.get("department_id", account["department_id"]), changes.get("taluka", account["taluka"]))
    updates = {"role": role, **limits, "active": changes.get("active", account["active"])}
    if "full_name" in changes:
        updates["full_name"] = " ".join(changes["full_name"].split())
        if not 2 <= len(updates["full_name"]) <= 80 or not updates["full_name"].isprintable():
            raise AccountError("Write the person's name.")
    changed = repo.update_officer(account["officer_id"], updates) or account
    if any(changed[key] != account[key] for key in ("role", "department_id", "taluka", "active")):
        repo.close_officer_sessions(account["officer_id"])
    return changed


def choose_password(repo: DatabaseRepository, account: dict[str, Any], password: str) -> None:
    """The person's own password. Other computers have to sign in again."""
    check_new_password(account, password)
    repo.update_officer(account["officer_id"], {"password_hash": hash_password(password), "must_change_password": False})
    repo.close_officer_sessions(account["officer_id"], keep=account["session"])


def reset_password(repo: DatabaseRepository, account: dict[str, Any]) -> str:
    password = new_password()
    repo.update_officer(account["officer_id"], {"password_hash": hash_password(password), "must_change_password": True})
    repo.close_officer_sessions(account["officer_id"])
    return password


def new_secret() -> tuple[str, str]:
    """A new password and its slow hash."""
    password = new_password()
    return password, hash_password(password)


def starter_team(repo: DatabaseRepository, *, created_by: str) -> list[tuple[dict[str, Any], str]]:
    """One login of each other role, to try them. A name that exists already stays as it is."""
    taluka = DISTRICT.talukas[0].name
    department = repo.get_departments()[0]
    works_for = {"department_id": department["department_id"]}
    team = (
        ("grievance", "Grievance officer", "grievance_officer", {}),
        ("tahsildar", f"Tahsildar, {taluka}", "tahsildar", {"taluka": taluka}),
        ("department", f"Officer, {department['department_name']}", "department_officer", works_for),
        ("field", f"Field worker, {department['department_name']}", FIELD_WORKER, works_for),
    )
    with ThreadPoolExecutor(len(team)) as pool:  # A hash is slow on purpose. One after the other took 13 seconds on a slow laptop.
        secrets_of = list(pool.map(lambda _: new_secret(), team))
    made = (
        make(repo, full_name=full_name, username=username, role=role, created_by=created_by, secret=secret, **limits)
        for (username, full_name, role, limits), secret in zip(team, secrets_of)
    )
    return [pair for pair in made if pair]


# ------------------------------------------------------------------ one click for each role, on a developer's computer
def demo_offer(repo: DatabaseRepository) -> dict[str, Any]:
    return {
        "roles": [{"role": name, "title": role.title, "needs": role.limited_to or None} for name, role in ROLES.items()],
        "departments": [{key: d[key] for key in ("department_id", "department_name")} for d in repo.get_departments()],
        "talukas": sorted(DISTRICT.centroids),
    }


def offices(repo: DatabaseRepository) -> dict[str, Any]:
    """Whose page the head of the district can open."""
    workers = [o for o in repo.list_officers() if o["role"] == FIELD_WORKER and o["active"]]
    return {
        **demo_offer(repo),
        "field_workers": [{key: o[key] for key in ("officer_id", "full_name", "department_id")} for o in workers],
    }


def demo_sign_in(
    repo: DatabaseRepository, settings: Settings, *, role: str, department_id: str | None, taluka: str | None
) -> tuple[str, dict[str, Any]]:
    """An ordinary account of this role. Its password is random and nobody ever sees it."""
    if not settings.opens_roles:
        raise PermissionError("Only on a developer's computer.")
    limits = _limits(repo, role, department_id, taluka)
    place = limits["department_id"] or limits["taluka"] or ""
    username = re.sub(r"[^a-z0-9.]+", "-", f"demo.{role.split('_')[0]}{'.' if place else ''}{place}".lower())
    account = repo.get_officer(username=username)
    if not account:
        works_for = repo.get_department(limits["department_id"])["department_name"] if limits["department_id"] else limits["taluka"]
        made = make(
            repo, full_name=f"{ROLES[role].title}{f', {works_for}' if works_for else ''}"[:80], username=username, role=role,
            created_by="sign in by role", **limits,
        )
        account = made[0] if made else repo.get_officer(username=username)
        account = repo.update_officer(account["officer_id"], {"must_change_password": False}) or account
    return open_session(repo, settings, account)


# ------------------------------------------------------------------ what a screen may show
def shown(repo: DatabaseRepository, account: dict[str, Any]) -> dict[str, Any]:
    role = ROLES[account["role"]]
    department = repo.get_department(account["department_id"]) if account["department_id"] else None
    return {
        "officer_id": account["officer_id"],
        "username": account["username"],
        "full_name": account["full_name"],
        "role": account["role"],
        "role_title": role.title,
        "department_id": account["department_id"],
        "department_name": department["department_name"] if department else None,
        "taluka": account["taluka"],
        "may": sorted(role.may),
        "must_change_password": account["must_change_password"],
    }


def shown_to_head(repo: DatabaseRepository, account: dict[str, Any]) -> dict[str, Any]:
    more = {key: account[key] for key in ("active", "created_at", "last_login_at")}
    return {**shown(repo, account), **more}
