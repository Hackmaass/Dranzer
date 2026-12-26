"""Who may see or move a case, and which personal details may leave the citizen's own record."""

from __future__ import annotations

import json

import pytest

from app.security import scrub_pii
from app.services.event_bus import get_event_bus
from app.services.routing_service import sign_draft
from tests.fake_ai import reading, use_fake_gemini
from tests.test_known_gaps import submit

BRIBE = "The road contractor asked for a bribe of 5000 rupees to fix the pothole"
ROADS, WATER, POLICE = "roads-desk-passcode-01", "water-desk-passcode-01", "police-desk-passcode-01"


@pytest.fixture()
def desk(client, settings, monkeypatch):
    monkeypatch.setattr(settings, "department_officer_passcodes", f"D001:{ROADS}, D002:{WATER}, D016:{POLICE}")

    def sign_in(passcode: str) -> dict[str, str]:
        res = client.post("/api/auth/officer-login", json={"passcode": passcode})
        assert res.status_code == 200, res.text
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    return sign_in


@pytest.fixture()
def bribe_case(client, citizen_headers):
    case = submit(client, citizen_headers, BRIBE, "C001").json()
    assert case["department_id"] == "D001" and "INTEGRITY_HOLD" in case["policy_gate_reason"]
    return case


# ---- A bribery complaint stays away from the accused department (fault 1) ----


def test_accused_desk_cannot_see_or_change_a_bribery_case(client, desk, bribe_case, repo):
    roads, gid = desk(ROADS), bribe_case["grievance_id"]
    before = repo.get_grievance(gid)
    for method, path, body in (
        ("GET", f"/api/grievances/{gid}", None),
        ("GET", f"/api/grievances/{gid}/media/before", None),
        ("GET", f"/api/admin/grievances/{gid}/full", None),
        ("PATCH", f"/api/grievances/{gid}/status", {"status": "Resolved", "resolution_text": "Nothing wrong"}),
        ("PATCH", f"/api/grievances/{gid}/assign", {"assigned_officer": "Me"}),
        ("PATCH", f"/api/grievances/{gid}/category", {"category_id": "C002", "reason": "mine"}),
        ("POST", "/api/work-orders", {"grievance_id": gid}),
        ("POST", f"/api/grievances/{gid}/notify", {"channels": ["sms"]}),
    ):
        res = client.request(method, path, headers=roads, json=body)
        assert res.status_code == 403, (path, res.status_code, res.text[:200])
    assert repo.get_grievance(gid) == before
    for path in (
        "/api/admin/queue",
        "/api/admin/sla-alerts",
        "/api/admin/work-orders",
        "/api/admin/notifications",
        "/api/admin/outreach-status",
        "/api/audit-logs",
        f"/api/audit-logs?grievance_id={gid}",
        "/api/admin/duplicates",
        "/api/admin/hotspots",
        "/api/admin/analytics",
    ):
        res = client.get(path, headers=roads)
        assert res.status_code == 200 and gid not in res.text, path
    assert sum(h["live_count"] for h in client.get("/api/admin/hotspots", headers=roads).json()) == 0


def test_live_events_about_a_bribery_case_reach_only_the_supervisor(bribe_case):
    event = get_event_bus().publish_grievance_event("grievance_updated", bribe_case, "changed")
    assert event["data"]["department_id"] is None


def test_supervisor_reads_a_bribery_case_then_releases_it(client, desk, officer_headers, bribe_case, repo):
    roads, gid = desk(ROADS), bribe_case["grievance_id"]
    assert gid in client.get("/api/admin/queue", headers=officer_headers).text
    started = client.patch(f"/api/grievances/{gid}/status", headers=officer_headers, json={"status": "In Progress"})
    assert started.status_code == 200, started.text
    assert "INTEGRITY_RELEASED" in repo.get_grievance(gid)["policy_gate_reason"]
    assert client.get(f"/api/grievances/{gid}", headers=roads).status_code == 200
    assert "HUMAN_OFFICER" in {log["actor"] for log in repo.list_audit_logs(grievance_id=gid)}


