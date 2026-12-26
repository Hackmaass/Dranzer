"""Retries never send twice, failures stay visible, and a deadline alert reaches a supervisor."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import time

import httpx
import pytest

from app.services import notification_service, webhook_service
from app.services.case_lifecycle import LifecycleError, confirm_fixed, reopen_for_citizen
from app.services.idempotency import IdempotencyStore
from app.services.notification_service import dispatch_citizen_notification
from app.services.sla_service import sweep_open_grievances
from tests.test_known_gaps import submit


@pytest.fixture()
def ticket(client, citizen_headers):
    return submit(client, citizen_headers, "Large pothole on main road", "C001").json()


@pytest.fixture()
def whatsapp(settings, monkeypatch):
    """A fake WhatsApp. No real message can leave: the network call itself is replaced."""
    settings.notification_mode = "live"
    settings.whatsapp_access_token = settings.whatsapp_phone_number_id = "fake"
    sent: list[str] = []
    reply = {"code": 200}

    def post(url, **kwargs):
        sent.append(kwargs["json"]["text"]["body"])
        if reply["code"] == 0:
            raise httpx.ReadTimeout("no answer")
        return httpx.Response(reply["code"], request=httpx.Request("POST", url))

    monkeypatch.setattr(notification_service.httpx, "post", post)
    return sent, reply


def tell(repo, settings, ticket, status="In Progress", **extra):
    return dispatch_citizen_notification(
        repo, settings, grievance_id=ticket["grievance_id"], status=status, identity_hiding=False,
        department_name="Roads", phone="+919800000001", **extra,
    )


# ------------------------------------------------------------------ messages
def test_the_same_update_is_sent_once(repo, settings, ticket, whatsapp):
    sent, _ = whatsapp
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda _: tell(repo, settings, ticket), range(8)))
    assert len(sent) == 1
    tell(repo, settings, ticket, "Resolved")
    assert len(sent) == 2, "a different update is a new message"


def test_a_refused_message_stays_visible_and_can_be_retried(client, officer_headers, repo, settings, ticket, whatsapp):
    sent, reply = whatsapp
    reply["code"] = 400
    row = tell(repo, settings, ticket)[0]
    shown = {n["id"]: n["status"] for n in client.get("/api/admin/notifications", headers=officer_headers).json()}
    assert shown[str(row["id"])] == "LIVE_FALLBACK_400"
    reply["code"] = 200
    path = f"/api/admin/notifications/{row['id']}/retry"
    assert client.post(path, headers=officer_headers).json()["status"] == "LIVE_SENT"
    assert client.post(path, headers=officer_headers).status_code == 409, "already delivered"
    assert len(sent) == 2


def test_a_message_that_may_have_arrived_is_never_sent_again(client, officer_headers, repo, settings, ticket, whatsapp):
    sent, reply = whatsapp
    reply["code"] = 0
    row = tell(repo, settings, ticket)[0]
    assert row["status"] == "UNKNOWN"
    reply["code"] = 200
    tell(repo, settings, ticket)
    assert client.post(f"/api/admin/notifications/{row['id']}/retry", headers=officer_headers).status_code == 409
    assert len(sent) == 1


def test_an_officer_pressing_send_twice_sends_once(client, officer_headers, repo, ticket):
    path = f"/api/grievances/{ticket['grievance_id']}/notify"
    before = len(repo.list_notifications(ticket["grievance_id"]))
    body = {"channels": ["whatsapp"], "custom_message": "The crew visits tomorrow"}
    first, second = (client.post(path, headers=officer_headers, json=body) for _ in range(2))
    assert first.status_code == second.status_code == 200
    assert len(repo.list_notifications(ticket["grievance_id"])) == before + 1
    assert second.json()["already_sent"] is True


# ------------------------------------------------------------------ work orders and submissions
def test_a_restart_does_not_lose_a_work_order(repo, settings, ticket, monkeypatch):
    settings.work_order_webhook_url, settings.work_order_webhook_secret = "https://dept.invalid/hook", "s" * 32
    row = repo.create_work_order(
        grievance_id=ticket["grievance_id"], department_id="D001", mock_webhook_id="M", webhook_payload={"a": 1},
        created_by="AI_SYSTEM", dispatch_status="PENDING",
    )
    keys: list[str] = []

    def receive(request: httpx.Request) -> httpx.Response:
        keys.append(request.headers["Idempotency-Key"])
        return httpx.Response(200)

    transport = httpx.MockTransport(receive)
    assert webhook_service.resume_pending_work_orders(repo, settings, transport=transport) == 0, "still being sent"
    time.sleep(0.05)
    assert webhook_service.resume_pending_work_orders(repo, settings, transport=transport, older_than_seconds=0) == 1
    assert webhook_service.resume_pending_work_orders(repo, settings, transport=transport, older_than_seconds=0) == 0
    assert keys == [str(row["work_order_id"])], "the receiver can recognise a repeat by this key"


def test_resubmitting_after_a_restart_returns_the_same_case(client, citizen_headers, repo):
    headers = {**citizen_headers, "Idempotency-Key": "app-retry-0001"}
    first = submit(client, headers, "Large pothole on main road", "C001").json()
    client.app.state.submit_idempotency = IdempotencyStore()  # What a restart leaves behind.
    again = submit(client, headers, "Large pothole on main road", "C001")
    assert again.status_code == 201 and again.json()["grievance_id"] == first["grievance_id"]
    assert len(repo.list_grievances(limit=None)) == 1


# ------------------------------------------------------------------ simultaneous updates
def test_confirm_and_dispute_together_keep_one_answer(repo, ticket):
    gid = ticket["grievance_id"]
    for _ in range(10):
        repo.update_grievance(gid, {"status": "Resolved", "dispute_count": 0})
        case = repo.get_grievance(gid)
        logs = len(repo.list_audit_logs(gid))

        def act(kind, case=case):
            try:
                if kind == "confirm":
                    return confirm_fixed(repo, case, who="c", action="A", summary="s")["status"]
                return reopen_for_citizen(repo, case, who="c", action="B", reason="Not fixed")["status"]
            except LifecycleError:
                return None

        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(act, ["confirm", "dispute"] * 2))
        final = repo.get_grievance(gid)
        assert {r for r in results if r} == {final["status"]}
        assert len(repo.list_audit_logs(gid)) == logs + 1 and final["dispute_count"] <= 1


def test_two_deadline_checks_together_record_one_alert(repo, ticket):
    gid = ticket["grievance_id"]
    repo.update_grievance(gid, {"due_at": datetime.now(timezone.utc) - timedelta(days=1), "sla_alert_status": "NONE"})
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda _: sweep_open_grievances(repo), range(4)))
    assert sum(a["action"] == "SLA_AUTO_BREACHED" for a in repo.list_audit_logs(gid)) == 1
    assert len([a for a in repo.list_supervisor_alerts() if a["grievance_id"] == gid]) == 1


def test_many_people_reading_at_once_never_wait_for_each_other_forever(client, citizen_headers, ticket):
    path = f"/api/grievances/{ticket['grievance_id']}"
    started = time.perf_counter()
    with ThreadPoolExecutor(24) as pool:
        codes = list(pool.map(lambda _: client.get(path, headers=citizen_headers).status_code, range(96)))
    assert set(codes) == {200} and time.perf_counter() - started < 20


# ------------------------------------------------------------------ supervisor alerts
def test_a_late_case_reaches_the_supervisor_until_seen(client, citizen_headers, officer_headers, settings, repo, ticket):
    gid = ticket["grievance_id"]
    repo.update_grievance(gid, {"due_at": datetime.now(timezone.utc) - timedelta(hours=1)})
    sweep_open_grievances(repo)
    alerts = client.get("/api/admin/supervisor-alerts", headers=officer_headers).json()
    assert [(a["grievance_id"], a["level"], a["acknowledged_at"]) for a in alerts] == [(gid, "BREACHED", None)]

    settings.department_officer_passcodes = "D001:roads-desk-passcode-01"
    token = client.post("/api/auth/officer-login", json={"passcode": "roads-desk-passcode-01"}).json()["access_token"]
    desk = {"Authorization": f"Bearer {token}"}
    path = f"/api/admin/supervisor-alerts/{alerts[0]['alert_id']}/acknowledge"
    assert client.get("/api/admin/supervisor-alerts", headers=desk).status_code == 403
    assert client.post(path, headers=desk).status_code == 403

    assert client.post(path, headers=officer_headers).status_code == 200
    assert client.post(path, headers=officer_headers).status_code == 409
    sweep_open_grievances(repo)
    assert client.get("/api/admin/supervisor-alerts", headers=officer_headers).json() == []
    assert any(a["action"] == "SUPERVISOR_ALERT_SEEN" for a in repo.list_audit_logs(gid))

    # The citizen reopens it, so the supervisor hears about it again.
    repo.update_grievance(gid, {"status": "Resolved"})
    client.post(f"/api/grievances/{gid}/dispute", headers=citizen_headers, json={"action": "dispute", "reason": "Still broken"})
    sweep_open_grievances(repo)
    assert len(client.get("/api/admin/supervisor-alerts", headers=officer_headers).json()) == 1


def test_one_bad_case_does_not_stop_the_deadline_check(client, citizen_headers, repo, ticket, monkeypatch):
    other = submit(client, citizen_headers, "Streetlight not working", "C009").json()
    late = datetime.now(timezone.utc) - timedelta(days=1)
    for case in (ticket, other):
        repo.update_grievance(case["grievance_id"], {"due_at": late, "sla_alert_status": "NONE"})
    save = repo.update_grievance

    def broken_for_one(gid, *args, **kwargs):
        if gid == ticket["grievance_id"]:
            raise RuntimeError("cannot save")
        return save(gid, *args, **kwargs)

    monkeypatch.setattr(repo, "update_grievance", broken_for_one)
    result = sweep_open_grievances(repo)
    assert result["failed_ids"] == [ticket["grievance_id"]]
    assert repo.get_grievance(other["grievance_id"])["sla_alert_status"] == "BREACHED"


# ------------------------------------------------------------------ many cases
def test_600_cases_are_all_checked_listed_and_counted(client, officer_headers, repo, ticket):
    base = {k: v for k, v in repo.get_grievance(ticket["grievance_id"]).items() if not k.endswith("_media_version")}
    late = datetime.now(timezone.utc) - timedelta(days=1)
    for i in range(599):
        repo.create_grievance(
            {**base, "grievance_id": f"GRV-LOAD-{i:04d}", "embedding": None, "due_at": late, "sla_alert_status": "NONE",
             "priority": "CRITICAL" if i == 598 else "LOW"}
        )
    started = time.perf_counter()
    assert sweep_open_grievances(repo)["checked_count"] == 600
    assert time.perf_counter() - started < 20
    assert len(repo.list_supervisor_alerts()) >= 599

    seen: list[str] = []
    while page := client.get(f"/api/admin/queue?limit=250&offset={len(seen)}", headers=officer_headers).json():
        seen += [g["grievance_id"] for g in page]
    assert len(seen) == len(set(seen)) == 600
    assert seen[0] == "GRV-LOAD-0598", "one critical case comes before hundreds of small ones"
    assert client.get("/api/admin/analytics", headers=officer_headers).json()["summary"]["live_total"] == 600
    assert len(client.get("/api/admin/sla-alerts", headers=officer_headers).json()["alerts"]) >= 599
