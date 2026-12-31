"""The field worker, the citizen and the supervisor see the same deadline, also while the demo clock is ahead."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.extensions import clock, store
from app.services.stages import is_late
from tests.test_known_gaps import submit

DUE = datetime(2026, 12, 31, 12, tzinfo=timezone.utc)


@pytest.mark.parametrize("status, seconds, late", [
    ("In Progress", -1, False), ("In Progress", 0, True), ("In Progress", 1, True),
    ("Disputed", 1, True), ("Resolved", 1, False), ("Closed", 1, False),
])
def test_late_from_the_exact_due_time_on(status, seconds, late):
    assert is_late({"status": status, "due_at": DUE}, DUE + timedelta(seconds=seconds)) is late


def test_every_role_sees_the_same_deadline(client, repo, login, citizen_headers, officer_headers, settings, monkeypatch):
    gid = submit(client, citizen_headers, "Large pothole on main road", "C001").json()["grievance_id"]
    worker, mine = login("field_worker", department_id="D001", want="both")
    given = client.patch(f"/api/grievances/{gid}/field-worker", headers=officer_headers, json={"officer_id": str(worker["officer_id"]), "instruction": "Go"})
    assert given.status_code == 200, given.text
    repo.update_grievance(gid, {"due_at": datetime.now(timezone.utc) + timedelta(hours=24)})
    late = lambda: client.get("/api/field/cases?language=en", headers=mine).json()[0]["late"]  # noqa: E731
    assert late() is False

    client.post("/api/extensions/clock", headers=officer_headers, json={"advance_hours": 25})
    logged = len(repo.list_audit_logs(gid))
    assert [late(), late()] == [True, True] and len(repo.list_audit_logs(gid)) == logged  # Looking tells nobody anything.
    assert repo.get_grievance(gid)["sla_alert_status"] == "BREACHED"
    row, = client.get("/api/extensions/escalation", headers=officer_headers).json()
    assert row["grievance_id"] == gid

    client.post("/api/extensions/clock", headers=officer_headers, json={"reset": True})
    assert late() is False
    store.put(repo, "clock", "demo", {"hours": 99, "moves": []})
    monkeypatch.setattr(settings, "app_env", "production")  # A shift left in the database moves no real deadline.
    assert is_late(repo.get_grievance(gid), clock.now(repo)) is False


def test_a_repair_after_the_clock_moved_is_not_older_than_its_report(client, citizen_headers, officer_headers, repo):
    client.post("/api/extensions/clock", headers=officer_headers, json={"advance_hours": 24 * 12})
    gid = submit(client, citizen_headers, "Large pothole on main road", "C001").json()["grievance_id"]
    done = {"status": "Resolved", "resolution_text": "Hole filled"}
    assert client.patch(f"/api/grievances/{gid}/status", headers=officer_headers, json=done).status_code == 200
    case = repo.get_grievance(gid)
    assert case["created_at"] <= case["resolved_at"] <= clock.now(repo)