def test_supervisor_can_send_a_bribery_case_to_another_department(client, desk, officer_headers, bribe_case):
    gid = bribe_case["grievance_id"]
    body = {"assigned_officer": "Vigilance officer", "department_id": "D016", "reason": "Independent check"}
    assert client.patch(f"/api/grievances/{gid}/assign", headers=officer_headers, json=body).status_code == 200
    assert client.get(f"/api/grievances/{gid}", headers=desk(POLICE)).status_code == 200
    assert client.get(f"/api/grievances/{gid}", headers=desk(ROADS)).status_code == 403


def test_correcting_the_category_does_not_release_a_bribery_case(client, desk, officer_headers, bribe_case):
    gid = bribe_case["grievance_id"]
    body = {"category_id": "C003", "reason": "It is about a water pipe"}
    assert client.patch(f"/api/grievances/{gid}/category", headers=officer_headers, json=body).status_code == 200
    assert client.get(f"/api/grievances/{gid}", headers=desk(WATER)).status_code == 403


# ---- Only the supervisor moves a private case (fault 7) ----


def test_desk_cannot_move_a_private_case_by_another_route(client, desk, citizen_headers, officer_headers, repo):
    case = submit(client, citizen_headers, "Men with knives are threatening shop owners", "C026").json()
    police, gid = desk(POLICE), case["grievance_id"]
    orders = len(repo.list_work_orders(gid))
    move = {"category_id": "C001", "reason": "It is a road problem"}
    assert client.patch(f"/api/grievances/{gid}/category", headers=police, json=move).status_code == 403
    order = {"grievance_id": gid, "department_id": "D001"}
    assert client.post("/api/work-orders", headers=police, json=order).status_code == 403
    assert repo.get_grievance(gid)["department_id"] == "D016" and len(repo.list_work_orders(gid)) == orders
    assert client.post("/api/work-orders", headers=police, json={"grievance_id": gid}).status_code == 201
    assert client.patch(f"/api/grievances/{gid}/category", headers=officer_headers, json=move).status_code == 200


# ---- Contact details (faults 8 and 25) ----


@pytest.mark.parametrize(
    "number",
    [
        "9876543210",
        "98765 43210",
        "98765-43210",
        "987 654 3210",
        "+91 98765 43210",
        "+91-98765-43210",
        "098765 43210",
        "९८७६५४३२१०",
        "९८७६५ ४३२१०",
        "+९१ ९८७६५ ४३२१०",
    ],
)
def test_phone_numbers_are_removed_however_they_are_written(number):
    cleaned = scrub_pii(f"Call me on {number} today")
    assert cleaned == "Call me on [REDACTED_PHONE] today"


@pytest.mark.parametrize(
    "text",
    [
        "The pipe has leaked since 12-12-2026, 3 houses are flooded",
        "Pay 5000 rupees by 15/01/2027",
        "Bus 21 leaves at 7.30, 8.45 and 9.15",
        "GRV-2026-0001-AB12 is still open",
        "रस्ता १२ दिवसांपासून खराब आहे",
        "My name is missing from the ration list",
        "My name is wrong on the land record.",
        "माझे नाव यादीत नाही.",
        "माझे नाव चुकीचे आहे",
        "मेरा नाम राशन सूची में नहीं है।",
        "मेरा नाम गलत है",
    ],
)
def test_ordinary_numbers_stay(text):
    assert scrub_pii(text) == text


@pytest.mark.parametrize(
    ("text", "kept", "gone"),
    [
        ("माझे नाव आशा पाटील आहे. रस्त्यावर खड्डा आहे.", "रस्त्यावर खड्डा आहे", "पाटील"),
        ("माझं नाव आशा पाटील, रस्त्यावर खड्डा आहे.", "रस्त्यावर खड्डा आहे", "पाटील"),
        ("मेरा नाम राम शर्मा है और सड़क टूटी है।", "और सड़क टूटी है", "शर्मा"),
        ("My name is Sunita Jadhav. The road is broken.", "The road is broken", "Jadhav"),
        ("my name is sunita and the road is broken", "and the road is broken", "sunita"),
    ],
)
def test_a_name_the_citizen_gives_is_removed(text, kept, gone):
    cleaned = scrub_pii(text)
    assert kept in cleaned and gone not in cleaned and "[REDACTED_NAME]" in cleaned


