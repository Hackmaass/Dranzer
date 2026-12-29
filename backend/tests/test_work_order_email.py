"""Work orders go to the department by email, from our own Gmail. Only a sent email is called sent, and it names nobody."""

from __future__ import annotations

import smtplib

import pytest

from app.services import webhook_service
from tests.test_break_work import routine, set_status
from tests.test_chat import Talk
from tests.test_known_gaps import submit

SECRETS = ("Asha", "9876543210", "+91")


class FakeGmail:
    """Stands in for the network. ``fails`` maps a step (connect, login, send) to the error it raises."""

    def __init__(self) -> None:
        self.fails: dict[str, list[Exception]] = {}
        self.sent: list = []
        self.logins: list[tuple[str, str]] = []
        self.asked: list[tuple[str, int]] = []

    def step(self, name: str) -> None:
        if self.fails.get(name):
            raise self.fails[name].pop(0)

    def __call__(self, host: str, port: int, **_more) -> "FakeGmail":
        self.asked.append((host, port))
        self.step("connect")
        return self

    def __enter__(self) -> "FakeGmail":
        return self

    def __exit__(self, *_error) -> None:
        return None

    def login(self, name: str, password: str) -> None:
        self.step("login")
        self.logins.append((name, password))

    def send_message(self, message) -> None:
        self.step("send")
        self.sent.append(message)


@pytest.fixture()
def gmail(monkeypatch, settings) -> FakeGmail:
    fake = FakeGmail()
    monkeypatch.setattr(webhook_service.smtplib, "SMTP_SSL", fake)
    monkeypatch.setattr(webhook_service, "_RETRY_DELAYS", (0.0, 0.0, 0.0))
    monkeypatch.setattr(webhook_service._sender, "submit", lambda work, *args: work(*args))  # Not later, but now.
    for name, value in {
        "notification_mode": "live", "gmail_address": "takrarsathi.test@example.org",
        "gmail_app_password": "abcd efgh ijkl mnop", "work_order_email_to": "roads@example.org",
    }.items():
        monkeypatch.setattr(settings, name, value)
    return fake


def order_of(repo, gid: str) -> dict:
    return repo.list_work_orders(gid)[0]


def test_a_routine_case_emails_the_department(client, citizen_headers, settings, repo, gmail):
    gid = routine(client, citizen_headers, settings)["grievance_id"]
    [mail] = gmail.sent
    assert gmail.asked == [("smtp.gmail.com", 465)] and gmail.logins == [("takrarsathi.test@example.org", "abcdefghijklmnop")]
    assert mail["To"] == "roads@example.org" and mail["From"] == "takrarsathi.test@example.org"
    assert gid in mail["Subject"] and "pothole" in mail["Subject"].lower()
    text = mail.get_content()
    assert "First step:" in text and "/#/case/" in text and not any(word in text for word in SECRETS)
    order = order_of(repo, gid)
    assert order["dispatch_status"] == "DELIVERED" and order["webhook_payload"]["sent_by"] == "email"
    assert str(order["work_order_id"]) in mail["Message-ID"], "a repeated email can be recognised"


@pytest.mark.parametrize("off", ["notification_mode", "gmail_address", "gmail_app_password", "work_order_email_to"])
def test_test_mode_or_a_missing_setting_sends_nothing_and_says_so(client, citizen_headers, settings, repo, gmail, monkeypatch, off):
    monkeypatch.setattr(settings, off, "mock" if off == "notification_mode" else "")
    gid = routine(client, citizen_headers, settings)["grievance_id"]
    assert gmail.asked == [] and order_of(repo, gid)["dispatch_status"] == "SIMULATED_SENT"


def test_a_private_case_emails_only_its_number(client, citizen_headers, officer_headers, settings, repo, gmail):
    gid = submit(client, citizen_headers, "A live electric wire has fallen on the road near the school.", "C010").json()["grievance_id"]
    assert gmail.sent == [], "a held case waits for an officer"
    assert set_status(client, officer_headers, gid, "In Progress").status_code == 200
    [mail] = gmail.sent
    said = f"{mail['Subject']} {mail.get_content()}".lower()
    assert gid.lower() in said and "open the dashboard" in said
    assert not any(word in said for word in ("wire", "electric", "school", "danger", "hazard"))


def test_a_refused_email_is_shown_as_failed_and_can_be_sent_again(client, citizen_headers, officer_headers, settings, repo, gmail):
    refused = smtplib.SMTPRecipientsRefused({"roads@example.org": (550, b"no such user")})
    gmail.fails["send"] = [refused, refused, refused]
    gid = routine(client, citizen_headers, settings)["grievance_id"]
    order = order_of(repo, gid)
    assert order["dispatch_status"] == "FAILED" and gmail.sent == []
    again = client.post(f"/api/admin/work-orders/{order['work_order_id']}/retry", headers=officer_headers)
    assert again.json()["dispatch_status"] == "DELIVERED" and len(gmail.sent) == 1
    assert client.post(f"/api/admin/work-orders/{order['work_order_id']}/retry", headers=officer_headers).status_code == 409


def test_a_wrong_password_is_not_tried_three_times(client, citizen_headers, settings, repo, gmail):
    """Google locks an account that keeps trying."""
    gmail.fails["login"] = [smtplib.SMTPAuthenticationError(535, b"bad credentials")] * 3
    gid = routine(client, citizen_headers, settings)["grievance_id"]
    assert order_of(repo, gid)["dispatch_status"] == "FAILED" and len(gmail.asked) == 1


def test_no_connection_is_tried_again(client, citizen_headers, settings, repo, gmail):
    gmail.fails["connect"] = [OSError("no route"), TimeoutError("slow")]
    gid = routine(client, citizen_headers, settings)["grievance_id"]
    assert order_of(repo, gid)["dispatch_status"] == "DELIVERED" and len(gmail.sent) == 1 and len(gmail.asked) == 3


def test_an_email_that_may_have_left_is_never_sent_twice(client, citizen_headers, officer_headers, settings, repo, gmail):
    gmail.fails["send"] = [smtplib.SMTPServerDisconnected("lost while sending")]
    gid = routine(client, citizen_headers, settings)["grievance_id"]
    order = order_of(repo, gid)
    assert order["dispatch_status"] == "UNKNOWN" and len(gmail.asked) == 1
    assert client.post(f"/api/admin/work-orders/{order['work_order_id']}/retry", headers=officer_headers).status_code == 409
    assert set_status(client, officer_headers, gid, "In Progress").status_code == 200
    assert len(repo.list_work_orders(gid)) == 1, "the department may have it already"


def test_the_department_webhook_wins_over_email(client, citizen_headers, settings, repo, gmail, monkeypatch):
    monkeypatch.setattr(settings, "work_order_webhook_url", "https://dept.invalid/hook")
    monkeypatch.setattr(settings, "work_order_webhook_secret", "s" * 32)
    used = []
    monkeypatch.setattr(webhook_service, "_post_order", lambda *_a, **_k: used.append(1) or "DELIVERED")
    gid = routine(client, citizen_headers, settings)["grievance_id"]
    assert used and gmail.asked == [] and order_of(repo, gid)["webhook_payload"]["sent_by"] == "webhook"


def test_the_chat_never_writes_an_email_to_a_citizen(client, citizen_headers, gmail):
    talk = Talk(client, citizen_headers, "en")
    talk.say("The street lights near the school in Taroda village are off for four days")
    talk.say("asha@example.org is my address, send me updates by email")
    assert all(mail["To"] == "roads@example.org" for mail in gmail.sent)
