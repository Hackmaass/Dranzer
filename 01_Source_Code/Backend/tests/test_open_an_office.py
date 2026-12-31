"""The head of the district opens the page of any officer, without another password. Nobody else can."""

from __future__ import annotations

import pytest

from app.services import officer_accounts
from tests.test_known_gaps import submit


@pytest.fixture()
def opened(officer_headers):
    """``opened("department_officer~D005")``: the head's own session, with the office that is open written behind it."""
    return lambda office: {"Authorization": f"{officer_headers['Authorization']}~{office}"}


@pytest.fixture()
def light(client, citizen_headers):
    return submit(client, citizen_headers, "Live wire is hanging near the market", "C010").json()


def test_the_head_sees_exactly_what_the_officer_of_that_department_sees(client, opened, login, light):
    gid, office = light["grievance_id"], opened(f"department_officer~{light['department_id']}")
    me = client.get("/api/auth/officer/me", headers=office).json()
    assert (me["role"], me["department_id"]) == ("department_officer", light["department_id"])
    assert "supervise" not in me["may"] and "accounts" not in me["may"]
    own = login("department_officer", department_id=light["department_id"])
    seen, theirs = (client.get("/api/admin/queue", headers=h).json() for h in (office, own))
    assert seen == theirs and gid in str(seen)

    other = opened("department_officer~D002")
    assert gid not in str(client.get("/api/admin/queue", headers=other).json())
    assert client.get(f"/api/grievances/{gid}", headers=other).status_code == 403


def test_an_open_office_can_do_only_what_that_office_can(client, opened):
    for office in ("department_officer~D002", "grievance_officer", "tahsildar~Nanded"):
        assert client.get("/api/admin/officers", headers=opened(office)).status_code == 403, office
        assert client.get("/api/auth/officer/offices", headers=opened(office)).status_code == 403, office


def test_the_log_says_who_really_did_it(client, opened, light, repo):
    gid = light["grievance_id"]
    res = client.patch(
        f"/api/grievances/{gid}/status", headers=opened(f"department_officer~{light['department_id']}"), json={"status": "In Progress"}
    )
    assert res.status_code == 200, res.text
    names = [row["agent_or_user_name"] for row in repo.list_audit_logs(gid)]
    assert any("opened by District head" in name and "Department officer" in name for name in names), names


def test_the_page_of_a_field_worker_shows_the_work_of_that_person(client, opened, login, officer_headers):
    worker = login("field_worker", department_id="D001", want="officer")
    offices = client.get("/api/auth/officer/offices", headers=officer_headers).json()
    assert [w["officer_id"] for w in offices["field_workers"]] == [worker["officer_id"]]
    office = opened(f"field_worker~{worker['officer_id']}")
    assert client.get("/api/auth/officer/me", headers=office).json()["officer_id"] == worker["officer_id"]
    assert client.get("/api/field/cases", headers=office).status_code == 200
    assert client.get("/api/admin/queue", headers=office).status_code == 403


def test_nobody_else_can_open_an_office(client, login):
    for role, limits in (("grievance_officer", {}), ("department_officer", {"department_id": "D002"}), ("tahsildar", {"taluka": "Nanded"})):
        mine = login(role, **limits)
        for office in ("district_head", "grievance_officer", "department_officer~D005"):
            wanted = {"Authorization": f"{mine['Authorization']}~{office}"}
            assert client.get("/api/auth/officer/me", headers=wanted).status_code == 401, (role, office)
        assert client.get("/api/auth/officer/offices", headers=mine).status_code == 403


@pytest.mark.parametrize("office", [
    "", "nobody", "district_head", "department_officer", "department_officer~", "tahsildar~Pune", "field_worker~D001",
    "field_worker~nobody", "grievance_officer~D001", "department_officer~D001~D002", "department_officer~D001;x",
])
def test_an_office_that_does_not_exist_opens_nothing(client, opened, office):
    assert client.get("/api/auth/officer/me", headers=opened(office)).status_code == 401


def test_the_office_closes_with_the_session_of_the_head(client, opened, officer_headers, repo, login):
    worker = login("field_worker", department_id="D001", want="officer")
    field, desk = opened(f"field_worker~{worker['officer_id']}"), opened("department_officer~D002")
    repo.update_officer(worker["officer_id"], {"active": False})
    assert client.get("/api/auth/officer/me", headers=field).status_code == 401
    assert client.get("/api/auth/officer/me", headers=desk).status_code == 200
    assert client.post("/api/auth/officer/logout", headers=desk).status_code == 204
    assert client.get("/api/auth/officer/me", headers=desk).status_code == 401
    assert client.get("/api/auth/officer/me", headers=officer_headers).status_code == 401


def test_a_password_is_changed_only_on_the_own_page(client, opened, settings):
    body = {"current_password": settings.demo_officer_passcode, "new_password": "a-new-long-password"}
    assert client.post("/api/auth/officer/password", headers=opened("grievance_officer"), json=body).status_code == 403
    assert officer_accounts.OFFICE_MARK not in officer_accounts.secrets.token_urlsafe(4000)
