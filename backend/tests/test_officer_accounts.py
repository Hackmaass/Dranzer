"""Each officer signs in with their own name and password. No shared passcode, no signed officer token, no demo token."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import re

from jose import jwt
import pytest

from app.security import ALGORITHM, create_access_token
from app.services import officer_accounts
from app.services.district import DISTRICT

LOGIN = "/api/auth/officer/login"
TALUKA = DISTRICT.talukas[1].name


def sign_in(client, username: str, password: str):
    return client.post(LOGIN, json={"username": username, "password": password})


def headers_of(answer) -> dict[str, str]:
    assert answer.status_code == 200, answer.text
    return {"Authorization": f"Bearer {answer.json()['access_token']}"}


@pytest.fixture()
def head(client, settings) -> dict[str, str]:
    return headers_of(sign_in(client, "collector", settings.demo_officer_passcode))


@pytest.fixture()
def water(client, head) -> dict[str, str]:
    """A login that the head of the district made, with the password that was shown once."""
    made = client.post(
        "/api/admin/officers",
        headers=head,
        json={"full_name": "Water Officer", "username": "water.officer", "role": "department_officer", "department_id": "D002"},
    )
    assert made.status_code == 201, made.text
    return made.json()


# ------------------------------------------------------------------ signing in
def test_the_head_of_the_district_signs_in_with_a_name_and_a_password(client, settings):
    answer = sign_in(client, "collector", settings.demo_officer_passcode)
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["officer"]["role"] == "district_head"
    assert "accounts" in body["officer"]["may"]
    assert datetime.fromisoformat(body["expires_at"]) > datetime.now(timezone.utc)
    headers = headers_of(answer)
    assert client.get("/api/admin/queue", headers=headers).status_code == 200
    me = client.get("/api/auth/officer/me", headers=headers).json()
    assert me == body["officer"]
    assert "hash" not in json.dumps(body) and settings.demo_officer_passcode not in answer.text


def test_the_name_may_be_typed_with_spaces_and_capitals(client, settings):
    assert sign_in(client, "  Collector ", settings.demo_officer_passcode).status_code == 200


def test_the_token_is_a_random_number_and_only_its_hash_is_stored(client, settings, repo):
    token = sign_in(client, "collector", settings.demo_officer_passcode).json()["access_token"]
    assert token.count(".") == 0 and len(token) >= 40, "A signed token would carry the role inside it."
    assert token != sign_in(client, "collector", settings.demo_officer_passcode).json()["access_token"]
    stored = json.dumps([repo.get_officer(username="collector"), repo.list_officers()], default=str)
    assert token not in stored and settings.demo_officer_passcode not in stored


@pytest.mark.parametrize("name,password", [("collector", "wrong-password-1"), ("nobody", "wrong-password-1"), ("", "x")])
def test_a_wrong_name_and_a_wrong_password_get_the_same_answer(client, name, password):
    answer = sign_in(client, name, password)
    assert answer.status_code == (401 if name else 422)
    if name:
        assert answer.json()["detail"] == officer_accounts.WRONG


def test_too_many_wrong_tries_wait_and_other_names_still_work(client, settings, water):
    for _ in range(settings.officer_login_max_attempts):
        assert sign_in(client, "water.officer", "wrong-password-1").status_code == 401
    blocked = sign_in(client, "water.officer", water["password"])
    assert blocked.status_code == 429 and int(blocked.headers["Retry-After"]) >= 1
    assert sign_in(client, "collector", settings.demo_officer_passcode).status_code == 200


def test_a_right_password_clears_the_wrong_tries(client, settings):
    for _ in range(3):
        for _ in range(settings.officer_login_max_attempts - 1):
            assert sign_in(client, "collector", "wrong-password-1").status_code == 401
        assert sign_in(client, "collector", settings.demo_officer_passcode).status_code == 200


def test_guessing_many_names_from_one_network_is_stopped(client, settings):
    codes = [sign_in(client, f"name{n}", "wrong-password-1").status_code for n in range(settings.officer_login_network_max_attempts + 1)]
    assert codes[-1] == 429 and set(codes[:-1]) == {401}


# ------------------------------------------------------------------ the old ways are gone
def test_the_shared_passcode_login_is_gone(client, settings):
    answer = client.post("/api/auth/officer-login", json={"passcode": settings.demo_officer_passcode})
    assert answer.status_code in {404, 405}
    assert "access_token" not in answer.text


@pytest.mark.parametrize("claims", [{}, {"auth_type": "officer", "is_anonymous": False}, {"department_id": "D001"}])
def test_a_signed_officer_token_opens_nothing(client, settings, claims):
    """Even one signed with the right secret: whoever knew the secret could have made it."""
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "sub": "officer-demo-01", "role": "officer", "name": "District Duty Officer",
            "iat": int(now.timestamp()), "exp": int((now + timedelta(hours=1)).timestamp()), **claims,
        },
        settings.jwt_secret,
        algorithm=ALGORITHM,
    )
    for path in ("/api/admin/queue", "/api/audit-logs", "/api/auth/officer/me", "/api/admin/officers", "/api/grievances/x"):
        assert client.get(path, headers={"Authorization": f"Bearer {token}"}).status_code == 401, path


def test_the_server_can_no_longer_make_a_signed_officer_token(settings):
    with pytest.raises((ValueError, TypeError)):
        create_access_token(user_id="o", role="officer", display_name="O", auth_type="officer", settings=settings)


def test_the_demo_token_gives_no_officer(client):
    assert client.post("/api/auth/demo-token", json={"role": "officer"}).status_code == 403


# ------------------------------------------------------------------ ending a session
def test_signing_out_ends_only_this_session(client, settings):
    first = headers_of(sign_in(client, "collector", settings.demo_officer_passcode))
    second = headers_of(sign_in(client, "collector", settings.demo_officer_passcode))
    assert client.get("/api/auth/officer/me", headers=first).status_code == 200
    assert client.post("/api/auth/officer/logout", headers=first).status_code == 204
    assert client.get("/api/auth/officer/me", headers=first).status_code == 401
    assert client.get("/api/auth/officer/me", headers=second).status_code == 200


def test_a_stopped_login_ends_at_once(client, head, water):
    session = headers_of(sign_in(client, "water.officer", water["password"]))
    assert client.get("/api/admin/queue", headers=session).status_code == 200
    path = f"/api/admin/officers/{water['officer']['officer_id']}"
    assert client.patch(path, headers=head, json={"active": False}).status_code == 200
    assert client.get("/api/admin/queue", headers=session).status_code == 401
    answer = sign_in(client, "water.officer", water["password"])
    assert answer.status_code == 401 and answer.json()["detail"] == officer_accounts.WRONG
    assert client.patch(path, headers=head, json={"active": True}).status_code == 200
    assert client.get("/api/admin/queue", headers=session).status_code == 401, "An ended session stays ended."
    assert sign_in(client, "water.officer", water["password"]).status_code == 200


def test_another_role_or_department_ends_the_open_sessions(client, head, water):
    session = headers_of(sign_in(client, "water.officer", water["password"]))
    path = f"/api/admin/officers/{water['officer']['officer_id']}"
    assert client.patch(path, headers=head, json={"department_id": "D001"}).status_code == 200
    assert client.get("/api/auth/officer/me", headers=session).status_code == 401
    again = headers_of(sign_in(client, "water.officer", water["password"]))
    assert client.get("/api/auth/officer/me", headers=again).json()["department_id"] == "D001"


def test_a_session_ends_after_the_working_day(client, settings, repo, monkeypatch):
    session = headers_of(sign_in(client, "collector", settings.demo_officer_passcode))
    later = datetime.now(timezone.utc) + timedelta(hours=settings.officer_session_hours, minutes=1)
    monkeypatch.setattr(officer_accounts, "now", lambda: later)
    assert client.get("/api/auth/officer/me", headers=session).status_code == 401


# ------------------------------------------------------------------ passwords
def test_an_officer_chooses_an_own_password(client, water):
    here = headers_of(sign_in(client, "water.officer", water["password"]))
    elsewhere = headers_of(sign_in(client, "water.officer", water["password"]))
    assert client.get("/api/auth/officer/me", headers=here).json()["must_change_password"] is True
    path, new = "/api/auth/officer/password", "vihir-ani-pani-77"

    def change(old: str, password: str) -> int:
        return client.post(path, headers=here, json={"current_password": old, "new_password": password}).status_code

    assert change("wrong-password-1", new) == 403
    assert change(water["password"], "short") == 422
    assert change(water["password"], "water.officer") == 422, "The name is not a password."
    assert change(water["password"], water["password"]) == 422
    assert change(water["password"], new) == 200
    assert client.get("/api/auth/officer/me", headers=here).json()["must_change_password"] is False
    assert client.get("/api/auth/officer/me", headers=elsewhere).status_code == 401
    assert sign_in(client, "water.officer", water["password"]).status_code == 401
    assert sign_in(client, "water.officer", new).status_code == 200


def test_guessing_the_old_password_in_an_open_session_is_stopped(client, settings, water):
    here = headers_of(sign_in(client, "water.officer", water["password"]))
    codes = [
        client.post(
            "/api/auth/officer/password", headers=here, json={"current_password": f"guess-{n}", "new_password": "vihir-ani-pani-77"}
        ).status_code
        for n in range(settings.officer_login_max_attempts + 1)
    ]
    assert codes[-1] == 429


def test_the_head_gives_a_new_password_when_one_is_forgotten(client, head, water):
    session = headers_of(sign_in(client, "water.officer", water["password"]))
    answer = client.post(f"/api/admin/officers/{water['officer']['officer_id']}/password", headers=head)
    assert answer.status_code == 200, answer.text
    new = answer.json()["password"]
    assert new != water["password"]
    assert client.get("/api/auth/officer/me", headers=session).status_code == 401
    assert sign_in(client, "water.officer", water["password"]).status_code == 401
    assert sign_in(client, "water.officer", new).json()["officer"]["must_change_password"] is True


def test_made_passwords_are_long_and_easy_to_type():
    made = {officer_accounts.new_password() for _ in range(200)}
    assert len(made) == 200
    for password in made:
        assert re.fullmatch(r"[a-z2-9]{4}(-[a-z2-9]{4}){3}", password), password
        assert not set(password) & set("ilo01"), "Letters that look alike cause wrong tries."


def test_a_password_is_stored_as_a_slow_hash_with_its_own_salt(monkeypatch):
    monkeypatch.setattr(officer_accounts, "COST", officer_accounts.REAL_COST)
    first, second = (officer_accounts.hash_password("vihir-ani-pani-77") for _ in range(2))
    assert first != second and "vihir" not in first
    rounds, block, lanes = officer_accounts.REAL_COST
    assert rounds * block * 128 >= 16 * 1024 * 1024 and lanes >= 5, "Weaker than the OWASP advice for scrypt."
    assert officer_accounts.password_matches("vihir-ani-pani-77", first)
    assert not officer_accounts.password_matches("vihir-ani-pani-78", first)
    assert not officer_accounts.password_matches("anything", "broken") and not officer_accounts.password_matches("", "")


# ------------------------------------------------------------------ the first login comes from the server's own setting
def test_a_new_first_password_on_the_server_replaces_the_old_one(client, settings, repo):
    old = headers_of(sign_in(client, "collector", settings.demo_officer_passcode))
    settings.demo_officer_passcode = "another-first-password-02"
    assert sign_in(client, "collector", "another-first-password-02").status_code == 200
    assert client.get("/api/auth/officer/me", headers=old).status_code == 401
    assert sign_in(client, "collector", "test-officer-passcode-wp01a").status_code == 401


def test_an_own_password_of_the_head_survives_a_restart(client, settings, repo, head):
    first, own = settings.demo_officer_passcode, "maza-swatacha-shabda-5"
    changed = client.post(
        "/api/auth/officer/password", headers=head, json={"current_password": first, "new_password": own}
    )
    assert changed.status_code == 200, changed.text
    repo.first_account_checked = ""  # A restart: the server looks at its setting again.
    assert sign_in(client, "collector", own).status_code == 200
    assert sign_in(client, "collector", first).status_code == 401


@pytest.mark.parametrize("passcode", ["", "replace-with-officer-demo-passcode"])
def test_without_a_real_first_password_there_is_no_first_login(client, settings, repo, passcode):
    settings.demo_officer_passcode = passcode
    assert sign_in(client, "collector", passcode or "anything-at-all").status_code == 401
    assert repo.list_officers() == []


# ------------------------------------------------------------------ making logins
def test_only_the_head_of_the_district_makes_and_changes_logins(client, repo, login, water):
    officer_id = water["officer"]["officer_id"]
    body = {"full_name": "X Y", "username": "x.y", "role": "grievance_officer"}
    others = [
        login("grievance_officer"),
        login("tahsildar", taluka=TALUKA),
        login("department_officer", department_id="D002"),
        login("field_worker", department_id="D002"),
    ]
    before = repo.list_officers()
    for headers in others:
        for method, path, payload in (
            ("GET", "/api/admin/officers", None),
            ("POST", "/api/admin/officers", body),
            ("POST", "/api/admin/officers/starter-team", None),
            ("PATCH", f"/api/admin/officers/{officer_id}", {"active": False}),
            ("POST", f"/api/admin/officers/{officer_id}/password", None),
        ):
            assert client.request(method, path, headers=headers, json=payload).status_code == 403, path
    assert repo.list_officers() == before


@pytest.mark.parametrize(
    "change,why",
    [
        ({"role": "superadmin"}, "no such role"),
        ({"role": "tahsildar"}, "a Tahsildar needs a taluka"),
        ({"role": "tahsildar", "taluka": "Atlantis"}, "no such taluka"),
        ({"role": "department_officer"}, "a department officer needs a department"),
        ({"role": "department_officer", "department_id": "D999"}, "no such department"),
        ({"role": "field_worker"}, "a field worker needs a department"),
        ({"username": "a b"}, "a space in the name"),
        ({"username": "ab"}, "too short"),
        ({"username": "<script>"}, "not a name"),
        ({"full_name": " "}, "no name"),
    ],
)
def test_a_login_that_makes_no_sense_is_refused(client, head, repo, change, why):
    body = {"full_name": "Some Officer", "username": "some.officer", "role": "grievance_officer", **change}
    assert client.post("/api/admin/officers", headers=head, json=body).status_code == 422, why
    assert [o["username"] for o in repo.list_officers()] == ["collector"]


def test_a_role_keeps_only_what_belongs_to_it(client, head):
    """A department left over on a grievance officer would confuse everybody later."""
    body = {"full_name": "Sorting Officer", "username": "sorting", "role": "grievance_officer", "department_id": "D001", "taluka": TALUKA}
    officer = client.post("/api/admin/officers", headers=head, json=body).json()["officer"]
    assert officer["department_id"] is None and officer["taluka"] is None


def test_a_change_cannot_leave_a_role_without_its_limits(client, head, water):
    """A Tahsildar without a taluka must never come to mean "sees everything"."""
    path = f"/api/admin/officers/{water['officer']['officer_id']}"
    assert client.patch(path, headers=head, json={"role": "tahsildar"}).status_code == 422
    assert client.patch(path, headers=head, json={"department_id": None}).status_code == 422
    changed = client.patch(path, headers=head, json={"role": "tahsildar", "taluka": TALUKA})
    assert changed.status_code == 200
    assert (changed.json()["taluka"], changed.json()["department_id"]) == (TALUKA, None)


def test_a_name_is_used_only_once(client, head, water):
    body = {"full_name": "Second", "username": "Water.Officer", "role": "grievance_officer"}
    assert client.post("/api/admin/officers", headers=head, json=body).status_code == 409


def test_the_head_cannot_lock_themself_out(client, head):
    me = client.get("/api/auth/officer/me", headers=head).json()
    path = f"/api/admin/officers/{me['officer_id']}"
    assert client.patch(path, headers=head, json={"active": False}).status_code == 409
    assert client.patch(path, headers=head, json={"role": "grievance_officer"}).status_code == 409


def test_the_list_of_logins_shows_no_password(client, head, water):
    text = client.get("/api/admin/officers", headers=head).text
    assert "water.officer" in text and "hash" not in text and water["password"] not in text


def test_the_starter_team_has_one_login_of_each_role(client, head):
    made = client.post("/api/admin/officers/starter-team", headers=head)
    assert made.status_code == 201, made.text
    team = made.json()
    assert [t["officer"]["role"] for t in team] == ["grievance_officer", "tahsildar", "department_officer", "field_worker"]
    for member in team:
        session = headers_of(sign_in(client, member["officer"]["username"], member["password"]))
        assert client.get("/api/auth/officer/me", headers=session).json()["role"] == member["officer"]["role"]
    again = client.post("/api/admin/officers/starter-team", headers=head)
    assert again.status_code == 201 and again.json() == [], "Pressing twice makes no second team and resets nobody."


def test_a_citizen_is_never_an_officer(client, citizen_headers):
    for path in ("/api/auth/officer/me", "/api/admin/officers", "/api/field/cases"):
        assert client.get(path, headers=citizen_headers).status_code == 403, path
        assert client.get(path).status_code == 401, path
    assert client.post("/api/auth/officer/logout", headers=citizen_headers).status_code == 403
