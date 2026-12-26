"""An officer reaches only their own department's cases, on every route that shows or changes one."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.routers import admin
from app.security import AuthenticatedUser
from tests.test_known_gaps import submit

PASSCODES = "D002:water-desk-passcode-01, D016:police-desk-passcode-01"


@pytest.fixture()
def desk(client, settings, monkeypatch):
    """Sign in with a desk's own passcode. The department comes from the passcode, never from the request."""
    monkeypatch.setattr(settings, "department_officer_passcodes", PASSCODES)

    def sign_in(passcode: str) -> dict[str, str]:
        res = client.post(
            "/api/auth/officer-login", json={"passcode": passcode, "department_id": "D016"}
        )
        assert res.status_code == 200, res.text
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    return sign_in


@pytest.fixture()
def water(desk):
    return desk("water-desk-passcode-01")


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
    assert client.get(path, headers=desk("police-desk-passcode-01")).status_code == 200
    assert client.get(path, headers=officer_headers).status_code == 200


def test_only_a_supervisor_moves_a_private_case(client, desk, officer_headers, police_case):
    path = f"/api/grievances/{police_case['grievance_id']}/assign"
    body = {"assigned_officer": "Roads engineer", "department_id": "D001", "reason": "Wrong desk"}
    assert client.patch(path, headers=desk("police-desk-passcode-01"), json=body).status_code == 403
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
    officer = AuthenticatedUser(user_id="o", role="officer", display_name="o", department_id=department)
    event = {"data": {"department_id": event_department} if event_department else {}}
    assert admin.event_visible(officer, event) is shown


def test_desk_passcodes_are_checked_on_a_live_server(settings):
    live = settings.model_copy(
        update={
            "app_env": "production",
            "citizen_otp_provider": "twilio",
            "demo_officer_passcode": "strong-supervisor-passcode-01",
            "database_url": "postgresql://db.invalid/nivaran",
        }
    )
    live.model_copy(update={"department_officer_passcodes": PASSCODES}).validate_security_config()
    for bad in (
        "D002:short",
        "D002",
        "D002:strong-supervisor-passcode-01",
        "D002:the-same-long-passcode, D016:the-same-long-passcode",
    ):
        with pytest.raises(RuntimeError, match="DEPARTMENT_OFFICER_PASSCODES"):
            live.model_copy(update={"department_officer_passcodes": bad}).validate_security_config()


def test_a_department_name_is_not_a_passcode(client, desk):
    assert client.post("/api/auth/officer-login", json={"passcode": "D002"}).status_code == 401
