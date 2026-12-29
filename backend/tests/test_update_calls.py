"""Outgoing update calls: a computer voice gives the update and asks one question. Everything here talks to a fake Twilio."""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
from types import SimpleNamespace
from urllib.parse import urlparse
from xml.etree import ElementTree

import httpx
import pytest

from app.services import update_calls
from tests.fake_ai import use_fake_sarvam
from tests.test_chat import Talk, anonymous, resolve
from tests.test_known_gaps import submit
from tests.test_updates import file_one, start_work

CITIZEN = "+919876543210"
TOKEN = "fake-twilio-token"
BASE = "https://api.takrarsathi.test"
MP3 = b"\xff\xf3" + b"1" * 400


@pytest.fixture(autouse=True)
def _own_folder(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)


@pytest.fixture()
def twilio(settings, monkeypatch):
    """A fake Twilio in live mode. The network call itself is replaced, so nobody's phone can ring."""
    for name, value in {
        "notification_mode": "live", "twilio_account_sid": "AC-fake", "twilio_auth_token": TOKEN,
        "twilio_from_number": "+15005550006", "test_contacts": CITIZEN, "public_base_url": BASE,
    }.items():
        monkeypatch.setattr(settings, name, value)
    made: list[dict] = []
    reply = SimpleNamespace(code=201, made=made)

    def post(url: str, *, data: dict, auth: tuple, timeout: float) -> httpx.Response:
        assert url == "https://api.twilio.com/2010-04-01/Accounts/AC-fake/Calls.json" and auth == ("AC-fake", TOKEN)
        made.append(data)
        if isinstance(reply.code, Exception):
            raise reply.code
        return httpx.Response(reply.code, request=httpx.Request("POST", url))

    monkeypatch.setattr(update_calls.httpx, "post", post)
    monkeypatch.setattr(update_calls._ringer, "submit", lambda work, *args: work(*args))  # Not later, but now.
    return reply


@pytest.fixture()
def talk(client, citizen_headers) -> Talk:
    return Talk(client, citizen_headers, "en")


def call(client, officer_headers, gid: str, expect: int = 200) -> dict:
    answer = client.post(f"/api/admin/grievances/{gid}/call", headers=officer_headers)
    assert answer.status_code == expect, answer.text
    return answer.json()


def said(twiml: str) -> str:
    return " ".join(node.text or "" for node in ElementTree.fromstring(twiml).iter("Say"))


def as_twilio(client, url: str, *, signed: bool = True, **form: str) -> httpx.Response:
    """What Twilio sends to our address, with its signature (https://www.twilio.com/docs/usage/security)."""
    words = url + "".join(f"{name}{form[name]}" for name in sorted(form))
    mark = base64.b64encode(hmac.new(TOKEN.encode(), words.encode(), hashlib.sha1).digest()).decode()
    parts = urlparse(url)
    assert f"{parts.scheme}://{parts.netloc}" == BASE
    return client.post(f"{parts.path}?{parts.query}", data=form, headers={"X-Twilio-Signature": mark if signed else "wrong"})


def answer_url(made: dict) -> str:
    return next(ElementTree.fromstring(made["Twiml"]).iter("Gather")).get("action")


def rows(repo, gid: str) -> list[dict]:
    return [row for row in repo.list_notifications(gid) if row["channel"] == "CALL"]


# ------------------------------------------------------------------ what is said
def test_the_call_says_it_is_a_computer_gives_the_update_and_asks(client, talk, officer_headers, repo, twilio):
    gid = file_one(talk)
    resolve(client, officer_headers, gid)
    [made] = twilio.made
    assert made["To"] == CITIZEN and made["From"] == "+15005550006"
    words = said(made["Twiml"])
    assert "computer voice" in words and "Is it really fixed?" in words and "press 1" in words and "press 2" in words
    assert "Asha" not in words and "9876543210" not in words and "New valve fitted" not in words, "no name, no officer's note"
    gather = next(ElementTree.fromstring(made["Twiml"]).iter("Gather"))
    assert set(gather.get("input").split()) == {"dtmf", "speech"} and gather.get("language") == "en-IN"
    assert rows(repo, gid)[0]["status"] == "CALLING" and "3210" in rows(repo, gid)[0]["recipient_masked"]


