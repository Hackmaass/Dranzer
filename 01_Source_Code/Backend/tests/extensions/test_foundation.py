"""The foundation that every extension uses: records, clock, hooks, rules and loading."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from app import extensions
from app.config import Settings
from app.extensions import clock, hooks, policy_link, store
from app.main import create_app
from scripts.run_migrations import discover_migrations
from tests.test_known_gaps import submit


@pytest.fixture()
def own_hooks(monkeypatch):
    """Hooks of this test only."""
    monkeypatch.setattr(hooks, "_hooks", {event: [] for event in hooks.EVENTS})


@pytest.fixture()
def ticket(client, citizen_headers):
    return submit(client, citizen_headers, "Large pothole on main road", "C001").json()


def move(client, headers, **body):
    return client.post("/api/extensions/clock", headers=headers, json=body)


# ------------------------------------------------------------------ records
def test_two_threads_with_one_key_make_one_record(repo):
    with ThreadPoolExecutor(8) as pool:
        made = list(pool.map(lambda n: store.put_once(repo, "step", "case|1", {"n": n}), range(16)))
    assert made.count(True) == 1 and len(store.find(repo, "step")) == 1
    assert store.get(repo, "step", "case|1")["data"] == {"n": made.index(True)}


def test_a_failed_group_of_changes_leaves_no_record(repo):
    store.put(repo, "step", "old", {"n": 1}, grievance_id="G1")
    with pytest.raises(RuntimeError), repo.transaction():
        store.put_once(repo, "step", "new", {})
        store.change(repo, "step", "old", lambda data: {"n": data["n"] + 1})
        raise RuntimeError("stop")
    assert store.get(repo, "step", "new") is None and store.get(repo, "step", "old")["data"] == {"n": 1}


def test_changes_at_the_same_time_are_never_lost(repo):
    store.put(repo, "count", "a", {"n": 0})
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda _: store.change(repo, "count", "a", lambda data: {"n": data["n"] + 1}), range(20)))
    assert store.get(repo, "count", "a")["data"] == {"n": 20}
    with pytest.raises(KeyError):
        store.change(repo, "count", "missing", dict)


def test_records_are_found_by_case_oldest_first_and_are_copies(repo):
    for key, case in (("b", "G1"), ("a", "G1"), ("c", "G2")):
        store.put_once(repo, "note", key, {"list": [key]}, grievance_id=case)
    assert [row["key"] for row in store.find(repo, "note")] == ["b", "a", "c"]
    mine = store.find(repo, "note", grievance_id="G1")
    assert [row["key"] for row in mine] == ["b", "a"]
    mine[0]["data"]["list"].append("changed")
    store.put(repo, "note", "b", store.get(repo, "note", "b")["data"])
    row = store.get(repo, "note", "b")
    assert row["data"] == {"list": ["b"]} and row["grievance_id"] == "G1"
    assert set(row) == {"kind", "key", "grievance_id", "data", "created_at", "updated_at"}


# ------------------------------------------------------------------ clock
def test_the_demo_clock_moves_deadlines_and_checks_at_once(client, officer_headers, repo, ticket, own_hooks):
    seen: list[datetime] = []
    hooks.on("sweep")(lambda repo, cfg, now: seen.append(now))
    answer = move(client, officer_headers, advance_hours=24 * 30)
    assert answer.status_code == 200 and answer.json()["escalated_ids"] == [ticket["grievance_id"]]
    assert seen and seen[0] - datetime.now(timezone.utc) > timedelta(days=29)
    assert move(client, officer_headers, advance_hours=1).json()["shifted_hours"] == 24 * 30 + 1
    assert move(client, officer_headers, reset=True).json()["shifted_hours"] == 0


def test_a_new_case_after_a_move_starts_at_the_moved_time(client, officer_headers, citizen_headers, repo):
    move(client, officer_headers, advance_hours=24 * 40)
    case = repo.get_grievance(submit(client, citizen_headers, "Large pothole on main road", "C001").json()["grievance_id"])
    due = case["due_at"] if isinstance(case["due_at"], datetime) else datetime.fromisoformat(case["due_at"])
    assert abs(due - case["created_at"] - timedelta(days=case["sla_days"])) < timedelta(minutes=5)
    move(client, officer_headers, advance_hours=1)
    assert repo.get_grievance(case["grievance_id"])["sla_alert_status"] != "BREACHED"


@pytest.mark.parametrize("body", [{}, {"advance_hours": -1}, {"advance_hours": 0}, {"advance_hours": 9e9}, {"advance_hours": 1, "reset": True}])
def test_the_clock_takes_only_a_sensible_move(client, officer_headers, body):
    assert move(client, officer_headers, **body).status_code == 422


def test_only_the_district_head_moves_the_clock(client, citizen_headers, login, repo):
    for headers in (citizen_headers, login("department_officer", department_id="D001"), login("grievance_officer")):
        assert move(client, headers, advance_hours=5).status_code == 403
    assert client.post("/api/extensions/clock", json={"advance_hours": 5}).status_code == 401
    assert clock.shift(repo) == timedelta(0)


def test_the_clock_is_refused_in_production(client, officer_headers, repo, settings):
    move(client, officer_headers, advance_hours=48)
    settings.app_env = "production"
    assert move(client, officer_headers, advance_hours=5).status_code == 403
    assert clock.shift(repo) == timedelta(0), "a shift that is left over counts for nothing"


# ------------------------------------------------------------------ hooks
def test_every_event_reaches_its_hook_after_saving(client, citizen_headers, officer_headers, own_hooks):
    seen: list[tuple] = []
    hooks.on("case_filed")(lambda repo, cfg, case: seen.append(("filed", repo.get_grievance(case["grievance_id"])["status"] != "")))
    hooks.on("status_changed")(
        lambda repo, cfg, case, before: seen.append((before, case["status"], repo.get_grievance(case["grievance_id"])["status"]))
    )
    hooks.on("disputed")(lambda repo, cfg, case: seen.append(("disputed", case["dispute_count"])))
    gid = submit(client, citizen_headers, "Large pothole on main road", "C001").json()["grievance_id"]
    path = f"/api/grievances/{gid}"
    client.patch(f"{path}/status", headers=officer_headers, json={"status": "Resolved", "resolution_text": "Hole filled"})
    client.post(f"{path}/dispute", headers=citizen_headers, json={"action": "dispute", "reason": "Still there"})
    client.patch(f"{path}/status", headers=officer_headers, json={"status": "Resolved", "resolution_text": "Filled again"})
    client.post(f"{path}/dispute", headers=citizen_headers, json={"action": "confirm"})
    assert seen[0] == ("filed", True) and ("disputed", 1) in seen
    changes = [row for row in seen if len(row) == 3]
    assert [row[1] for row in changes] == ["Resolved", "Disputed", "Resolved", "Closed"]
    assert all(row[1] == row[2] for row in changes) and changes[1][0] == "Resolved"


def test_one_failing_hook_stops_nothing(client, citizen_headers, own_hooks, caplog):
    seen: list[str] = []

    @hooks.on("case_filed")
    def broken(repo, cfg, case):
        case["status"] = "Closed"
        raise RuntimeError("a private name")

    hooks.on("case_filed")(lambda repo, cfg, case: seen.append(case["status"]))
    answer = submit(client, citizen_headers, "Large pothole on main road", "C001")
    assert answer.status_code == 201 and seen == [answer.json()["status"]] and seen != ["Closed"]
    assert "RuntimeError" in caplog.text and "a private name" not in caplog.text


def test_nothing_is_told_when_saving_fails(repo, ticket, own_hooks):
    seen: list[str] = []
    hooks.on("status_changed")(lambda repo, cfg, case, before: seen.append(before))
    with pytest.raises(RuntimeError), repo.transaction():
        repo.update_grievance(ticket["grievance_id"], {"status": "Escalated"}, only_if={"status": ticket["status"]})
        raise RuntimeError("stop")
    assert seen == []


# ------------------------------------------------------------------ rules, loading, console, migrations
def test_the_rules_of_a_case(repo, ticket):
    rules = policy_link.rules_for(repo, repo.get_grievance(ticket["grievance_id"]))
    assert rules == {
        "department_id": ticket["department_id"], "sla_days": ticket["sla_days"], "evidence_mode": None, "escalation_hours": (24, 12),
    }


def test_an_extension_is_loaded_by_itself(tmp_path, monkeypatch, settings):
    folder = tmp_path / "sample_extension"
    folder.mkdir()
    (folder / "__init__.py").write_text("")
    (folder / "router.py").write_text("from fastapi import APIRouter\nrouter = APIRouter()\nrouter.get('/hello')(lambda: 'hi')\n")
    monkeypatch.setattr(extensions, "__path__", [*extensions.__path__, str(tmp_path)])
    app = FastAPI()
    assert "sample_extension" in extensions.load(app, settings)
    assert TestClient(app).get("/api/extensions/sample_extension/hello").json() == "hi"


def test_the_console_is_served_only_in_development(tmp_path, monkeypatch, settings):
    (tmp_path / "index.html").write_text("console")
    monkeypatch.setattr(extensions, "CONSOLE", tmp_path)
    assert TestClient(create_app(settings)).get("/extension-console/").text == "console"
    live = FastAPI()
    extensions.load(live, Settings(app_env="production"))
    assert TestClient(live).get("/extension-console/").status_code == 404


def test_only_the_reserved_migration_numbers_may_be_missing(tmp_path: Path):
    assert discover_migrations()[-1].version >= 20
    for number in [*range(1, 9), 10, 20]:
        (tmp_path / f"{number:03d}_x.sql").write_text("SELECT 1;")
    assert [m.version for m in discover_migrations(tmp_path)] == [*range(1, 9), 10, 20]
    (tmp_path / "022_x.sql").write_text("SELECT 1;")
    with pytest.raises(ValueError, match="Non-contiguous"):
        discover_migrations(tmp_path)
