"""Strange input and strange AI replies get a clear answer, never a server fault."""

from __future__ import annotations

import json
import time

from fastapi.testclient import TestClient
import pytest

from app.config import Settings
from app.security import scrub_pii
from tests.fake_ai import reading, use_fake_gemini
from tests.test_known_gaps import submit

POTHOLE = "Large pothole on main road"


@pytest.fixture()
def raw(client):
    return TestClient(client.app, raise_server_exceptions=False)


def send(raw, headers, body: str):
    """Send JSON as written: Infinity and broken Unicode are what a faulty or hostile app sends."""
    return raw.post("/api/grievances", headers={**headers, "Content-Type": "application/json"}, content=body)


BODY = {
    "raw_complaint_text": POTHOLE,
    "english_complaint_text": POTHOLE,
    "category_id": "C001",
    "broad_location_taluka": "Nanded",
    "broad_location_locality": "Vazirabad",
    "confirmed_by_citizen": True,
}


@pytest.mark.parametrize("bad", ["Infinity", "-Infinity", "NaN", "1e400", "999"])
def test_impossible_coordinates_are_refused(raw, citizen_headers, bad):
    res = send(raw, citizen_headers, json.dumps(BODY)[:-1] + f', "geo_lat": {bad}, "geo_lng": 77.3}}')
    assert res.status_code == 422 and isinstance(res.json()["detail"], list)


def test_coordinates_far_from_the_district_are_not_used(client, citizen_headers):
    case = submit(client, citizen_headers, POTHOLE, "C001", geo_lat=28.61, geo_lng=77.21).json()
    assert abs(case["geo_lat"] - 28.61) > 5


def test_broken_characters_do_not_cause_a_fault(raw, citizen_headers, repo):
    for piece in ("\\ud800", "\\u0000"):
        res = send(raw, citizen_headers, json.dumps(BODY).replace("Large", f"Large{piece}"))
        assert res.status_code == 201, (piece, res.text)
        assert res.json()["raw_complaint_text"] == POTHOLE


def test_odd_addresses_and_filters_do_not_cause_a_fault(raw, citizen_headers, officer_headers):
    for method, path, body in (
        ("GET", "/api/admin/queue?offset=99999999999999999999999", None),
        ("GET", "/api/admin/queue?status=%00", None),
        ("GET", "/api/grievances/history?q=%00", None),
        ("GET", "/api/grievances/%00", None),
        ("GET", "/api/admin/work-orders?grievance_id=%00", None),
        ("PATCH", "/api/admin/duplicates/not-a-group", {"status": "CONFIRMED"}),
        ("POST", "/api/admin/work-orders/not-an-order/retry", None),
        ("POST", "/api/admin/notifications/not-a-message/retry", None),
    ):
        res = raw.request(method, path, headers=officer_headers, json=body)
        assert res.status_code < 500, (path, res.status_code)


def test_a_refusal_does_not_repeat_what_the_citizen_wrote(raw, citizen_headers):
    secret = "x" * 20_000 + "my husband"
    res = submit(raw, citizen_headers, secret, "C001")
    assert res.status_code == 422 and "husband" not in res.text


@pytest.mark.parametrize("text", ["        ", "\n\t \n  ", "ab", "x" * 10_001])
def test_empty_and_endless_complaints_are_refused(raw, citizen_headers, text):
    assert submit(raw, citizen_headers, text, "C001").status_code == 422


def test_a_long_draft_is_refused_and_a_normal_long_one_is_quick(raw, citizen_headers):
    path = "/api/grievances/intake-draft"
    assert raw.post(path, headers=citizen_headers, json={"complaint_text": "a." * 30_000}).status_code == 422
    start = time.perf_counter()
    assert raw.post(path, headers=citizen_headers, json={"complaint_text": "a." * 2_400}).status_code == 200
    assert time.perf_counter() - start < 2


