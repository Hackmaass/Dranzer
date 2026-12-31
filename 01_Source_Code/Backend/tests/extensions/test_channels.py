"""WhatsApp, SMS, calls and mail as ways into the chat. Nothing here reaches the internet."""

from __future__ import annotations

import base64
from email.message import EmailMessage
import hashlib
import hmac
import io
import json
import re
import threading
import time

import httpx
from PIL import Image
import pytest

from app.extensions import channels, messages, store
from app.extensions.channels import calls, mail, router
from app.security import OfficerLoginRateLimiter, twilio_signature
from tests.extensions.test_escalation import resolve

SECRET = "x" * 30
PHONE = "+919812345678"
BASE = "/api/extensions/channels"
PROBLEM = "The street light near the school in Taroda village, Nanded taluka is off for four days"


@pytest.fixture(autouse=True)
def fresh(settings, monkeypatch):
    settings.whatsapp_gateway_secret = SECRET
    monkeypatch.setattr(channels, "_per_person", OfficerLoginRateLimiter(max_attempts=40))
    monkeypatch.setattr(channels, "_together", OfficerLoginRateLimiter(max_attempts=600))
    yield
    channels.finish()


@pytest.fixture()
def live(settings, monkeypatch):
    for name, value in {
        "notification_mode": "live", "twilio_account_sid": "AC1", "twilio_auth_token": "t", "twilio_from_number": "+15550001111",
        "public_base_url": "https://api.example.org", "test_contacts": PHONE, "gmail_address": "desk@example.org", "gmail_app_password": "pw",
        "email_intake_to": "desk+takrar@example.org",
    }.items():
        setattr(settings, name, value)
    sent = []
    monkeypatch.setattr(messages, "_twilio", lambda cfg, channel, phone, text: sent.append((channel, phone, text)) or messages.SENT)
    monkeypatch.setattr(messages, "_mail", lambda cfg, to, subject, text, key, headers=None: sent.append((to, subject, text, headers)) or messages.SENT)
    monkeypatch.setattr("app.services.case_lifecycle.call_by_itself", lambda *_: None)
    monkeypatch.setattr(messages, "_night", lambda: False)
    return sent


def write(client, n, text="", phone=PHONE, **more):
    answer = client.post(f"{BASE}/whatsapp", json={"id": f"wamid-{n}", "phone": phone, "name": "Asha", "text": text, **more},
                         headers={"Authorization": f"Bearer {SECRET}"})
    assert answer.status_code == 200, answer.text
    return answer.json()["text"]


def number_of(reply, label):
    return re.search(rf"^(\d+)\. {label}", reply, re.M)[1]


def file_by_whatsapp(client, text=PROBLEM, phone=PHONE):
    reply = write(client, f"{phone}-a", text, phone)
    for n in range(6):
        if "Yes, register it" in reply:
            break
        reply = write(client, f"{phone}-{n}", "I don't know", phone)
    reply = write(client, f"{phone}-yes", number_of(reply, "Yes, register it"), phone)
    return re.search(r"GRV-[\dA-Z-]+", reply)[0], reply


def outbox(client, **body):
    return client.post(f"{BASE}/whatsapp/outbox", json=body, headers={"Authorization": f"Bearer {SECRET}"}).json()["messages"]


# ------------------------------------------------------------------ WhatsApp
def test_a_complaint_by_whatsapp_is_filed_with_numbers_for_buttons(client, repo):
    first = write(client, 0, PROBLEM)
    assert first.startswith(channels.WELCOME) and channels.WELCOME not in write(client, 1, "four days")
    gid, reply = file_by_whatsapp(client, phone="+919800000001")
    assert "Complaint number: GRV-" in reply
    case = repo.get_grievance(gid)
    vault = repo.get_citizen_vault(str(case["vault_id"]))
    assert vault["phone"] == "+919800000001" and case["broad_location_taluka"] == "Nanded"


def test_it_is_the_same_account_as_in_the_app(client, citizen_headers):
    gid, _ = file_by_whatsapp(client, phone="+919876543210")
    assert client.get(f"/api/grievances/{gid}", headers=citizen_headers).status_code == 200


def test_the_same_message_again_files_nothing_new(client, repo):
    gid, reply = file_by_whatsapp(client)
    again = write(client, f"{PHONE}-yes", "1")
    assert again == reply and len(repo.list_grievances_by_auth_user(repo.get_citizen_vault(str(repo.get_grievance(gid)["vault_id"]))["auth_user_id"])) == 1


