"""Extension 7: a dispute or a missed deadline moves the case one level up, once, and nothing old is lost."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pytest

from app.extensions import clock, escalation, hooks, store
from tests.test_known_gaps import submit


@pytest.fixture()
def ticket(client, citizen_headers):
    return submit(client, citizen_headers, "Large pothole on main road", "C001").json()


def resolve(client, headers, gid, note="Hole filled with asphalt"):
    answer = client.patch(f"/api/grievances/{gid}/status", headers=headers, json={"status": "Resolved", "resolution_text": note})
    assert answer.status_code == 200, answer.text


def dispute(client, headers, gid, reason="Still broken"):
    return client.post(f"/api/grievances/{gid}/dispute", headers=headers, json={"action": "dispute", "reason": reason})


def move(client, headers, hours):
    answer = client.post("/api/extensions/clock", headers=headers, json={"advance_hours": hours})
    assert answer.status_code == 200, answer.text


def timeline(client, headers, gid):
    answer = client.get(f"/api/extensions/escalation/{gid}/timeline", headers=headers)
    assert answer.status_code == 200, answer.text
    return answer.json()


def steps(repo, gid):
    return [row["data"] for row in store.find(repo, "escalation_step", grievance_id=gid)]


def test_the_demo_check(client, citizen_headers, officer_headers, repo, ticket):
    """Dispute a resolution, then miss the supervisor's deadline: both steps and the whole story under one ID."""
    gid, filed = ticket["grievance_id"], repo.get_grievance(ticket["grievance_id"])
    assert timeline(client, officer_headers, gid)["owner"]["role"] == "department_officer"
    resolve(client, officer_headers, gid)
    assert dispute(client, citizen_headers, gid).status_code == 200
    now = timeline(client, officer_headers, gid)
    assert (now["level"], now["owner"]["role"]) == (1, "grievance_officer")
    left = datetime.fromisoformat(now["due_at"]) - clock.now(repo)
    assert timedelta(hours=23, minutes=55) < left <= timedelta(hours=24)

    move(client, officer_headers, 25)
    story = timeline(client, officer_headers, gid)
    assert (story["level"], story["owner"]["role"]) == (2, "district_head") and story["needs_person"] is None
    left = datetime.fromisoformat(story["due_at"]) - clock.now(repo)
    assert timedelta(hours=11, minutes=55) < left <= timedelta(hours=12)
    ups = [item for item in story["items"] if item["kind"] == "escalation"]
    assert [item["trigger"] for item in ups] == ["dispute", "missed"]
    assert ups[0]["old_due_at"] == story["original_due_at"] and ups[1]["old_due_at"] == now["due_at"]
    assert "Still broken" in ups[0]["reason"]
    assert story["items"][0]["kind"] == "filed"
    times = [datetime.fromisoformat(item["at"]) for item in story["items"]]
    assert times == sorted(times), "the story also stays in order when the clock was moved"

    case = repo.get_grievance(gid)
    assert (case["created_at"], case["due_at"], case["raw_complaint_text"]) == (filed["created_at"], filed["due_at"], filed["raw_complaint_text"])


def test_the_senior_officer_misses_it_and_a_person_is_asked_for_once(client, citizen_headers, officer_headers, repo, ticket):
    gid = ticket["grievance_id"]
    resolve(client, officer_headers, gid)
    dispute(client, citizen_headers, gid)
    move(client, officer_headers, 25)
    move(client, officer_headers, 13)
    flag = timeline(client, officer_headers, gid)["needs_person"]
    assert flag and flag["at"]
    move(client, officer_headers, 100)
    after = timeline(client, officer_headers, gid)
    assert after["needs_person"] == flag and after["level"] == 2
    assert sum(item["kind"] == "needs_person" for item in after["items"]) == 1


def test_one_check_moves_a_case_one_level_at_most(client, officer_headers, repo, ticket):
    move(client, officer_headers, 24 * 60)
    assert timeline(client, officer_headers, ticket["grievance_id"])["level"] == 1
    hooks.fire("sweep", repo, repo.settings, clock.now(repo))
    assert timeline(client, officer_headers, ticket["grievance_id"])["level"] == 1


def test_a_trigger_counts_once_also_at_the_same_time(client, citizen_headers, officer_headers, repo, settings, ticket):
    gid = ticket["grievance_id"]
    case = repo.get_grievance(gid)
    with ThreadPoolExecutor(8) as pool:
        moved = list(pool.map(
            lambda _: escalation.raise_level(repo, settings, case, trigger_key=f"{gid}|x|1", reason="Test"), range(8)
        ))
    assert moved.count(True) == 1 and len(steps(repo, gid)) == 1
    move(client, officer_headers, 24 * 60)
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda _: hooks.fire("sweep", repo, settings, clock.now(repo)), range(8)))
    assert len(steps(repo, gid)) == 2


