"""Tests for DevOps production guardrails: migrations, storage lock, Modal breaker."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from app.config import Settings
from app.db import DatabaseRepository
from app.services.modal_client import ModalCircuitBreaker, ModalInferenceClient
from scripts.run_migrations import apply_migrations, discover_migrations


def test_discover_migrations_validates_repo_baseline() -> None:
    migrations = discover_migrations()
    assert migrations
    assert migrations[0].filename == "001_initial_schema.sql"
    assert len(migrations[0].checksum) == 64


def test_discover_migrations_rejects_gaps_and_bad_names(tmp_path: Path) -> None:
    (tmp_path / "001_init.sql").write_text("SELECT 1;", encoding="utf-8")
    (tmp_path / "003_gap.sql").write_text("SELECT 1;", encoding="utf-8")
    with pytest.raises(ValueError, match="Non-contiguous migration sequence"):
        discover_migrations(tmp_path)

    bad_dir = tmp_path / "bad"
    bad_dir.mkdir()
    (bad_dir / "init.sql").write_text("SELECT 1;", encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid migration filename"):
        discover_migrations(bad_dir)


def test_apply_migrations_skips_cleanly_when_database_url_empty() -> None:
    applied, skipped = apply_migrations("")
    assert applied == []
    assert "001_initial_schema.sql" in skipped


def test_require_remote_storage_blocks_ephemeral_local_uploads() -> None:
    bad_cfg = Settings(
        app_env="production",
        jwt_secret="valid-random-secret-at-least-32-chars-0001",
        require_remote_storage=True,
        supabase_url="",
        supabase_service_role_key="",
        database_url="",
    )
    with pytest.raises(RuntimeError, match="REQUIRE_REMOTE_STORAGE=true"):
        bad_cfg.validate_security_config()

    # Bypass validate_security_config directly to ensure runtime write path also refuses local /uploads
    repo = DatabaseRepository(bad_cfg)
    with pytest.raises(RuntimeError, match="refusing local /uploads fallback"):
        repo.upload_attachment_bytes("evidence.jpg", b"abc", "image/jpeg")


def test_modal_circuit_breaker_trips_and_recovers(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = [100.0]
    monkeypatch.setattr("app.services.modal_client.time.monotonic", lambda: clock[0])

    calls = 0
    should_fail = True

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if should_fail:
            raise httpx.ReadTimeout("simulated Modal GPU cold start timeout")
        return httpx.Response(200, json={"label": "pothole", "confidence": 0.93})

    cfg = Settings(
        app_env="development",
        jwt_secret="dev-test-secret-minimum-32-characters-1234",
        modal_ml_endpoint="https://modal.example.com",
        modal_timeout_seconds=1.0,
        modal_cb_failure_threshold=2,
        modal_cb_recovery_seconds=30,
        database_url="",
    )
    breaker = ModalCircuitBreaker(failure_threshold=2, recovery_seconds=30)
    client = ModalInferenceClient(cfg, breaker=breaker, transport=httpx.MockTransport(handler))

    # 1st & 2nd failures open the circuit and return fallback cleanly
    r1 = client.invoke_with_fallback("predict", {"text": "road broken"}, lambda: {"label": "fallback"})
    assert r1.fallback_used is True and r1.provider == "fallback" and r1.circuit_state == "CLOSED"

    r2 = client.invoke_with_fallback("predict", {"text": "road broken"}, lambda: {"label": "fallback"})
    assert r2.fallback_used is True and r2.circuit_state == "OPEN"
    assert calls == 2

    # Subsequent calls short-circuit immediately without touching network while OPEN
    r3 = client.invoke_with_fallback("predict", {"text": "road broken"}, lambda: {"label": "fallback"})
    assert r3.fallback_used is True and r3.reason == "circuit_open"
    assert calls == 2

    # Advance past cooldown -> HALF_OPEN probe succeeds and closes circuit
    clock[0] += 31.0
    should_fail = False
    r4 = client.invoke_with_fallback("predict", {"text": "road broken"}, lambda: {"label": "fallback"})
    assert r4.fallback_used is False and r4.provider == "modal" and r4.circuit_state == "CLOSED"
    assert r4.data["confidence"] == 0.93
    assert calls == 3