def test_photo_voice_place_and_nothing(client, repo):
    picture = io.BytesIO()
    Image.effect_noise((300, 300), 60).convert("RGB").save(picture, "JPEG")
    assert write(client, 1, "Pothole on the main road", photo_base64=base64.b64encode(picture.getvalue()).decode())
    assert len(repo._media_attachments if repo._pool is None else [1]) == 1
    assert "type a few words" in write(client, 2, audio_base64=base64.b64encode(b"x" * 500).decode(), audio_type="audio/ogg; codecs=opus")
    assert write(client, 3, lat=19.11, lng=77.29)
    assert channels.CANNOT_READ["en"] in write(client, 4)
    assert write(client, 5, photo_base64=base64.b64encode(b"not a photo").decode()) == channels.SORRY["en"]


def test_the_language_follows_the_person(client):
    assert "काय" in write(client, 1, "मराठी")
    for text, before, expected in [
        ("रस्त्यावर खड्डा आहे", "", "mr"), ("सड़क पर गड्ढा है", "", "hi"), ("नळ बंद", "", "mr"), ("तरोडा", "hi", "hi"),
        ("There is no water in our village", "mr", "en"), ("ok", "mr", "mr"), ("2", "hi", "hi"), ("हिंदी", "mr", "hi"),
        ("hamare gaon mein pani nahin aa raha hai", "", "hi"),
    ]:
        assert channels.language_of(text, before) == expected, text


def test_only_the_gateway_gets_in(client, settings):
    body = {"id": "abcd", "phone": PHONE, "text": "x"}
    for headers in ({}, {"Authorization": "Bearer wrong"}):
        assert client.post(f"{BASE}/whatsapp", json=body, headers=headers).status_code == 401
        assert client.post(f"{BASE}/whatsapp/outbox", json={}, headers=headers).status_code == 401
    settings.whatsapp_gateway_secret = "short"
    assert client.post(f"{BASE}/whatsapp", json=body, headers={"Authorization": "Bearer short"}).status_code == 404


def test_two_machines_do_not_talk_for_ever(client, monkeypatch):
    monkeypatch.setattr(channels, "_per_person", OfficerLoginRateLimiter(max_attempts=3))
    replies = [write(client, n, "hello") for n in range(5)]
    assert all(replies[:3]) and replies[3:] == ["", ""]


# ------------------------------------------------------------------ news
def test_news_goes_back_by_whatsapp_once_and_can_be_answered(client, repo, officer_headers, live):
    gid, _ = file_by_whatsapp(client)
    channels.finish()
    outbox(client, sent=[m["id"] for m in outbox(client)])
    resolve(client, officer_headers, gid)
    channels.finish()
    waiting = outbox(client)
    assert len(waiting) == 1 and waiting[0]["phone"] == PHONE and gid in waiting[0]["text"]
    assert outbox(client) == waiting, "it is offered until the gateway has sent it"
    assert outbox(client, sent=[waiting[0]["id"]]) == []
    assert repo.get_notification(notification_id=waiting[0]["id"])["status"] == messages.SENT
    assert PHONE not in str(store.find(repo, channels.OUTBOX)), "a sent message leaves no number behind"
    channels._sweep(repo, _cfg(client), None)
    assert outbox(client) == []
    assert not [s for s in live if s[0] in (messages.SMS, messages.WHATSAPP)], "not a second time by Twilio"
    write(client, "fixed", number_of(waiting[0]["text"], "Yes, it is fixed"))
    assert repo.get_grievance(gid)["status"] == "Closed"


def _cfg(client):
    from app.config import get_settings

    return client.app.dependency_overrides[get_settings]()


def test_news_of_a_private_case_stays_in_the_chat(client, repo, officer_headers, live, monkeypatch):
    gid, _ = file_by_whatsapp(client)
    channels.finish()
    outbox(client, sent=[m["id"] for m in outbox(client)])
    monkeypatch.setattr(channels, "is_private", lambda case: True)
    resolve(client, officer_headers, gid)
    channels.finish()
    assert outbox(client) == []


# ------------------------------------------------------------------ Twilio
def twilio(client, path, **form):
    url = f"https://api.example.org{BASE}{path}"
    return client.post(f"{BASE}{path}", data=form, headers={"X-Twilio-Signature": twilio_signature(url, form, "t")})


