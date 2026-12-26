"""Work-orders, officer corrections, retries, speech fallback and provider limits."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import time

from fastapi.testclient import TestClient
import httpx
import pytest

from app.config import Settings
from app.db import DatabaseRepository
from app.services import ai_client, webhook_service
from app.services.audit_service import record_audit_event, verify_audit_chain
from app.services.tts_service import SpeechUnavailable, TTSService
from tests.test_routing_safety import _submit, _token, _user_id

SECRET = "department-webhook-secret"
POTHOLE = "Large pothole on the road near Vazirabad."


@pytest.fixture(autouse=True)
def _fresh_breakers():
    ai_client.reset_providers()
    yield
    ai_client.reset_providers()


def _routine(client: TestClient, headers: dict[str, str], settings: Settings) -> dict:
    token = _token(settings, POTHOLE, "C001", user=_user_id(headers))
    return _submit(client, headers, POTHOLE, "C001", draft_token=token)


def _complete(client: TestClient, order_id: str, summary: str = "Pothole filled.", **override) -> httpx.Response:
    body = json.dumps({"summary": summary}).encode()
    timestamp = override.get("timestamp", str(int(time.time())))
    signature = override.get("signature", webhook_service.sign_webhook(body, timestamp, SECRET))
    return client.post(
        f"/api/webhooks/work-orders/{order_id}/complete",
        content=body,
        headers={"X-Nivaran-Timestamp": timestamp, "X-Nivaran-Signature": signature},
    )


def test_routine_case_runs_from_dispatch_to_citizen_confirmation(
    client, citizen_headers, settings, repo, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "work_order_webhook_secret", SECRET)
    case = _routine(client, citizen_headers, settings)
    gid = case["grievance_id"]
    order = repo.list_work_orders(gid)[0]
    assert order["dispatch_status"] == "SIMULATED_SENT"  # no URL configured, so it says so

    assert _complete(client, order["work_order_id"], signature="0" * 64).status_code == 403
    assert _complete(client, order["work_order_id"], timestamp=str(int(time.time()) - 900)).status_code == 403
    assert repo.get_grievance(gid)["status"] == "In Progress"

    assert _complete(client, order["work_order_id"]).json()["status"] == "Resolved"
    events = len(repo.list_audit_logs(grievance_id=gid))
    assert _complete(client, order["work_order_id"]).json()["repeated"] is True
    assert len(repo.list_audit_logs(grievance_id=gid)) == events

    done = client.post(f"/api/grievances/{gid}/dispute", headers=citizen_headers, json={"action": "confirm"})
    assert done.json()["status"] == "Closed"


def test_callback_is_refused_without_a_configured_secret(client, citizen_headers, settings, repo) -> None:
    case = _routine(client, citizen_headers, settings)
    order = repo.list_work_orders(case["grievance_id"])[0]
    assert _complete(client, order["work_order_id"]).status_code == 403


def test_sensitive_case_is_held_and_never_resolved_by_a_callback(
    client, citizen_headers, officer_headers, settings, repo, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "work_order_webhook_secret", SECRET)
    case = _submit(client, citizen_headers, "A live electric wire has fallen on the road.", "C010")
    gid = case["grievance_id"]
    held = repo.list_work_orders(gid)[0]
    assert held["dispatch_status"] == "HELD_FOR_OFFICER"
    assert _complete(client, held["work_order_id"]).status_code == 409

    client.patch(f"/api/grievances/{gid}/status", headers=officer_headers, json={"status": "In Progress"})
    released = repo.list_work_orders(gid)[0]
    assert released["dispatch_status"] == "SIMULATED_SENT"
    assert _complete(client, released["work_order_id"]).status_code == 200
    assert repo.get_grievance(gid)["status"] == "In Progress"


def test_work_order_is_signed_and_retried(client, citizen_headers, settings, repo) -> None:
    case = _routine(client, citizen_headers, settings)
    order = repo.list_work_orders(case["grievance_id"])[0]
    assert repo.update_work_order_status(str(order["work_order_id"]), "PENDING", only_from="SIMULATED_SENT")
    live = settings.model_copy(
        update={"work_order_webhook_url": "https://dept.example/hook", "work_order_webhook_secret": SECRET}
    )
    seen: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(500 if len(seen) == 1 else 200)

    result = webhook_service.deliver_work_order(
        repo, dict(order), live, transport=httpx.MockTransport(answer), delays=(0, 0)
    )
    assert result == "DELIVERED" == repo.get_work_order(order["work_order_id"])["dispatch_status"]
    assert len({r.headers["Idempotency-Key"] for r in seen}) == 1 and len(seen) == 2
    assert webhook_service.webhook_signature_valid(
        seen[1].content, seen[1].headers["X-Nivaran-Timestamp"], seen[1].headers["X-Nivaran-Signature"], SECRET
    )


def test_officer_corrects_routine_to_sensitive(client, citizen_headers, officer_headers, settings, repo) -> None:
    gid = _routine(client, citizen_headers, settings)["grievance_id"]
    res = client.patch(
        f"/api/grievances/{gid}/category",
        headers=officer_headers,
        json={"category_id": "C017", "reason": "Caller 9876543210 described harassment."},
    )
    case, master = res.json(), repo.get_category("C017")
    assert case["department_id"] == master["responsible_department_id"]
    assert case["sensitive"] and case["identity_hiding"] and case["status"] == "In Review"
    assert case["location_precision"] == "TALUKA_CENTROID"
    entry = next(e for e in repo.list_audit_logs(grievance_id=gid) if e["action"] == "CATEGORY_CORRECTED")
    assert entry["metadata"]["from_category"] == "C001" and "9876543210" not in entry["decision_summary"]


def test_correction_away_from_sensitive_keeps_protection(client, citizen_headers, officer_headers) -> None:
    gid = _submit(client, citizen_headers, "A man is stalking women near the garden.", "C017")["grievance_id"]
    case = client.patch(
        f"/api/grievances/{gid}/category", headers=officer_headers,
        json={"category_id": "C016", "reason": "About the garden itself."},
    ).json()
    assert case["category_id"] == "C016"
    assert case["sensitive"] and case["identity_hiding"] and not case["auto_resolution_allowed"]


def test_citizen_cannot_correct_category(client, citizen_headers, settings) -> None:
    gid = _routine(client, citizen_headers, settings)["grievance_id"]
    res = client.patch(
        f"/api/grievances/{gid}/category", headers=citizen_headers,
        json={"category_id": "C002", "reason": "I prefer this."},
    )
    assert res.status_code == 403


def test_parallel_retries_make_one_ticket(client, citizen_headers, repo) -> None:
    body = {
        "raw_complaint_text": POTHOLE, "english_complaint_text": POTHOLE,
        "category_id": "C001", "confirmed_by_citizen": True,
        "broad_location_taluka": "Nanded",
        "broad_location_locality": "Vazirabad",
    }
    headers = {**citizen_headers, "Idempotency-Key": "phone-retry-0001"}
    with ThreadPoolExecutor(10) as pool:
        answers = list(pool.map(lambda _: client.post("/api/grievances", headers=headers, json=body), range(10)))
    assert {a.status_code for a in answers} == {201}
    assert len({a.json()["grievance_id"] for a in answers}) == 1 == len(repo.list_grievances(limit=None))


def test_audit_chain_survives_parallel_writes(client, citizen_headers, repo: DatabaseRepository) -> None:
    gid = _submit(client, citizen_headers, "Pothole near bus stand.", "C001")["grievance_id"]
    before = len(repo.list_audit_logs(gid))

    def write(n: int) -> None:
        record_audit_event(
            repo, grievance_id=gid, actor="AI_SYSTEM", agent_or_user_name="t",
            action=f"A{n}", policy_rule_applied="-", decision_summary="-",
        )

    with ThreadPoolExecutor(16) as pool:
        list(pool.map(write, range(200)))
    hashes = [e["prev_hash"] for e in repo.list_audit_logs(gid, limit=1000)]
    assert len(set(hashes)) == len(hashes) == before + 200


def test_queue_reads_aliases_once(client, citizen_headers, officer_headers, repo, monkeypatch) -> None:
    for text in ("Pothole near bus stand.", "Garbage pile near school.", "Water leakage in lane."):
        _submit(client, citizen_headers, text, "C001")
    for row in repo._grievances.values():
        row.pop("anonymized_alias", None)
    calls: list[int] = []
    original = repo.get_vault_aliases
    monkeypatch.setattr(repo, "get_vault_aliases", lambda ids: calls.append(len(ids)) or original(ids))
    monkeypatch.setattr(repo, "get_citizen_vault", lambda _id: pytest.fail("one query per row"))
    rows = client.get("/api/admin/queue", headers=officer_headers).json()
    assert len(rows) == 3 and len(calls) == 1
    assert all(r["anonymized_alias"].startswith("ANON") for r in rows)


def test_untranslated_speech_is_not_read_in_a_marathi_voice(settings) -> None:
    speech = TTSService(settings)
    with pytest.raises(SpeechUnavailable) as plain:
        speech.synthesize(text="The road crew visits tomorrow.", language="mr")
    assert (plain.value.text, plain.value.language) == ("The road crew visits tomorrow.", "en")
    with pytest.raises(SpeechUnavailable) as known:
        speech.synthesize(text="Ticket GRV-2026-0001 submitted. Current status is In Review.", language="mr")
    assert known.value.language == "mr" and "तक्रार क्रमांक" in known.value.text


def test_failing_provider_is_paused(settings) -> None:
    calls: list[int] = []

    def fail() -> None:
        calls.append(1)
        raise TimeoutError

    for _ in range(6):
        with pytest.raises((TimeoutError, ai_client.ProviderUnavailable)):
            ai_client.guarded("gemini", fail)
    assert len(calls) == 3
    assert ai_client.provider_health()["gemini"] == "OPEN"


def test_gemini_client_has_a_time_limit(settings) -> None:
    client = ai_client.gemini_client(settings.model_copy(update={"gemini_api_key": "not-a-real-key"}))
    assert client is not None
    assert client._client._api_client._http_options.timeout == int(settings.gemini_timeout_seconds * 1000)


def test_latency_is_reported_by_route_without_case_ids(client, citizen_headers, officer_headers) -> None:
    gid = _submit(client, citizen_headers, POTHOLE, "C001")["grievance_id"]
    res = client.get(f"/api/grievances/{gid}", headers={**citizen_headers, "X-Request-ID": "abc-12345"})
    assert res.headers["X-Request-ID"] == "abc-12345"
    routes = client.get("/api/admin/performance", headers=officer_headers).json()["routes"]
    assert any(r["route"].endswith("/{grievance_id}") and r["p95_ms"] > 0 for r in routes)
    assert gid not in json.dumps(routes)
    assert client.get("/api/admin/performance", headers=citizen_headers).status_code == 403


def test_paid_ai_calls_are_limited_per_person(client: TestClient, citizen_headers: dict) -> None:
    body = {"text": "Test", "language": "en"}
    client.app.state.ai_user_limiter._max_attempts = 2
    codes = [client.post("/api/tts", json=body, headers=citizen_headers).status_code for _ in range(3)]
    assert codes[2] == 429 and 429 not in codes[:2]

    # The draft shares the same allowance; another person on the same network is unaffected.
    draft = {"complaint_text": "Pothole near the school", "language": "en"}
    blocked = client.post("/api/grievances/intake-draft", json=draft, headers=citizen_headers)
    assert blocked.status_code == 429 and int(blocked.headers["Retry-After"]) > 0
    other = client.post("/api/auth/citizen/anonymous").json()["access_token"]
    ok = client.post("/api/grievances/intake-draft", json=draft, headers={"Authorization": f"Bearer {other}"})
    assert ok.status_code == 200
