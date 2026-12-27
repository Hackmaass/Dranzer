"""An officer reaches only their own department's cases, on every route that shows or changes one."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.routers import admin
from app.security import AuthenticatedUser
from app.services import officer_accounts
from app.services.event_bus import get_event_bus
from tests.test_known_gaps import submit


@pytest.fixture()
def desk(login):
    """An officer of one department."""
    return lambda department_id: login("department_officer", department_id=department_id)


@pytest.fixture()
def water(desk):
    return desk("D002")


@pytest.fixture()
def police_case(client, citizen_headers):
    return submit(client, citizen_headers, "Men with knives are threatening shop owners", "C026").json()


@pytest.fixture()
def water_case(client, citizen_headers):
    return submit(client, citizen_headers, "Water pipe is leaking near the market", "C003").json()


def test_water_officer_cannot_open_or_change_a_police_case(client, water, police_case, repo):
    gid = police_case["grievance_id"]
    assert police_case["department_id"] == "D016"
    before = repo.get_grievance(gid)
    calls = [
        ("GET", f"/api/grievances/{gid}", None),
        ("GET", f"/api/grievances/{gid}/media/before", None),
        ("GET", f"/api/admin/grievances/{gid}/full", None),
        ("GET", f"/api/admin/grievances/{gid}/voice-preview", None),
        ("PATCH", f"/api/grievances/{gid}/status", {"status": "In Progress"}),
        ("PATCH", f"/api/grievances/{gid}/assign", {"assigned_officer": "Me", "department_id": "D002"}),
        ("PATCH", f"/api/grievances/{gid}/category", {"category_id": "C003", "reason": "mine now"}),
        ("POST", f"/api/grievances/{gid}/notify", {"channels": ["sms"]}),
        ("POST", "/api/work-orders", {"grievance_id": gid}),
        ("POST", "/api/admin/assistant", {"question": "What is this?", "active_grievance_id": gid}),
    ]
    for method, path, body in calls:
        res = client.request(method, path, headers=water, json=body)
        assert res.status_code == 403, (path, res.status_code, res.text[:200])
    assert repo.get_grievance(gid) == before


def test_other_departments_never_appear_in_lists_search_or_counts(
    client, water, officer_headers, police_case, water_case
):
    gid = police_case["grievance_id"]
    client.post("/api/work-orders", headers=officer_headers, json={"grievance_id": gid})
    for path in (
        "/api/admin/queue",
        "/api/admin/queue?department_id=D016",
        "/api/admin/queue?sensitive=true",
        "/api/admin/sla-alerts",
        "/api/admin/work-orders",
        f"/api/admin/work-orders?grievance_id={gid}",
        "/api/admin/notifications",
        f"/api/admin/notifications?grievance_id={gid}",
        "/api/admin/outreach-status",
        "/api/audit-logs",
        f"/api/audit-logs?grievance_id={gid}",
        "/api/admin/duplicates",
        "/api/admin/hotspots",
        "/api/admin/analytics",
    ):
        res = client.get(path, headers=water)
        assert res.status_code == 200, (path, res.text)
        assert gid not in res.text, path
    assert [g["grievance_id"] for g in client.get("/api/admin/queue", headers=water).json()] == [
        water_case["grievance_id"]
    ]
    assert sum(h["sensitive_count"] for h in client.get("/api/admin/hotspots", headers=water).json()) == 0
    departments = client.get("/api/admin/analytics", headers=water).json()["departments"]
    assert [d["department_id"] for d in departments] == ["D002"]
    history = client.get("/api/grievances/history?limit=800", headers=water).json()
    assert history and {h["department_id"] for h in history} == {"D002"}
    answer = client.post("/api/admin/assistant", headers=water, json={"question": "show sensitive cases"})
    assert answer.status_code == 200 and gid not in answer.text


def test_own_cases_work_and_can_be_handed_over(client, water, water_case):
    gid = water_case["grievance_id"]
    assert client.get(f"/api/grievances/{gid}", headers=water).status_code == 200
    assert client.get(f"/api/admin/grievances/{gid}/full", headers=water).status_code == 200
    started = client.patch(f"/api/grievances/{gid}/status", headers=water, json={"status": "In Progress"})
    assert started.status_code == 200
    moved = client.patch(
        f"/api/grievances/{gid}/assign",
        headers=water,
        json={"assigned_officer": "Roads engineer", "department_id": "D001", "reason": "Road repair"},
    )
    assert moved.status_code == 200
    assert client.get(f"/api/grievances/{gid}", headers=water).status_code == 403


def test_police_and_supervisor_can_open_the_police_case(client, desk, officer_headers, police_case):
    path = f"/api/admin/grievances/{police_case['grievance_id']}/full"
    assert client.get(path, headers=desk("D016")).status_code == 200
    assert client.get(path, headers=officer_headers).status_code == 200


def test_only_a_supervisor_moves_a_private_case(client, desk, officer_headers, police_case):
    path = f"/api/grievances/{police_case['grievance_id']}/assign"
    body = {"assigned_officer": "Roads engineer", "department_id": "D001", "reason": "Wrong desk"}
    assert client.patch(path, headers=desk("D016"), json=body).status_code == 403
    assert client.patch(path, headers=officer_headers, json=body).status_code == 200


def test_group_with_another_departments_case_needs_a_supervisor(
    client, water, officer_headers, police_case, water_case, repo
):
    group = repo.create_duplicate_group(title="t", category_id="C003", taluka="Nanded", locality="x")
    for case in (police_case, water_case):
        repo.update_grievance(case["grievance_id"], {"duplicate_group_id": group})
    seen = client.get("/api/admin/duplicates", headers=water).json()
    assert [t["grievance_id"] for t in seen[0]["tickets"]] == [water_case["grievance_id"]]
    dossier = client.get(f"/api/admin/grievances/{water_case['grievance_id']}/full", headers=water)
    assert police_case["grievance_id"] not in dossier.text
    path = f"/api/admin/duplicates/{group}"
    assert client.patch(path, headers=water, json={"status": "CONFIRMED"}).status_code == 403
    assert client.patch(path, headers=officer_headers, json={"status": "CONFIRMED"}).status_code == 200


def test_demo_cases_and_sweep_details_stay_with_the_supervisor(client, water, police_case, repo):
    assert client.post("/api/admin/demo-scenarios", headers=water).status_code == 403
    repo.update_grievance(
        police_case["grievance_id"],
        {"due_at": datetime.now(timezone.utc) - timedelta(days=1), "sla_alert_status": "NONE"},
    )
    assert police_case["grievance_id"] not in client.post("/api/admin/sla-sweep", headers=water).text


@pytest.mark.parametrize(
    "event_department,department,shown",
    [("D002", "D002", True), ("D016", "D002", False), (None, "D002", False), ("D016", None, True), (None, None, True)],
)
def test_live_events_are_filtered(event_department, department, shown):
    role = "department_officer" if department else "district_head"
    officer = AuthenticatedUser(user_id="o", role="officer", display_name="o", officer_role=role, department_id=department)
    event = get_event_bus().publish("x", cases=[{"department_id": event_department}] if event_department else [])
    assert admin.event_visible(officer, event) is shown


def test_the_department_comes_from_the_login_and_never_from_the_request(client, desk, repo):
    """Neither the department's number nor an extra field in the request opens a desk."""
    desk("D002")
    name = next(o["username"] for o in repo.list_officers() if o["department_id"] == "D002")
    for body in ({"username": "D002", "password": "D002"}, {"username": name, "password": "D002", "department_id": "D002"}):
        assert client.post("/api/auth/officer/login", json=body).status_code == 401
    known = next(o for o in repo.list_officers() if o["username"] == name)
    password = officer_accounts.reset_password(repo, known)
    answer = client.post(
        "/api/auth/officer/login",
        json={"username": name, "password": password, "department_id": "D016", "role": "district_head"},
    ).json()
    assert (answer["officer"]["department_id"], answer["officer"]["role"]) == ("D002", "department_officer")
