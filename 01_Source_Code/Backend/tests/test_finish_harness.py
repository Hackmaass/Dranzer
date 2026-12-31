"""Hardening tests for the final handover harness."""

from __future__ import annotations

import httpx
import pytest

from app.services import case_lifecycle, update_calls
from app.services.case_lifecycle import LifecycleError, reopen_for_citizen
from app.services.notification_service import PENDING
from app.services.update_calls import CallRefused
from tests.test_routing_safety import _submit, _token, _user_id


def _make_case(repo, *, category_id="C001", status="Resolved", dispute_count=0, dispute_reason=None, vault_id=None):
    return repo.create_grievance(
        {
            "grievance_id": f"NIV-TEST-{dispute_count}-{status[:3]}",
            "vault_id": vault_id,
            "category_id": category_id,
            "department_id": "D001",
            "citizen_text": "Water pipe leaking near bus stand",
            "original_language": "en",
            "language": "en",
            "priority": "Medium",
            "status": status,
            "sensitive": False,
            "identity_hiding": False,
            "ai_auto_closed": False,
            "policy_gate_reason": "AUTO_ROUTED",
            "sla_alert_status": "NORMAL",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "CIDCO",
            "due_at": "2026-12-30T00:00:00+00:00",
            "dispute_count": dispute_count,
            "dispute_reason": dispute_reason,
        }
    )


def test_a_dispute_always_reopens_and_a_retry_counts_once(repo):
    assert case_lifecycle.PERSON_AFTER == 5

    # Dispute #5 on a Resolved case succeeds.
    case = _make_case(repo, status="Resolved", dispute_count=4)
    case = repo.update_grievance(case["grievance_id"], {"dispute_count": 4})
    reopened = reopen_for_citizen(repo, case, who="ANON-1", action="CITIZEN_DISPUTED", reason="Still leaking")
    assert reopened["status"] == "Disputed"
    assert reopened["dispute_count"] == 5

    # Exact same reason retried after a lost response stays idempotent (returns case).
    retried = reopen_for_citizen(repo, reopened, who="ANON-1", action="CITIZEN_DISPUTED", reason="Still leaking")
    assert retried["dispute_count"] == 5

    # It is open already, so another reason has nothing to reopen.
    with pytest.raises(LifecycleError, match="open again already"):
        reopen_for_citizen(repo, reopened, who="ANON-1", action="CITIZEN_DISPUTED", reason="Reopening again")

    # After the next repair the citizen can say no again, as often as it is not fixed.
    fixed = repo.update_grievance(case["grievance_id"], {"status": "Resolved"})
    again = reopen_for_citizen(repo, fixed, who="ANON-1", action="CITIZEN_DISPUTED", reason="Reopening again")
    assert (again["status"], again["dispute_count"]) == ("Disputed", 6)


def test_the_sixth_dispute_reopens_the_same_case(client, citizen_headers, settings, repo):
    text = "Large pothole on the road near Vazirabad."
    created = _submit(
        client,
        citizen_headers,
        text,
        "C001",
        draft_token=_token(settings, text, "C001", user=_user_id(citizen_headers)),
    )
    gid = created["grievance_id"]
    repo.update_grievance(gid, {"status": "Resolved", "dispute_count": 5})

    resp = client.post(
        f"/api/grievances/{gid}/dispute",
        headers=citizen_headers,
        json={"action": "dispute", "reason": "It is still not fixed"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["grievance_id"] == gid and repo.get_grievance(gid)["status"] == "Disputed"


def test_update_call_handles_missing_category_and_dedupe_race(repo, settings, monkeypatch):
    auth_user_id = repo.get_or_create_citizen_account(
        phone_lookup_hash="test-hash-finish-harness",
        verified_e164_phone="+919876543210",
    )
    vault_id = repo.create_citizen_vault(
        auth_user_id=auth_user_id,
        anonymized_alias="ANON-CALL1",
        full_name="Test Citizen",
        phone="+919876543210",
        email=None,
        precise_address=None,
        precise_lat=None,
        precise_lng=None,
    )
    case = _make_case(repo, category_id="CAT-DOES-NOT-EXIST", status="In Progress", vault_id=vault_id)

    with pytest.raises(CallRefused):
        update_calls.call(repo, settings, case)

    # Dedupe race where create_notification returns None and get_notification also returns None.
    monkeypatch.setattr(repo, "get_category", lambda _cid: {"category_id": _cid, "category_name": "Water", "subcategory": "Water"})
    monkeypatch.setattr(repo, "create_notification", lambda **_kw: None)
    monkeypatch.setattr(repo, "get_notification", lambda **_kw: None)
    with pytest.raises(CallRefused):
        update_calls.call(repo, settings, case)


def test_update_call_ring_swallows_post_twilio_status_db_error(repo, settings, monkeypatch):
    monkeypatch.setattr(
        httpx,
        "post",
        lambda *_a, **_kw: httpx.Response(201, json={"sid": "CA123"}),
    )
    monkeypatch.setattr(update_calls, "_twiml", lambda *_a, **_kw: "<Response/>")

    def boom(*_a, **_kw):
        raise RuntimeError("transient db error")

    monkeypatch.setattr(repo, "update_notification_status", boom)
    row = {"id": "notif-1", "message_body": "Hello", "status": PENDING}
    # Must not raise unhandled exception inside the background executor thread.
    update_calls._ring(repo, settings, row, "+919812345678", "", "en")
