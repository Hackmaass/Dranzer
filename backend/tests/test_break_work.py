"""A failure halfway, two people at once, or a second press never loses work and never does it twice."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import time

from fastapi.testclient import TestClient
import httpx
import pytest

from app.services import notification_service, webhook_service
from app.services.audit_service import record_audit_event, verify_audit_chain
from app.services.idempotency import IdempotencyStore
from tests.test_known_gaps import submit
from tests.test_routing_safety import _submit, _token, _user_id

SECRET = "department-webhook-secret"
POTHOLE = "Large pothole on the road near Vazirabad."


@pytest.fixture()
def raw(client):
    """Like a real server: an unexpected fault is a 500 answer, not an exception in the test."""
    return TestClient(client.app, raise_server_exceptions=False)


def fail_once(repo, monkeypatch, name: str) -> None:
    real, calls = getattr(repo, name), []

    def broken(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("database went away")
        return real(*args, **kwargs)

    monkeypatch.setattr(repo, name, broken)


def meanwhile(repo, monkeypatch, name: str, action) -> None:
    """Someone else acts after this request has read the case and before it saves."""
    real, done = getattr(repo, name), []

    def wrapped(*args, **kwargs):
        if not done:
            done.append(1)
            action()
        return real(*args, **kwargs)

    monkeypatch.setattr(repo, name, wrapped)


def routine(client, headers, settings, **extra) -> dict:
    return _submit(client, headers, POTHOLE, "C001", draft_token=_token(settings, POTHOLE, "C001", user=_user_id(headers)), **extra)


def set_status(client, headers, gid: str, status: str, **extra):
    return client.patch(f"/api/grievances/{gid}/status", headers=headers, json={"status": status, **extra})


def answer(client, headers, gid: str, action: str, reason: str = "Still broken"):
    return client.post(f"/api/grievances/{gid}/dispute", headers=headers, json={"action": action, "reason": reason})


def report_done(client, order_id):
    body, now = json.dumps({"summary": "Work done"}).encode(), str(int(time.time()))
    signature = webhook_service.sign_webhook(body, now, SECRET)
    return client.post(
        f"/api/webhooks/work-orders/{order_id}/complete",
        content=body,
        headers={"X-Nivaran-Timestamp": now, "X-Nivaran-Signature": signature},
    )


def active_orders(repo, gid: str) -> list[dict]:
    return [w for w in repo.list_work_orders(gid) if w["dispatch_status"] in {"SIMULATED_SENT", "PENDING", "DELIVERED"}]


# ---- Everything is saved, or nothing is (faults 5 and 10) ----


@pytest.mark.parametrize("broken", ["create_work_order", "create_notification", "append_audit_log"])
def test_a_failure_while_filing_leaves_nothing_behind(
    raw, citizen_headers, settings, repo, monkeypatch, broken
):
    fail_once(repo, monkeypatch, broken)
    headers = {**citizen_headers, "Idempotency-Key": "half-saved-0001"}
    body = {
        "raw_complaint_text": POTHOLE,
        "english_complaint_text": POTHOLE,
        "category_id": "C001",
        "broad_location_taluka": "Nanded",
        "broad_location_locality": "Vazirabad",
        "confirmed_by_citizen": True,
        "draft_token": _token(settings, POTHOLE, "C001", user=_user_id(citizen_headers)),
    }
    assert raw.post("/api/grievances", headers=headers, json=body).status_code == 500
    assert repo.list_grievances(limit=None) == [] and repo.list_work_orders() == []
    raw.app.state.submit_idempotency = IdempotencyStore()  # As after a restart.
    second = raw.post("/api/grievances", headers=headers, json=body)
    assert second.status_code == 201, second.text
    gid = second.json()["grievance_id"]
    assert len(repo.list_grievances(limit=None)) == 1 and len(active_orders(repo, gid)) == 1
    assert repo.list_notifications(gid)
    assert "TRIAGE_AND_ROUTE" in {log["action"] for log in repo.list_audit_logs(gid)}


def test_a_photo_can_be_used_again_after_a_failed_filing(raw, citizen_headers, repo, monkeypatch):
    from io import BytesIO

    from PIL import Image

    photo = BytesIO()
    Image.new("RGB", (64, 64), (90, 90, 90)).save(photo, format="JPEG")
    uploaded = raw.post(
        "/api/media/upload", headers=citizen_headers, files={"file": ("a.jpg", photo.getvalue(), "image/jpeg")}
    ).json()["attachment_id"]
    fail_once(repo, monkeypatch, "create_work_order")
    assert submit(raw, citizen_headers, POTHOLE, "C001", attachment_id=uploaded).status_code == 500
    assert submit(raw, citizen_headers, POTHOLE, "C001", attachment_id=uploaded).status_code == 201


def test_a_failed_start_can_be_pressed_again(raw, citizen_headers, officer_headers, repo, monkeypatch):
    gid = submit(raw, citizen_headers, POTHOLE, "C001").json()["grievance_id"]
    fail_once(repo, monkeypatch, "create_work_order")
    assert set_status(raw, officer_headers, gid, "In Progress").status_code == 500
    assert repo.get_grievance(gid)["status"] == "In Review" and not active_orders(repo, gid)
    assert set_status(raw, officer_headers, gid, "In Progress").status_code == 200
    assert len(active_orders(repo, gid)) == 1


@pytest.mark.parametrize("broken", ["update_grievance", "append_audit_log"])
def test_a_departments_report_survives_a_failure(raw, citizen_headers, settings, repo, monkeypatch, broken):
    monkeypatch.setattr(settings, "work_order_webhook_secret", SECRET)
    gid = routine(raw, citizen_headers, settings)["grievance_id"]
    order = active_orders(repo, gid)[0]["work_order_id"]
    fail_once(repo, monkeypatch, broken)
    assert report_done(raw, order).status_code == 500
    again = report_done(raw, order).json()
    assert again["repeated"] is False and repo.get_grievance(gid)["status"] == "Resolved"


def test_a_work_order_is_sent_only_after_the_case_is_saved(raw, citizen_headers, settings, repo, monkeypatch):
    sent: list[str] = []
    monkeypatch.setattr(settings, "work_order_webhook_url", "https://dept.example/hook")
    monkeypatch.setattr(settings, "work_order_webhook_secret", SECRET)
    monkeypatch.setattr(webhook_service._sender, "submit", lambda _fn, _repo, order, _cfg: sent.append(order["grievance_id"]))
    fail_once(repo, monkeypatch, "append_audit_log")
    token = _token(settings, POTHOLE, "C001", user=_user_id(citizen_headers))
    assert submit(raw, citizen_headers, POTHOLE, "C001", draft_token=token).status_code == 500
    assert sent == []
    saved = submit(raw, citizen_headers, POTHOLE, "C001", draft_token=token).json()
    assert sent == [saved["grievance_id"]]


def test_filing_at_the_same_time_keeps_one_audit_chain(client, citizen_headers, settings, repo):
    first = submit(client, citizen_headers, POTHOLE, "C001").json()["grievance_id"]

    def file(n: int) -> int:
        return submit(client, citizen_headers, f"{POTHOLE} Number {n}", "C001", broad_location_locality=f"Ward {n}").status_code

    with ThreadPoolExecutor(12) as pool:
        filed = [pool.submit(file, n) for n in range(24)]
        noise = [
            pool.submit(
                record_audit_event, repo, grievance_id=first, actor="AI_SYSTEM", agent_or_user_name="t",
                action="NOISE", policy_rule_applied="-", decision_summary="-",
            )
            for _ in range(24)
        ]
        assert {f.result(timeout=30) for f in filed} == {201}
        for entry in noise:
            entry.result(timeout=30)
    logs = sorted(repo.list_audit_logs(limit=1000), key=lambda row: row["id"])
    assert len(logs) >= 48 and verify_audit_chain(logs)


# ---- Two people at once (fault 9) ----


def test_assigning_does_not_undo_a_repair(client, citizen_headers, officer_headers, repo, monkeypatch):
    gid = submit(client, citizen_headers, POTHOLE, "C001").json()["grievance_id"]
    meanwhile(
        repo, monkeypatch, "get_department",
        lambda: set_status(client, officer_headers, gid, "Resolved", resolution_text="Filled the hole"),
    )
    late = client.patch(f"/api/grievances/{gid}/assign", headers=officer_headers, json={"assigned_officer": "Officer B"})
    assert late.status_code == 409 and repo.get_grievance(gid)["status"] == "Resolved"


def test_correcting_does_not_reopen_a_closed_case(client, citizen_headers, officer_headers, repo, monkeypatch):
    gid = submit(client, citizen_headers, POTHOLE, "C001").json()["grievance_id"]
    set_status(client, officer_headers, gid, "Resolved", resolution_text="Filled the hole")
    meanwhile(repo, monkeypatch, "get_category", lambda: answer(client, citizen_headers, gid, "confirm"))
    body = {"category_id": "C002", "reason": "It is a footpath"}
    late = client.patch(f"/api/grievances/{gid}/category", headers=officer_headers, json=body)
    assert late.status_code == 409 and repo.get_grievance(gid)["status"] == "Closed"


def test_an_officer_cannot_reopen_what_the_citizen_closed(client, citizen_headers, officer_headers, repo):
    gid = submit(client, citizen_headers, POTHOLE, "C001").json()["grievance_id"]
    set_status(client, officer_headers, gid, "Resolved", resolution_text="Filled the hole")
    assert answer(client, citizen_headers, gid, "confirm").status_code == 200
    assert set_status(client, officer_headers, gid, "In Review").status_code == 409
    assert repo.get_grievance(gid)["status"] == "Closed"
    assert answer(client, citizen_headers, gid, "dispute").status_code == 200  # The citizen still can.


# ---- One active work order (faults 11 and 23) ----


def test_one_case_has_one_active_work_order(client, citizen_headers, officer_headers, repo):
    gid = submit(client, citizen_headers, POTHOLE, "C001").json()["grievance_id"]
    for status in ("In Progress", "Escalated", "In Progress"):
        assert set_status(client, officer_headers, gid, status).status_code == 200
    again = client.post("/api/work-orders", headers=officer_headers, json={"grievance_id": gid})
    assert again.status_code == 409 and len(active_orders(repo, gid)) == 1


def test_pressing_send_twice_at_once_makes_one_order(client, citizen_headers, officer_headers, repo):
    gid = submit(client, citizen_headers, POTHOLE, "C001").json()["grievance_id"]
    with ThreadPoolExecutor(6) as pool:
        codes = list(
            pool.map(
                lambda _: client.post("/api/work-orders", headers=officer_headers, json={"grievance_id": gid}).status_code,
                range(6),
            )
        )
    assert sorted(codes) == [201, 409, 409, 409, 409, 409] and len(active_orders(repo, gid)) == 1


def test_a_late_report_on_old_work_does_not_resolve_a_disputed_case(
    client, citizen_headers, officer_headers, settings, repo, monkeypatch
):
    monkeypatch.setattr(settings, "work_order_webhook_secret", SECRET)
    gid = routine(client, citizen_headers, settings)["grievance_id"]
    old = active_orders(repo, gid)[0]["work_order_id"]
    set_status(client, officer_headers, gid, "Resolved", resolution_text="Filled the hole")
    assert answer(client, citizen_headers, gid, "dispute").status_code == 200
    assert set_status(client, officer_headers, gid, "In Progress").status_code == 200
    new = active_orders(repo, gid)
    assert len(new) == 1 and new[0]["work_order_id"] != old  # New work after a dispute gets its own order.
    assert report_done(client, old).status_code == 200
    assert repo.get_grievance(gid)["status"] == "In Progress"
    assert report_done(client, new[0]["work_order_id"]).json()["status"] == "Resolved"


# ---- A message is saved before it is sent (fault 22) ----


@pytest.mark.parametrize("broken", ["create_notification", "update_notification_status"])
def test_officers_message_is_never_sent_twice(
    raw, citizen_headers, officer_headers, settings, repo, monkeypatch, broken
):
    gid = submit(raw, citizen_headers, POTHOLE, "C001").json()["grievance_id"]
    for name, value in (
        ("notification_mode", "live"), ("whatsapp_access_token", "fake"), ("whatsapp_phone_number_id", "fake"),
        ("test_contacts", "+919876543210"),
    ):
        monkeypatch.setattr(settings, name, value)
    sent: list[str] = []

    def post(url: str, **_kwargs) -> httpx.Response:
        sent.append(url)
        return httpx.Response(200, request=httpx.Request("POST", url))

    monkeypatch.setattr(notification_service.httpx, "post", post)
    fail_once(repo, monkeypatch, broken)
    body = {"channels": ["whatsapp"], "custom_message": "The crew visits tomorrow"}
    for _ in range(2):
        raw.post(f"/api/grievances/{gid}/notify", headers=officer_headers, json=body)
    assert len(sent) == 1
