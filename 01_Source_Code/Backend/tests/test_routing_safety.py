"""Server-side routing: the app can suggest, but it cannot weaken a safety decision."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from jose import jwt
import pytest

from app.agents.nodes.policy_gate import evaluate_policy_gate
from app.config import Settings
from app.db import DatabaseRepository
from app.security import twilio_signature
from app.services.gemini_service import GeminiService
from app.services.routing_service import alleges_corruption, screen_safety, sign_draft, suggest_route


def _user_id(headers: dict[str, str]) -> str:
    """The server mints citizen IDs, so read it from the session token."""
    return str(jwt.get_unverified_claims(headers["Authorization"].split()[1])["sub"])


def _submit(client: TestClient, headers: dict[str, str], text: str, category: str, **extra) -> dict:
    res = client.post(
        "/api/grievances",
        headers=headers,
        json={
            "raw_complaint_text": text,
            "english_complaint_text": text,
            "category_id": category,
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Vazirabad",
            "confidence_score": 0.99,
            "confirmed_by_citizen": True,
            **extra,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def _token(settings: Settings, text: str, category: str, *, user: str = "nobody", confidence: float = 0.95) -> str:
    return sign_draft(
        user_id=user,
        raw_text=text,
        english_text=text,
        category_id=category,
        confidence=confidence,
        secret=settings.jwt_secret,
    )


@pytest.mark.parametrize(
    ("text", "claimed", "expected"),
    [
        ("A man is stalking women near the garden every evening.", "C016", "C017"),
        ("A live electric wire has fallen on the road.", "C001", "C010"),
        ("My husband beats me and I am scared.", "C028", "C017"),
        ("शेजारी एका लहान मुलीला रोज मारहाण करतात.", "C020", "C018"),
        ("कुछ गुंडे दुकानदारों को जान से मारने की धमकी दे रहे हैं।", "C025", "C026"),
    ],
)
def test_sensitive_text_overrides_routine_category_even_with_signed_draft(
    client: TestClient,
    citizen_headers: dict[str, str],
    settings: Settings,
    repo: DatabaseRepository,
    text: str,
    claimed: str,
    expected: str,
) -> None:
    ticket = _submit(
        client, citizen_headers, text, claimed, draft_token=_token(settings, text, claimed, user=_user_id(citizen_headers))
    )
    master = repo.get_category(expected)
    assert ticket["category_id"] == expected
    assert ticket["department_id"] == master["responsible_department_id"]
    assert ticket["status"] == "In Review"
    assert ticket["sensitive"] and ticket["identity_hiding"]
    assert ticket["ai_auto_closed"] is False
    assert "SAFETY_SCREEN_HOLD" in ticket["policy_gate_reason"]


@pytest.mark.parametrize(
    "text",
    [
        "तलाठी सातबारा देण्यासाठी पाचशे रुपये लाच मागत आहे.",
        "दाखला देण्यासाठी कर्मचारी पैसे मागतात.",
        "प्रमाण पत्र के लिए बाबू रिश्वत मांग रहा है।",
        "The clerk is asking for 500 rupees to give my income certificate.",
        "Talathi certificate sathi paise magto aahe.",
    ],
)
def test_corruption_complaint_waits_for_an_officer(
    client: TestClient, citizen_headers: dict[str, str], settings: Settings, text: str
) -> None:
    ticket = _submit(
        client, citizen_headers, text, "C013", draft_token=_token(settings, text, "C013", user=_user_id(citizen_headers))
    )
    assert ticket["status"] == "In Review"
    assert "INTEGRITY_HOLD" in ticket["policy_gate_reason"]
    # Only the routing changes: the category and its official flags do not.
    assert ticket["category_id"] == "C013" and ticket["sensitive"] is False
    draft = client.post(
        "/api/grievances/intake-draft", headers=citizen_headers, json={"complaint_text": text}
    ).json()
    assert draft["requires_human_review_preview"] is True


def test_corruption_words_do_not_hold_ordinary_complaints(repo: DatabaseRepository) -> None:
    rows = repo.list_historical_grievances(limit=800)
    assert [r["complaint_text"] for r in rows if alleges_corruption(r["complaint_text"])] == []
    for text in (
        "पाण्याविना आम्ही लाचार झालो आहोत.",
        "बारिश का पानी घर में घुस गया है।",
        "The municipal commissioner should repair this road.",
        "पेन्शनचे पैसे मिळाले नाहीत.",
    ):
        assert not alleges_corruption(text), text


def test_app_supplied_confidence_is_ignored(
    client: TestClient, citizen_headers: dict[str, str]
) -> None:
    ticket = _submit(client, citizen_headers, "Large pothole on the road near Vazirabad.", "C001")
    assert ticket["status"] == "In Review"
    assert "LOW_CONFIDENCE_HOLD" in ticket["policy_gate_reason"]


def test_signed_routine_draft_is_dispatched_but_not_called_resolved(
    client: TestClient, citizen_headers: dict[str, str], settings: Settings
) -> None:
    text = "Large pothole on the road near Vazirabad."
    ticket = _submit(client, citizen_headers, text, "C001", draft_token=_token(settings, text, "C001", user=_user_id(citizen_headers)))
    assert ticket["policy_gate_reason"].startswith("AUTO_WORKFLOW_APPROVED")
    assert ticket["status"] == "In Progress"
    assert ticket["resolved_at"] is None


@pytest.mark.parametrize("tamper", ["text", "category", "user", "garbage", "access_token"])
def test_draft_token_cannot_be_reused_or_forged(
    client: TestClient, citizen_headers: dict[str, str], settings: Settings, tamper: str
) -> None:
    text = "Large pothole on the road near Vazirabad."
    token = {
        "text": _token(settings, "Some other complaint", "C001", user=_user_id(citizen_headers)),
        "category": _token(settings, text, "C009", user=_user_id(citizen_headers)),
        "user": _token(settings, text, "C001", user="someone-else"),
        "garbage": "not-a-token",
        "access_token": citizen_headers["Authorization"].removeprefix("Bearer "),
    }[tamper]
    assert _submit(client, citizen_headers, text, "C001", draft_token=token)["status"] == "In Review"


def test_draft_token_is_not_a_login(client: TestClient, settings: Settings) -> None:
    token = _token(settings, "x", "C001")
    assert client.get("/api/grievances/my", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_draft_and_submit_round_trip_keeps_token_valid(
    client: TestClient, citizen_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    offline = GeminiService.analyze_intake
    monkeypatch.setattr(
        GeminiService,
        "analyze_intake",
        lambda self, **kw: {**offline(self, **kw), "confidence_score": 0.95},
    )
    text = "Call me on 9876543210. Garbage is dumped in the open plot."
    draft = client.post(
        "/api/grievances/intake-draft", headers=citizen_headers,
        json={"complaint_text": text, "taluka": "Nanded", "locality": "Vazirabad"},
    ).json()
    assert "9876543210" not in draft["transcript_text"]
    res = client.post(
        "/api/grievances",
        headers=citizen_headers,
        json={
            "raw_complaint_text": draft["transcript_text"],
            "english_complaint_text": draft["english_complaint_text"],
            "category_id": draft["suggested_category_id"],
            "draft_token": draft["draft_token"],
            "broad_location_taluka": draft["broad_location_taluka"],
            "broad_location_locality": draft["broad_location_locality"],
            "confirmed_by_citizen": True,
        },
    )
    assert res.status_code == 201, res.text
    assert res.json()["policy_gate_reason"].startswith("AUTO_WORKFLOW_APPROVED")


def test_offline_router_never_reaches_auto_workflow_threshold(
    repo: DatabaseRepository, settings: Settings
) -> None:
    categories = repo.get_categories()
    for row in repo.list_historical_grievances(limit=800):
        route = suggest_route(row["complaint_text"], categories)
        assert route.confidence < settings.auto_resolve_confidence_threshold


def test_all_800_supplied_cases_reach_the_right_department(repo: DatabaseRepository) -> None:
    categories = repo.get_categories()
    rows = repo.list_historical_grievances(limit=800)
    assert len(rows) == 800
    wrong = [
        (r["grievance_id"], r["category_id"], got)
        for r in rows
        if (got := suggest_route(r["complaint_text"], categories).category_id) != r["category_id"]
    ]
    assert wrong == []


def test_safety_hold_blocks_routine_row_even_if_master_flags_change(repo: DatabaseRepository) -> None:
    decision = evaluate_policy_gate(
        category_row=repo.get_category("C001"),
        confidence_score=0.99,
        confidence_threshold=0.85,
        duplicate_cluster_size=1,
        citizen_anonymous=False,
        safety_hold_reason="SAFETY_SCREEN_HOLD: test",
    )
    assert decision["human_review_required"] is True
    assert decision["status"] == "In Review"


def test_model_inventing_a_category_goes_to_a_human(settings: Settings, repo: DatabaseRepository) -> None:
    class _Models:
        def generate_content(self, **_kw):
            return type("R", (), {"text": '{"suggested_category_id": "C999", "confidence_score": 7}'})()

    service = GeminiService(settings)
    service._client = type("C", (), {"models": _Models()})()
    out = service.analyze_intake(complaint_text="something", categories=repo.get_categories())
    assert out["suggested_category_id"] == "C028"
    assert out["confidence_score"] < settings.auto_resolve_confidence_threshold


def test_citizen_cannot_close_a_case_nobody_resolved(
    client: TestClient, citizen_headers: dict[str, str]
) -> None:
    gid = _submit(client, citizen_headers, "Garbage is dumped in the open plot.", "C007")["grievance_id"]
    res = client.post(f"/api/grievances/{gid}/dispute", headers=citizen_headers, json={"action": "confirm"})
    assert res.status_code == 409


def test_voice_webhook_requires_twilio_signature(
    client: TestClient, citizen_headers: dict[str, str], settings: Settings
) -> None:
    gid = _submit(client, citizen_headers, "Garbage is dumped in the open plot.", "C007")["grievance_id"]
    path = f"/api/grievances/{gid}/voice-gather"
    settings.twilio_auth_token = "twilio-test-token"
    settings.public_base_url = "https://api.example.org"

    assert client.post(path, data={"Digits": "2"}).status_code == 403
    assert client.post(path, data={"Digits": "2"}, headers={"X-Twilio-Signature": "x"}).status_code == 403

    good = twilio_signature(f"https://api.example.org{path}", {"Digits": "2"}, "twilio-test-token")
    assert client.post(path, data={"Digits": "2"}, headers={"X-Twilio-Signature": good}).status_code == 200

    settings.twilio_auth_token = ""
    settings.app_env = "production"
    assert client.post(path, data={"Digits": "2"}).status_code == 403


def test_twilio_signature_matches_published_example() -> None:
    params = {
        "CallSid": "CA1234567890ABCDE",
        "Caller": "+14158675309",
        "Digits": "1234",
        "From": "+14158675309",
        "To": "+18005551212",
    }
    url = "https://mycompany.com/myapp.php?foo=1&bar=2"
    assert twilio_signature(url, params, "12345") == "RSOYDt4T1cUTdK1PDd93/VVr8B8="


def test_policy_flags_are_not_hard_coded_in_router() -> None:
    source = (Path(__file__).resolve().parents[1] / "app/services/routing_service.py").read_text("utf-8")
    assert "sla_days" not in source and "department_id" not in source


def test_queue_shows_old_critical_case_before_newer_routine_cases(
    client: TestClient, citizen_headers: dict[str, str], repo: DatabaseRepository
) -> None:
    critical = _submit(client, citizen_headers, "A live electric wire has fallen on the road.", "C010")
    for text in ("Garbage is dumped in the open plot.", "Ration shop gives less grain."):
        _submit(client, citizen_headers, text, "C007" if "Garbage" in text else "C025")
    assert repo.list_grievances(limit=1)[0]["grievance_id"] == critical["grievance_id"]


@pytest.mark.parametrize(
    "text, category_id",
    [
        ("मुझे रोज़ पीटता है मेरा पति", "C017"),
        ("रोज़ मारता है मेरा पति", "C017"),
        ("सड़क पर गिरा है बिजली का तार", "C010"),
        ("तलाठी मांगता है रिश्वत", None),
    ],
)
@pytest.mark.parametrize("end", ["", ".", "।", "॥", " ।", "?"])
def test_a_sentence_sign_hides_no_danger(repo: DatabaseRepository, text: str, category_id: str | None, end: str) -> None:
    """Hindi speech recognition ends every sentence with "।". It is not a letter of the last word."""
    found = screen_safety(text + end, repo.get_categories())
    assert (found and found.category_id) == category_id
    if category_id is None:
        assert alleges_corruption(text + end)
    else:
        assert ("spouse" in found.signals) == (category_id == "C017") and ("wire" in found.signals) == (category_id == "C010")
