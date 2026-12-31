"""The guided demo: a second server with made-up cases behind /api/demo of the real one, and the whole story on it."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient
import httpx
import pytest

from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.main import create_app
from app.routers import demo as demo_router

STORY = ("pipe burst, road damaged, street light off", "Taroda village, Nanded", "since two days")
WATER, ROADS, LIGHT = "D002", "D001", "D005"


def _server(**changes) -> FastAPI:
    cfg = Settings(**{
        "app_env": "development", "database_url": "", "supabase_url": "", "gemini_api_key": "", "sarvam_api_key": "",
        "elevenlabs_api_key": "", "langfuse_public_key": "", "citizen_otp_provider": "mock", "dev_citizen_mock_otp": "123456",
        "citizen_identity_pepper": "test-citizen-identity-pepper-at-least-32-chars", "sla_sweep_interval_seconds": 0,
        "notification_mode": "mock", **changes,
    })
    server, repo = create_app(cfg), DatabaseRepository(cfg)
    server.dependency_overrides[get_settings] = lambda: cfg
    server.dependency_overrides[get_repo] = lambda: repo
    server.state.repo = repo
    return server


@pytest.fixture()
def pretend() -> FastAPI:
    return _server()


@pytest.fixture()
def real(pretend: FastAPI) -> FastAPI:
    server = _server(jwt_secret="the-real-server-has-another-secret-000", demo_server_url="http://demo:8000")
    server.dependency_overrides[demo_router.demo_client] = lambda: httpx.AsyncClient(
        transport=httpx.ASGITransport(app=pretend), base_url="http://demo:8000"
    )
    return server


@pytest.fixture()
def web(real: FastAPI) -> TestClient:
    return TestClient(real)


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _citizen(web: TestClient, base: str = "/api/demo") -> str:
    who = {"name": "Asha", "phone": "9876543210"}
    assert web.post(f"{base}/api/auth/citizen/start", json=who).status_code == 200
    answer = web.post(f"{base}/api/auth/citizen/otp/verify", json={**who, "code": "123456"})
    assert answer.status_code == 200, answer.text
    return answer.json()["access_token"]


def _officer(web: TestClient, role: str, department_id: str | None = None) -> dict[str, str]:
    choice = {"role": role, **({"department_id": department_id} if department_id else {})}
    answer = web.post("/api/demo/api/auth/officer/demo", json=choice)
    assert answer.status_code == 200, answer.text
    return _bearer(answer.json()["access_token"])


def test_without_the_setting_there_is_no_demo() -> None:
    web = TestClient(_server())
    assert web.get("/api/demo/api/categories").status_code == 404
    assert web.post("/api/demo/api/auth/officer/demo", json={"role": "district_head"}).status_code == 404


def test_the_demo_is_reached_through_the_real_server(web: TestClient) -> None:
    offer = web.get("/api/demo/api/auth/officer/demo")
    assert offer.status_code == 200
    assert {"district_head", "grievance_officer"} <= {role["role"] for role in offer.json()["roles"]}


@pytest.mark.parametrize("path", [
    "docs", "openapi.json", "extension-console/", "api/docs", "api/extensions/clock", "api/extensions/channels/sms",
    "api/webhooks/work-orders/1/complete", "api/calls", "api/admin/officers", "api/admin/drill", "api/admin/demo-scenarios",
    "api/auth/officer/login", "api/auth/officer/password", "api/grievances/GRV-2026-0001/voice-gather",
    "api/chat/../extensions/clock", "api/chat/%2e%2e/extensions/clock", "api/chat%2F..%2Fextensions/clock",
    "api/chat//extensions", "api/demo/api/categories", "api/chatter",
])
@pytest.mark.parametrize("method", ["GET", "POST"])
def test_only_the_paths_of_the_two_apps_are_passed_on(web: TestClient, method: str, path: str) -> None:
    assert web.request(method, f"/api/demo/{path}").status_code == 404


def test_nobody_changes_the_rules_of_the_demo_for_everybody(web: TestClient) -> None:
    head = _officer(web, "district_head")
    assert web.get("/api/demo/api/extensions/policy", headers=head).status_code == 200
    assert web.post("/api/demo/api/extensions/policy/activate", headers=head, json={"version": "v2"}).status_code == 404


def test_a_login_of_one_server_is_worth_nothing_on_the_other(web: TestClient) -> None:
    demo_citizen, real_citizen = _citizen(web), _citizen(web, "")
    assert web.get("/api/demo/api/chat", headers=_bearer(demo_citizen)).status_code == 200
    assert web.get("/api/chat", headers=_bearer(demo_citizen)).status_code == 401
    assert web.get("/api/chat", headers=_bearer(real_citizen)).status_code == 200
    assert web.get("/api/demo/api/chat", headers=_bearer(real_citizen)).status_code == 401
    head = _officer(web, "district_head")
    assert web.get("/api/demo/api/admin/queue", headers=head).status_code == 200
    assert web.get("/api/admin/queue", headers=head).status_code == 401


def test_only_what_the_demo_needs_is_passed_on(real: FastAPI) -> None:
    seen: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={}, headers={"Set-Cookie": "a=b", "Server": "inside", "Location": "http://demo:8000/"})

    real.dependency_overrides[demo_router.demo_client] = lambda: httpx.AsyncClient(
        transport=httpx.MockTransport(answer), base_url="http://demo:8000"
    )
    got = TestClient(real).get(
        "/api/demo/api/chat?language=mr", headers={**_bearer("x"), "Cookie": "secret=1", "X-Forwarded-For": "1.2.3.4"}
    )
    assert seen[0].url == "http://demo:8000/api/chat?language=mr"
    assert seen[0].headers["authorization"] == "Bearer x"
    assert "cookie" not in seen[0].headers and "x-forwarded-for" not in seen[0].headers
    assert not {"set-cookie", "server", "location"} & set(got.headers)


def test_a_demo_that_is_away_says_so(real: FastAPI) -> None:
    def away(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("nobody there")

    real.dependency_overrides[demo_router.demo_client] = lambda: httpx.AsyncClient(
        transport=httpx.MockTransport(away), base_url="http://demo:8000"
    )
    answer = TestClient(real).get("/api/demo/api/categories")
    assert answer.status_code == 503 and answer.json()["detail"] == demo_router.AWAY


def test_too_much_is_refused_before_it_reaches_the_demo(web: TestClient, real: FastAPI) -> None:
    assert web.post("/api/demo/api/chat", content=b"x" * (demo_router.MOST_BYTES + 1)).status_code == 413
    real.state.demo_limiter = type(real.state.demo_limiter)(max_attempts=2, window_seconds=60)
    codes = [web.get("/api/demo/api/categories").status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_the_whole_story(web: TestClient, real: FastAPI) -> None:
    """One complaint, three offices, two times "No", and a "Yes" at the end. The real server never hears of it."""
    citizen, asked = _bearer(_citizen(web)), 0
    officer, head = _officer(web, "grievance_officer"), _officer(web, "district_head")
    offices = {name: _officer(web, "department_officer", name) for name in (WATER, ROADS, LIGHT)}

    def say(**words) -> dict:
        nonlocal asked
        asked += 1
        answer = web.post("/api/demo/api/chat", headers=citizen, json={"message_id": f"story-message-{asked}", "language": "en", **words})
        assert answer.status_code == 200, answer.text
        return answer.json()["messages"][-1]

    def press(start: str) -> None:
        last = web.get("/api/demo/api/chat", headers=citizen).json()["messages"][-1]
        say(button=next(b["id"] for b in last["buttons"] if b["id"].startswith(start)))

    assert [bool(say(text=words)["draft"]) for words in STORY] == [False, False, True]
    gid = say(button="yes")["case"]["grievance_id"]
    assert gid.startswith("GRV-")

    def look() -> dict:
        return web.get(f"/api/demo/api/admin/grievances/{gid}/full", headers=head).json()["grievance"]

    def move(who: dict, status: str, words: str | None = None) -> None:
        body = {"status": status, **({"resolution_text": words} if words else {})}
        answer = web.patch(f"/api/demo/api/grievances/{gid}/status", headers=who, json=body)
        assert answer.status_code == 200, answer.text

    def owner() -> str:
        return web.get(f"/api/demo/api/extensions/escalation/{gid}/timeline", headers=head).json()["owner"]["role"]

    assert look()["department_id"] == WATER
    plan = web.post(f"/api/demo/api/extensions/tasks/{gid}", headers=officer, json={"accept_proposal": True}).json()
    assert [task["department_id"] for task in plan["tasks"]] == [WATER, ROADS, LIGHT]
    move(officer, "In Progress")
    for task in plan["tasks"]:
        for step in ("start", "done"):
            path = f"/api/demo/api/extensions/tasks/{gid}/{task['task_id']}/{step}"
            answer = web.post(path, headers=offices[task["department_id"]], json={"note": "Repaired and checked."})
            assert answer.status_code == 200, answer.text
    move(offices[WATER], "Resolved", "The pipe, the road and the light are repaired.")
    assert look()["status"] == "Resolved"

    press("not_fixed")
    assert (look()["status"], owner()) == ("Disputed", "grievance_officer")
    move(officer, "In Progress")
    move(officer, "Resolved", "The light was repaired again.")
    press("not_fixed")
    assert (look()["status"], owner()) == ("Disputed", "district_head")
    move(head, "In Progress")
    move(head, "Resolved", "I went there myself. All three are repaired.")
    press("fixed")
    assert look()["status"] == "Closed"
    assert [case["grievance_id"] for case in web.get("/api/demo/api/admin/queue", headers=head).json()] == [gid]
    assert real.state.repo.get_grievance(gid) is None
