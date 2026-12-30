"""An appeal: the citizen says "No", names a reason, and a higher officer who did not close the case decides."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from app.extensions import clock
from app.services import case_lifecycle
from tests.test_chat import talk  # noqa: F401
from tests.test_known_gaps import submit

NOT_TOLD = "Issue remains unresolved per citizen feedback."


@pytest.fixture()
def case(client, citizen_headers):
    return submit(client, citizen_headers, "Large pothole on main road", "C001").json()


def resolve(client, headers, gid, **more):
    return client.patch(f"/api/grievances/{gid}/status", headers=headers, json={"status": "Resolved", "resolution_text": "Filled the hole", **more})


def appeal(client, headers, gid, **more):
    return client.post(f"/api/grievances/{gid}/dispute", headers=headers, json={"action": "dispute", **more})


def owner(client, headers, gid):
    story = client.get(f"/api/extensions/escalation/{gid}/timeline", headers=headers).json()
    return story["owner"]["role"], len([row for row in story["items"] if row["kind"] == "escalation"])


@pytest.mark.parametrize("code,words", list(case_lifecycle.APPEAL_REASONS.items()))
def test_every_reason_is_kept_in_words(client, citizen_headers, officer_headers, case, code, words):
    gid = case["grievance_id"]
    resolve(client, officer_headers, gid)
    plain = appeal(client, citizen_headers, gid, reason_code=code)
    assert plain.status_code == 200 and plain.json()["status"] == "Disputed" and plain.json()["dispute_reason"] == words
    resolve(client, officer_headers, gid)
    noted = appeal(client, citizen_headers, gid, reason_code=code, reason="Call me on 9876543210, the left side is open")
    assert noted.json()["dispute_reason"].startswith(f"{words}: ") and "9876543210" not in noted.json()["dispute_reason"]


def test_an_unknown_reason_is_refused_and_an_old_app_needs_none(client, citizen_headers, officer_headers, case):
    gid = case["grievance_id"]
    resolve(client, officer_headers, gid)
    assert appeal(client, citizen_headers, gid, reason_code="because").status_code == 422
    assert appeal(client, citizen_headers, gid).json()["dispute_reason"] == NOT_TOLD


def test_an_appeal_counts_once(client, citizen_headers, officer_headers, case):
    gid = case["grievance_id"]
    assert appeal(client, citizen_headers, gid, reason_code="partly").status_code == 409, "Nothing was decided yet"
    resolve(client, officer_headers, gid)
    for _ in range(2):
        assert appeal(client, citizen_headers, gid, reason_code="partly").status_code == 200
    assert appeal(client, citizen_headers, gid, reason_code="not_done").status_code == 409, "The first one is still open"
    assert client.post(f"/api/grievances/{gid}/dispute", headers=citizen_headers, json={"action": "confirm"}).status_code == 409
    assert owner(client, officer_headers, gid) == ("grievance_officer", 1)
    assert client.get(f"/api/grievances/{gid}", headers=citizen_headers).json()["dispute_count"] == 1


def test_a_closed_case_can_be_appealed_too(client, citizen_headers, officer_headers, case):
    gid = case["grievance_id"]
    resolve(client, officer_headers, gid)
    client.post(f"/api/grievances/{gid}/dispute", headers=citizen_headers, json={"action": "confirm"})
    again = appeal(client, citizen_headers, gid, reason_code="came_back")
    assert again.json()["status"] == "Disputed" and again.json()["grievance_id"] == gid


def test_nobody_decides_an_appeal_against_themselves(client, citizen_headers, login, case):
    gid = case["grievance_id"]
    supervisor, other, head = login("grievance_officer", full_name="Asha"), login("grievance_officer", full_name="Vikas"), login("district_head")
    assert resolve(client, supervisor, gid).status_code == 200
    appeal(client, citizen_headers, gid, reason_code="not_done")
    refused = resolve(client, supervisor, gid)
    assert refused.status_code == 409 and refused.json()["detail"] == case_lifecycle.SAME_PERSON
    assert client.patch(f"/api/grievances/{gid}/status", headers=supervisor, json={"status": "In Progress"}).status_code == 200
    assert resolve(client, other, gid).status_code == 200
    appeal(client, citizen_headers, gid, reason_code="not_done")
    assert resolve(client, head, gid).status_code == 200
    appeal(client, citizen_headers, gid, reason_code="not_done")
    assert resolve(client, head, gid).status_code == 200, "Nobody stands above the head of the district"


def test_the_citizen_sees_who_has_it_and_until_when(client, citizen_headers, officer_headers, repo, case):
    gid, path = case["grievance_id"], f"/api/grievances/{case['grievance_id']}"
    first = client.get(path, headers=citizen_headers).json()
    assert first["appeal"] is None
    for role, hours in (("grievance_officer", 24), ("district_head", 12)):
        resolve(client, officer_headers, gid)
        assert client.get(path, headers=citizen_headers).json()["appeal"] is None
        said = appeal(client, citizen_headers, gid, reason_code="partly").json()
        now = client.get(path, headers=citizen_headers).json()
        mine = client.get("/api/grievances/my", headers=citizen_headers).json()[0]
        assert said["appeal"] == now["appeal"] == mine["appeal"] and set(now["appeal"]) == {"role", "due_at"}
        left = datetime.fromisoformat(now["appeal"]["due_at"]) - clock.now(repo)
        assert now["appeal"]["role"] == role and timedelta(hours=hours - 1) < left <= timedelta(hours=hours)
        assert (now["created_at"], now["due_at"]) == (first["created_at"], first["due_at"]), "The first date and deadline stay"


def test_somebody_else_cannot_appeal(client, officer_headers, case):
    who = {"phone": "+919876500000", "code": "123456", "name": "Ravi"}
    client.post("/api/auth/citizen/otp/start", json={"phone": who["phone"]})
    other = {"Authorization": f"Bearer {client.post('/api/auth/citizen/otp/verify', json=who).json()['access_token']}"}
    resolve(client, officer_headers, case["grievance_id"])
    assert appeal(client, other, case["grievance_id"], reason_code="partly").status_code == 403


def test_a_protected_case_tells_no_words(client, citizen_headers, officer_headers):
    gid = submit(client, citizen_headers, "A man follows me at the bus stand", "C017").json()["grievance_id"]
    resolve(client, officer_headers, gid)
    appeal(client, citizen_headers, gid, reason_code="not_done", reason="He stands there again")
    for path in (f"/api/extensions/escalation/{gid}/timeline", "/api/extensions/escalation", "/api/admin/supervisor-alerts"):
        assert "stands there" not in client.get(path, headers=officer_headers).text


def test_the_chat_asks_why_and_the_answer_is_no_second_appeal(client, talk, officer_headers):
    gid = talk.file()["grievance_id"]
    resolve(client, officer_headers, gid)
    talk.say("माझ्या तक्रारीचं काय झालं?")
    asked = talk.tap(f"not_fixed:{gid}")
    assert [button["id"] for button in asked["buttons"]] == [f"{code}:{gid}" for code in case_lifecycle.APPEAL_REASONS]
    assert asked["buttons"][1]["label"] == "काम अर्धवट झाले"
    assert talk.cases()[0]["status"] == "Disputed", "The No counts, also when nobody answers the question"
    assert talk.tap(f"partly:{gid}")["case"]["stage"] == "reopened"
    talk.tap(f"not_done:{gid}")  # An old button, pressed later.
    case = talk.cases()[0]
    assert case["dispute_reason"] == "Only partly fixed" and case["dispute_count"] == 1
    assert owner(client, officer_headers, gid) == ("grievance_officer", 1)


def test_the_chat_keeps_the_own_words_beside_the_reason(client, talk, officer_headers):
    gid = talk.file()["grievance_id"]
    resolve(client, officer_headers, gid)
    talk.say("माझ्या तक्रारीचं काय झालं?")
    talk.say("नाही, एक दिवस पाणी आलं आणि परत बंद झालं")
    talk.tap(f"came_back:{gid}")
    said = talk.cases()[0]["dispute_reason"]
    assert said.startswith("The problem came back: ") and "परत बंद" in said


def test_after_three_departments_only_the_road_goes_back(client, citizen_headers, login):
    gid = submit(client, citizen_headers, "A burst pipe damaged the road and the streetlight", "C003").json()["grievance_id"]
    supervisor, head, path = login("grievance_officer"), login("district_head"), f"/api/extensions/tasks/{gid}"
    client.post(path, headers=supervisor, json={"accept_proposal": True})
    desks = {name: login("department_officer", department_id=office) for name, office in (("pipe", "D002"), ("road", "D001"), ("light", "D005"))}

    def work(name, desk):
        assert client.post(f"{path}/{name}/start", headers=desks[desk]).status_code == 200
        assert client.post(f"{path}/{name}/done", headers=desks[desk], json={"note": "Repaired and checked"}).status_code == 200

    for name in desks:
        work(name, name)
    assert resolve(client, desks["pipe"], gid).status_code == 200
    appeal(client, citizen_headers, gid, reason_code="partly", reason="The road is still open")
    again = client.post(path, headers=supervisor, json={"tasks": [{"task_id": "road-2", "title": "Repair the road", "department_id": "D001", "days": 1}]})
    assert [task["status"] for task in again.json()["tasks"]] == ["done", "done", "done", "ready"]
    assert resolve(client, supervisor, gid).status_code == 409, "The road is not done yet"
    work("road-2", "road")
    assert resolve(client, supervisor, gid).status_code == 200
    appeal(client, citizen_headers, gid, reason_code="not_done")
    assert resolve(client, supervisor, gid).status_code == 409 and owner(client, head, gid)[0] == "district_head"
    assert resolve(client, head, gid).status_code == 200
    closed = client.post(f"/api/grievances/{gid}/dispute", headers=citizen_headers, json={"action": "confirm"}).json()
    assert closed["status"] == "Closed" and closed["grievance_id"] == gid
