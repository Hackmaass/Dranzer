"""One repair, several people who reported the problem: each of them is asked whether it is really fixed."""

from __future__ import annotations

import pytest

from app.agents import case_officer
from app.services.case_lifecycle import said_by_reporters
from tests.test_case_officer import agent, alerts, reports, steps  # noqa: F401
from tests.test_chat import Talk
from tests.test_delivery import SECRET, _routine
from tests.test_known_gaps import submit

HOLE = "Large pothole on the road near the bus stand"
NOTE = "Hole filled with asphalt. Spoke to Mr Kulkarni of house 12."


def report_it(client, headers, text=HOLE, category="C001", **more):
    answer = submit(client, headers, text, category, **more)
    assert answer.status_code == 201, answer.text
    return answer.json()["grievance_id"]


def person(client, phone):
    client.post("/api/auth/citizen/otp/start", json={"phone": phone})
    answer = client.post("/api/auth/citizen/otp/verify", json={"phone": phone, "code": "123456", "name": "Test Person"})
    return {"Authorization": f"Bearer {answer.json()['access_token']}"}


@pytest.fixture()
def second(client):
    return person(client, "+919811111112")


def works_on(client, officer_headers, gid, status="In Progress", **more):
    answer = client.patch(f"/api/grievances/{gid}/status", headers=officer_headers, json={"status": status, **more})
    assert answer.status_code == 200, answer.text


def repaired(client, officer_headers, gid):
    works_on(client, officer_headers, gid)
    works_on(client, officer_headers, gid, "Resolved", resolution_text=NOTE)


def answers(client, headers, gid, action, **more):
    answer = client.post(f"/api/grievances/{gid}/dispute", headers=headers, json={"action": action, **more})
    assert answer.status_code == 200, answer.text


def test_the_second_person_is_asked_too_and_each_case_stays_its_own(client, citizen_headers, second, officer_headers, repo):
    a, b = report_it(client, citizen_headers), report_it(client, second)
    repaired(client, officer_headers, a)
    other = repo.get_grievance(b)
    assert other["status"] == "Resolved" and other["resolved_at"]
    assert any("Resolved" in row["message_body"] for row in repo.list_notifications(b))
    line = next(row for row in repo.list_audit_logs(b) if row["action"] == "LINKED_REPORTER_ASKED")
    assert line["actor"] == "AI_SYSTEM" and a in line["decision_summary"]
    # One answer never speaks for another person.
    answers(client, citizen_headers, a, "confirm")
    assert repo.get_grievance(a)["status"] == "Closed" and repo.get_grievance(b)["status"] == "Resolved"
    answers(client, second, b, "dispute", reason="My side of the road is still broken")
    assert repo.get_grievance(b)["status"] == "Disputed" and repo.get_grievance(a)["status"] == "Closed"


@pytest.mark.parametrize("language,word", [("en", "Another person"), ("mr", "दुसऱ्या"), ("hi", "किसी और")])
def test_the_note_about_one_person_is_not_shown_to_another(client, citizen_headers, second, officer_headers, repo, language, word):
    a, b = report_it(client, citizen_headers), report_it(client, second, original_language=language)
    repaired(client, officer_headers, a)
    seen = client.get(f"/api/grievances/{b}", headers=second)
    assert word in seen.json()["resolution_text"]
    assert "Kulkarni" not in seen.text and a not in seen.text


def test_the_chat_asks_the_second_person_with_buttons(client, citizen_headers, second, officer_headers):
    a, b = report_it(client, citizen_headers), report_it(client, second)
    talk = Talk(client, second, "en")
    talk.history()
    repaired(client, officer_headers, a)
    assert f"not_fixed:{b}" in str(talk.history())


def test_the_departments_report_asks_everybody_with_and_without_the_agent(client, citizen_headers, second, settings, repo, monkeypatch):
    monkeypatch.setattr(settings, "work_order_webhook_secret", SECRET)
    for on in (False, True):
        monkeypatch.setattr(settings, "case_officer", on)
        a = _routine(client, citizen_headers, settings)["grievance_id"]
        case = repo.get_grievance(a)
        b = report_it(client, second, case["raw_complaint_text"], broad_location_locality=case["broad_location_locality"])
        case_officer.finish()
        assert repo.get_grievance(a)["duplicate_group_id"] == repo.get_grievance(b)["duplicate_group_id"] is not None
        if on:
            reports(client, repo, a, "Work done.")
            assert repo.get_grievance(b)["status"] == "In Review"  # A weak report reaches nobody.
        reports(client, repo, a, "Pothole filled with asphalt.")
        assert repo.get_grievance(b)["status"] == "Resolved"
        for gid in (a, b):
            repo.update_grievance(gid, {"duplicate_group_id": None, "status": "Closed"})


def test_a_dismissed_group_or_a_case_taken_out_is_left_alone(client, citizen_headers, second, officer_headers, repo):
    a, b = report_it(client, citizen_headers), report_it(client, second)
    group = str(repo.get_grievance(a)["duplicate_group_id"])
    repo.update_duplicate_group_status(group, "DISMISSED")
    repaired(client, officer_headers, a)
    assert repo.get_grievance(b)["status"] == "In Review"


@pytest.mark.parametrize(
    "change",
    [{"status": "Closed"}, {"status": "Disputed"}, {"department_id": "D002"}, {"sensitive": True},
     {"policy_gate_reason": "INTEGRITY_HOLD: x"}, {"policy_gate_reason": "SAFETY_SCREEN_HOLD: x"}],
)
def test_a_finished_disputed_moved_or_protected_case_is_left_alone(client, citizen_headers, second, officer_headers, repo, change):
    a, b = report_it(client, citizen_headers), report_it(client, second)
    before = repo.update_grievance(b, change)["status"]
    repaired(client, officer_headers, a)
    assert repo.get_grievance(b)["status"] == before


def test_a_person_without_a_number_is_asked_as_well(client, citizen_headers, second, officer_headers, repo):
    a, b = report_it(client, citizen_headers), report_it(client, second, anonymous=True)
    assert repo.get_grievance(b)["identity_hiding"]
    repaired(client, officer_headers, a)
    assert repo.get_grievance(b)["status"] == "Resolved"
    assert all("protected" in row["recipient_masked"] for row in repo.list_notifications(b))


def test_the_supervisor_reads_what_everybody_said(agent, client, citizen_headers, second, officer_headers, repo):  # noqa: F811
    a, b = report_it(client, citizen_headers), report_it(client, second)
    c = report_it(client, person(client, "+919811111113"))
    repaired(client, officer_headers, a)
    answers(client, citizen_headers, a, "confirm")
    answers(client, second, b, "dispute", reason="Still broken")
    assert "brief_human" in steps(repo, b)
    says = next(r["decision_summary"] for r in repo.list_audit_logs(b) if r["action"] == "AGENT_BRIEF_HUMAN")
    assert "Of 3 reports: 1 says fixed, 1 says not fixed, 1 has not answered." in says
    assert said_by_reporters(repo, repo.get_grievance(c)) == {"reports": 3, "fixed": 1, "not_fixed": 1}
    assert alerts(repo, b)
    # The department never wrote the sentence that this person read, so the next order does not say so.
    ask = repo.list_work_orders(b)[0]["webhook_payload"]["ask"]
    assert "Still broken" in ask and "Your report said" not in ask