def test_an_sms_is_answered_by_sms(client, live):
    assert client.post(f"{BASE}/sms", data={"From": PHONE, "Body": "x", "MessageSid": "SM123"}).status_code == 403
    answer = twilio(client, "/sms", From=PHONE, Body=PROBLEM, MessageSid="SM123")
    assert answer.status_code == 200 and "<Message" not in answer.text
    channels.finish()
    assert [(s[0], s[1]) for s in live] == [(messages.SMS, PHONE)]


def textbee(client, sender=PHONE, text=PROBLEM, id="sms-1", secret="s" * 24, age=0, event="MESSAGE_RECEIVED"):
    body = json.dumps({"webhookEvent": event, "smsId": id, "sender": sender, "message": text, "deviceId": "d"})
    at = str(int(time.time()) - age)
    signed = hmac.new(secret.encode(), f"{at}.{body}".encode(), hashlib.sha256).hexdigest()
    answer = client.post(f"{BASE}/textbee", content=body, headers={"X-Textbee-Signature": f"t={at},v1={signed}"})
    channels.finish()
    return answer.status_code


@pytest.fixture()
def bee(settings, live, monkeypatch):
    settings.textbee_api_key, settings.textbee_webhook_secret = "key", "s" * 24
    sent = []
    monkeypatch.setattr(messages.httpx, "post", lambda url, **request: sent.append((url, request)) or httpx.Response(201))
    return sent


def test_an_sms_on_our_own_phone_is_answered_from_there(client, bee, live):
    assert textbee(client) == 200 == textbee(client)
    assert len(bee) == 1 and live == [], "once, and not through Twilio"
    url, request = bee[0]
    assert url.startswith("https://api.textbee.dev/") and request["headers"] == {"x-api-key": "key"}
    assert request["json"]["recipients"] == [PHONE] and request["json"]["message"].startswith(channels.WELCOME)


def test_a_long_list_stays_out_of_an_sms():
    raw = {"text": "Which taluka?", "buttons": [{"id": str(n), "label": f"T{n}"} for n in range(16)]}
    assert channels.written(raw, "en", "sms") == "Which taluka?" and "16. T15" in channels.written(raw, "en", "whatsapp")


def test_private_sms_on_our_phone_are_left_alone(client, repo, bee):
    for n, sender in enumerate(("AD-HDFCBK", "+919800000009", "56161", "")):
        assert textbee(client, sender=sender, id=f"p{n}") == 200
    assert textbee(client, event="MESSAGE_SENT") == 200
    assert bee == [] and store.find(repo, router.TEXTBEE) == [] and store.find(repo, channels.PERSON) == []


def test_only_textbee_gets_in(client, settings, bee):
    assert textbee(client, secret="w" * 24) == 401 and textbee(client, age=400) == 401
    assert client.post(f"{BASE}/textbee", content=b"{}").status_code == 401
    settings.textbee_webhook_secret = ""
    assert textbee(client, secret="") == 401 and bee == []


def test_only_the_agreed_numbers_get_messages(client, repo, settings, officer_headers, live):
    settings.test_contacts = "+919800000009"
    twilio(client, "/sms", From=PHONE, Body=PROBLEM, MessageSid="SM123")
    channels.finish()
    assert live == []
    gid, _ = file_by_whatsapp(client)
    resolve(client, officer_headers, gid)
    channels.finish()
    assert outbox(client) == []


def test_an_sms_asks_for_the_place_in_words(client, live, repo):
    for n, text in enumerate(("Street light is off", "Yes, it is here")):
        twilio(client, "/sms", From=PHONE, Body=text, MessageSid=f"SM{n}00")
        channels.finish()
    assert channels.PLACE["en"] not in live[-1][2] and "look up" not in live[-1][2]


def test_a_whole_call(client, repo, live):
    def door(xml):
        return re.search(r'action="([^"]+)"', xml)[1].replace("&amp;", "&").split(BASE)[1]

    xml = twilio(client, "/call", CallSid="CA12345", From=PHONE).text
    xml = twilio(client, door(xml), CallSid="CA12345", From=PHONE, Digits="3").text
    assert "1 1 2" in xml and 'language="en-IN"' in xml
    xml = twilio(client, door(xml), CallSid="CA12345", From=PHONE, SpeechResult="").text
    assert "did not hear" in xml
    xml = twilio(client, door(xml), CallSid="CA12345", From=PHONE, SpeechResult=PROBLEM).text
    for _ in range(6):
        if "Yes, register it: press 1" in xml:
            break
        xml = twilio(client, door(xml), CallSid="CA12345", From=PHONE, SpeechResult="I don't know").text
    xml = twilio(client, door(xml), CallSid="CA12345", From=PHONE, Digits="1").text
    assert "G R V" in xml and "<Gather" not in xml
    case = next(iter(repo.list_grievances()))
    vault = repo.get_citizen_vault(str(case["vault_id"]))
    assert vault["contact_phone"] == PHONE and not vault["phone"], "a caller's number can be made up, so it counts as unchecked"