@pytest.mark.parametrize(("language", "code", "computer", "question"), [
    ("mr", "mr-IN", "संगणक", "खरंच झालं का?"), ("hi", "hi-IN", "कंप्यूटर", "क्या सच में हो गया?"), ("ta", "mr-IN", "संगणक", "खरंच झालं का?"),
])
def test_the_call_uses_the_language_of_the_case_and_marathi_when_unknown(
    client, talk, officer_headers, repo, twilio, language, code, computer, question
):
    gid = file_one(talk)
    repo.update_grievance(gid, {"original_language": language})
    resolve(client, officer_headers, gid)
    twiml = twilio.made[0]["Twiml"]
    assert computer in said(twiml) and question in said(twiml) and f'language="{code}"' in twiml


def test_sarvam_speaks_and_its_sound_is_ready_before_the_phone_rings(client, talk, officer_headers, settings, monkeypatch, twilio):
    gid = file_one(talk)
    use_fake_sarvam(monkeypatch, settings, speak=MP3)
    resolve(client, officer_headers, gid)
    twiml = twilio.made[0]["Twiml"]
    sounds = [node.text for node in ElementTree.fromstring(twiml).iter("Play")]
    assert len(sounds) >= 3 and said(twiml) == "" and all(url.startswith(f"{BASE}/api/calls/sounds/") for url in sounds)
    for url in sounds:
        sound = client.get(urlparse(url).path)
        assert sound.status_code == 200 and sound.headers["content-type"] == "audio/mpeg" and sound.content.startswith(b"\xff\xf3")
    assert client.get("/api/calls/sounds/0123456789abcdef0123.mp3").status_code == 404


def test_without_a_question_the_call_only_tells(client, talk, officer_headers, twilio):
    gid = file_one(talk)
    start_work(client, officer_headers, gid)
    call(client, officer_headers, gid)
    words = said(twilio.made[0]["Twiml"])
    assert "the department has it" in words and "press" not in words and "<Gather" not in twilio.made[0]["Twiml"]


# ------------------------------------------------------------------ the answer
@pytest.mark.parametrize(("heard", "status"), [
    ({"Digits": "1"}, "Closed"), ({"Digits": "2"}, "Disputed"),
    ({"SpeechResult": "Yes, it is fixed"}, "Closed"), ({"SpeechResult": "No, it is still broken"}, "Disputed"),
    ({"SpeechResult": "हो, झालं"}, "Closed"), ({"SpeechResult": "नाही, अजून झालं नाही"}, "Disputed"),
    ({"SpeechResult": "Two."}, "Disputed"), ({"SpeechResult": "एक"}, "Closed"),
])
def test_the_answer_is_saved_on_the_case(client, talk, officer_headers, repo, twilio, heard, status):
    gid = file_one(talk)
    resolve(client, officer_headers, gid)
    done = as_twilio(client, answer_url(twilio.made[0]), **heard)
    assert done.status_code == 200 and done.headers["content-type"].startswith("application/xml")
    assert repo.get_grievance(gid)["status"] == status
    line = next(e for e in repo.list_audit_logs(gid) if e["actor"] == "CITIZEN" and "PHONE" in e["action"])
    assert line["agent_or_user_name"] and "Asha" not in str(line)
    assert rows(repo, gid)[0]["status"] == "ANSWERED"


def test_an_unclear_answer_is_asked_once_more_and_changes_nothing(client, talk, officer_headers, repo, twilio):
    gid = file_one(talk)
    resolve(client, officer_headers, gid)
    again = as_twilio(client, answer_url(twilio.made[0]), SpeechResult="who is speaking there")
    assert "press 1" in said(again.text)
    url = next(ElementTree.fromstring(again.text).iter("Gather")).get("action")
    end = as_twilio(client, url, SpeechResult="hmm")
    assert "<Gather" not in end.text and "app" in said(end.text)
    assert repo.get_grievance(gid)["status"] == "Resolved"


