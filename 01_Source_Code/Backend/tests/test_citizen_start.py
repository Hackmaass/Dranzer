"""The start screen: a code only when the server can send one, and never old complaints for an unchecked number."""

from __future__ import annotations

from fastapi import HTTPException
import pytest

from app.config import get_settings
from app.security import decode_access_token
from app.services.otp_service import get_otp_provider

PHONE = "98765 43210"


def _without_codes(client, settings):
    cfg = settings.model_copy(update={"citizen_otp_provider": "twilio"})
    client.app.dependency_overrides[get_settings] = lambda: cfg
    return cfg


def _start(client, name="Asha Patil", phone=PHONE):
    return client.post("/api/auth/citizen/start", json={"phone": phone, "name": name})


def _signed_in(client):
    answer = _start(client).json()
    assert answer["status"] == "signed_in"
    return answer["session"], {"Authorization": f"Bearer {answer['session']['access_token']}"}


def _file(client, headers, **more):
    return client.post(
        "/api/grievances",
        headers=headers,
        json={
            "raw_complaint_text": "The street lights near the school are off. Call 9876543210.",
            "english_complaint_text": "The street lights near the school are off. Call 9876543210.",
            "original_language": "en",
            "category_id": "C007",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Near the school",
            "sentiment": "Neutral",
            "confidence_score": 0.9,
            "anonymous": False,
            "confirmed_by_citizen": True,
            **more,
        },
    )


def _vault(repo, case):
    return repo.get_citizen_vault(repo.get_grievance(case["grievance_id"])["vault_id"])


def test_a_code_is_sent_when_the_server_can_send_one(client):
    answer = _start(client)
    assert answer.status_code == 200
    assert answer.json() == {"status": "code_sent", "session": None}
    done = client.post("/api/auth/citizen/otp/verify", json={"phone": PHONE, "code": "123456", "name": "Asha"})
    assert done.json()["auth_type"] == "registered"


def test_without_a_code_service_the_person_can_still_start(client, settings, repo):
    cfg = _without_codes(client, settings)
    session, headers = _signed_in(client)
    assert (session["auth_type"], session["is_anonymous"], session["display_name"]) == ("unverified", False, "Asha Patil")
    user = decode_access_token(session["access_token"], cfg)
    assert user.phone is None and user.contact_phone == "+919876543210"

    case = _file(client, headers)
    assert case.status_code == 201, case.text
    vault = _vault(repo, case.json())
    assert vault["full_name"] == "Asha Patil"
    assert vault["contact_phone"] == "+919876543210"
    assert vault["phone"] is None  # Nothing is ever sent to a number nobody checked.
    assert "9876543210" not in case.text


def test_the_same_number_never_opens_the_complaints_of_somebody_else(client, settings, repo):
    client.post("/api/auth/citizen/otp/start", json={"phone": PHONE})
    owner = client.post("/api/auth/citizen/otp/verify", json={"phone": PHONE, "code": "123456"}).json()["access_token"]
    owned = _file(client, {"Authorization": f"Bearer {owner}"}).json()["grievance_id"]

    _without_codes(client, settings)
    _, first = _signed_in(client)
    assert client.get("/api/grievances/my", headers=first).json() == []
    assert client.get(f"/api/grievances/{owned}", headers=first).status_code in {403, 404}
    assert client.get("/api/chat?language=en", headers=first).json()["messages"][0]["id"] == "hello"
    _file(client, first)
    _, second = _signed_in(client)
    assert client.get("/api/grievances/my", headers=second).json() == []


def test_a_hidden_identity_keeps_neither_name_nor_number(client, settings, repo):
    _without_codes(client, settings)
    _, headers = _signed_in(client)
    case = _file(client, headers, anonymous=True)
    vault = _vault(repo, case.json())
    assert vault["full_name"] is None and vault["contact_phone"] is None


def test_a_wrong_number_is_refused(client, settings):
    _without_codes(client, settings)
    assert _start(client, phone="12345678").status_code == 422
    assert client.get("/api/auth/citizen/start").status_code == 405


def test_a_session_lasts_long_enough_to_follow_a_complaint(client, settings):
    _without_codes(client, settings)
    session, _ = _signed_in(client)
    from jose import jwt

    claims = jwt.get_unverified_claims(session["access_token"])
    assert claims["exp"] - claims["iat"] >= 60 * 24 * 3600


class CannotSend:
    """Twilio is set up, but this number gets no code: a trial account, no credit, or no answer."""

    def __init__(self, status: int) -> None:
        self.status = status

    def is_ready(self) -> bool:
        return True

    def start_verification(self, phone_e164: str) -> None:
        raise HTTPException(status_code=self.status, detail="made up")

    def check_verification(self, phone_e164: str, code: str) -> bool:
        return False


@pytest.mark.parametrize("status", [400, 503])
def test_a_code_that_cannot_be_sent_locks_nobody_out(client, status):
    """The person starts with a new, empty identity. An unchecked number opens no old complaints."""
    client.post("/api/auth/citizen/otp/start", json={"phone": PHONE})
    owner = client.post("/api/auth/citizen/otp/verify", json={"phone": PHONE, "code": "123456"}).json()["access_token"]
    owned = _file(client, {"Authorization": f"Bearer {owner}"}).json()["grievance_id"]

    client.app.dependency_overrides[get_otp_provider] = lambda: CannotSend(status)
    session, headers = _signed_in(client)
    assert session["auth_type"] == "unverified"
    assert client.get("/api/grievances/my", headers=headers).json() == []
    assert client.get(f"/api/grievances/{owned}", headers=headers).status_code == 403


def test_too_many_codes_for_one_number_is_still_refused(client):
    client.app.dependency_overrides[get_otp_provider] = lambda: CannotSend(429)
    assert _start(client).status_code == 429
    assert _start(client, phone="12345").status_code == 422