def test_a_slow_answer_keeps_the_caller_on_the_line(client, live, monkeypatch):
    go = threading.Event()
    monkeypatch.setattr(router, "_PATIENCE", 0.05)
    monkeypatch.setattr(router, "receive", lambda *_: go.wait(5) and channels.Reply("Here it is", "en"))

    xml = twilio(client, "/call/turn?language=en&turn=1", CallSid="CA999", From=PHONE, SpeechResult="water").text
    assert "<Redirect" in xml and "wait=1" in xml
    go.set()
    monkeypatch.setattr(router, "_PATIENCE", 5)
    assert "Here it is" in twilio(client, "/call/turn?language=en&turn=1&wait=1", CallSid="CA999", From=PHONE).text


@pytest.fixture()
def rings(monkeypatch):
    """Twilio takes every call, unless ``answer`` says otherwise."""
    class Twilio:
        calls, answer = [], httpx.Response(201, json={"sid": "CA1"})

        def post(self, url, data, **_):
            self.calls.append(data)
            return self.answer

    twilio_api = Twilio()
    twilio_api.calls = []
    monkeypatch.setattr(calls.httpx, "post", twilio_api.post)
    monkeypatch.setattr(calls, "_often", OfficerLoginRateLimiter(max_attempts=2))
    return twilio_api


def pick_up(client, rings, sid="CA777"):
    path = rings.calls[-1]["Url"].split(BASE)[1]
    return twilio(client, path, CallSid=sid, From="+15550001111").text


def test_whatsapp_asks_for_a_call_and_the_complaint_is_finished_there(client, repo, live, rings):
    assert calls.HINT["en"] in write(client, 1, PROBLEM)
    assert write(client, 2, "Call me!") == calls.RINGING["en"] == write(client, 2, "Call me!")
    assert len(rings.calls) == 1 and rings.calls[0]["To"] == PHONE, "the same message never rings twice"
    xml = pick_up(client, rings)
    assert calls.START["en"] not in xml and "go on with your complaint" in xml, "it does not begin anew"
    for _ in range(7):
        if "Yes, register it: press 1" in xml:
            break
        path = re.search(r'action="([^"]+)"', xml)[1].replace("&amp;", "&").split(BASE)[1]
        xml = twilio(client, path, CallSid="CA777", From="+15550001111", SpeechResult="I don't know").text
    path = re.search(r'action="([^"]+)"', xml)[1].replace("&amp;", "&").split(BASE)[1]
    xml = twilio(client, path, CallSid="CA777", From="+15550001111", Digits="1").text
    assert "G R V" in xml
    case = next(iter(repo.list_grievances()))
    assert repo.get_citizen_vault(str(case["vault_id"]))["phone"] == PHONE, "the person's own account, not a caller's"
    waiting = outbox(client)
    assert [m["phone"] for m in waiting] == [PHONE] and case["grievance_id"] in waiting[0]["text"]


def test_a_call_without_a_complaint_begins_with_the_question(client, live, rings):
    write(client, 1, "मराठी")
    assert write(client, 2, "कॉल करा") == calls.RINGING["mr"]
    assert "काय अडचण आहे" in pick_up(client, rings)


def test_nobody_is_told_that_it_rings_when_it_does_not(client, settings, live, rings):
    write(client, 1, "English")
    rings.answer = httpx.Response(400, json={"code": 21219})
    assert write(client, 2, "call") == calls.NO_CALL["en"]
    settings.test_contacts = "+919800000009"
    assert write(client, 3, "call") == calls.NO_CALL["en"] and calls.HINT["en"] not in write(client, 4, "hello")
    settings.test_contacts, settings.notification_mode = PHONE, "mock"
    assert write(client, 5, "call") == calls.NO_CALL["en"] and len(rings.calls) == 1


def test_calls_are_limited_and_only_a_plain_wish_counts(client, live, rings):
    write(client, 0, "English")
    assert [write(client, n, "call") for n in (1, 2, 3)] == [calls.RINGING["en"]] * 2 + [calls.NO_CALL["en"]]
    for text in ("call", "Please call me", "कॉल", "मला फोन करा", "मुझे कॉल करो"):
        assert calls.is_asked(text), text
    for text in ("the call centre does not answer", "फोन लागत नाही", "phone lines are cut in our village"):
        assert not calls.is_asked(text), text


