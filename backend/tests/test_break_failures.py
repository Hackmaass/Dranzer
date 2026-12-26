"""When the database or Gemini is away, people get a quick, honest answer."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import socket
import threading
import time

from fastapi.testclient import TestClient
import pytest

from app import config, db
from app.db import DatabaseRepository
from app.main import create_app
from app.services.ai_client import reset_providers
from tests.test_known_gaps import submit


def test_a_missing_database_is_reported_quickly(settings):
    away = settings.model_copy(update={"database_url": "postgresql://postgres@127.0.0.1:1/none"})
    repo = DatabaseRepository(away)
    app = create_app(away)
    app.dependency_overrides[config.get_settings] = lambda: away
    app.dependency_overrides[db.get_repo] = lambda: repo
    try:
        with_faults = TestClient(app, raise_server_exceptions=False)
        start = time.perf_counter()
        health = with_faults.get("/api/health")
        assert health.status_code == 503 and health.json()["status"] == "database unavailable"
        assert time.perf_counter() - start < 6
        assert with_faults.get("/api/categories").status_code == 503
    finally:
        repo.close()


def test_requests_work_again_after_the_database_restarts(client, repo, postgres_url):
    if not postgres_url:
        pytest.skip("Needs PostgreSQL")
    import psycopg

    with ThreadPoolExecutor(8) as many:  # Busy first, so that every connection in the pool is open.
        list(many.map(lambda _n: repo.health_check(), range(200)))
    with psycopg.connect(postgres_url, autocommit=True) as admin:
        admin.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity"
            " WHERE datname = current_database() AND pid <> pg_backend_pid()"
        )
    time.sleep(1.2)
    faults = TestClient(client.app, raise_server_exceptions=False)
    start = time.perf_counter()
    assert [faults.get("/api/categories").status_code for _ in range(10)] == [200] * 10
    assert time.perf_counter() - start < 2


@pytest.fixture()
def silent_gemini(settings, monkeypatch):
    """A server that accepts the connection and never answers."""
    server, held = socket.create_server(("127.0.0.1", 0)), []

    def accept() -> None:
        try:
            while True:
                held.append(server.accept())
        except OSError:
            pass

    threading.Thread(target=accept, daemon=True).start()
    monkeypatch.setenv("GOOGLE_GEMINI_BASE_URL", f"http://127.0.0.1:{server.getsockname()[1]}")
    monkeypatch.setattr(settings, "gemini_api_key", "fake-key-for-tests")
    reset_providers()
    yield settings
    server.close()
    for connection, _ in held:
        connection.close()
    reset_providers()


def test_a_silent_gemini_costs_one_time_limit_not_three(client, citizen_headers, silent_gemini, monkeypatch):
    monkeypatch.setattr(silent_gemini, "gemini_timeout_seconds", 1.5)
    monkeypatch.setattr(silent_gemini, "ai_submission_seconds", 1.5)
    start = time.perf_counter()
    case = submit(client, citizen_headers, "Large pothole on main road", "C001")
    assert case.status_code == 201 and case.json()["status"] == "In Review"
    assert time.perf_counter() - start < 2.6