def test_what_was_answered_by_phone_also_stands_in_the_chat(client, talk, officer_headers, twilio):
    gid = file_one(talk)
    resolve(client, officer_headers, gid)
    talk.history()
    as_twilio(client, answer_url(twilio.made[0]), Digits="2")
    assert talk.history()[-1]["case"]["stage"] == "reopened"


@pytest.mark.parametrize("form", [{"Digits": "1"}, {"SpeechResult": "yes"}])
def test_a_forged_answer_is_refused(client, talk, officer_headers, repo, twilio, form):
    gid = file_one(talk)
    resolve(client, officer_headers, gid)
    url = answer_url(twilio.made[0])
    assert as_twilio(client, url, signed=False, **form).status_code == 403
    assert client.post(urlparse(url).path, data=form).status_code == 403
    assert repo.get_grievance(gid)["status"] == "Resolved"


def test_an_answer_after_the_case_has_moved_on_changes_nothing(client, talk, officer_headers, repo, twilio):
    gid = file_one(talk)
    resolve(client, officer_headers, gid)
    talk.history()
    talk.tap(f"not_fixed:{gid}")
    late = as_twilio(client, answer_url(twilio.made[0]), Digits="1")
    assert late.status_code == 200 and repo.get_grievance(gid)["status"] == "Disputed"


# ------------------------------------------------------------------ who may be called, and how often
def test_the_same_update_is_called_once(client, talk, officer_headers, repo, twilio):
    gid = file_one(talk)
    resolve(client, officer_headers, gid)
    assert len(twilio.made) == 1, "after Resolved the call comes by itself"
    for _ in range(3):
        call(client, officer_headers, gid, expect=409)
    assert len(twilio.made) == 1 and len(rows(repo, gid)) == 1


def test_a_new_change_may_be_called_again(client, talk, officer_headers, twilio):
    gid = file_one(talk)
    resolve(client, officer_headers, gid)
    as_twilio(client, answer_url(twilio.made[0]), Digits="2")
    start_work(client, officer_headers, gid)
    resolve(client, officer_headers, gid)
    assert len(twilio.made) == 2


@pytest.mark.parametrize("why", ["mock mode", "no keys", "not a test contact", "no test contacts"])
def test_nobody_is_called_by_mistake(client, talk, officer_headers, settings, repo, monkeypatch, twilio, why):
    name, value = {
        "mock mode": ("notification_mode", "mock"), "no keys": ("twilio_from_number", ""),
        "not a test contact": ("test_contacts", "+919812345678"), "no test contacts": ("test_contacts", ""),
    }[why]
    monkeypatch.setattr(settings, name, value)
    gid = file_one(talk)
    resolve(client, officer_headers, gid)
    answer = call(client, officer_headers, gid, expect=200 if why == "mock mode" else 409)
    assert twilio.made == []
    if why == "mock mode":
        assert answer["status"] == "SIMULATED_SENT" and "Is it really fixed?" in answer["words"]
        line = next(e for e in repo.list_audit_logs(gid) if e["action"] == "UPDATE_CALL_SIMULATED")
        assert line["actor"] == "AI_SYSTEM" and "nobody was called" in line["decision_summary"].lower()
    else:
        assert rows(repo, gid) == []


def test_an_unchecked_number_is_never_called(client, officer_headers, settings, repo, twilio, monkeypatch):
    monkeypatch.setattr(settings, "test_contacts", "everyone")
    monkeypatch.setattr(settings, "citizen_otp_provider", "twilio")  # Without keys: the number cannot be checked.
    start = client.post("/api/auth/citizen/start", json={"phone": "9876543210", "name": "Asha"}).json()
    talk = Talk(client, {"Authorization": f"Bearer {start['session']['access_token']}"}, "en")
    gid = file_one(talk)
    resolve(client, officer_headers, gid)
    assert "checked" in call(client, officer_headers, gid, expect=409)["detail"] and twilio.made == []