# ------------------------------------------------------------------ mail
def letter(text=PROBLEM, subject="Street light", **headers):
    m = EmailMessage()
    for name, value in {"From": "Asha <asha@example.com>", "To": "desk+takrar@example.org", "Subject": subject, "Message-ID": "<1@example.com>",
                        **{k.replace("_", "-"): v for k, v in headers.items()}}.items():
        m[name] = value
    m.set_content(text)
    return m


def test_a_mail_is_answered_in_its_conversation(repo, settings, live):
    assert mail.answer(repo, settings, letter())
    to, subject, text, headers = live[0]
    assert to == "asha@example.com" and subject == "Re: Street light" and headers["In-Reply-To"] == "<1@example.com>"
    assert headers["Auto-Submitted"] == "auto-replied"


def test_an_answer_by_mail_counts_without_what_stands_below_it():
    for below in ("On Wed, 30 Dec 2026 at 10:00, Takrarsathi <a@b.org>\nwrote:\n> 1. Yes", "> old", "--\nAsha", "-----Original Message-----\nx"):
        assert mail.words_of(letter(f"2\n\n{below}", subject="Re: Street light")) == "2"
    page = letter("x", subject="Re: a")
    page.set_content("<style>p{}</style><p>No water &amp; no light</p><blockquote>old</blockquote>", subtype="html")
    assert mail.words_of(page) == "No water & no light"


@pytest.mark.parametrize("headers", [
    {"To": "desk@example.org"}, {"Auto_Submitted": "auto-replied"}, {"List_Unsubscribe": "<x>"}, {"Precedence": "bulk"},
    {"From": "no-reply@shop.example"}, {"From": "desk@example.org"}, {"Return_Path": "<>"},
    {"Authentication_Results": "mx.google.com; dkim=none; dmarc=fail (p=REJECT)"},
])
def test_private_mail_machines_and_false_senders_get_no_answer(repo, settings, live, headers):
    assert not mail.answer(repo, settings, letter(**headers)) and live == []


def test_the_inbox_starts_now_and_every_mail_is_read_once(repo, settings, live, monkeypatch):
    box = {1: letter(Message_ID="<old@x>"), 2: letter(To="desk@example.org")}
    asked = []

    class Gmail:
        def __init__(self, *_, **__): ...
        def __enter__(self): return self
        def __exit__(self, *_): ...
        def login(self, *_): ...
        def select(self, name, readonly): assert readonly
        def response(self, _): return "UIDVALIDITY", [b"7"]
        def uid(self, command, *rest):
            if command == "SEARCH":
                first = 1 if rest[1] == "ALL" else int(re.search(r"\d+", rest[1])[0])
                return "OK", [" ".join(str(u) for u in box if u >= first or u == max(box)).encode()]
            asked.append(rest)
            raw = bytes(box[int(rest[0])])
            return "OK", [(b"1 (RFC822.SIZE %d BODY" % len(raw), raw), b")"]

    monkeypatch.setattr(mail.imaplib, "IMAP4_SSL", Gmail)
    monkeypatch.setattr(mail.imaplib.IMAP4_SSL, "abort", OSError, raising=False)
    assert mail.read_new(repo, settings) == 0 and live == []
    box[3], box[4] = letter(To="desk@example.org", Message_ID="<3@x>"), letter(Message_ID="<4@x>")
    assert mail.read_new(repo, settings) == 1 and mail.read_new(repo, settings) == 0 and len(live) == 1
    assert ("3", "(BODY.PEEK[])") not in asked, "private mail is never opened"


def test_the_ways_in_are_shown_to_the_head(client, officer_headers, live):
    outbox(client)
    assert client.get(f"{BASE}/status", headers=officer_headers).json() == {
        "live": True, "whatsapp": True, "sms": True, "call": True, "email": True}
    assert client.get(f"{BASE}/status").status_code == 401


@pytest.mark.parametrize("line, pool", [(channels, channels._worker), (messages, messages._sender)])
def test_finish_waits_for_slow_work_and_for_what_that_work_starts(line, pool):
    done = []

    def slow():
        time.sleep(0.3)
        pool.submit(lambda: (time.sleep(0.1), done.append("second")))
        done.append("first")

    pool.submit(slow)
    line.finish()
    assert done == ["first", "second"]
