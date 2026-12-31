"""A3: attacks on extensions 3, 5 and 7. Two at once, a restart in the middle, jumps of the clock, circles, no right."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest

from app.extensions import clock, escalation, hooks, silence, store
from app.extensions.sweep import run_checks
from app.services.case_lifecycle import LifecycleError, reopen_for_citizen
from tests.test_known_gaps import submit


@pytest.fixture()
def gid(client, citizen_headers):
    return submit(client, citizen_headers, "Large pothole on main road", "C001").json()["grievance_id"]


def solve(client, headers, gid):
    answer = client.patch(f"/api/grievances/{gid}/status", headers=headers, json={"status": "Resolved", "resolution_text": "Hole filled"})
    assert answer.status_code == 200, answer.text


def dispute(client, headers, gid, reason="Still there"):
    return client.post(f"/api/grievances/{gid}/dispute", headers=headers, json={"action": "dispute", "reason": reason})


def move(client, headers, hours):
    assert client.post("/api/extensions/clock", headers=headers, json={"advance_hours": hours}).status_code == 200


def steps(client, headers, gid):
    items = client.get(f"/api/extensions/escalation/{gid}/timeline", headers=headers).json()["items"]
    return [item for item in items if item["kind"] == "escalation"]


def test_the_same_dispute_from_eight_places_at_once(client, citizen_headers, officer_headers, repo, gid):
    solve(client, officer_headers, gid)
    case = repo.get_grievance(gid)

    def press(_):
        try:
            return bool(reopen_for_citizen(repo, case, who="citizen", action="CITIZEN_DISPUTED_REOPENED", reason="Still there"))
        except LifecycleError:
            return False

    with ThreadPoolExecutor(8) as pool:
        won = list(pool.map(press, range(8)))
    assert sum(won) == 1 and repo.get_grievance(gid)["dispute_count"] == 1
    assert [item["trigger"] for item in steps(client, officer_headers, gid)] == ["dispute"]
    assert silence.waiting_for(repo, gid) is None


def test_a_second_click_on_dispute_is_one_dispute(client, citizen_headers, officer_headers, repo, gid):
    solve(client, officer_headers, gid)
    codes = [dispute(client, citizen_headers, gid).status_code for _ in range(3)]
    assert codes[0] == 200 and repo.get_grievance(gid)["dispute_count"] == 1
    assert len(steps(client, officer_headers, gid)) == 1


def test_the_server_stops_after_saving_and_before_the_hooks(client, citizen_headers, officer_headers, repo, settings, gid, monkeypatch):
    """The dispute is saved, then the power fails. The next check does the missed part, and only once."""
    with monkeypatch.context() as off:
        off.setattr(hooks, "fire", lambda *args, **kwargs: None)
        for name in ("app.db", "app.services.case_lifecycle", "app.routers.grievances"):
            module = __import__(name, fromlist=["x"])
            if hasattr(module, "fire"):
                off.setattr(module, "fire", lambda *args, **kwargs: None)
        solve(client, officer_headers, gid)
    assert silence.waiting_for(repo, gid) is None, "the hook did not run"
    for _ in range(3):
        run_checks(repo, settings)
    assert silence.waiting_for(repo, gid)["question"] == "fixed"
    assert len(store.find(repo, silence.WAIT, grievance_id=gid)) == 1


def test_a_jump_of_60_days_moves_one_level_in_each_check(client, citizen_headers, officer_headers, repo, settings, gid):
    first = repo.get_grievance(gid)
    move(client, officer_headers, 24 * 60)
    assert len(steps(client, officer_headers, gid)) <= 1
    for _ in range(6):
        run_checks(repo, settings)
    assert len(steps(client, officer_headers, gid)) == 1, "the new owner gets the new deadline first"
    for _ in range(4):
        move(client, officer_headers, 30)
    story = client.get(f"/api/extensions/escalation/{gid}/timeline", headers=officer_headers).json()
    assert story["level"] == 2 and story["needs_person"] and len(steps(client, officer_headers, gid)) == 2
    now = repo.get_grievance(gid)
    assert (now["created_at"], now["due_at"], now["status"]) == (first["created_at"], first["due_at"], first["status"])


def test_the_clock_never_goes_back_into_a_second_escalation(client, citizen_headers, officer_headers, repo, settings, gid):
    solve(client, officer_headers, gid)
    dispute(client, citizen_headers, gid)
    move(client, officer_headers, 25)
    before = [(item["trigger"], item["old_due_at"]) for item in steps(client, officer_headers, gid)]
    client.post("/api/extensions/clock", headers=officer_headers, json={"reset": True})
    move(client, officer_headers, 25)
    run_checks(repo, settings)
    assert [(item["trigger"], item["old_due_at"]) for item in steps(client, officer_headers, gid)][: len(before)] == before
    assert len({row["key"] for row in store.find(repo, escalation.STEP, grievance_id=gid)}) == len(store.find(repo, escalation.STEP, grievance_id=gid))


def plan(client, headers, gid):
    path = f"/api/extensions/tasks/{gid}"
    assert client.post(path, headers=headers, json={"tasks": [
        {"task_id": "fix", "title": "Repair the place", "department_id": "D001"}]}).status_code == 200
    return path


def test_a_circle_of_three_departments_stops(client, officer_headers, gid):
    path = plan(client, officer_headers, gid)
    for there in ("D002", "D005", "D001"):
        answer = client.post(f"{path}/fix/transfer", headers=officer_headers, json={"department_id": there, "reason": "Not our work"})
        assert answer.status_code == 200, answer.text
    assert answer.json()["status"] == "stopped" and len(answer.json()["transfers"]) == 3
    assert client.post(f"{path}/fix/transfer", headers=officer_headers, json={"department_id": "D002", "reason": "Again"}).status_code == 409
    assert client.get(path, headers=officer_headers).json()["can_be_resolved"] is False


def test_transfers_at_the_same_time_lose_none(client, officer_headers, repo, settings, gid):
    from app.extensions import tasks

    plan(client, officer_headers, gid)

    def send(there):
        try:
            tasks.transfer(repo, settings, gid, "fix", there, who="Officer", reason="Not our work")
            return 1
        except tasks.TaskError:
            return 0

    with ThreadPoolExecutor(6) as pool:
        done = sum(pool.map(send, ["D002", "D005", "D003", "D002", "D005", "D003"]))
    task = tasks.tasks_of(repo, gid)[0]
    assert len(task["transfers"]) <= done
    chain = [(move["from"], move["to"]) for move in task["transfers"]]
    assert all(one[1] == two[0] for one, two in zip(chain, chain[1:])) and chain[0][0] == "D001"


def test_a_late_dispute_of_a_closed_case(client, citizen_headers, officer_headers, repo, gid):
    solve(client, officer_headers, gid)
    assert client.post(f"/api/grievances/{gid}/dispute", headers=citizen_headers, json={"action": "confirm"}).status_code == 200
    move(client, officer_headers, 24 * 90)
    answer = dispute(client, citizen_headers, gid)
    case = repo.get_grievance(gid)
    # Either it opens the same case again with one step, or it is refused and nothing at all happens.
    if answer.status_code == 200:
        assert case["status"] == "Disputed" and len(steps(client, officer_headers, gid)) == 1
    else:
        assert answer.status_code == 409 and case["status"] == "Closed" and steps(client, officer_headers, gid) == []


def test_nobody_without_the_right_gets_anything(client, citizen_headers, officer_headers, login, repo, gid):
    plan(client, officer_headers, gid)
    before = repo.get_grievance(gid)
    stranger = login("department_officer", department_id="D002")
    worker = login("field_worker", department_id="D001")
    tahsildar = login("tahsildar", taluka="Nanded")
    base = f"/api/extensions/tasks/{gid}"
    tries = [
        ("POST", f"{base}/fix/decide", {"reason": "I say so"}),
        ("POST", f"{base}/fix/done", {"note": "Done by me"}),
        ("POST", f"{base}/fix/transfer", {"department_id": "D005", "reason": "Away"}),
        ("POST", "/api/extensions/clock", {"advance_hours": 48}),
        ("POST", f"/api/extensions/silence/{gid}/ask", {"prompt": "Hello?"}),
        ("POST", f"/api/extensions/evidence/{gid}/decision", {"pair": "0" * 64, "decision": "accept", "reason": "Fine by me"}),
        ("POST", f"/api/extensions/hotspots/{'0' * 64}/decision", {"decision": "accept", "reason": "Fine by me"}),
    ]
    for headers in (stranger, worker, tahsildar, citizen_headers, {}):
        for method, path, body in tries:
            assert client.request(method, path, headers=headers, json=body).status_code in {401, 403, 404}, path
    for path in (f"/api/extensions/escalation/{gid}/timeline", f"/api/extensions/evidence/{gid}", f"/api/extensions/silence/{gid}"):
        assert client.get(path, headers=stranger).status_code == 403 and client.get(path, headers=citizen_headers).status_code == 403
    after = repo.get_grievance(gid)
    assert {k: after[k] for k in ("status", "department_id", "due_at")} == {k: before[k] for k in ("status", "department_id", "due_at")}
    assert clock.now(repo) - after["created_at"] < timedelta(hours=1), "the clock did not move"
