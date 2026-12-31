"""Messages that go out by themselves. Nothing here reaches the internet: Twilio, Gmail and the department are stand-ins."""

from __future__ import annotations

import json
import time

import pytest

from app.extensions import escalation, hooks, messages, store
from app.services import webhook_service
from tests.extensions.test_escalation import dispute, move, resolve
from tests.test_known_gaps import submit

PHONE = "+919876543210"  # The number of ``citizen_headers``, checked with a code.
BOSS = "+919811112222"


def outgoing(repo, gid):
    return [n for n in repo.list_notifications(grievance_id=gid) if ":SEND:" in (n.get("dedupe_key") or "")]


def alerts(repo):
    return [n for n in repo.list_notifications() if (n.get("dedupe_key") or "").startswith("ALERT:")]


@pytest.fixture()
def live(settings, monkeypatch):
    """Live mode with made-up keys. What would go to Twilio and Gmail lands in two lists."""
    for name, value in {
        "notification_mode": "live", "twilio_account_sid": "AC1", "twilio_auth_token": "t", "twilio_from_number": "+15550001111",
        "twilio_whatsapp_from": "+14155238886", "test_contacts": f"{PHONE},{BOSS}", "gmail_address": "desk@example.org",
        "gmail_app_password": "pw", "supervisor_phones": BOSS, "supervisor_emails": "head@example.org",
    }.items():
        setattr(settings, name, value)
    sent = {"twilio": [], "mail": [], "answer": 201}

    class Answer:
        def __init__(self, code):
            self.status_code, self.is_success, self.is_client_error = code, code < 300, 400 <= code < 500

    def post(url, data, **_more):
        sent["twilio"].append(data)
        return Answer(sent["answer"] if data["To"].startswith("whatsapp:") else 201)

    monkeypatch.setattr(messages.httpx, "post", post)
    monkeypatch.setattr(messages, "_mail", lambda cfg, to, subject, text, key: sent["mail"].append((to, subject, text)) or "LIVE_SENT")
    monkeypatch.setattr("app.services.case_lifecycle.call_by_itself", lambda *_: None)
    return sent


# ------------------------------------------------------------------ the citizen
def test_every_change_is_told_once_in_the_language_of_the_case(client, citizen_headers, officer_headers, repo, settings):
    settings.simulate_updates = True
    gid = submit(client, citizen_headers, "Large pothole on main road", "C001").json()["grievance_id"]
    before = len(outgoing(repo, gid))
    assert before == 1, "the confirmation"
    resolve(client, officer_headers, gid)
    told = outgoing(repo, gid)
    assert len(told) == 2 and {n["status"] for n in told} == {"SIMULATED_SENT"}
    messages.tell_citizen(repo, repo.settings, repo.get_grievance(gid))
    assert len(outgoing(repo, gid)) == 2
    assert all(gid in n["message_body"] and "987654" not in n["recipient_masked"] for n in told)


def test_live_it_goes_by_whatsapp(client, citizen_headers, repo, live):
    gid = submit(client, citizen_headers, "Large pothole on main road", "C001").json()["grievance_id"]
    messages.finish()
    assert [m["To"] for m in live["twilio"]] == [f"whatsapp:{PHONE}"] and live["twilio"][0]["From"] == "whatsapp:+14155238886"
    assert outgoing(repo, gid)[0]["status"] == "LIVE_SENT"


def test_when_whatsapp_refuses_it_goes_by_sms(client, citizen_headers, repo, live):
    live["answer"] = 400
    gid = submit(client, citizen_headers, "Large pothole on main road", "C001").json()["grievance_id"]
    messages.finish()
    assert [m["To"] for m in live["twilio"]] == [f"whatsapp:{PHONE}", PHONE]
    assert outgoing(repo, gid)[0]["status"] == "LIVE_SENT"


def test_nobody_outside_of_the_list_gets_a_message(client, citizen_headers, repo, live, settings):
    settings.test_contacts = BOSS
    gid = submit(client, citizen_headers, "Large pothole on main road", "C001").json()["grievance_id"]
    messages.finish()
    assert not live["twilio"] and outgoing(repo, gid)[0]["status"] == "SIMULATED_SENT"


def test_a_protected_case_is_never_told_outside_of_the_app(client, citizen_headers, officer_headers, repo, live):
    gid = submit(client, citizen_headers, "A child is made to work and is beaten", "C018").json()["grievance_id"]
    messages.finish()
    assert not outgoing(repo, gid) and not live["twilio"]