def test_an_anonymous_person_is_never_called(client, officer_headers, settings, twilio, monkeypatch):
    monkeypatch.setattr(settings, "test_contacts", "everyone")
    gid = file_one(Talk(client, anonymous(client), "en"))
    resolve(client, officer_headers, gid)
    call(client, officer_headers, gid, expect=409)
    assert twilio.made == []


@pytest.mark.parametrize("change", [{"sensitive": True}, {"identity_hiding": True}])
def test_a_private_case_is_never_called(client, talk, officer_headers, repo, twilio, change):
    gid = file_one(talk)
    repo.update_grievance(gid, change)
    resolve(client, officer_headers, gid)
    call(client, officer_headers, gid, expect=409)
    assert twilio.made == []


def test_only_officers_who_may_contact_citizens_can_call(client, talk, officer_headers, login, twilio, repo):
    gid = file_one(talk)
    case = repo.get_grievance(gid)
    call(client, login("field_worker", department_id=case["department_id"]), gid, expect=403)
    assert client.post(f"/api/admin/grievances/{gid}/call", headers=talk.headers).status_code in (401, 403)
    assert twilio.made == []


# ------------------------------------------------------------------ what happened to the call
def test_a_refused_call_stays_visible_and_can_be_tried_again(client, talk, officer_headers, repo, twilio):
    twilio.code = 400
    gid = file_one(talk)
    resolve(client, officer_headers, gid)
    [row] = rows(repo, gid)
    assert row["status"] == "LIVE_FALLBACK_400"
    twilio.code = 201
    path = f"/api/admin/notifications/{row['id']}/retry"
    assert client.post(path, headers=officer_headers).json()["status"] == "CALLING"
    assert client.post(path, headers=officer_headers).status_code == 409, "it is ringing already"
    assert len(twilio.made) == 2 and len(rows(repo, gid)) == 1


def test_a_call_that_may_have_started_is_never_repeated(client, talk, officer_headers, repo, twilio):
    twilio.code = httpx.ReadTimeout("no answer")
    gid = file_one(talk)
    resolve(client, officer_headers, gid)
    [row] = rows(repo, gid)
    assert row["status"] == "UNKNOWN"
    twilio.code = 201
    assert client.post(f"/api/admin/notifications/{row['id']}/retry", headers=officer_headers).status_code == 409
    call(client, officer_headers, gid, expect=409)
    assert len(twilio.made) == 1


@pytest.mark.parametrize(("ended", "status"), [("completed", "ANSWERED"), ("no-answer", "NOT_REACHED"), ("busy", "NOT_REACHED"), ("failed", "NOT_REACHED")])
def test_the_case_shows_whether_somebody_picked_up(client, talk, officer_headers, repo, twilio, ended, status):
    gid = file_one(talk)
    resolve(client, officer_headers, gid)
    url = twilio.made[0]["StatusCallback"]
    assert as_twilio(client, url, signed=False, CallStatus=ended).status_code == 403
    assert as_twilio(client, url, CallStatus=ended).status_code == 204
    assert rows(repo, gid)[0]["status"] == status
    if status == "NOT_REACHED":
        assert call(client, officer_headers, gid)["status"] == "CALLING" and len(twilio.made) == 2


def test_at_night_only_test_contacts_are_called(client, talk, officer_headers, settings, monkeypatch, twilio):
    monkeypatch.setattr(update_calls, "_hour_in_india", lambda: 23)
    monkeypatch.setattr(settings, "test_contacts", "everyone")
    gid = file_one(talk)
    resolve(client, officer_headers, gid)
    assert twilio.made == [] and "night" in call(client, officer_headers, gid, expect=409)["detail"]
    monkeypatch.setattr(settings, "test_contacts", CITIZEN)
    call(client, officer_headers, gid)
    assert len(twilio.made) == 1


