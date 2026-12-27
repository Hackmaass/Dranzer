"""Shared pytest fixtures providing isolated dev repository and TestClient."""

from __future__ import annotations

import os
from urllib.parse import urlparse
import uuid

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import DatabaseRepository
from app.main import create_app

# Tests must not depend on, or spend, the keys in a developer's own .env.
Settings.model_config["env_file"] = None


def _throwaway_postgres() -> str:
    """The same tests also run on a real PostgreSQL, but only on this computer and only when asked."""
    url = os.getenv("TEST_POSTGRES_URL", "")
    if not url or os.getenv("TEST_POSTGRES_DISPOSABLE") != "1":
        return ""
    if urlparse(url).hostname not in {"localhost", "127.0.0.1"}:
        raise RuntimeError("TEST_POSTGRES_URL must point to this computer: these tests empty the tables.")
    return url


@pytest.fixture(scope="session")
def postgres_url():
    """A new database for this test run, built by the real migrations and removed at the end."""
    base = _throwaway_postgres()
    if not base:
        yield ""
        return
    import psycopg

    from app.config import get_settings
    from app.services.embedding_service import EmbeddingService
    from scripts.run_migrations import apply_migrations
    from scripts.seed_supabase import seed_categories, seed_departments, seed_historical_grievances

    name = f"nivaran_test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(base, autocommit=True) as admin:
        admin.execute(f"CREATE DATABASE {name}")
    url = urlparse(base)._replace(path=f"/{name}").geturl()
    try:
        apply_migrations(url)
        with psycopg.connect(url) as conn:
            for seed in (seed_departments, seed_categories, seed_historical_grievances):
                seed(conn, get_settings().data_dir)
            embedder = EmbeddingService(Settings(app_env="development", gemini_api_key="", database_url=""))
            for gid, text in conn.execute("SELECT grievance_id, complaint_text FROM historical_grievances").fetchall():
                vector = str(embedder.embed_complaint(english_text=text))
                conn.execute("UPDATE historical_grievances SET embedding = %s::vector WHERE grievance_id = %s", (vector, gid))
        yield url
    finally:
        with psycopg.connect(base, autocommit=True) as admin:
            admin.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")


@pytest.fixture()
def settings(postgres_url: str) -> Settings:
    return Settings(
        app_env="development",
        jwt_secret="test-jwt-secret-key-at-least-32-chars-wp01a",
        demo_officer_passcode="test-officer-passcode-wp01a",
        citizen_identity_pepper="test-citizen-identity-pepper-at-least-32-chars",
        citizen_otp_provider="mock",
        dev_citizen_mock_otp="123456",
        database_url=postgres_url,
        gemini_api_key="",
        sarvam_api_key="",
        elevenlabs_api_key="",
        langfuse_public_key="",
        langfuse_secret_key="",
        notification_mode="mock",
    )


@pytest.fixture()
def repo(settings: Settings, request: pytest.FixtureRequest):
    if settings.has_postgres and request.node.get_closest_marker("memory_only"):
        pytest.skip("Looks inside the in-memory store")
    store = DatabaseRepository(settings)
    if settings.has_postgres:
        with store._pool.connection() as conn:
            conn.execute(
                "TRUNCATE grievances, citizen_vault, citizen_accounts, duplicate_groups, work_orders, audit_logs,"
                " notifications_outbox, media_attachments, submission_keys, supervisor_alerts, citizen_chats CASCADE"
            )
    yield store
    store.close()


@pytest.fixture(autouse=True)
def _finish_background_work(monkeypatch: pytest.MonkeyPatch):
    """The chat sorts a complaint while the person reads the summary. That must end before the stand-ins go away."""
    yield
    from app.services.chat_service import finish_background_work

    finish_background_work()


@pytest.fixture()
def client(settings: Settings, repo: DatabaseRepository) -> TestClient:
    from app import config, db

    config.get_settings.cache_clear()
    db.get_repo.cache_clear()
    app = create_app()
    app.dependency_overrides[config.get_settings] = lambda: settings
    app.dependency_overrides[db.get_repo] = lambda: repo
    return TestClient(app)


@pytest.fixture()
def citizen_headers(client: TestClient) -> dict[str, str]:
    assert (
        client.post("/api/auth/citizen/otp/start", json={"phone": "+919876543210"}).status_code
        == 200
    )
    res = client.post(
        "/api/auth/citizen/otp/verify",
        json={"phone": "+919876543210", "code": "123456", "name": "Asha Patil"},
    )
    assert res.status_code == 200
    tok = res.json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


@pytest.fixture()
def officer_headers(client: TestClient, settings: Settings) -> dict[str, str]:
    tok = client.post(
        "/api/auth/officer-login",
        json={"passcode": settings.demo_officer_passcode},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}