# ------------------------------------------------------------------ the supervisors
def test_a_late_case_reaches_the_phone_and_the_mail_of_the_supervisor_once(client, citizen_headers, officer_headers, repo, live):
    gid = submit(client, citizen_headers, "Large pothole on main road", "C001").json()["grievance_id"]
    messages.finish()
    live["twilio"].clear()
    move(client, officer_headers, 24 * 5 + 1)
    messages.finish()
    texts = [m["Body"] for m in live["twilio"] if BOSS in m["To"]]
    assert texts and all(gid in text and "pothole" not in text.lower() for text in texts)
    assert {to for to, _, _ in live["mail"]} == {"head@example.org"}
    count = len(texts)
    hooks.fire("sweep", repo, repo.settings, None)
    messages.finish()
    assert len([m for m in live["twilio"] if BOSS in m["To"]]) == count


def test_many_alerts_at_once_are_one_message(client, citizen_headers, officer_headers, repo, settings):
    settings.supervisor_phones = BOSS
    ids = [submit(client, citizen_headers, f"Pothole number {n} on road {n}", "C001").json()["grievance_id"] for n in range(5)]
    for gid in ids:
        escalation.raise_level(repo, settings, repo.get_grievance(gid), trigger_key=f"{gid}|x", reason="test")
    messages.tell_supervisors(repo, settings)
    assert len(alerts(repo)) == 1 and "5 complaints need you" in alerts(repo)[0]["message_body"]


def test_without_a_contact_nothing_is_written_down(client, citizen_headers, officer_headers, repo):
    submit(client, citizen_headers, "Large pothole on main road", "C001")
    move(client, officer_headers, 24 * 5 + 1)
    assert not alerts(repo)


# ------------------------------------------------------------------ the department
@pytest.fixture()
def department(client, settings, monkeypatch):
    """The mock department of this server, reached through the real sender and the real signature."""
    settings.work_order_webhook_url = "http://department/api/extensions/messages/mock-department"
    settings.work_order_webhook_secret = "a-secret-of-this-test"

    class Line:
        def __init__(self, **_):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def post(self, url, content, headers):
            return client.post(url.removeprefix("http://department"), content=content, headers=headers)

    monkeypatch.setattr(webhook_service.httpx, "Client", Line)


def inbox(client, headers):
    return client.get("/api/extensions/messages/mock-department", headers=headers).json()


def test_routed_resolved_and_escalated_all_reach_the_department(client, citizen_headers, officer_headers, repo, department):
    gid = submit(client, citizen_headers, "Large pothole on main road", "C001").json()["grievance_id"]
    client.patch(f"/api/grievances/{gid}/status", headers=officer_headers, json={"status": "In Progress"})
    resolve(client, officer_headers, gid)
    assert dispute(client, citizen_headers, gid).status_code == 200
    for _ in range(50):
        messages.finish()
        kinds = [item["kind"] for item in reversed(inbox(client, officer_headers))]
        if {"work_order", "resolved", "escalated"} <= set(kinds):
            break
        time.sleep(0.1)
    assert {"work_order", "resolved", "escalated"} <= set(kinds)
    for item in inbox(client, officer_headers):
        assert "9876543210" not in json.dumps(item)
    assert {e["event"]: e["delivery"] for e in client.get(f"/api/extensions/messages/department/{gid}", headers=officer_headers).json()} == {
        "resolved": "DELIVERED", "escalated": "DELIVERED"
    }


def test_the_mock_department_takes_only_signed_orders_and_only_here(client, officer_headers, settings, department):
    url = "/api/extensions/messages/mock-department"
    assert client.post(url, json={"work_order_id": "x"}).status_code == 401
    settings.app_env = "production"
    assert client.post(url, json={"work_order_id": "x"}).status_code == 404
    assert client.get(url, headers=officer_headers).status_code == 404


def test_without_a_department_address_the_event_is_marked_as_simulated(client, citizen_headers, officer_headers, repo):
    gid = submit(client, citizen_headers, "Large pothole on main road", "C001").json()["grievance_id"]
    resolve(client, officer_headers, gid)
    assert [row["data"]["delivery"] for row in store.find(repo, "department_event", grievance_id=gid)] == ["SIMULATED_SENT"]


def test_the_page_shows_what_would_go_out_without_a_whole_number(client, officer_headers, live):
    answer = client.get("/api/extensions/messages/channels", headers=officer_headers).json()
    assert answer["live"] and answer["whatsapp"] and answer["sms"] and answer["mail"]
    assert BOSS not in json.dumps(answer)
