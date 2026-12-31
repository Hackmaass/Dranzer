"""WP-01B tests for citizen OTP verification, persistent identity, Twilio REST client, and ownership RBAC."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import threading

from fastapi.testclient import TestClient
import httpx
from jose import jwt
import pytest

from app.config import Settings
from app.db import DatabaseRepository
from app.main import create_app
from app.security import (
    ALGORITHM,
    decode_access_token,
    hash_citizen_phone,
    normalize_e164_phone,
    to_auth_uuid,
)
from app.services.otp_service import DevMockOtpProvider, TwilioVerifyProvider


def _make_mock_settings(**overrides: object) -> Settings:
    base = {
        "app_env": "development",
        "jwt_secret": "test-jwt-secret-key-at-least-32-chars-wp01b",
        "demo_officer_passcode": "test-officer-passcode-wp01b",
        "citizen_identity_pepper": "test-citizen-identity-pepper-at-least-32-chars",
        "citizen_otp_provider": "mock",
        "dev_citizen_mock_otp": "654321",
        "citizen_otp_max_attempts": 3,
        "citizen_otp_window_seconds": 300,
        "database_url": "",
        "gemini_api_key": "",
        "elevenlabs_api_key": "",
        "langfuse_public_key": "",
        "langfuse_secret_key": "",
        "notification_mode": "mock",
    }
    base.update(overrides)
    return Settings(**base)


def test_phone_normalization_and_HMAC_lookup_hash() -> None:
    assert normalize_e164_phone("9876543210") == "+919876543210"
    assert normalize_e164_phone("+91 98765-43210") == "+919876543210"
    assert normalize_e164_phone("+14155552671") == "+14155552671"

    for invalid in ["", "12345", "+0123456789", "not-a-phone", "+91abc"]:
        with pytest.raises(ValueError):
            normalize_e164_phone(invalid)

    cfg_a = _make_mock_settings(citizen_identity_pepper="pepper-alpha-secret-value-at-least-32-chars")
    cfg_b = _make_mock_settings(citizen_identity_pepper="pepper-beta-secret-value-at-least-32-chars")
    h1 = hash_citizen_phone("+919876543210", cfg_a)
    h2 = hash_citizen_phone("+919876543210", cfg_a)
    h3 = hash_citizen_phone("+919876543210", cfg_b)
    assert h1 == h2
    assert h1 != h3
    assert "9876543210" not in h1


def test_twilio_verify_provider_rest_contract_and_error_handling(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service_sid = "VA" + "a" * 32
    cfg = _make_mock_settings(
        app_env="production",
        citizen_otp_provider="twilio",
        dev_citizen_mock_otp="",
        twilio_api_key_sid="SK" + "b" * 32,
        twilio_api_key_secret="secret-key-value-1234",
        twilio_verify_service_sid=service_sid,
    )
    provider = TwilioVerifyProvider(cfg)
    calls: list[dict[str, object]] = []

    def fake_post(url: str, **kwargs: object) -> httpx.Response:
        calls.append({"url": url, **kwargs})
        if url.endswith("/Verifications"):
            return httpx.Response(201, json={"status": "pending", "sid": "VE123"})
        code = kwargs["data"]["Code"]  # type: ignore[index]
        if code == "000000":
            return httpx.Response(404, json={"message": "not found"})
        if code == "111111":
            return httpx.Response(200, json={"status": "pending"})
        return httpx.Response(200, json={"status": "approved"})

    monkeypatch.setattr("app.services.otp_service.httpx.post", fake_post)

    provider.start_verification("+919876543210")
    assert provider.check_verification("+919876543210", "000000") is False
    assert provider.check_verification("+919876543210", "111111") is False
    assert provider.check_verification("+919876543210", "654321") is True

    assert calls[0]["url"] == f"https://verify.twilio.com/v2/Services/{service_sid}/Verifications"
    assert calls[0]["data"] == {"To": "+919876543210", "Channel": "sms"}
    assert calls[0]["auth"] == ("SK" + "b" * 32, "secret-key-value-1234")
    assert calls[0]["timeout"] is not None
    assert calls[1]["url"] == f"https://verify.twilio.com/v2/Services/{service_sid}/VerificationCheck"

    # Network error maps cleanly to 503 without leaking phone/secret
    def broken_post(url: str, **kwargs: object) -> httpx.Response:
        raise httpx.ConnectTimeout("timed out")

    monkeypatch.setattr("app.services.otp_service.httpx.post", broken_post)
    with pytest.raises(Exception) as exc_info:
        provider.start_verification("+919876543210")
    assert exc_info.value.status_code == 503  # type: ignore[attr-defined]
    assert "9876543210" not in str(exc_info.value.detail)  # type: ignore[attr-defined]
    assert "secret-key-value-1234" not in str(exc_info.value.detail)  # type: ignore[attr-defined]

    # Missing Twilio config fails closed 503
    unconfigured = TwilioVerifyProvider(_make_mock_settings(citizen_otp_provider="twilio"))
    with pytest.raises(Exception) as cfg_exc:
        unconfigured.start_verification("+919876543210")
    assert cfg_exc.value.status_code == 503  # type: ignore[attr-defined]


def test_twilio_verify_http_400_and_429_error_mapping(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg = _make_mock_settings(
        app_env="production",
        citizen_otp_provider="twilio",
        dev_citizen_mock_otp="",
        twilio_api_key_sid="SK" + "c" * 32,
        twilio_api_key_secret="super-secret-twilio-key-9999",
        twilio_verify_service_sid="VA" + "d" * 32,
        database_url="postgresql://db.invalid/takrarsathi",
    )
    provider = TwilioVerifyProvider(cfg)

    def post_400(url: str, **kwargs: object) -> httpx.Response:
        return httpx.Response(
            400,
            json={"message": "Twilio rejected +919876543210 raw detail"},
        )

    monkeypatch.setattr("app.services.otp_service.httpx.post", post_400)
    with pytest.raises(Exception) as exc_start_400:
        provider.start_verification("+919876543210")
    assert exc_start_400.value.status_code == 400  # type: ignore[attr-defined]
    detail_400 = str(exc_start_400.value.detail)  # type: ignore[attr-defined]
    assert "9876543210" not in detail_400
    assert "super-secret-twilio-key-9999" not in detail_400
    assert "raw detail" not in detail_400
    assert provider.check_verification("+919876543210", "123456") is False

    def post_429(url: str, **kwargs: object) -> httpx.Response:
        return httpx.Response(429, json={"message": "Rate limited +919876543210"})

    monkeypatch.setattr("app.services.otp_service.httpx.post", post_429)
    with pytest.raises(Exception) as exc_start_429:
        provider.start_verification("+919876543210")
    assert exc_start_429.value.status_code == 429  # type: ignore[attr-defined]
    with pytest.raises(Exception) as exc_check_429:
        provider.check_verification("+919876543210", "123456")
    assert exc_check_429.value.status_code == 429  # type: ignore[attr-defined]

    # End-to-end /otp/verify must never mint a JWT when Twilio returns 400 or 429
    from app import config, db
    from app.services import otp_service

    repo = DatabaseRepository(cfg.model_copy(update={"database_url": ""}))
    app = create_app(settings_override=cfg)
    app.dependency_overrides[config.get_settings] = lambda: cfg
    app.dependency_overrides[db.get_repo] = lambda: repo
    app.dependency_overrides[otp_service.get_otp_provider] = lambda: provider
    client = TestClient(app)

    res_429 = client.post(
        "/api/auth/citizen/otp/verify",
        json={"phone": "+919876543210", "code": "123456"},
    )
    assert res_429.status_code == 429
    assert "access_token" not in res_429.json()

    monkeypatch.setattr("app.services.otp_service.httpx.post", post_400)
    res_401 = client.post(
        "/api/auth/citizen/otp/verify",
        json={"phone": "+919876543210", "code": "123456"},
    )
    assert res_401.status_code == 401
    assert "access_token" not in res_401.json()
    assert len(repo._citizen_accounts) == 0


def test_dev_mock_otp_provider_refuses_non_dev_or_empty_code() -> None:
    with pytest.raises(RuntimeError):
        DevMockOtpProvider(_make_mock_settings(app_env="production", dev_citizen_mock_otp="123456"))

    empty_code = DevMockOtpProvider(_make_mock_settings(app_env="development", dev_citizen_mock_otp=""))
    with pytest.raises(Exception) as exc2:
        empty_code.check_verification("+919876543210", "123456")
    assert exc2.value.status_code == 503  # type: ignore[attr-defined]


def test_otp_verify_creates_persistent_account_prevents_enumeration_and_preserves_continuity() -> None:
    cfg = _make_mock_settings()
    repo = DatabaseRepository(cfg)
    app = create_app(settings_override=cfg)
    from app import config, db

    app.dependency_overrides[config.get_settings] = lambda: cfg
    app.dependency_overrides[db.get_repo] = lambda: repo
    client = TestClient(app)

    # First-time start -> generic pending response; failed verify does NOT create citizen account
    s1 = client.post("/api/auth/citizen/otp/start", json={"phone": "9876543210"})
    assert s1.status_code == 200
    msg_new = s1.json()["message"]

    bad_verify = client.post(
        "/api/auth/citizen/otp/verify",
        json={"phone": "+919876543210", "code": "000000", "name": "Asha Patil"},
    )
    assert bad_verify.status_code == 401
    assert len(repo._citizen_accounts) == 0

    # Valid OTP verify creates persistent UUID and issues registered JWT
    v1 = client.post(
        "/api/auth/citizen/otp/verify",
        json={"phone": "+919876543210", "code": "654321", "name": "Asha Patil"},
    )
    assert v1.status_code == 200
    body1 = v1.json()
    assert body1["role"] == "citizen"
    assert body1["auth_type"] == "registered"
    assert body1["is_anonymous"] is False
    claims1 = decode_access_token(body1["access_token"], settings=cfg)
    assert claims1.auth_type == "registered"
    assert claims1.is_anonymous is False
    assert not claims1.user_id.startswith("citizen-")

    # Existing phone start returns identical generic message (no account existence oracle)
    s2 = client.post("/api/auth/citizen/otp/start", json={"phone": "+919876543210"})
    assert s2.status_code == 200
    assert s2.json()["message"] == msg_new

    # Second OTP verify resolves the exact same persistent auth_user_id
    v2 = client.post(
        "/api/auth/citizen/otp/verify",
        json={"phone": "9876543210", "code": "654321", "name": "Asha P."},
    )
    assert v2.status_code == 200
    claims2 = decode_access_token(v2.json()["access_token"], settings=cfg)
    assert claims2.user_id == claims1.user_id


def test_otp_rate_limiting_blocks_flood_and_resets_after_valid_verify() -> None:
    cfg = _make_mock_settings(citizen_otp_max_attempts=2, trusted_proxy_ips="testclient")
    repo = DatabaseRepository(cfg)
    app = create_app(settings_override=cfg)
    from app import config, db

    app.dependency_overrides[config.get_settings] = lambda: cfg
    app.dependency_overrides[db.get_repo] = lambda: repo
    client = TestClient(app)

    # Same phone across distinct IPs hits per-phone start limit after 2 attempts
    assert (
        client.post(
            "/api/auth/citizen/otp/start",
            json={"phone": "+919811111111"},
            headers={"X-Forwarded-For": "203.0.113.1"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/auth/citizen/otp/start",
            json={"phone": "+919811111111"},
            headers={"X-Forwarded-For": "203.0.113.2"},
        ).status_code
        == 200
    )
    blocked_start = client.post(
        "/api/auth/citizen/otp/start",
        json={"phone": "+919811111111"},
        headers={"X-Forwarded-For": "203.0.113.3"},
    )
    assert blocked_start.status_code == 429
    assert "Retry-After" in blocked_start.headers

    # Failed verify attempts lock out on 3rd try even with valid code; valid before lockout resets counter
    ip_hdr = {"X-Forwarded-For": "203.0.113.10"}
    assert (
        client.post(
            "/api/auth/citizen/otp/start",
            json={"phone": "+919822222222"},
            headers=ip_hdr,
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/auth/citizen/otp/verify",
            json={"phone": "+919822222222", "code": "000000"},
            headers=ip_hdr,
        ).status_code
        == 401
    )
    ok_verify = client.post(
        "/api/auth/citizen/otp/verify",
        json={"phone": "+919822222222", "code": "654321"},
        headers=ip_hdr,
    )
    assert ok_verify.status_code == 200

    # After reset, 2 more wrong attempts trigger 429 on 3rd
    assert (
        client.post(
            "/api/auth/citizen/otp/start",
            json={"phone": "+919822222222"},
            headers=ip_hdr,
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/auth/citizen/otp/verify",
            json={"phone": "+919822222222", "code": "000000"},
            headers=ip_hdr,
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/auth/citizen/otp/verify",
            json={"phone": "+919822222222", "code": "000000"},
            headers=ip_hdr,
        ).status_code
        == 401
    )
    blocked_verify = client.post(
        "/api/auth/citizen/otp/verify",
        json={"phone": "+919822222222", "code": "654321"},
        headers=ip_hdr,
    )
    assert blocked_verify.status_code == 429
    assert "Retry-After" in blocked_verify.headers


def test_concurrent_citizen_account_creation_returns_single_uuid(
    settings: Settings, repo: DatabaseRepository
) -> None:
    phone_hash = hash_citizen_phone("+919833334444", settings)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(
            pool.map(
                lambda _: repo.get_or_create_citizen_account(
                    phone_lookup_hash=phone_hash,
                    verified_e164_phone="+919833334444",
                    legacy_candidate_ids=(to_auth_uuid("citizen-+919833334444"),),
                ),
                range(8),
            )
        )
    assert len(set(results)) == 1


@pytest.mark.memory_only
def test_verified_otp_reclaims_legacy_citizen_vault_only_after_phone_verification(
    settings: Settings, repo: DatabaseRepository
) -> None:
    legacy_uid = to_auth_uuid("citizen-+919811112222")
    vault_id = repo.create_citizen_vault(
        auth_user_id=legacy_uid,
        anonymized_alias="ANON-LEG1",
        full_name="Sunita Kale",
        phone="+919811112222",
        email=None,
        precise_address=None,
        precise_lat=None,
        precise_lng=None,
    )
    repo.create_grievance(
        {
            "grievance_id": "GRV-LEGACY-01",
            "vault_id": vault_id,
            "raw_complaint_text": "Streetlight out near temple",
            "english_complaint_text": "Streetlight out near temple",
            "original_language": "en",
            "category_id": "C001",
            "department_id": "D001",
            "assigned_officer": "Junior Engineer",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Vazirabad",
            "location_precision": "EXACT_CIVIC",
            "priority": "MEDIUM",
            "status": "Submitted",
            "sensitive": False,
            "identity_hiding": False,
            "auto_resolution_allowed": True,
            "ai_summary": "Streetlight out near temple",
            "ai_explanation": "Legacy historical ticket.",
            "confidence_score": 0.9,
            "policy_gate_reason": "Routine submission",
            "sla_days": 5,
            "due_at": datetime.now(timezone.utc),
            "sla_risk_score": 0.1,
            "sla_alert_status": "ON_TRACK",
            "resolution_actor": "NONE",
            "ai_auto_closed": False,
            "created_at": datetime.now(timezone.utc),
        }
    )

    from app import config, db

    app = create_app(settings_override=settings)
    app.dependency_overrides[config.get_settings] = lambda: settings
    app.dependency_overrides[db.get_repo] = lambda: repo
    client = TestClient(app)

    # Attacker cannot impersonate legacy citizen via demo-token phone/user_id spoofing
    spoof = client.post(
        "/api/auth/demo-token",
        json={
            "role": "citizen",
            "user_id": "citizen-+919811112222",
            "name": "Sunita Kale",
            "phone": "+919811112222",
        },
    ).json()
    assert spoof["auth_type"] == "anonymous"
    assert client.get(
        "/api/grievances/my", headers={"Authorization": f"Bearer {spoof['access_token']}"}
    ).json() == []
    assert (
        client.get(
            "/api/grievances/GRV-LEGACY-01",
            headers={"Authorization": f"Bearer {spoof['access_token']}"},
        ).status_code
        == 403
    )

    # Legitimate citizen completes OTP verification -> recovers legacy vault ownership
    assert client.post("/api/auth/citizen/otp/start", json={"phone": "+919811112222"}).status_code == 200
    verified = client.post(
        "/api/auth/citizen/otp/verify",
        json={"phone": "+919811112222", "code": settings.dev_citizen_mock_otp},
    ).json()
    tok = verified["access_token"]
    assert decode_access_token(tok, settings=settings).user_id == legacy_uid
    my_items = client.get("/api/grievances/my", headers={"Authorization": f"Bearer {tok}"}).json()
    assert [g["grievance_id"] for g in my_items] == ["GRV-LEGACY-01"]


@pytest.mark.memory_only
def test_vault_phones_match_rejects_empty_and_null_only_legacy_rows(
    settings: Settings, repo: DatabaseRepository
) -> None:
    assert DatabaseRepository._vault_phones_match([None], "+919876543210") is False
    assert DatabaseRepository._vault_phones_match([""], "+919876543210") is False
    assert DatabaseRepository._vault_phones_match([None, "", "  "], "+919876543210") is False
    assert DatabaseRepository._vault_phones_match(["9876543210"], "+919876543210") is True
    assert DatabaseRepository._vault_phones_match(["+919800000000"], "+919876543210") is False
    assert DatabaseRepository._vault_phones_match([None, "9876543210"], "+919876543210") is True
    assert (
        DatabaseRepository._vault_phones_match(["9876543210", "+919800000000"], "+919876543210")
        is False
    )

    # Empty/NULL phone legacy vault rows must NEVER be claimed via OTP verification
    legacy_null_uid = to_auth_uuid("citizen-+919811113333")
    null_vault_id = repo.create_citizen_vault(
        auth_user_id=legacy_null_uid,
        anonymized_alias="ANON-NULL1",
        full_name=None,
        phone=None,
        email=None,
        precise_address=None,
        precise_lat=None,
        precise_lng=None,
    )
    repo.create_grievance(
        {
            "grievance_id": "GRV-LEGACY-NULL",
            "vault_id": null_vault_id,
            "raw_complaint_text": "Anonymous complaint without phone",
            "english_complaint_text": "Anonymous complaint without phone",
            "original_language": "en",
            "category_id": "C001",
            "department_id": "D001",
            "assigned_officer": "Junior Engineer",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Vazirabad",
            "location_precision": "TALUKA_CENTROID",
            "priority": "MEDIUM",
            "status": "In Review",
            "sensitive": False,
            "identity_hiding": True,
            "auto_resolution_allowed": True,
            "ai_summary": "Anonymous complaint",
            "ai_explanation": "Legacy unattributed ticket.",
            "confidence_score": 0.9,
            "policy_gate_reason": "Identity hidden",
            "sla_days": 5,
            "due_at": datetime.now(timezone.utc),
            "sla_risk_score": 0.1,
            "sla_alert_status": "ON_TRACK",
            "resolution_actor": "NONE",
            "ai_auto_closed": False,
            "created_at": datetime.now(timezone.utc),
        }
    )

    from app import config, db

    app = create_app(settings_override=settings)
    app.dependency_overrides[config.get_settings] = lambda: settings
    app.dependency_overrides[db.get_repo] = lambda: repo
    client = TestClient(app)

    assert client.post("/api/auth/citizen/otp/start", json={"phone": "+919811113333"}).status_code == 200
    verified = client.post(
        "/api/auth/citizen/otp/verify",
        json={"phone": "+919811113333", "code": settings.dev_citizen_mock_otp},
    ).json()
    tok = verified["access_token"]
    assert decode_access_token(tok, settings=settings).user_id != legacy_null_uid
    assert client.get("/api/grievances/my", headers={"Authorization": f"Bearer {tok}"}).json() == []
    assert (
        client.get(
            "/api/grievances/GRV-LEGACY-NULL",
            headers={"Authorization": f"Bearer {tok}"},
        ).status_code
        == 403
    )


def test_anonymous_session_forces_privacy_in_intake_draft_even_when_anonymous_false(
    client: TestClient,
    citizen_headers: dict[str, str],
) -> None:
    anon_tok = client.post("/api/auth/citizen/anonymous").json()["access_token"]
    anon_hdrs = {"Authorization": f"Bearer {anon_tok}"}

    draft_res = client.post(
        "/api/grievances/intake-draft",
        headers=anon_hdrs,
        json={
            "complaint_text": "Pothole outside house, call +919876543210.",
            "taluka": "Nanded",
            "locality": "Vazirabad",
            "geo_lat": 19.1462,
            "geo_lng": 77.3195,
            "anonymous": False,
        },
    )
    assert draft_res.status_code == 200
    draft = draft_res.json()
    assert draft["identity_hiding_preview"] is True
    assert draft["geo_lat"] == 19.1383
    assert draft["geo_lng"] == 77.3210
    assert "9876543210" not in draft["transcript_text"]
    assert "9876543210" not in draft["english_complaint_text"]

    # Registered citizens still preserve exact civic location when anonymous=False and hide when anonymous=True
    reg_public = client.post(
        "/api/grievances/intake-draft",
        headers=citizen_headers,
        json={
            "complaint_text": "Pothole near main market.",
            "taluka": "Nanded",
            "locality": "Vazirabad",
            "geo_lat": 19.1462,
            "geo_lng": 77.3195,
            "anonymous": False,
        },
    ).json()
    assert reg_public["identity_hiding_preview"] is False
    assert reg_public["geo_lat"] == 19.1462
    assert reg_public["geo_lng"] == 77.3195
    assert reg_public["broad_location_locality"] == "Vazirabad"

    reg_private = client.post(
        "/api/grievances/intake-draft",
        headers=citizen_headers,
        json={
            "complaint_text": "Pothole near main market.",
            "taluka": "Nanded",
            "locality": "Vazirabad",
            "geo_lat": 19.1462,
            "geo_lng": 77.3195,
            "anonymous": True,
        },
    ).json()
    assert reg_private["identity_hiding_preview"] is True
    assert reg_private["geo_lat"] == 19.1383
    assert reg_private["geo_lng"] == 77.3210


def test_anonymous_and_cross_citizen_ownership_and_officer_isolation(
    client: TestClient,
    settings: Settings,
    citizen_headers: dict[str, str],
    officer_headers: dict[str, str],
) -> None:
    # Create anonymous session 1 and anonymous session 2 via both endpoints
    anon1 = client.post("/api/auth/citizen/anonymous").json()
    anon2 = client.post(
        "/api/auth/demo-token",
        json={"role": "citizen", "user_id": "forged-id", "name": "Fake", "phone": "+919876543210"},
    ).json()
    assert anon1["is_anonymous"] is True
    assert anon2["is_anonymous"] is True

    c1 = decode_access_token(anon1["access_token"], settings=settings)
    c2 = decode_access_token(anon2["access_token"], settings=settings)
    assert c1.user_id != c2.user_id
    assert c2.user_id != to_auth_uuid("forged-id")
    raw_c1 = jwt.decode(anon1["access_token"], settings.jwt_secret, algorithms=[ALGORITHM])
    assert raw_c1["exp"] - raw_c1["iat"] == settings.anonymous_token_expire_hours * 3600

    # Anonymous session submitting with anonymous=False still enforces identity_hiding=True
    anon_hdrs = {"Authorization": f"Bearer {anon1['access_token']}"}
    anon_grievance = client.post(
        "/api/grievances",
        headers=anon_hdrs,
        json={
            "raw_complaint_text": "Garbage heap behind market.",
            "english_complaint_text": "Garbage heap behind market.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Vazirabad",
            "geo_lat": 19.1462,
            "geo_lng": 77.3195,
            "confidence_score": 0.92,
            "anonymous": False,
            "citizen_name": "Should Be Stripped",
            "citizen_phone": "+919999999999",
            "confirmed_by_citizen": True,
        },
    )
    assert anon_grievance.status_code == 201
    anon_gid = anon_grievance.json()["grievance_id"]
    assert anon_grievance.json()["identity_hiding"] is True
    assert anon_grievance.json()["location_precision"] == "TALUKA_CENTROID"

    # Verified registered citizen creates their own grievance
    reg_grievance = client.post(
        "/api/grievances",
        headers=citizen_headers,
        json={
            "raw_complaint_text": "Water pipe leak on main road.",
            "english_complaint_text": "Water pipe leak on main road.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Vazirabad",
            "geo_lat": 19.1462,
            "geo_lng": 77.3195,
            "confidence_score": 0.95,
            "anonymous": False,
            "confirmed_by_citizen": True,
        },
    )
    assert reg_grievance.status_code == 201
    reg_gid = reg_grievance.json()["grievance_id"]

    # Second verified citizen cannot read or dispute Citizen 1's grievance
    assert client.post("/api/auth/citizen/otp/start", json={"phone": "+919700001111"}).status_code == 200
    cit2_tok = client.post(
        "/api/auth/citizen/otp/verify",
        json={"phone": "+919700001111", "code": settings.dev_citizen_mock_otp},
    ).json()["access_token"]
    cit2_hdrs = {"Authorization": f"Bearer {cit2_tok}"}

    assert client.get(f"/api/grievances/{reg_gid}", headers=cit2_hdrs).status_code == 403
    assert client.get(f"/api/grievances/{anon_gid}", headers=cit2_hdrs).status_code == 403
    assert (
        client.post(
            f"/api/grievances/{reg_gid}/dispute",
            headers=cit2_hdrs,
            json={"action": "dispute", "reason": "Unauthorized"},
        ).status_code
        == 403
    )

    # Anonymous session 1 CAN track and dispute its own ticket during the same session
    anon1_my = client.get("/api/grievances/my", headers=anon_hdrs)
    assert anon1_my.status_code == 200
    assert anon_gid in [item["grievance_id"] for item in anon1_my.json()]
    assert client.get(f"/api/grievances/{anon_gid}", headers=anon_hdrs).status_code == 200

    # Anonymous session 2 cannot read or dispute anonymous session 1 or registered citizen
    anon2_hdrs = {"Authorization": f"Bearer {anon2['access_token']}"}
    assert client.get(f"/api/grievances/{anon_gid}", headers=anon2_hdrs).status_code == 403
    assert client.get(f"/api/grievances/{reg_gid}", headers=anon2_hdrs).status_code == 403
    assert (
        client.post(
            f"/api/grievances/{anon_gid}/dispute",
            headers=anon2_hdrs,
            json={"action": "dispute", "reason": "Unauthorized anonymous dispute"},
        ).status_code
        == 403
    )

    anon1_dispute = client.post(
        f"/api/grievances/{anon_gid}/dispute",
        headers=anon_hdrs,
        json={"action": "dispute", "reason": "Issue still unresolved."},
    )
    assert anon1_dispute.status_code == 200
    assert anon1_dispute.json()["status"] == "Disputed"

    # Officer can read grievances for triage, but CANNOT invoke citizen-only /my or /dispute routes
    assert client.get(f"/api/grievances/{reg_gid}", headers=officer_headers).status_code == 200
    assert client.get("/api/grievances/my", headers=officer_headers).status_code == 403
    assert (
        client.post(
            f"/api/grievances/{reg_gid}/dispute",
            headers=officer_headers,
            json={"action": "dispute", "reason": "Officer hijack attempt"},
        ).status_code
        == 403
    )


def test_dev_mock_otp_atomicity_expiry_and_single_consumer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = [5000.0]
    monkeypatch.setattr("app.services.otp_service.time.monotonic", lambda: clock[0])

    from app.services import otp_service

    cfg = _make_mock_settings(citizen_otp_window_seconds=60)
    provider = DevMockOtpProvider(cfg)

    provider.start_verification("+919844445555")
    # Challenge store never retains raw phone digits
    assert all("9844445555" not in k[0] for k in otp_service._DEV_MOCK_CHALLENGES)

    # Wrong code fails without consuming valid active challenge
    assert provider.check_verification("+919844445555", "000000") is False
    assert provider.check_verification("+919844445555", "654321") is True
    # Replay of the consumed OTP must fail
    assert provider.check_verification("+919844445555", "654321") is False

    # Expired challenge must fail cleanly
    provider.start_verification("+919844446666")
    clock[0] += 61.0
    assert provider.check_verification("+919844446666", "654321") is False

    # Concurrent verification against a single challenge permits strictly ONE winner
    provider.start_verification("+919844447777")
    barrier = threading.Barrier(8)

    def attempt(_: int) -> bool:
        barrier.wait()
        return provider.check_verification("+919844447777", "654321")

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(attempt, range(8)))
    assert outcomes.count(True) == 1
    assert outcomes.count(False) == 7


def test_otp_rate_limiting_atomic_under_concurrent_ip_and_phone_flood() -> None:
    cfg = _make_mock_settings(
        citizen_otp_max_attempts=2, citizen_otp_network_max_attempts=2, trusted_proxy_ips="testclient"
    )
    repo = DatabaseRepository(cfg)
    app = create_app(settings_override=cfg)
    from app import config, db
    from app.services import otp_service

    class _CountingProvider:
        def __init__(self) -> None:
            self.start_calls = 0
            self.check_calls = 0
            self._lock = threading.Lock()

        def start_verification(self, phone_e164: str) -> None:
            with self._lock:
                self.start_calls += 1

        def check_verification(self, phone_e164: str, code: str) -> bool:
            with self._lock:
                self.check_calls += 1
            return False

    counting = _CountingProvider()
    app.dependency_overrides[config.get_settings] = lambda: cfg
    app.dependency_overrides[db.get_repo] = lambda: repo
    app.dependency_overrides[otp_service.get_otp_provider] = lambda: counting
    client = TestClient(app)

    # 8 concurrent start calls from one IP -> strictly 2 allowed, 6 return 429
    start_ip_barrier = threading.Barrier(8)

    def fire_ip_start(idx: int) -> int:
        start_ip_barrier.wait()
        res = client.post(
            "/api/auth/citizen/otp/start",
            json={"phone": f"+91985555{idx:04d}"},
            headers={"X-Forwarded-For": "198.51.100.77"},
        )
        return res.status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        ip_codes = list(pool.map(fire_ip_start, range(8)))
    assert ip_codes.count(200) == 2
    assert ip_codes.count(429) == 6
    assert counting.start_calls == 2

    # 8 concurrent start calls for one phone across distinct IPs -> strictly 2 allowed, 6 return 429
    start_phone_barrier = threading.Barrier(8)

    def fire_phone_start(idx: int) -> int:
        start_phone_barrier.wait()
        res = client.post(
            "/api/auth/citizen/otp/start",
            json={"phone": "+919866660000"},
            headers={"X-Forwarded-For": f"198.51.101.{10 + idx}"},
        )
        return res.status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        phone_codes = list(pool.map(fire_phone_start, range(8)))
    assert phone_codes.count(200) == 2
    assert phone_codes.count(429) == 6
    assert counting.start_calls == 4

    # 8 concurrent wrong-code verify calls -> strictly 2 reach provider (401), 6 blocked upfront (429)
    verify_barrier = threading.Barrier(8)

    def fire_verify(_: int) -> int:
        verify_barrier.wait()
        res = client.post(
            "/api/auth/citizen/otp/verify",
            json={"phone": "+919877770000", "code": "000000"},
            headers={"X-Forwarded-For": "198.51.102.50"},
        )
        return res.status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        verify_codes = list(pool.map(fire_verify, range(8)))
    assert verify_codes.count(401) == 2
    assert verify_codes.count(429) == 6
    assert counting.check_calls == 2


def test_verified_phone_authority_cannot_be_overridden_by_body_citizen_phone(
    client: TestClient,
    repo: DatabaseRepository,
    citizen_headers: dict[str, str],
) -> None:
    # Registered citizen (+919876543210) supplies spoofed body.citizen_phone (+919999999999)
    res = client.post(
        "/api/grievances",
        headers=citizen_headers,
        json={
            "raw_complaint_text": "Garbage heap outside school; caller wrote +919999999999.",
            "english_complaint_text": "Garbage heap outside school; caller wrote +919999999999.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Vazirabad",
            "confidence_score": 0.94,
            "anonymous": False,
            "citizen_phone": "+919999999999",
            "confirmed_by_citizen": True,
        },
    )
    assert res.status_code == 201
    created = res.json()
    vault = repo.get_citizen_vault(created["vault_id"])
    assert vault is not None
    # Persisted citizen_vault.phone uses server-verified JWT phone, NOT body.citizen_phone
    assert vault["phone"] == "+919876543210"
    assert "9999999999" not in created["raw_complaint_text"]
    assert "9999999999" not in created["english_complaint_text"]

    # Anonymous citizen supplying body.citizen_phone still stores phone=None
    anon_tok = client.post("/api/auth/citizen/anonymous").json()["access_token"]
    anon_res = client.post(
        "/api/grievances",
        headers={"Authorization": f"Bearer {anon_tok}"},
        json={
            "raw_complaint_text": "Broken culvert near bus stand.",
            "english_complaint_text": "Broken culvert near bus stand.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Vazirabad",
            "confidence_score": 0.93,
            "anonymous": False,
            "citizen_phone": "+919999999999",
            "confirmed_by_citizen": True,
        },
    )
    assert anon_res.status_code == 201
    anon_vault = repo.get_citizen_vault(anon_res.json()["vault_id"])
    assert anon_vault is not None
    assert anon_vault["phone"] is None


def test_identity_hiding_enforces_zero_pii_persistence_across_category_registered_and_anonymous(
    client: TestClient,
    repo: DatabaseRepository,
    citizen_headers: dict[str, str],
) -> None:
    anon_tok = client.post("/api/auth/citizen/anonymous").json()["access_token"]
    anon_headers = {"Authorization": f"Bearer {anon_tok}"}

    cases = [
        # 1. Registered citizen submitting category with cat["identity_hiding"]=True (C017) + anonymous=False
        ("registered-category-hide", citizen_headers, "C017", False),
        # 2. Registered citizen submitting routine category (C001) + anonymous=True
        ("registered-explicit-anon", citizen_headers, "C001", True),
        # 3. Anonymous session submitting routine category (C001) + anonymous=False
        ("anonymous-jwt-override", anon_headers, "C001", False),
    ]

    for label, hdrs, category_id, anon_flag in cases:
        res = client.post(
            "/api/grievances",
            headers=hdrs,
            json={
                "raw_complaint_text": (
                    f"[{label}] Complaint by Asha Patil, call +919876543210, "
                    "email asha@example.com at House 42 Vazirabad."
                ),
                "english_complaint_text": (
                    f"[{label}] Complaint by Asha Patil, call +919876543210, "
                    "email asha@example.com at House 42 Vazirabad."
                ),
                "category_id": category_id,
                "broad_location_taluka": "Nanded",
                "broad_location_locality": "Vazirabad",
                "geo_lat": 19.1462,
                "geo_lng": 77.3195,
                "confidence_score": 0.95,
                "anonymous": anon_flag,
                "citizen_name": "Asha Patil",
                "citizen_phone": "+919999888877",
                "citizen_email": "asha@example.com",
                "precise_address": "House 42, Vazirabad, Nanded",
                "confirmed_by_citizen": True,
            },
        )
        assert res.status_code == 201, label
        ticket = res.json()
        assert ticket["identity_hiding"] is True, label
        assert ticket["location_precision"] == "TALUKA_CENTROID", label
        assert (ticket["geo_lat"], ticket["geo_lng"]) == (19.1383, 77.3210), label

        # Vault must store zero identifying fields or precise coordinates
        vault = repo.get_citizen_vault(ticket["vault_id"])
        assert vault is not None, label
        assert vault["full_name"] is None, label
        assert vault["phone"] is None, label
        assert vault["email"] is None, label
        assert vault["precise_address"] is None, label
        assert vault["precise_lat"] is None, label
        assert vault["precise_lng"] is None, label

        # Complaint content must be scrubbed of PII
        assert "Asha Patil" not in ticket["raw_complaint_text"], label
        assert "9876543210" not in ticket["raw_complaint_text"], label
        assert "asha@example.com" not in ticket["raw_complaint_text"], label
        assert "Asha Patil" not in ticket["english_complaint_text"], label
        assert "9876543210" not in ticket["english_complaint_text"], label
        assert "asha@example.com" not in ticket["english_complaint_text"], label

        # Outbox notifications for this grievance must be safety-locked with zero contact details
        outbox_rows = repo.list_notifications(ticket["grievance_id"])
        assert len(outbox_rows) >= 1, label
        for notif in outbox_rows:
            assert notif["status"] == "WITHHELD_SAFETY_LOCK", label
            assert notif["recipient_masked"] == "protected-in-app", label
            assert "9876543210" not in notif["message_body"], label
            assert "3210" not in notif["message_body"], label
            assert "8877" not in notif["message_body"], label
            assert "asha@example.com" not in notif["message_body"], label
            assert "Asha" not in notif["message_body"], label
