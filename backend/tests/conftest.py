"""Shared pytest fixtures providing isolated dev repository and TestClient."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import DatabaseRepository
from app.main import create_app

# Tests must not depend on, or spend, the keys in a developer's own .env.
Settings.model_config["env_file"] = None


@pytest.fixture()
def settings() -> Settings:
    return Settings(
        app_env="development",
        jwt_secret="test-jwt-secret-key-at-least-32-chars-wp01a",
        demo_officer_passcode="test-officer-passcode-wp01a",
        citizen_identity_pepper="test-citizen-identity-pepper-at-least-32-chars",
        citizen_otp_provider="mock",
        dev_citizen_mock_otp="123456",
        database_url="",
        gemini_api_key="",
        sarvam_api_key="",
        elevenlabs_api_key="",
        langfuse_public_key="",
        langfuse_secret_key="",
        notification_mode="mock",
    )


@pytest.fixture()
def repo(settings: Settings) -> DatabaseRepository:
    return DatabaseRepository(settings)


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