def test_cleaning_time_grows_in_step_with_the_text():
    start = time.perf_counter()
    for text in ("a." * 40_000, "9 " * 40_000, "माझे नाव " * 8_000, "my name is " * 8_000, "a@" * 40_000):
        scrub_pii(text)
    assert time.perf_counter() - start < 4  # The old email pattern alone needed about 4 s for the first one.


# ---- Strange replies from Gemini (fault 19) ----


@pytest.mark.parametrize(
    "change",
    [
        {"missing_details": 5},
        {"missing_details": [{"a": 1}, "Taluka"]},
        {"missing_details": "Which road?"},
        {"ai_image_assessment": {"x": 1}},
        {"confidence_score": "high"},
        {"confidence_score": float("nan")},
        {"suggested_category_id": ["C001"]},
        {"detected_language": ["en"]},
        {"detected_language": "klingon"},
        {"ai_summary": ["a"]},
        {"sentiment": {"a": 1}},
        {"transcript_text": ["a"]},
        {"urgency": ["HIGH"]},
    ],
)
def test_strange_ai_reply_still_gives_a_draft(raw, citizen_headers, settings, monkeypatch, change):
    use_fake_gemini(monkeypatch, settings, lambda _call: reading(**change))
    body = {"complaint_text": POTHOLE, "taluka": "Nanded", "locality": "CIDCO"}
    res = raw.post("/api/grievances/intake-draft", headers=citizen_headers, json=body)
    assert res.status_code == 200, res.text
    draft = res.json()
    assert draft["detected_language"] in {"en", "mr", "hi"} and all(isinstance(d, str) for d in draft["missing_details"])
    assert "{" not in draft["ai_summary"] + (draft["ai_image_assessment"] or "") + draft["transcript_text"]


@pytest.mark.parametrize("reply", ["[1]", "null", "not json", '"text"', ""])
def test_a_reply_that_is_not_a_reading_uses_the_rules(raw, citizen_headers, settings, monkeypatch, reply):
    use_fake_gemini(monkeypatch, settings, lambda _call: reply)
    res = raw.post("/api/grievances/intake-draft", headers=citizen_headers, json={"complaint_text": POTHOLE})
    assert res.status_code == 200 and res.json()["suggested_category_id"] == "C001"


@pytest.mark.parametrize("vector", [[0.1] * 3, [0.1] * 3072, [float("nan")] * 768, []])
def test_a_vector_of_the_wrong_shape_does_not_stop_a_complaint(raw, citizen_headers, settings, monkeypatch, repo, vector):
    use_fake_gemini(monkeypatch, settings, vector=lambda _call: vector)
    assert submit(raw, citizen_headers, POTHOLE, "C001").status_code == 201


# ---- One address, many people (fault 21) ----


def test_twenty_people_on_one_wifi_can_sign_in(client):
    for n in range(20):
        phone = f"+9198765000{n:02d}"
        assert client.post("/api/auth/citizen/otp/start", json={"phone": phone}).status_code == 200, n
        done = client.post("/api/auth/citizen/otp/verify", json={"phone": phone, "code": "123456"})
        assert done.status_code == 200, n
    assert {client.post("/api/auth/citizen/anonymous").status_code for _ in range(40)} == {200}


def test_one_phone_still_gets_only_five_codes(client):
    codes = [client.post("/api/auth/citizen/otp/start", json={"phone": "+919876543219"}).status_code for _ in range(6)]
    assert codes == [200] * 5 + [429]


def test_guessing_codes_for_one_phone_stays_limited(client):
    body = {"phone": "+919876543218", "code": "000000"}
    codes = [client.post("/api/auth/citizen/otp/verify", json=body).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


# ---- A live server without a database (fault 15) ----


def test_a_live_server_refuses_to_keep_cases_in_memory():
    live = dict(
        app_env="production",
        jwt_secret="k" * 20 + "7" * 20,
        citizen_identity_pepper="q" * 20 + "8" * 20,
        citizen_otp_provider="twilio",
        demo_officer_passcode="",
    )
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        Settings(**live, database_url="").validate_security_config()
    Settings(**live, database_url="postgresql://db.example/takrarsathi").validate_security_config()