def test_a_dispute_that_the_hook_missed_is_found_by_the_check(client, citizen_headers, officer_headers, repo, settings, ticket, monkeypatch):
    gid = ticket["grievance_id"]
    resolve(client, officer_headers, gid)
    with monkeypatch.context() as stopped:
        stopped.setattr(hooks, "_hooks", {event: [] for event in hooks.EVENTS})
        dispute(client, citizen_headers, gid)
    assert steps(repo, gid) == []
    for _ in range(2):
        hooks.fire("sweep", repo, settings, clock.now(repo))
    assert [step["trigger"] for step in steps(repo, gid)] == ["dispute"]


def test_a_finished_case_is_not_escalated(client, citizen_headers, officer_headers, repo, settings, ticket):
    gid = ticket["grievance_id"]
    resolve(client, officer_headers, gid)
    move(client, officer_headers, 24 * 60)
    assert steps(repo, gid) == []
    assert not escalation.raise_level(repo, settings, repo.get_grievance(gid), trigger_key="late", reason="x")
    assert dispute(client, citizen_headers, gid).status_code == 200
    assert escalation.raise_level(repo, settings, repo.get_grievance(gid), trigger_key="late", reason="x"), "it did not use up the key"


def test_too_many_disputes_ask_for_a_person(client, citizen_headers, officer_headers, repo, ticket):
    gid = ticket["grievance_id"]
    for number in range(5):
        resolve(client, officer_headers, gid)
        assert dispute(client, citizen_headers, gid, f"Still broken {number}").status_code == 200
    story = timeline(client, officer_headers, gid)
    assert story["level"] == 2 and story["needs_person"]
    resolve(client, officer_headers, gid)
    refused = dispute(client, citizen_headers, gid, "Broken again")
    assert refused.status_code == 409 and "person" in refused.json()["detail"]
    story = timeline(client, officer_headers, gid)
    assert sum(item["kind"] == "needs_person" for item in story["items"]) == 2, "the refused dispute is not lost"


def test_the_new_owner_is_told(client, citizen_headers, officer_headers, login, repo, ticket):
    gid = ticket["grievance_id"]
    supervisor = login("grievance_officer")
    assert client.get("/api/extensions/escalation", headers=supervisor).json() == []
    resolve(client, officer_headers, gid)
    dispute(client, citizen_headers, gid)
    mine = client.get("/api/extensions/escalation?mine=true", headers=supervisor).json()
    assert [row["grievance_id"] for row in mine] == [gid] and mine[0]["due_at"]
    assert client.get("/api/extensions/escalation?mine=true", headers=officer_headers).json() == []
    assert any(a["grievance_id"] == gid for a in client.get("/api/admin/supervisor-alerts", headers=supervisor).json())


def test_only_the_right_officers_read_the_story(client, citizen_headers, login, ticket):
    path = f"/api/extensions/escalation/{ticket['grievance_id']}/timeline"
    assert client.get(path).status_code == 401
    assert client.get(path, headers=citizen_headers).status_code == 403
    assert client.get(path, headers=login("field_worker", department_id="D001")).status_code == 403
    other = "D002" if ticket["department_id"] != "D002" else "D003"
    assert client.get(path, headers=login("department_officer", department_id=other)).status_code == 403
    assert client.get(path, headers=login("department_officer", department_id=ticket["department_id"])).status_code == 200


def test_a_protected_case_shows_no_words(client, citizen_headers, officer_headers, repo):
    case = submit(client, citizen_headers, "A man follows women near the college every evening", "C001").json()
    gid = case["grievance_id"]
    if not case["sensitive"]:
        with repo.transaction():
            repo.update_grievance(gid, {"sensitive": True, "identity_hiding": True})
    repo.update_grievance(gid, {"status": "Resolved"})
    dispute(client, citizen_headers, gid, "He still stands at Shivaji lane")
    text = client.get(f"/api/extensions/escalation/{gid}/timeline", headers=officer_headers).text
    text += client.get("/api/extensions/escalation", headers=officer_headers).text
    assert "Shivaji" not in text and "follows" not in text and "Vazirabad" not in text


def test_a_corrected_category_keeps_the_old_deadline_in_the_story(client, officer_headers, repo, ticket):
    gid = ticket["grievance_id"]
    before = timeline(client, officer_headers, gid)["original_due_at"]
    answer = client.patch(
        f"/api/grievances/{gid}/category", headers=officer_headers, json={"category_id": "C009", "reason": "It is a streetlight"}
    )
    assert answer.status_code == 200, answer.text
    assert timeline(client, officer_headers, gid)["original_due_at"] == before
