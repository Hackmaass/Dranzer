"""Authentication, fail-closed config, rate limiter, and JWT security tests for WP-01A."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import threading

from fastapi import HTTPException
from fastapi.testclient import TestClient
from jose import jwt
import pytest

from app import config, db
from app.config import DEFAULT_DEV_JWT_SECRET, Settings
from app.db import DatabaseRepository
from app.main import create_app
from app.schemas import DemoTokenResponse
from app.security import (
    ALGORITHM,
    AuthenticatedUser,
    OfficerLoginRateLimiter,
    create_access_token,
    decode_access_token,
    extract_client_ip,
)


def test_unauthenticated_officer_demo_token_rejected(client: TestClient) -> None:
    res = client.post(
        "/api/auth/demo-token",
        json={"role": "officer", "user_id": "spoof-01", "name": "Spoofed Officer"},
    )
    assert res.status_code == 403


@pytest.mark.parametrize("bad_role", ["admin", "superadmin", "root", "OFFICER", ""])
def test_arbitrary_elevated_roles_rejected_on_demo_token(
    client: TestClient, bad_role: str
) -> None:
    res = client.post("/api/auth/demo-token", json={"role": bad_role, "name": "Attacker"})
    assert res.status_code == 403


def test_citizen_demo_token_preserves_isolated_citizen_role(
    client: TestClient, settings: Settings
) -> None:
    res = client.post(
        "/api/auth/demo-token",
        json={
            "role": "citizen",
            "user_id": "citizen-iso-01",
            "name": "Meera Joshi",
            "department_id": "D001",
        },
    )
    assert res.status_code == 200
    claims = decode_access_token(res.json()["access_token"], settings=settings)
    assert claims.role == "citizen"
    assert claims.auth_type == "anonymous"
    assert claims.is_anonymous is True
    assert claims.user_id != "citizen-iso-01"
    assert claims.department_id is None
    assert client.get(
        "/api/admin/queue",
        headers={"Authorization": f"Bearer {res.json()['access_token']}"},
    ).status_code == 403


LOGIN = "/api/auth/officer/login"


def test_officer_login_missing_placeholder_and_invalid_passcode_rejected(
    client: TestClient,
) -> None:
    assert client.post(LOGIN, json={}).status_code == 422
    assert client.post(LOGIN, json={"username": "collector", "password": ""}).status_code == 422
    assert client.post(LOGIN, json={"username": "collector", "password": "wrong-passcode"}).status_code == 401

    # Known example placeholder must fail authentication even if copied verbatim into dev env
    dev_placeholder = Settings(
        app_env="development",
        jwt_secret="dev-test-secret-minimum-32-characters-1234",
        demo_officer_passcode="replace-with-officer-demo-passcode",
        database_url="",
    )
    app = create_app(settings_override=dev_placeholder)
    app.dependency_overrides[config.get_settings] = lambda: dev_placeholder
    app.dependency_overrides[db.get_repo] = lambda: DatabaseRepository(dev_placeholder)
    with TestClient(app) as dev_client:
        res = dev_client.post(LOGIN, json={"username": "collector", "password": "replace-with-officer-demo-passcode"})
        assert res.status_code == 401


def test_officer_login_rate_limits_and_resets_after_success(
    client: TestClient, settings: Settings
) -> None:
    wrong = {"username": "collector", "password": "bad-secret"}
    right = {"username": "collector", "password": settings.demo_officer_passcode}
    for _ in range(settings.officer_login_max_attempts - 1):
        assert client.post(LOGIN, json=wrong).status_code == 401

    # Valid login clears accumulated failures for the caller
    ok = client.post(LOGIN, json=right)
    assert ok.status_code == 200

    # Caller now has full retry budget again rather than blocking after 1 more bad attempt
    for _ in range(settings.officer_login_max_attempts):
        assert client.post(LOGIN, json=wrong).status_code == 401

    blocked = client.post(LOGIN, json=right)
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers


def test_rate_limiter_window_expiry_and_bounded_memory(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = [1000.0]
    monkeypatch.setattr("app.security.time.monotonic", lambda: clock[0])

    limiter = OfficerLoginRateLimiter(max_attempts=2, window_seconds=60, max_tracked_keys=3)
    limiter.record_failure("10.0.0.1")
    limiter.record_failure("10.0.0.1")
    allowed, retry = limiter.check_allowed("10.0.0.1")
    assert allowed is False and retry >= 1

    # Advance past sliding window -> bucket expires cleanly
    clock[0] += 61.0
    allowed_after, retry_after = limiter.check_allowed("10.0.0.1")
    assert allowed_after is True and retry_after == 0

    # Fill beyond max_tracked_keys -> map size stays bounded
    for i in range(10):
        limiter.record_failure(f"192.0.2.{i}")
    assert len(limiter._failures) <= 3


def test_rate_limiter_preserves_active_lockout_under_ip_flood(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = [2000.0]
    monkeypatch.setattr("app.security.time.monotonic", lambda: clock[0])

    limiter = OfficerLoginRateLimiter(max_attempts=3, window_seconds=60, max_tracked_keys=4)
    for _ in range(3):
        limiter.record_failure("victim-ip")
    assert limiter.check_allowed("victim-ip")[0] is False

    # 20 distinct 1-attempt flood keys must evict non-locked flooders, not the locked-out IP.
    for i in range(20):
        limiter.record_failure(f"flood-{i}")
    assert len(limiter._failures) <= 4
    assert limiter.check_allowed("victim-ip")[0] is False

    # Saturate all 4 slots with locked-out IPs -> new untracked IPs also fail safe cleanly until expiry.
    for idx in range(3):
        for _ in range(3):
            limiter.record_failure(f"locked-{idx}")
    assert len(limiter._failures) == 4
    assert limiter.check_allowed("fresh-flooder")[0] is False

    clock[0] += 61.0
    assert limiter.check_allowed("fresh-flooder") == (True, 0)


def test_rate_limiter_retry_after_rounds_up_fractional_seconds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = [3000.0]
    monkeypatch.setattr("app.security.time.monotonic", lambda: clock[0])

    limiter = OfficerLoginRateLimiter(max_attempts=2, window_seconds=60, max_tracked_keys=2)
    limiter.record_failure("ip-a")
    limiter.record_failure("ip-a")
    limiter.record_failure("ip-b")
    limiter.record_failure("ip-b")

    # 58.1s elapsed => 1.9s remaining => ceil rounds up to 2s on both per-IP and saturated paths.
    clock[0] = 3058.1
    assert limiter.check_allowed("ip-a") == (False, 2)
    assert limiter.check_allowed("unseen-ip") == (False, 2)

    clock[0] = 3059.9
    assert limiter.check_allowed("ip-a") == (False, 1)
    assert limiter.check_allowed("unseen-ip") == (False, 1)

    clock[0] = 3060.0
    assert limiter.check_allowed("ip-a") == (True, 0)


def test_rate_limiter_thread_safety_under_barrier() -> None:
    limiter = OfficerLoginRateLimiter(max_attempts=4, window_seconds=120, max_tracked_keys=8)
    barrier = threading.Barrier(12)

    def _worker(worker_id: int) -> None:
        barrier.wait(timeout=5.0)
        for step in range(25):
            key = f"ip-{(worker_id + step) % 24}"
            limiter.check_allowed(key)
            limiter.record_failure(key)
            if step % 9 == 0:
                limiter.reset(key)

    with ThreadPoolExecutor(max_workers=12) as pool:
        futures = [pool.submit(_worker, i) for i in range(12)]
        for fut in futures:
            fut.result()

    assert len(limiter._failures) <= 8


def test_extract_client_ip_only_honors_xff_from_trusted_proxy() -> None:
    class _Client:
        def __init__(self, host: str) -> None:
            self.host = host

    class _Req:
        def __init__(self, host: str, xff: str = "") -> None:
            self.client = _Client(host)
            self.headers = {"x-forwarded-for": xff} if xff else {}

    untrusted_cfg = Settings(app_env="development", trusted_proxy_ips="", database_url="")
    spoof_req = _Req("203.0.113.5", xff="198.51.100.9")  # type: ignore[arg-type]
    assert extract_client_ip(spoof_req, untrusted_cfg) == "203.0.113.5"

    trusted_cfg = Settings(app_env="development", trusted_proxy_ips="127.0.0.1,172.18.0.1", database_url="")
    proxied_req = _Req("127.0.0.1", xff="1.2.3.4, 198.51.100.42")  # type: ignore[arg-type]
    assert extract_client_ip(proxied_req, trusted_cfg) == "198.51.100.42"


def test_officer_login_unconfigured_passcode_fails_closed() -> None:
    test_cfg = Settings(
        app_env="production",
        jwt_secret="prod-random-secret-at-least-32-chars-0001",
        demo_officer_passcode="",
        citizen_identity_pepper="prod-random-pepper-at-least-32-chars-0001",
        database_url="postgresql://db.invalid/takrarsathi",
    )
    repo = DatabaseRepository(test_cfg.model_copy(update={"database_url": ""}))
    app = create_app(settings_override=test_cfg)
    app.dependency_overrides[config.get_settings] = lambda: test_cfg
    app.dependency_overrides[db.get_repo] = lambda: repo
    with TestClient(app) as prod_client:
        for password in ("anything", " "):
            assert prod_client.post(LOGIN, json={"username": "collector", "password": password}).status_code == 401
    assert repo.list_officers() == []


def test_valid_officer_passcode_issues_server_controlled_identity(
    client: TestClient,
    settings: Settings,
) -> None:
    res = client.post(
        LOGIN,
        json={
            "username": "collector",
            "password": settings.demo_officer_passcode,
            "user_id": "attacker-override",
            "officer_id": "attacker-override",
            "role": "superadmin",
            "name": "Chief Overrider",
            "full_name": "Chief Overrider",
        },
    )
    assert res.status_code == 200
    body = res.json()
    headers = {"Authorization": f"Bearer {body['access_token']}"}
    for officer in (body["officer"], client.get("/api/auth/officer/me", headers=headers).json()):
        assert officer["role"] == "district_head"
        assert officer["full_name"] == "District head"
        assert officer["officer_id"] != "attacker-override"
    with pytest.raises(HTTPException):
        decode_access_token(body["access_token"], settings=settings)


@pytest.mark.parametrize("env_value", ["", "test", "staging", "production"])
def test_deployed_and_omitted_app_env_reject_unsafe_jwt_and_passcode(env_value: str) -> None:
    default_jwt_cfg = Settings(app_env=env_value, jwt_secret=DEFAULT_DEV_JWT_SECRET, database_url="")
    with pytest.raises(RuntimeError, match="Unsafe or missing JWT_SECRET"):
        with TestClient(create_app(settings_override=default_jwt_cfg)):
            pass

    placeholder_jwt_cfg = Settings(
        app_env=env_value,
        jwt_secret="replace-with-a-long-random-secret-string-0001",
        database_url="",
    )
    with pytest.raises(RuntimeError, match="Unsafe or missing JWT_SECRET"):
        placeholder_jwt_cfg.validate_security_config()

    short_passcode_cfg = Settings(
        app_env=env_value,
        jwt_secret="valid-random-secret-at-least-32-chars-0001",
        demo_officer_passcode="short-pass",
        database_url="",
    )
    with pytest.raises(RuntimeError, match="Unsafe DEMO_OFFICER_PASSCODE"):
        short_passcode_cfg.validate_security_config()

    placeholder_passcode_cfg = Settings(
        app_env=env_value,
        jwt_secret="valid-random-secret-at-least-32-chars-0001",
        demo_officer_passcode="replace-with-officer-demo-passcode",
        database_url="",
    )
    with pytest.raises(RuntimeError, match="Unsafe DEMO_OFFICER_PASSCODE"):
        placeholder_passcode_cfg.validate_security_config()


@pytest.mark.parametrize("env_value", ["development", "test", "staging", "production"])
def test_valid_explicit_environments_boot_cleanly(env_value: str) -> None:
    safe_cfg = Settings(
        app_env=env_value,
        jwt_secret="secure-deployed-secret-minimum-32-chars-99",
        demo_officer_passcode="strong-demo-officer-passcode-16plus",
        citizen_identity_pepper="secure-deployed-pepper-minimum-32-chars-99",
        database_url="postgresql://db.invalid/takrarsathi",
    )
    safe_cfg.validate_security_config()
    app = create_app(settings_override=safe_cfg)
    assert app is not None


@pytest.mark.parametrize("env_value", ["", "test", "staging", "production"])
def test_deployed_environments_reject_unsafe_pepper_or_mock_otp(env_value: str) -> None:
    missing_pepper = Settings(
        app_env=env_value,
        jwt_secret="secure-deployed-secret-minimum-32-chars-99",
        demo_officer_passcode="strong-demo-officer-passcode-16plus",
        citizen_identity_pepper="",
        database_url="",
    )
    with pytest.raises(RuntimeError, match="CITIZEN_IDENTITY_PEPPER"):
        missing_pepper.validate_security_config()

    equal_pepper = Settings(
        app_env=env_value,
        jwt_secret="secure-deployed-secret-minimum-32-chars-99",
        demo_officer_passcode="strong-demo-officer-passcode-16plus",
        citizen_identity_pepper="secure-deployed-secret-minimum-32-chars-99",
        database_url="",
    )
    with pytest.raises(RuntimeError, match="distinct from JWT_SECRET"):
        equal_pepper.validate_security_config()

    mock_otp_cfg = Settings(
        app_env=env_value,
        jwt_secret="secure-deployed-secret-minimum-32-chars-99",
        demo_officer_passcode="strong-demo-officer-passcode-16plus",
        citizen_identity_pepper="secure-deployed-pepper-minimum-32-chars-99",
        citizen_otp_provider="mock",
        dev_citizen_mock_otp="123456",
        database_url="",
    )
    with pytest.raises(RuntimeError, match="Mock citizen OTP provider is forbidden"):
        mock_otp_cfg.validate_security_config()


def test_default_create_app_lifespan_validates_without_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    unsafe_test_env = Settings(
        app_env="test",
        jwt_secret=DEFAULT_DEV_JWT_SECRET,
        database_url="",
    )
    monkeypatch.setattr("app.main.get_settings", lambda: unsafe_test_env)
    default_app = create_app()
    with pytest.raises(RuntimeError, match="Unsafe or missing JWT_SECRET"):
        with TestClient(default_app):
            pass


def test_tampered_expired_and_malformed_jwt_rejected_by_protected_endpoint(
    client: TestClient,
    settings: Settings,
) -> None:
    now = datetime.now(timezone.utc)
    valid = jwt.encode(
        {
            "sub": "officer-demo-01",
            "role": "officer",
            "name": "District Duty Officer",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(hours=1)).timestamp()),
        },
        settings.jwt_secret,
        algorithm=ALGORITHM,
    )
    parts = valid.split(".")
    tampered = f"{parts[0]}.{parts[1]}.tampered_sig"
    assert client.get("/api/admin/queue", headers={"Authorization": f"Bearer {tampered}"}).status_code == 401

    expired = jwt.encode(
        {
            "sub": "officer-demo-01",
            "role": "officer",
            "iat": int((now - timedelta(hours=2)).timestamp()),
            "exp": int((now - timedelta(hours=1)).timestamp()),
        },
        settings.jwt_secret,
        algorithm=ALGORITHM,
    )
    assert client.get("/api/admin/queue", headers={"Authorization": f"Bearer {expired}"}).status_code == 401

    missing_iat = jwt.encode(
        {
            "sub": "officer-demo-01",
            "role": "officer",
            "exp": int((now + timedelta(hours=1)).timestamp()),
        },
        settings.jwt_secret,
        algorithm=ALGORITHM,
    )
    assert client.get("/api/admin/queue", headers={"Authorization": f"Bearer {missing_iat}"}).status_code == 401


def test_rbac_enforcement_for_missing_citizen_and_officer_tokens(
    client: TestClient,
    citizen_headers: dict[str, str],
    officer_headers: dict[str, str],
) -> None:
    assert client.get("/api/admin/queue").status_code == 401
    assert client.get("/api/grievances/my").status_code == 401
    assert client.get("/api/admin/queue", headers={"Authorization": "Bearer invalid.jwt.token"}).status_code == 401

    for path in ("/api/admin/queue", "/api/admin/analytics", "/api/audit-logs", "/api/grievances/history"):
        assert client.get(path, headers=citizen_headers).status_code == 403
        assert client.get(path, headers=officer_headers).status_code == 200

    mine = client.get("/api/grievances/my", headers=citizen_headers)
    assert mine.status_code == 200


@pytest.mark.parametrize("workers_var", ["WEB_CONCURRENCY", "UVICORN_WORKERS"])
def test_deployed_environments_reject_multi_worker_process_local_limiter(
    monkeypatch: pytest.MonkeyPatch, workers_var: str
) -> None:
    cfg = Settings(
        app_env="production",
        jwt_secret="secure-deployed-secret-minimum-32-chars-99",
        demo_officer_passcode="strong-demo-officer-passcode-16plus",
        citizen_identity_pepper="secure-deployed-pepper-minimum-32-chars-99",
        database_url="postgresql://db.invalid/takrarsathi",
    )
    monkeypatch.setenv(workers_var, "2")
    with pytest.raises(RuntimeError, match=workers_var):
        cfg.validate_security_config()

    monkeypatch.setenv(workers_var, "1")
    cfg.validate_security_config()


def test_authenticated_user_and_token_response_enforce_strict_invariants(
    settings: Settings,
) -> None:
    # AuthenticatedUser rejects missing citizen auth_type and mismatched claims
    with pytest.raises(ValueError, match="auth_type"):
        AuthenticatedUser(user_id="cit-1", role="citizen", display_name="Asha")
    with pytest.raises(ValueError, match="Officer"):
        AuthenticatedUser(
            user_id="off-1",
            role="officer",
            display_name="Duty",
            auth_type="anonymous",
            is_anonymous=False,
        )
    with pytest.raises(ValueError, match="Anonymous"):
        AuthenticatedUser(
            user_id="cit-anon",
            role="citizen",
            display_name="Anon",
            auth_type="anonymous",
            is_anonymous=True,
            phone="+919876543210",
        )

    officer = AuthenticatedUser(user_id="off-1", role="officer", display_name="Duty Officer", officer_role="district_head")
    assert officer.auth_type == "officer" and officer.is_anonymous is False

    # DemoTokenResponse rejects inconsistent role/auth_type/is_anonymous combinations
    with pytest.raises(ValueError):
        DemoTokenResponse(
            access_token="tok",
            role="officer",
            display_name="Duty",
            auth_type="registered",
            is_anonymous=False,
        )
    with pytest.raises(ValueError):
        DemoTokenResponse(
            access_token="tok",
            role="citizen",
            display_name="Citizen",
            auth_type="anonymous",
            is_anonymous=False,
        )

    # create_access_token enforces role/auth_type and verified phone for registered citizens
    with pytest.raises(ValueError):
        create_access_token(
            user_id="off-1",
            role="officer",
            display_name="Duty",
            auth_type="registered",
            settings=settings,
        )
    with pytest.raises(ValueError):
        create_access_token(
            user_id="cit-1",
            role="citizen",
            display_name="Asha",
            auth_type="registered",
            phone=None,
            settings=settings,
        )

    # decode_access_token rejects inconsistent or missing claims across all roles
    now = datetime.now(timezone.utc)
    bad_payloads = [
        {"sub": "off-1", "role": "officer", "auth_type": "registered", "is_anonymous": False},
        {"sub": "off-1", "role": "officer", "auth_type": "officer"},  # half-present claims
        {"sub": "off-1", "role": "officer", "auth_type": "officer", "is_anonymous": True},
        {"sub": "cit-1", "role": "citizen", "is_anonymous": True},  # missing auth_type
        {"sub": "cit-1", "role": "citizen", "auth_type": "anonymous", "is_anonymous": False},
        {"sub": "cit-1", "role": "citizen", "auth_type": "anonymous", "is_anonymous": True, "phone": "+919876543210"},
        {"sub": "cit-1", "role": "citizen", "auth_type": "registered", "is_anonymous": False},  # missing phone
    ]
    for extra in bad_payloads:
        bad_tok = jwt.encode(
            {
                **extra,
                "iat": int(now.timestamp()),
                "exp": int((now + timedelta(hours=1)).timestamp()),
            },
            settings.jwt_secret,
            algorithm=ALGORITHM,
        )
        with pytest.raises(HTTPException) as exc:
            decode_access_token(bad_tok, settings=settings)
        assert exc.value.status_code == 401

    # Registered citizen JWT preserves explicit verified phone and claims
    reg_tok = create_access_token(
        user_id="cit-uuid-1",
        role="citizen",
        display_name="Asha",
        auth_type="registered",
        phone="+919876543210",
        settings=settings,
    )
    reg_user = decode_access_token(reg_tok, settings=settings)
    assert reg_user.role == "citizen"
    assert reg_user.auth_type == "registered"
    assert reg_user.is_anonymous is False
    assert reg_user.phone == "+919876543210"
