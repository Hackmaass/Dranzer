"""A doubtful photo of a repair keeps the case open for a person, whoever sends it. The reviewer here is a stand-in."""

from __future__ import annotations

import base64
from datetime import datetime
import json

import pytest

from app.extensions import join, store
from app.services.webhook_service import sign_webhook
from tests.test_delivery import SECRET
from tests.test_known_gaps import submit
from tests.test_photo_proof import jpeg, street, upload


@pytest.fixture()
def verdict(monkeypatch):
    """``verdict("needs_review")`` sets the next answer. ``seen`` collects what the reviewer got."""
    state = {"answer": {"verdict": "plausible"}, "seen": []}

    def review(repo, case, before, after):
        state["seen"].append((before, after))
        if isinstance(state["answer"], Exception):
            raise state["answer"]
        return state["answer"]

    monkeypatch.setattr(join, "reviewer", lambda: review)

    def choose(answer):
        state["answer"] = answer if isinstance(answer, Exception) else {
            "verdict": answer, "matched": [], "suspicious": ["It looks like another place."], "uncertain": []}
        return state["seen"]

    return choose


@pytest.fixture()
def gid(client, citizen_headers, officer_headers):
    gid = submit(client, citizen_headers, "Large pothole on main road", "C001").json()["grievance_id"]
    assert client.patch(f"/api/grievances/{gid}/status", headers=officer_headers, json={"status": "In Progress"}).status_code == 200
    return gid


@pytest.fixture()
def desk(login):
    return login("department_officer", department_id="D001")


def resolve(client, headers, gid, seed=None):
    body = {"status": "Resolved", "resolution_text": "Hole filled with asphalt"}
    if seed is not None:
        body["after_attachment_id"] = upload(client, headers, jpeg(street(seed)))
    return client.patch(f"/api/grievances/{gid}/status", headers=headers, json=body)


@pytest.mark.parametrize("doubt", ["needs_review", "more_evidence", "something else", RuntimeError("broken")])
def test_a_doubtful_photo_keeps_the_case_open_until_a_supervisor_looked(client, desk, officer_headers, repo, gid, verdict, doubt):
    seen = verdict(doubt)
    answer = resolve(client, desk, gid, 11)
    assert answer.status_code == 200 and answer.json()["status"] == "In Review"
    assert seen[0][0] is None and seen[0][1]["object_key"], "the reviewer gets the saved rows of the photos"
    assert repo.get_grievance(gid)["after_image_url"], "the photo is kept"
    assert not any("Resolved" in row["message_body"] for row in repo.list_notifications(gid)), "the citizen is not told that it is fixed"
    assert any(alert["grievance_id"] == gid for alert in repo.list_supervisor_alerts())
    assert resolve(client, desk, gid).status_code == 409
    assert resolve(client, officer_headers, gid).json()["status"] == "Resolved"


def test_a_plausible_photo_goes_on_and_replaces_a_doubtful_one(client, desk, repo, gid, verdict):
    verdict("needs_review")
    assert resolve(client, desk, gid, 11).json()["status"] == "In Review"
    verdict("plausible")
    assert resolve(client, desk, gid, 12).json()["status"] == "Resolved"
    assert len(store.find(repo, join.REVIEW, grievance_id=gid)) == 2, "the first review stays"


@pytest.mark.parametrize("agent", [False, True])
@pytest.mark.parametrize("answer, status", [("needs_review", "In Progress"), ("plausible", "Resolved")])
def test_the_photo_of_a_department_system(client, settings, monkeypatch, repo, gid, verdict, agent, answer, status):
    from app.agents import case_officer

    monkeypatch.setattr(settings, "work_order_webhook_secret", SECRET)
    monkeypatch.setattr(settings, "case_officer", agent)
    verdict(answer)
    order = next(o for o in repo.list_work_orders(gid) if o["dispatch_status"] != "HELD_FOR_OFFICER")
    body = json.dumps({"summary": "Pothole filled with asphalt", "photo": base64.b64encode(jpeg(street(13))).decode()}).encode()
    stamp = str(int(datetime.now().timestamp()))
    sent = client.post(f"/api/webhooks/work-orders/{order['work_order_id']}/complete", content=body, headers={
        "X-Nivaran-Timestamp": stamp, "X-Nivaran-Signature": sign_webhook(body, stamp, SECRET)})
    case_officer.finish()
    assert sent.status_code == 200, sent.text
    assert repo.get_grievance(gid)["status"] == status
    report = next(row for row in repo.list_audit_logs(gid) if row["action"] == "DEPARTMENT_REPORTED_COMPLETE")
    assert (report["policy_rule_applied"] == "OFFICER_CHECK_REQUIRED") == (answer == "needs_review")


def test_the_photo_of_a_field_worker_is_reviewed_too(client, login, desk, repo, gid, verdict):
    verdict("needs_review")
    worker, headers = login("field_worker", department_id="D001", want="both")
    client.patch(f"/api/grievances/{gid}/field-worker", headers=desk, json={"officer_id": worker["officer_id"], "instruction": "Fill it"})
    done = client.post(f"/api/field/cases/{gid}/done", headers=headers, json={
        "note": "Hole filled", "after_attachment_id": upload(client, headers, jpeg(street(14)))})
    assert done.status_code == 200, done.text
    assert resolve(client, desk, gid).status_code == 409 and repo.get_grievance(gid)["status"] == "In Progress"


def test_without_extension_4_nothing_changes(client, desk, repo, gid, monkeypatch):
    monkeypatch.setattr(join, "reviewer", lambda: None)
    assert resolve(client, desk, gid, 15).json()["status"] == "Resolved" and store.find(repo, join.REVIEW) == []