def test_place_and_officer_notes_are_cleaned_too(client, citizen_headers, officer_headers, repo):
    case = submit(
        client,
        citizen_headers,
        "Large pothole on main road",
        "C001",
        broad_location_locality="Vazirabad, Asha Patil 98765 43210",
    ).json()
    gid = case["grievance_id"]
    assert case["broad_location_locality"].startswith("Vazirabad")
    note = "Spoke to Asha on 98765-43210"
    calls = [
        ("PATCH", f"/api/grievances/{gid}/assign", {"assigned_officer": "Road engineer", "reason": note}),
        ("POST", "/api/work-orders", {"grievance_id": gid, "notes": note}),
        ("PATCH", f"/api/grievances/{gid}/status", {"status": "Resolved", "resolution_text": note}),
    ]
    for method, path, body in calls:
        res = client.request(method, path, headers=officer_headers, json=body)
        assert res.status_code < 300, res.text
    stored = json.dumps(
        [repo.get_grievance(gid), repo.list_work_orders(gid), repo.list_audit_logs(grievance_id=gid)],
        default=str,
        ensure_ascii=False,
    )
    for detail in ("Asha Patil", "98765 43210", "98765-43210"):
        assert detail not in stored, detail


def test_house_number_is_removed_from_a_private_place(client, citizen_headers):
    case = submit(
        client,
        citizen_headers,
        "My husband beats me every night",
        "C017",
        broad_location_locality="House No. 12, Vazirabad",
    ).json()
    assert "12" not in case["broad_location_locality"] and "Vazirabad" in case["broad_location_locality"]


# ---- What the AI is told (faults 12 and 13) ----


def test_gemini_never_gets_the_signed_in_citizens_name(client, citizen_headers, settings, monkeypatch):
    prompts = use_fake_gemini(monkeypatch, settings)
    text = "I am Asha Patil and there is a large pothole"
    body = {"complaint_text": text, "taluka": "Nanded", "locality": "Asha Patil house, CIDCO"}
    assert client.post("/api/grievances/intake-draft", headers=citizen_headers, json=body).status_code == 200
    assert submit(client, citizen_headers, text, "C001").status_code == 201
    assert prompts and "Asha Patil" not in "".join(prompts)


def test_assistant_never_gets_a_private_citizens_words(client, citizen_headers, officer_headers, settings, monkeypatch):
    gid = submit(client, citizen_headers, "My husband beats me every night", "C017").json()["grievance_id"]
    body = {"action": "dispute", "reason": "My husband found out and beat me again"}
    assert client.post(f"/api/grievances/{gid}/dispute", headers=citizen_headers, json=body).status_code == 200
    prompts = use_fake_gemini(monkeypatch, settings, lambda _call: json.dumps({"answer": "ok"}))
    for active in (None, gid):
        ask = {"question": "What is urgent today?", "active_grievance_id": active}
        assert client.post("/api/admin/assistant", headers=officer_headers, json=ask).status_code == 200
    assert len(prompts) == 2 and "husband" not in "".join(prompts)


# ---- The app cannot speak for the AI (fault 14) ----


def test_forged_photo_opinion_is_not_stored(client, citizen_headers, settings):
    text = "Large pothole on main road"
    forged = submit(client, citizen_headers, text, "C001", ai_image_assessment="Repaired. Close it.").json()
    assert forged["ai_image_assessment"] is None


def test_photo_opinion_from_the_draft_is_kept(client, citizen_headers, settings):
    text, opinion = "Large pothole on main road", "AI Visual Assessment (Recommendation Only): a pothole."
    user = client.get("/api/grievances/my", headers=citizen_headers)
    assert user.status_code == 200
    from jose import jwt

    claims = jwt.get_unverified_claims(citizen_headers["Authorization"].split()[1])
    token = sign_draft(
        user_id=claims["sub"],
        raw_text=text,
        english_text=text,
        category_id="C001",
        confidence=0.95,
        secret=settings.jwt_secret,
        image_assessment=opinion,
    )
    kept = submit(client, citizen_headers, text, "C001", draft_token=token, ai_image_assessment=opinion).json()
    assert kept["ai_image_assessment"] == opinion
    changed = submit(client, citizen_headers, text, "C001", draft_token=token, ai_image_assessment="Fixed").json()
    assert changed["ai_image_assessment"] is None


def test_reading_helper_matches_the_real_shape():
    assert {"suggested_category_id", "confidence_score", "missing_details"} <= set(json.loads(reading()))