def test_a_fault_of_the_call_never_stops_the_officer(client, talk, officer_headers, repo, twilio, monkeypatch):
    monkeypatch.setattr(update_calls, "words_of", lambda *_a: 1 / 0)
    gid = file_one(talk)
    resolve(client, officer_headers, gid)
    assert repo.get_grievance(gid)["status"] == "Resolved" and twilio.made == []


# ------------------------------------------------------------------ the format of TEST_CONTACTS
@pytest.mark.parametrize("listed", ["+919876543210", "9876543210", "+91 98765 43210, +919812345678", "+919812345678;+919876543210", " everyone "])
def test_the_list_of_test_contacts_is_read_kindly(settings, listed):
    settings.test_contacts = listed
    assert settings.may_contact(CITIZEN)


@pytest.mark.parametrize("listed", ["", "  ", "543210", "+919812345678", "every one", "+91987654321"])
def test_a_number_that_is_not_listed_is_not_contacted(settings, listed):
    settings.test_contacts = listed
    assert not settings.may_contact(CITIZEN)


def test_the_friends_messages_also_reach_only_test_contacts(client, talk, officer_headers, settings, repo, twilio, monkeypatch):
    """The friend's SMS and call go through the same gate, without a change in that code."""
    gid = file_one(talk)
    monkeypatch.setattr(settings, "test_contacts", "+919812345678")
    body = {"channels": ["sms", "voice_call"], "custom_message": "The crew visits tomorrow"}
    refused = client.post(f"/api/grievances/{gid}/notify", headers=officer_headers, json=body)
    assert refused.status_code == 409 and "TEST_CONTACTS" in refused.json()["detail"] and twilio.made == []


def test_the_health_page_names_what_is_set_up_but_no_value(client, settings, twilio):
    for name, value in {"gmail_address": "made-up@example.org", "gmail_app_password": "made-up", "work_order_email_to": "dept@example.org"}.items():
        setattr(settings, name, value)
    seen = client.get("/api/health")
    ready = seen.json()["integrations"]
    assert ready["update_calls"] is True and ready["gmail"] is True and ready["google_maps"] is False
    assert not any(value in seen.text for value in ("AC-fake", TOKEN, "made-up", "example.org", CITIZEN))


def test_nothing_private_stands_in_the_address_that_twilio_gets(client, talk, officer_headers, twilio):
    gid = file_one(talk)
    resolve(client, officer_headers, gid)
    text = f"{twilio.made[0]['Twiml']} {twilio.made[0]['StatusCallback']}"
    assert gid not in text and not re.search(r"9876543210|Asha|Patil", text)


def test_a_repeated_answer_does_not_undo_the_officers_new_work(client, talk, officer_headers, repo, twilio):
    gid = file_one(talk)
    resolve(client, officer_headers, gid)
    url = answer_url(twilio.made[0])
    as_twilio(client, url, Digits="2")
    start_work(client, officer_headers, gid)
    late = as_twilio(client, url, Digits="2")  # Twilio asks again when our answer got lost.
    case = repo.get_grievance(gid)
    assert case["status"] == "In Progress" and case["dispute_count"] == 1
    assert "app" in said(late.text)


def test_a_name_or_number_said_on_the_phone_does_not_reach_the_officer(client, talk, officer_headers, repo, twilio):
    gid = file_one(talk)
    assert client.post(f"/api/admin/grievances/{gid}/ask", headers=officer_headers, json={"about": "place"}).status_code == 204
    call(client, officer_headers, gid)
    as_twilio(client, answer_url(twilio.made[0]), SpeechResult="Behind the Hanuman temple, ask for Asha Patil, 98765 43210")
    case = repo.get_grievance(gid)
    assert "Hanuman temple" in case["broad_location_locality"]
    assert not any(word in str(case) + str(repo.list_audit_logs(gid)) for word in ("Asha", "Patil", "43210"))
