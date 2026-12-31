"""WP-01C regression suite: secure uploads, mandatory EXIF sanitization, ownership, & auth retrieval."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
import threading
from unittest.mock import MagicMock
import uuid

from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image, PngImagePlugin
from PIL.TiffImagePlugin import IFDRational
import pytest

from app.config import Settings
from app.db import AttachmentQuotaExceededError, DatabaseRepository
from app.main import create_app
from app.services import media_service
from app.services.legacy_media_migration import migrate_legacy_grievance_media
from app.services.media_service import (
    MAX_IMAGE_BYTES,
    extract_exif_gps,
    parse_legacy_media_reference,
    process_uploaded_image,
    read_bounded_upload,
)


def _make_jpeg(
    size: tuple[int, int] = (24, 16),
    *,
    with_gps: bool = False,
    with_camera_meta: bool = False,
    orientation: int | None = None,
) -> bytes:
    img = Image.new("RGB", size, color=(40, 120, 210))
    if orientation == 6:
        # Paint top strip red and bottom strip blue so 90-deg CW transpose is verifiable.
        for x in range(size[0]):
            img.putpixel((x, 0), (255, 0, 0))
    exif = img.getexif()
    if with_gps:
        exif[34853] = {
            1: "N",
            2: (IFDRational(19, 1), IFDRational(9, 1), IFDRational(0, 1)),
            3: "E",
            4: (IFDRational(77, 1), IFDRational(19, 1), IFDRational(0, 1)),
        }
    if with_camera_meta:
        exif[271] = "SecretCamCorp"
        exif[272] = "ModelX-99"
        exif[305] = "Firmware-Private"
    if orientation is not None:
        exif[274] = orientation
    buf = BytesIO()
    exif_bytes = exif.tobytes() if len(exif) else None
    save_kwargs = {"format": "JPEG", "quality": 92}
    if exif_bytes:
        save_kwargs["exif"] = exif_bytes
    img.save(buf, **save_kwargs)
    return buf.getvalue()


def _make_png(size: tuple[int, int] = (20, 20), *, rgba: bool = False, with_text: bool = False) -> bytes:
    mode = "RGBA" if rgba else "RGB"
    color = (10, 140, 220, 128) if rgba else (10, 140, 220)
    img = Image.new(mode, size, color=color)
    buf = BytesIO()
    if with_text:
        info = PngImagePlugin.PngInfo()
        info.add_text("Author", "Hidden Author Name")
        info.add_text("GPSNote", "19.15,77.31")
        img.save(buf, format="PNG", pnginfo=info)
    else:
        img.save(buf, format="PNG")
    return buf.getvalue()


def _make_webp(size: tuple[int, int] = (18, 18)) -> bytes:
    img = Image.new("RGBA", size, color=(20, 200, 120, 160))
    buf = BytesIO()
    img.save(buf, format="WEBP")
    return buf.getvalue()


def _second_citizen_headers(client: TestClient) -> dict[str, str]:
    assert (
        client.post("/api/auth/citizen/otp/start", json={"phone": "+919822223333"}).status_code
        == 200
    )
    res = client.post(
        "/api/auth/citizen/otp/verify",
        json={"phone": "+919822223333", "code": "123456", "name": "Other Citizen"},
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


@pytest.fixture(autouse=True)
def _isolated_uploads_cwd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)


def test_schema_sql_defines_media_attachments_with_rls() -> None:
    schema_path = Path(__file__).resolve().parents[2] / "Database" / "schema.sql"
    sql = schema_path.read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS media_attachments" in sql
    assert "ALTER TABLE media_attachments ENABLE ROW LEVEL SECURITY;" in sql
    assert "idx_media_attached_unique" in sql
    assert "chk_media_provenance" in sql
    assert "idx_media_uploader_active" in sql


def test_bounded_upload_stops_before_reading_excessive_stream() -> None:
    chunks_read = 0

    class _FakeUpload:
        def __init__(self) -> None:
            self.closed = False

        async def read(self, size: int = -1) -> bytes:
            nonlocal chunks_read
            chunks_read += 1
            return b"A" * (64 * 1024)

        async def close(self) -> None:
            self.closed = True

    fake = _FakeUpload()
    with pytest.raises(HTTPException) as exc:
        asyncio.run(read_bounded_upload(fake, max_bytes=128 * 1024, chunk_size=64 * 1024))  # type: ignore[arg-type]
    assert exc.value.status_code == 413
    assert chunks_read == 3
    assert fake.closed is True


def test_upload_validation_rejects_bad_inputs_and_uses_safe_server_key(
    client: TestClient,
    citizen_headers: dict[str, str],
    repo: DatabaseRepository,
) -> None:
    # Unauthenticated upload rejected
    no_auth = client.post(
        "/api/media/upload",
        files={"file": ("evidence.jpg", _make_jpeg(), "image/jpeg")},
    )
    assert no_auth.status_code == 401

    # Invalid image bytes rejected
    invalid = client.post(
        "/api/media/upload",
        headers=citizen_headers,
        files={"file": ("not_image.jpg", b"not really a jpeg", "image/jpeg")},
    )
    assert invalid.status_code == 400

    # Spoofed MIME type (PNG bytes labeled image/jpeg) rejected
    spoofed = client.post(
        "/api/media/upload",
        headers=citizen_headers,
        files={"file": ("fake.jpg", _make_png(), "image/jpeg")},
    )
    assert spoofed.status_code == 400

    # Malformed/truncated JPEG rejected
    malformed = client.post(
        "/api/media/upload",
        headers=citizen_headers,
        files={"file": ("broken.jpg", _make_jpeg()[:24], "image/jpeg")},
    )
    assert malformed.status_code == 400

    # Excessive dimensions rejected safely without full decode
    huge = _make_jpeg(size=(9000, 9000))
    too_wide = client.post(
        "/api/media/upload",
        headers=citizen_headers,
        files={"file": ("huge.jpg", huge, "image/jpeg")},
    )
    assert too_wide.status_code == 400

    # Oversized payload (> MAX_IMAGE_BYTES) rejected cleanly
    oversized = client.post(
        "/api/media/upload",
        headers=citizen_headers,
        files={"file": ("big.jpg", b"\xff\xd8\xff" + (b"\x00" * MAX_IMAGE_BYTES), "image/jpeg")},
    )
    assert oversized.status_code == 413

    # Valid JPEG with traversal filename persists under safe flat UUID.jpg object_key
    valid = client.post(
        "/api/media/upload",
        headers=citizen_headers,
        files={"file": ("../../evil/../../passwd.jpg", _make_jpeg(with_gps=True), "image/jpeg")},
        data={"hide_identity": "false"},
    )
    assert valid.status_code == 200
    body = valid.json()
    assert "image_url" not in body
    att = repo.get_media_attachment(body["attachment_id"])
    assert att is not None
    assert "/" not in att["object_key"] and "\\" not in att["object_key"]
    assert att["object_key"].endswith(".jpg")

    # Public static /uploads/ route must not exist
    assert client.get(f"/uploads/{att['object_key']}").status_code == 404

    # PNG with alpha & WebP succeed cleanly
    png_res = client.post(
        "/api/media/upload",
        headers=citizen_headers,
        files={"file": ("alpha.png", _make_png(rgba=True, with_text=True), "image/png")},
    )
    assert png_res.status_code == 200
    assert png_res.json()["content_type"] == "image/png"

    webp_res = client.post(
        "/api/media/upload",
        headers=citizen_headers,
        files={"file": ("photo.webp", _make_webp(), "image/webp")},
    )
    assert webp_res.status_code == 200
    assert webp_res.json()["content_type"] == "image/webp"


def test_mandatory_sanitization_strips_metadata_preserves_orientation_and_blocks_raw_fallback(
    client: TestClient,
    citizen_headers: dict[str, str],
    repo: DatabaseRepository,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Even when hide_identity=false, stored bytes must have GPS, camera EXIF, and orientation tag stripped
    jpeg_raw = _make_jpeg(size=(30, 12), with_gps=True, with_camera_meta=True, orientation=6)
    res = client.post(
        "/api/media/upload",
        headers=citizen_headers,
        files={"file": ("cam.jpg", jpeg_raw, "image/jpeg")},
        data={"hide_identity": "false"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["exif_stripped"] is True
    assert "exif_lat" not in data and "exif_lng" not in data
    att = repo.get_media_attachment(data["attachment_id"])
    assert att is not None
    persisted = repo.read_attachment_bytes(att["storage_backend"], att["object_key"])
    assert persisted is not None
    assert b"SecretCamCorp" not in persisted
    assert b"ModelX-99" not in persisted
    reopened = Image.open(BytesIO(persisted))
    assert extract_exif_gps(reopened) == (None, None)
    assert dict(reopened.getexif()) == {}
    # Orientation=6 rotated 30x12 into 12x30 physically
    assert reopened.size == (12, 30)

    # PNG tEXt metadata stripped while preserving RGBA alpha channel
    png_raw = _make_png(rgba=True, with_text=True)
    png_proc = process_uploaded_image(png_raw, "image/png")
    assert b"Hidden Author Name" not in png_proc.data
    assert Image.open(BytesIO(png_proc.data)).mode == "RGBA"

    # Sanitization failure rejects cleanly and persists zero unredacted files
    before_files = set(Path("uploads").glob("*")) if Path("uploads").exists() else set()
    secret_input = _make_jpeg(with_gps=True)

    def _boom(*args, **kwargs):
        raise OSError("encoder failure")

    monkeypatch.setattr(Image.Image, "save", _boom)
    fail_res = client.post(
        "/api/media/upload",
        headers=citizen_headers,
        files={"file": ("secret.jpg", secret_input, "image/jpeg")},
    )
    assert fail_res.status_code == 500
    after_files = set(Path("uploads").glob("*")) if Path("uploads").exists() else set()
    assert after_files == before_files


def test_attachment_ownership_tampering_and_anonymous_lifecycle(
    client: TestClient,
    citizen_headers: dict[str, str],
    officer_headers: dict[str, str],
) -> None:
    other_headers = _second_citizen_headers(client)

    up = client.post(
        "/api/media/upload",
        headers=citizen_headers,
        files={"file": ("pothole.jpg", _make_jpeg(with_gps=True), "image/jpeg")},
    )
    assert up.status_code == 200
    att_id = up.json()["attachment_id"]

    # Another citizen cannot inspect in intake-draft or steal in grievance submit
    stolen_draft = client.post(
        "/api/grievances/intake-draft",
        headers=other_headers,
        json={"complaint_text": "Road issue", "attachment_id": att_id},
    )
    assert stolen_draft.status_code == 403

    stolen_submit = client.post(
        "/api/grievances",
        headers=other_headers,
        json={
            "raw_complaint_text": "Road issue",
            "english_complaint_text": "Road issue",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Vazirabad",
            "attachment_id": att_id,
            "confirmed_by_citizen": True,
        },
    )
    assert stolen_submit.status_code == 403

    # Raw URL tampering or non-existent attachment IDs rejected
    assert (
        client.post(
            "/api/grievances",
            headers=citizen_headers,
            json={
                "raw_complaint_text": "Road issue",
                "english_complaint_text": "Road issue",
                "category_id": "C001",
                "broad_location_taluka": "Nanded",
                "broad_location_locality": "Vazirabad",
                "image_url": "/uploads/secret.jpg",
                "confirmed_by_citizen": True,
            },
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/grievances",
            headers=citizen_headers,
            json={
                "raw_complaint_text": "Road issue",
                "english_complaint_text": "Road issue",
                "category_id": "C001",
                "broad_location_taluka": "Nanded",
                "broad_location_locality": "Vazirabad",
                "attachment_id": "not-a-uuid",
                "confirmed_by_citizen": True,
            },
        ).status_code
        == 404
    )

    # Owning registered citizen attaches legitimately
    submit_payload = {
        "raw_complaint_text": "Deep pothole near Vazirabad.",
        "english_complaint_text": "Deep pothole near Vazirabad.",
        "category_id": "C001",
        "broad_location_taluka": "Nanded",
        "broad_location_locality": "Vazirabad",
        "attachment_id": att_id,
        "confidence_score": 0.94,
        "confirmed_by_citizen": True,
    }
    draft = client.post(
        "/api/grievances/intake-draft",
        headers=citizen_headers,
        json={"complaint_text": "Deep pothole near Vazirabad.", "attachment_id": att_id, "describe_photo": True},
    )
    assert draft.status_code == 200
    assert draft.json()["ai_image_assessment"] is not None

    # Re-attaching the same attachment_id concurrently yields exactly 1 success and 1 conflict
    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(client.post, "/api/grievances", headers=citizen_headers, json=submit_payload)
        f2 = pool.submit(client.post, "/api/grievances", headers=citizen_headers, json=submit_payload)
        r1, r2 = f1.result(), f2.result()
    codes = sorted([r1.status_code, r2.status_code])
    assert codes == [201, 409]
    created = r1.json() if r1.status_code == 201 else r2.json()
    gid = created["grievance_id"]
    assert created["image_url"] == f"/api/grievances/{gid}/media/before"

    # Media endpoint enforcement: 401 unauth, 403 cross-citizen, 200 owner & officer
    assert client.get(f"/api/grievances/{gid}/media/before").status_code == 401
    assert client.get(f"/api/grievances/{gid}/media/before", headers=other_headers).status_code == 403
    owner_get = client.get(f"/api/grievances/{gid}/media/before", headers=citizen_headers)
    assert owner_get.status_code == 200
    assert owner_get.headers["cache-control"] == "private, no-store"
    assert owner_get.headers["x-content-type-options"] == "nosniff"
    assert client.get(f"/api/grievances/{gid}/media/before", headers=officer_headers).status_code == 200
    assert client.get(f"/api/grievances/{gid}/media/after", headers=officer_headers).status_code == 404

    # Anonymous citizen workflow preserves ownership + suppresses EXIF coords in upload response
    anon_tok = client.post("/api/auth/citizen/anonymous").json()["access_token"]
    anon_headers = {"Authorization": f"Bearer {anon_tok}"}
    anon_up = client.post(
        "/api/media/upload",
        headers=anon_headers,
        files={"file": ("anon.png", _make_png(), "image/png")},
        data={"hide_identity": "false"},
    )
    assert anon_up.status_code == 200
    assert "exif_lat" not in anon_up.json()
    assert "exif_lng" not in anon_up.json()
    anon_submit = client.post(
        "/api/grievances",
        headers=anon_headers,
        json={
            "raw_complaint_text": "Confidential child safety concern.",
            "english_complaint_text": "Confidential child safety concern.",
            "category_id": "C018",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Vazirabad",
            "attachment_id": anon_up.json()["attachment_id"],
            "confirmed_by_citizen": True,
        },
    )
    assert anon_submit.status_code == 201
    anon_gid = anon_submit.json()["grievance_id"]
    assert client.get(f"/api/grievances/{anon_gid}/media/before", headers=anon_headers).status_code == 200
    assert client.get(f"/api/grievances/{anon_gid}/media/before", headers=citizen_headers).status_code == 403


@pytest.mark.memory_only
def test_after_repair_evidence_and_supabase_storage_path(
    client: TestClient,
    citizen_headers: dict[str, str],
    officer_headers: dict[str, str],
    settings: Settings,
    repo: DatabaseRepository,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Configure mock Supabase Storage credentials while preserving offline repo
    object_store: dict[str, bytes] = {}
    monkeypatch.setattr(settings, "supabase_url", "https://example.supabase.co")
    monkeypatch.setattr(settings, "supabase_service_role_key", "super-secret-service-role-key")
    monkeypatch.setattr(settings, "supabase_storage_bucket", "grievance-attachments")

    def _fake_post(url: str, *, content: bytes, headers: dict, timeout: float):
        assert "Bearer super-secret-service-role-key" in headers["Authorization"]
        object_store[url.rsplit("/", 1)[-1]] = content
        resp = MagicMock()
        resp.status_code = 200
        resp.raise_for_status = MagicMock()
        return resp

    def _fake_get(url: str, *, headers: dict, timeout: float):
        assert "Bearer super-secret-service-role-key" in headers["Authorization"]
        key = url.rsplit("/", 1)[-1]
        resp = MagicMock()
        if key in object_store:
            resp.status_code = 200
            resp.content = object_store[key]
        else:
            resp.status_code = 404
            resp.content = b""
        return resp

    monkeypatch.setattr("app.db.httpx.post", _fake_post)
    monkeypatch.setattr("app.db.httpx.get", _fake_get)

    before_up = client.post(
        "/api/media/upload",
        headers=citizen_headers,
        files={"file": ("before.jpg", _make_jpeg(), "image/jpeg")},
    )
    assert before_up.status_code == 200
    before_att = repo.get_media_attachment(before_up.json()["attachment_id"])
    assert before_att is not None and before_att["storage_backend"] == "supabase"

    ticket = client.post(
        "/api/grievances",
        headers=citizen_headers,
        json={
            "raw_complaint_text": "Broken footpath near Vazirabad.",
            "english_complaint_text": "Broken footpath near Vazirabad.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Vazirabad",
            "attachment_id": before_up.json()["attachment_id"],
            "confirmed_by_citizen": True,
        },
    ).json()
    gid = ticket["grievance_id"]
    assert "super-secret-service-role-key" not in str(ticket)
    assert "supabase://" not in str(ticket)

    after_up = client.post(
        "/api/media/upload",
        headers=officer_headers,
        files={"file": ("after.png", _make_png(), "image/png")},
    )
    assert after_up.status_code == 200
    after_att_id = after_up.json()["attachment_id"]

    # Tampered raw after_image_url rejected
    assert (
        client.patch(
            f"/api/grievances/{gid}/status",
            headers=officer_headers,
            json={"status": "Resolved", "after_image_url": "/uploads/evil.jpg"},
        ).status_code
        == 400
    )

    updated = client.patch(
        f"/api/grievances/{gid}/status",
        headers=officer_headers,
        json={
            "status": "Resolved",
            "resolution_text": "Repaired cleanly.",
            "after_attachment_id": after_att_id,
        },
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["after_image_url"] == f"/api/grievances/{gid}/media/after"
    assert body["after_media_version"] == after_att_id
    assert body["before_media_version"] == before_up.json()["attachment_id"]
    assert body["ai_verification_assessment"]

    # Replacing after photo rotates after_media_version so frontends invalidate cached blobs
    after_up_2 = client.post(
        "/api/media/upload",
        headers=officer_headers,
        files={"file": ("after2.png", _make_png(), "image/png")},
    )
    assert after_up_2.status_code == 200
    after_att_id_2 = after_up_2.json()["attachment_id"]
    updated_2 = client.patch(
        f"/api/grievances/{gid}/status",
        headers=officer_headers,
        json={
            "status": "Resolved",
            "resolution_text": "Better photo added.",
            "after_attachment_id": after_att_id_2,
        },
    )
    assert updated_2.status_code == 200
    assert updated_2.json()["after_media_version"] == after_att_id_2
    assert updated_2.json()["after_media_version"] != body["after_media_version"]
    assert repo.get_media_attachment(after_att_id)["status"] == "REPLACED"  # type: ignore[index]

    after_get = client.get(f"/api/grievances/{gid}/media/after", headers=citizen_headers)
    assert after_get.status_code == 200
    assert after_get.headers["content-type"] == "image/png"

    # Malformed storage object key fails safely without leaking paths or secrets
    assert repo.read_attachment_bytes("supabase", "../etc/passwd") is None
    with repo._lock:
        stored_row = next(
            r for r in repo._media_attachments.values()
            if r.get("grievance_id") == gid and r.get("media_kind") == "after" and r.get("status") == "ATTACHED"
        )
        stored_row["object_key"] = "../bad.png"
    bad_get = client.get(f"/api/grievances/{gid}/media/after", headers=officer_headers)
    assert bad_get.status_code == 404
    assert "super-secret-service-role-key" not in bad_get.text
    assert len(media_service.validate_object_key(before_att["object_key"])) > 0


@pytest.mark.memory_only
def test_legacy_evidence_backfill_dry_run_apply_idempotency_and_auth(
    client: TestClient,
    citizen_headers: dict[str, str],
    officer_headers: dict[str, str],
    settings: Settings,
    repo: DatabaseRepository,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    other_headers = _second_citizen_headers(client)

    # Create a legitimate ticket owned by citizen_headers, then simulate pre-WP-01C legacy refs
    created = client.post(
        "/api/grievances",
        headers=citizen_headers,
        json={
            "raw_complaint_text": "Legacy water pipe leak complaint.",
            "english_complaint_text": "Legacy water pipe leak complaint.",
            "category_id": "C003",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "CIDCO",
            "confirmed_by_citizen": True,
        },
    ).json()
    gid = created["grievance_id"]

    legacy_local_name = f"{uuid.uuid4().hex}_legacy_before.jpg"
    Path("uploads").mkdir(parents=True, exist_ok=True)
    (Path("uploads") / legacy_local_name).write_bytes(_make_jpeg(with_gps=True, with_camera_meta=True))

    legacy_supa_name = f"{uuid.uuid4().hex}_legacy_after.png"
    supa_bucket_store: dict[str, bytes] = {legacy_supa_name: _make_png(with_text=True)}

    monkeypatch.setattr(settings, "supabase_url", "https://legacy.supabase.co")
    monkeypatch.setattr(settings, "supabase_service_role_key", "legacy-svc-key")
    monkeypatch.setattr(settings, "supabase_storage_bucket", "grievance-attachments")

    def _fake_supa_post(url: str, *, content: bytes, headers: dict, timeout: float):
        supa_bucket_store[url.rsplit("/", 1)[-1]] = content
        resp = MagicMock()
        resp.status_code = 200
        resp.raise_for_status = MagicMock()
        return resp

    def _fake_supa_get(url: str, *, headers: dict, timeout: float):
        key = url.rsplit("/", 1)[-1]
        resp = MagicMock()
        if key in supa_bucket_store:
            resp.status_code = 200
            resp.content = supa_bucket_store[key]
        else:
            resp.status_code = 404
            resp.content = b""
        return resp

    def _fake_supa_del(url: str, *, headers: dict, timeout: float):
        supa_bucket_store.pop(url.rsplit("/", 1)[-1], None)
        resp = MagicMock()
        resp.status_code = 200
        return resp

    monkeypatch.setattr("app.db.httpx.post", _fake_supa_post)
    monkeypatch.setattr("app.db.httpx.get", _fake_supa_get)
    monkeypatch.setattr("app.db.httpx.delete", _fake_supa_del)

    repo.update_grievance(
        gid,
        {
            "image_url": f"/uploads/{legacy_local_name}",
            "after_image_url": f"supabase://grievance-attachments/{legacy_supa_name}",
        },
    )

    # Malformed / traversal / wrong-bucket legacy refs rejected by parser
    for bad_ref in (
        "/uploads/../../etc/passwd",
        "/uploads/not-hex_prefix.jpg",
        "supabase://wrong-bucket/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa_ok.jpg",
        "supabase://grievance-attachments/sub/dir.jpg",
        "https://evil.example/a.jpg",
    ):
        with pytest.raises(ValueError):
            parse_legacy_media_reference(bad_ref, expected_bucket="grievance-attachments")

    # Add a second ticket with malformed ref to ensure dry-run and apply reject it cleanly
    mal_ticket = client.post(
        "/api/grievances",
        headers=citizen_headers,
        json={
            "raw_complaint_text": "Malformed legacy ref check.",
            "english_complaint_text": "Malformed legacy ref check.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Vazirabad",
            "confirmed_by_citizen": True,
        },
    ).json()
    repo.update_grievance(mal_ticket["grievance_id"], {"image_url": "/uploads/../etc/passwd"})

    # Dry-run writes nothing
    dry = migrate_legacy_grievance_media(repo, settings, apply=False)
    assert dry.dry_run is True
    assert dry.migrated == 2
    assert dry.rejected == 1
    assert repo.get_grievance_media_attachment(gid, "before") is None

    # Apply migrates legacy before (reading from local /uploads/...) and after (reading from supabase://...)
    # Note: because supabase creds are enabled in settings during apply, new sanitized objects write to supabase store.
    applied = migrate_legacy_grievance_media(repo, settings, apply=True)
    assert applied.dry_run is False
    assert applied.migrated == 2
    assert applied.rejected == 1

    # Provenance distinguishes legacy migration with NULL uploader_auth_user_id
    att_before = repo.get_grievance_media_attachment(gid, "before")
    att_after = repo.get_grievance_media_attachment(gid, "after")
    assert att_before is not None and att_after is not None
    assert att_before["provenance_source"] == "legacy_migration"
    assert att_before["uploader_auth_user_id"] is None
    assert att_before["uploader_role"] == "legacy_unknown"
    assert media_service.validate_object_key(att_before["object_key"])
    assert media_service.validate_object_key(att_after["object_key"])

    # Migrated blobs are sanitized (zero EXIF / PNG tEXt)
    migrated_before_bytes = repo.read_attachment_bytes(att_before["storage_backend"], att_before["object_key"])
    assert migrated_before_bytes is not None
    assert b"SecretCamCorp" not in migrated_before_bytes
    assert extract_exif_gps(Image.open(BytesIO(migrated_before_bytes))) == (None, None)

    migrated_after_bytes = repo.read_attachment_bytes(att_after["storage_backend"], att_after["object_key"])
    assert migrated_after_bytes is not None
    assert b"Hidden Author Name" not in migrated_after_bytes

    # Authorization preserved via citizen_vault ownership
    assert client.get(f"/api/grievances/{gid}/media/before").status_code == 401
    assert client.get(f"/api/grievances/{gid}/media/before", headers=other_headers).status_code == 403
    assert client.get(f"/api/grievances/{gid}/media/before", headers=citizen_headers).status_code == 200
    assert client.get(f"/api/grievances/{gid}/media/after", headers=officer_headers).status_code == 200

    # Retrying migration is idempotent (writes nothing twice)
    retry = migrate_legacy_grievance_media(repo, settings, apply=True)
    assert retry.migrated == 0
    assert retry.rejected == 1

    # Failed bind leaves legacy grievance ref untouched and cleans up newly stored sanitized blob
    repo.update_grievance(gid, {"image_url": f"/uploads/{legacy_local_name}"})
    with repo._lock:
        to_del = [
            k for k, v in repo._media_attachments.items()
            if v.get("grievance_id") == gid and v.get("media_kind") == "before"
        ]
        for k in to_del:
            repo._media_attachments.pop(k)
    store_len_before = len(supa_bucket_store)

    def _boom_bind(**kwargs):
        raise RuntimeError("db bind error")

    monkeypatch.setattr(repo, "bind_legacy_media_attachment", _boom_bind)
    failed_mig = migrate_legacy_grievance_media(repo, settings, apply=True)
    assert failed_mig.failed == 1
    assert len(supa_bucket_store) == store_len_before
    assert repo.get_grievance(gid)["image_url"] == f"/uploads/{legacy_local_name}"  # type: ignore[index]


def test_storage_exhaustion_quotas_rate_limits_and_cleanup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app import config, db

    cfg = Settings(
        app_env="development",
        jwt_secret="test-jwt-secret-key-at-least-32-chars-wp01c",
        demo_officer_passcode="test-officer-passcode-wp01c",
        citizen_identity_pepper="test-citizen-identity-pepper-at-least-32-chars",
        citizen_otp_provider="mock",
        dev_citizen_mock_otp="123456",
        database_url="",
        anonymous_session_max_requests=2,
        media_upload_max_requests=8,
        max_unattached_attachments_per_user=3,
        unattached_attachment_ttl_seconds=60,
        stale_claiming_attachment_ttl_seconds=30,
    )
    repo = DatabaseRepository(cfg)
    config.get_settings.cache_clear()
    db.get_repo.cache_clear()
    app = create_app(cfg)
    app.dependency_overrides[config.get_settings] = lambda: cfg
    app.dependency_overrides[db.get_repo] = lambda: repo
    client = TestClient(app)

    # 1. Anonymous session issuance is throttled
    assert client.post("/api/auth/citizen/anonymous").status_code == 200
    assert client.post("/api/auth/citizen/anonymous").status_code == 200
    anon_429 = client.post("/api/auth/citizen/anonymous")
    assert anon_429.status_code == 429
    assert "Retry-After" in anon_429.headers

    # 2. Unattached attachment quota (3) rejects 4th upload without leaving orphan file
    assert client.post("/api/auth/citizen/otp/start", json={"phone": "+919855551111"}).status_code == 200
    tok = client.post(
        "/api/auth/citizen/otp/verify",
        json={"phone": "+919855551111", "code": "123456", "name": "Quota User"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {tok}"}

    att_ids: list[str] = []
    for i in range(3):
        up = client.post(
            "/api/media/upload",
            headers=headers,
            files={"file": (f"p{i}.jpg", _make_jpeg(), "image/jpeg")},
        )
        assert up.status_code == 200
        att_ids.append(up.json()["attachment_id"])

    files_before = set(Path("uploads").glob("*"))
    quota_err = client.post(
        "/api/media/upload",
        headers=headers,
        files={"file": ("p3.jpg", _make_jpeg(), "image/jpeg")},
    )
    assert quota_err.status_code == 429
    assert set(Path("uploads").glob("*")) == files_before

    # Submitting frees one slot cleanly
    sub = client.post(
        "/api/grievances",
        headers=headers,
        json={
            "raw_complaint_text": "Streetlight out.",
            "english_complaint_text": "Streetlight out.",
            "category_id": "C009",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Vazirabad",
            "attachment_id": att_ids[0],
            "confirmed_by_citizen": True,
        },
    )
    assert sub.status_code == 201
    up_after = client.post(
        "/api/media/upload",
        headers=headers,
        files={"file": ("p4.jpg", _make_jpeg(), "image/jpeg")},
    )
    assert up_after.status_code == 200

    # 3. Upload rate limit fires after media_upload_max_requests (8)
    for _ in range(4):
        client.post(
            "/api/media/upload",
            headers=headers,
            files={"file": ("rate.jpg", _make_jpeg(), "image/jpeg")},
        )
    # 9th attempt (4 quota/rate ok + quota errors also counted) -> triggers 429 with Retry-After
    rate_429 = client.post(
        "/api/media/upload",
        headers=headers,
        files={"file": ("rate_final.jpg", _make_jpeg(), "image/jpeg")},
    )
    assert rate_429.status_code == 429
    assert "Retry-After" in rate_429.headers

    # 4. TTL & lifecycle cleanup purges expired UPLOADED, stale CLAIMING, and REPLACED while preserving ATTACHED
    old_time = datetime.now(timezone.utc) - timedelta(seconds=120)
    with repo._lock:
        # Mark att_ids[1] expired UPLOADED, att_ids[2] stale CLAIMING, and add a REPLACED row
        repo._media_attachments[att_ids[1]]["created_at"] = old_time
        repo._media_attachments[att_ids[2]]["status"] = "CLAIMING"
        repo._media_attachments[att_ids[2]]["updated_at"] = old_time
        replaced_key = media_service.generate_object_key("jpg")
        repo.store_attachment_bytes(replaced_key, _make_jpeg(), "image/jpeg")
        replaced_id = str(uuid.uuid4())
        repo._media_attachments[replaced_id] = {
            "attachment_id": replaced_id,
            "uploader_auth_user_id": repo._media_attachments[att_ids[0]]["uploader_auth_user_id"],
            "uploader_role": "citizen",
            "provenance_source": "authenticated_upload",
            "storage_backend": "local",
            "object_key": replaced_key,
            "content_type": "image/jpeg",
            "byte_size": 100,
            "grievance_id": sub.json()["grievance_id"],
            "media_kind": "after",
            "status": "REPLACED",
            "created_at": datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc),
            "attached_at": datetime.now(timezone.utc),
        }

    # Simulate transient storage delete failure first -> rows stay PURGING cleanly for retry
    orig_delete = repo.delete_attachment_bytes
    monkeypatch.setattr(repo, "delete_attachment_bytes", lambda *a, **k: False)
    first_pass = repo.purge_expired_media_attachments(
        uploaded_ttl_seconds=60, claiming_ttl_seconds=30
    )
    assert first_pass["candidates"] == 3 and first_pass["failed"] == 3 and first_pass["deleted"] == 0
    assert repo.get_media_attachment(att_ids[0])["status"] == "ATTACHED"  # type: ignore[index]

    # Retry succeeds and preserves ATTACHED + fresh UPLOADED (up_after)
    monkeypatch.setattr(repo, "delete_attachment_bytes", orig_delete)
    second_pass = repo.purge_expired_media_attachments(
        uploaded_ttl_seconds=60, claiming_ttl_seconds=30
    )
    assert second_pass["deleted"] == 3 and second_pass["failed"] == 0
    assert repo.get_media_attachment(att_ids[0])["status"] == "ATTACHED"  # type: ignore[index]
    assert repo.get_media_attachment(up_after.json()["attachment_id"])["status"] == "UPLOADED"  # type: ignore[index]
    assert repo.get_media_attachment(att_ids[1]) is None
    assert repo.get_media_attachment(att_ids[2]) is None
    assert repo.get_media_attachment(replaced_id) is None
    attached_att = repo.get_media_attachment(att_ids[0])
    assert repo.read_attachment_bytes(attached_att["storage_backend"], attached_att["object_key"]) is not None  # type: ignore[index]


def test_atomic_rollback_on_create_and_status_update_failure(
    client: TestClient,
    citizen_headers: dict[str, str],
    officer_headers: dict[str, str],
    repo: DatabaseRepository,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    up = client.post(
        "/api/media/upload",
        headers=citizen_headers,
        files={"file": ("atomic.jpg", _make_jpeg(), "image/jpeg")},
    )
    assert up.status_code == 200
    att_id = up.json()["attachment_id"]

    # Inject failure inside create_grievance -> claim released cleanly & zero orphaned grievance/vault persisted
    def _fail_create(*args, **kwargs):
        raise RuntimeError("simulated DB insert failure")

    monkeypatch.setattr(repo, "create_grievance", _fail_create)
    with pytest.raises(RuntimeError):
        client.post(
            "/api/grievances",
            headers=citizen_headers,
            json={
                "raw_complaint_text": "Road crack",
                "english_complaint_text": "Road crack",
                "category_id": "C001",
                "broad_location_taluka": "Nanded",
                "broad_location_locality": "Vazirabad",
                "attachment_id": att_id,
                "confirmed_by_citizen": True,
            },
        )
    assert repo.get_media_attachment(att_id)["status"] == "UPLOADED"  # type: ignore[index]
    assert repo.list_grievances() == []
    assert len(repo._vault) == 0

    monkeypatch.undo()
    ok = client.post(
        "/api/grievances",
        headers=citizen_headers,
        json={
            "raw_complaint_text": "Road crack",
            "english_complaint_text": "Road crack",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Vazirabad",
            "attachment_id": att_id,
            "confirmed_by_citizen": True,
        },
    )
    assert ok.status_code == 201
    gid = ok.json()["grievance_id"]

    # Inject failure during status update with after_attachment_id -> claim releases and after_image_url stays None
    after_up = client.post(
        "/api/media/upload",
        headers=officer_headers,
        files={"file": ("after.jpg", _make_jpeg(), "image/jpeg")},
    )
    after_id = after_up.json()["attachment_id"]

    def _fail_update(*args, **kwargs):
        raise RuntimeError("simulated status update rollback")

    monkeypatch.setattr(repo, "update_grievance", _fail_update)
    with pytest.raises(RuntimeError):
        client.patch(
            f"/api/grievances/{gid}/status",
            headers=officer_headers,
            json={"status": "Resolved", "resolution_text": "Crack filled.", "after_attachment_id": after_id},
        )
    assert repo.get_media_attachment(after_id)["status"] == "UPLOADED"  # type: ignore[index]
    assert repo.get_grievance(gid)["after_image_url"] is None  # type: ignore[index]


def test_postgres_sql_branch_media_attachments_transactions_and_concurrency() -> None:
    """Exercise exact Postgres SQL statements & transaction rollback paths via SQL stub."""
    cfg = Settings(
        app_env="development",
        jwt_secret="test-jwt-secret-key-at-least-32-chars-wp01c",
        citizen_identity_pepper="test-citizen-identity-pepper-at-least-32-chars",
        database_url="",
    )
    repo = DatabaseRepository(cfg)

    class _FakeCursor:
        def __init__(self, *, one=None, all_rows=None) -> None:
            self._one = one
            self._all = all_rows or []

        def fetchone(self):
            return self._one

        def fetchall(self):
            return self._all

    class _FakeTx:
        def __init__(self, conn: "_FakeConn") -> None:
            self.conn = conn
            self.snapshot = None

        def __enter__(self):
            import copy
            self.snapshot = copy.deepcopy(self.conn.state)
            return self

        def __exit__(self, exc_type, exc, tb):
            if exc_type is not None and self.snapshot is not None:
                self.conn.state.clear()
                self.conn.state.update(self.snapshot)
            return False

    class _FakeConn:
        def __init__(self, state: dict, lock: threading.Lock) -> None:
            self.state = state
            self._lock = lock
            self.queries: list[str] = []

        def transaction(self) -> _FakeTx:
            return _FakeTx(self)

        def execute(self, query: str, params=()) -> _FakeCursor:
            q = " ".join(query.split())
            self.queries.append(q)
            with self._lock:
                if q.startswith("SELECT pg_advisory_xact_lock"):
                    return _FakeCursor(one={"pg_advisory_xact_lock": ""})
                if q.startswith("SELECT COUNT(*) AS cnt FROM media_attachments"):
                    uid = params[0]
                    cnt = sum(
                        1 for r in self.state["media"].values()
                        if str(r.get("uploader_auth_user_id")) == uid and r["status"] in ("UPLOADED", "CLAIMING")
                    )
                    return _FakeCursor(one={"cnt": cnt})
                if q.startswith("INSERT INTO media_attachments"):
                    aid, uid, role, prov, backend, key, ctype, bsize = params[:8]
                    row = {
                        "attachment_id": aid,
                        "uploader_auth_user_id": uid,
                        "uploader_role": role,
                        "provenance_source": prov,
                        "storage_backend": backend,
                        "object_key": key,
                        "content_type": ctype,
                        "byte_size": bsize,
                        "grievance_id": None,
                        "media_kind": None,
                        "status": "UPLOADED",
                    }
                    self.state["media"][aid] = row
                    return _FakeCursor(one=dict(row))
                if q.startswith("SELECT * FROM media_attachments WHERE attachment_id = %s FOR UPDATE"):
                    row = self.state["media"].get(params[0])
                    return _FakeCursor(one=dict(row) if row else None)
                if q.startswith("UPDATE media_attachments SET status = 'CLAIMING'"):
                    row = self.state["media"].get(params[0])
                    if row and row["status"] == "UPLOADED":
                        row["status"] = "CLAIMING"
                        return _FakeCursor(one=dict(row))
                    return _FakeCursor(one=None)
                if q.startswith("UPDATE media_attachments SET status = 'UPLOADED'"):
                    row = self.state["media"].get(params[0])
                    if row and row["status"] == "CLAIMING":
                        row["status"] = "UPLOADED"
                    return _FakeCursor(one=None)
                if q.startswith("INSERT INTO citizen_vault"):
                    vid = params[0]
                    self.state["vaults"][vid] = {"vault_id": vid, "auth_user_id": params[1]}
                    return _FakeCursor(one=None)
                if q.startswith("INSERT INTO grievances"):
                    gid = params["grievance_id"]
                    g = {**params, "after_image_url": None}
                    self.state["grievances"][gid] = g
                    return _FakeCursor(one=dict(g))
                if "SET grievance_id = %s, media_kind = 'before', status = 'ATTACHED'" in q:
                    gid, aid = params
                    row = self.state["media"].get(aid)
                    if row and row["status"] == "CLAIMING":
                        row["status"] = "ATTACHED"
                        row["grievance_id"] = gid
                        row["media_kind"] = "before"
                        return _FakeCursor(one={"attachment_id": aid})
                    return _FakeCursor(one=None)
                if q.startswith("UPDATE grievances SET"):
                    gid = params[-1]
                    if gid not in self.state["grievances"]:
                        return _FakeCursor(one=None)
                    self.state["grievances"][gid]["status"] = params[0]
                    return _FakeCursor(one=dict(self.state["grievances"][gid]))
                if q.startswith("UPDATE media_attachments SET status = 'REPLACED'"):
                    gid = params[0]
                    for row in self.state["media"].values():
                        if row.get("grievance_id") == gid and row.get("media_kind") == "after" and row["status"] == "ATTACHED":
                            row["status"] = "REPLACED"
                    return _FakeCursor(one=None)
                if "SET grievance_id = %s, media_kind = 'after', status = 'ATTACHED'" in q:
                    gid, aid = params
                    row = self.state["media"].get(aid)
                    if row and row["status"] == "CLAIMING":
                        row["status"] = "ATTACHED"
                        row["grievance_id"] = gid
                        row["media_kind"] = "after"
                        return _FakeCursor(one={"attachment_id": aid})
                    return _FakeCursor(one=None)
                if q.startswith("SELECT grievance_id, media_kind, attachment_id::text AS version_id"):
                    gids = set(params[0])
                    rows = [
                        {
                            "grievance_id": r["grievance_id"],
                            "media_kind": r["media_kind"],
                            "version_id": r["attachment_id"],
                        }
                        for r in self.state["media"].values()
                        if r.get("grievance_id") in gids and r["status"] == "ATTACHED"
                    ]
                    return _FakeCursor(all_rows=rows)
            raise AssertionError(f"Unexpected SQL: {q}")

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    class _FakePool:
        def __init__(self, state: dict) -> None:
            self.state = state
            self._lock = threading.Lock()

        def connection(self) -> _FakeConn:
            return _FakeConn(self.state, self._lock)

    state: dict = {"media": {}, "vaults": {}, "grievances": {}}
    repo._pool = _FakePool(state)  # type: ignore[assignment]

    uid = str(uuid.uuid4())
    a1 = str(uuid.uuid4())
    repo.create_media_attachment(
        attachment_id=a1,
        uploader_auth_user_id=uid,
        uploader_role="citizen",
        provenance_source="authenticated_upload",
        storage_backend="local",
        object_key=media_service.generate_object_key("jpg"),
        content_type="image/jpeg",
        byte_size=128,
        max_unattached_per_user=1,
    )
    with pytest.raises(AttachmentQuotaExceededError):
        repo.create_media_attachment(
            attachment_id=str(uuid.uuid4()),
            uploader_auth_user_id=uid,
            uploader_role="citizen",
            provenance_source="authenticated_upload",
            storage_backend="local",
            object_key=media_service.generate_object_key("jpg"),
            content_type="image/jpeg",
            byte_size=128,
            max_unattached_per_user=1,
        )

    # Concurrent SQL claim race -> exactly one OK, three CONFLICT
    barrier = threading.Barrier(4)

    def _race_claim(_: int) -> str:
        barrier.wait()
        st, _ = repo.claim_media_attachment(a1, uploader_auth_user_id=uid)
        return st

    with ThreadPoolExecutor(max_workers=4) as ex:
        outcomes = list(ex.map(_race_claim, range(4)))
    assert sorted(outcomes) == ["CONFLICT", "CONFLICT", "CONFLICT", "OK"]

    # Rollback when attachment_id is not in CLAIMING state -> vault & grievance NOT committed
    repo.release_media_attachment_claim(a1)
    bad_vid = str(uuid.uuid4())
    with pytest.raises(RuntimeError):
        repo.create_grievance(
            {
                "grievance_id": "GRV-PG-FAIL",
                "vault_id": bad_vid,
                "duplicate_group_id": None,
                "original_language": "en",
                "raw_complaint_text": "t",
                "english_complaint_text": "t",
                "image_url": "/api/grievances/GRV-PG-FAIL/media/before",
                "ai_image_assessment": None,
                "category_id": "C001",
                "department_id": "D001",
                "assigned_officer": "Officer",
                "broad_location_taluka": "Nanded",
                "broad_location_locality": "CIDCO",
                "geo_lat": 19.15,
                "geo_lng": 77.31,
                "location_precision": "EXACT_CIVIC",
                "priority": "MEDIUM",
                "status": "Submitted",
                "sensitive": False,
                "identity_hiding": False,
                "auto_resolution_allowed": True,
                "ai_summary": "s",
                "ai_explanation": "e",
                "sentiment": "Neutral",
                "confidence_score": 0.9,
                "policy_gate_reason": "r",
                "retrieved_case_ids": [],
                "sla_days": 5,
                "due_at": datetime.now(timezone.utc),
                "sla_risk_score": 0.2,
                "sla_alert_status": "NONE",
                "langfuse_trace_id": None,
                "langfuse_trace_url": None,
                "resolution_actor": "NOT_RESOLVED",
                "resolution_text": None,
                "ai_auto_closed": False,
                "embedding": None,
            },
            vault_payload={
                "vault_id": bad_vid,
                "auth_user_id": uid,
                "anonymized_alias": "ANON-FAIL",
                "full_name": None,
                "phone": None,
                "email": None,
                "precise_address": None,
                "precise_lat": None,
                "precise_lng": None,
            },
            attachment_id=a1,
        )
    assert "GRV-PG-FAIL" not in state["grievances"]
    assert bad_vid not in state["vaults"]

    # Claim + atomic create_grievance succeeds
    assert repo.claim_media_attachment(a1, uploader_auth_user_id=uid)[0] == "OK"
    good_vid = str(uuid.uuid4())
    created = repo.create_grievance(
        {
            "grievance_id": "GRV-PG-OK",
            "vault_id": good_vid,
            "duplicate_group_id": None,
            "original_language": "en",
            "raw_complaint_text": "t",
            "english_complaint_text": "t",
            "image_url": "/api/grievances/GRV-PG-OK/media/before",
            "ai_image_assessment": None,
            "category_id": "C001",
            "department_id": "D001",
            "assigned_officer": "Officer",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "CIDCO",
            "geo_lat": 19.15,
            "geo_lng": 77.31,
            "location_precision": "EXACT_CIVIC",
            "priority": "MEDIUM",
            "status": "Submitted",
            "sensitive": False,
            "identity_hiding": False,
            "auto_resolution_allowed": True,
            "ai_summary": "s",
            "ai_explanation": "e",
            "sentiment": "Neutral",
            "confidence_score": 0.9,
            "policy_gate_reason": "r",
            "retrieved_case_ids": [],
            "sla_days": 5,
            "due_at": datetime.now(timezone.utc),
            "sla_risk_score": 0.2,
            "sla_alert_status": "NONE",
            "langfuse_trace_id": None,
            "langfuse_trace_url": None,
            "resolution_actor": "NOT_RESOLVED",
            "resolution_text": None,
            "ai_auto_closed": False,
            "embedding": None,
        },
        vault_payload={
            "vault_id": good_vid,
            "auth_user_id": uid,
            "anonymized_alias": "ANON-OK",
            "full_name": None,
            "phone": None,
            "email": None,
            "precise_address": None,
            "precise_lat": None,
            "precise_lng": None,
        },
        attachment_id=a1,
    )
    assert created["before_media_version"] == a1
    assert state["media"][a1]["status"] == "ATTACHED"

    # Replace transitions on after_attachment_id inside update_grievance transaction
    officer_uid = str(uuid.uuid4())
    after1 = str(uuid.uuid4())
    after2 = str(uuid.uuid4())
    for aid in (after1, after2):
        repo.create_media_attachment(
            attachment_id=aid,
            uploader_auth_user_id=officer_uid,
            uploader_role="officer",
            provenance_source="authenticated_upload",
            storage_backend="local",
            object_key=media_service.generate_object_key("png"),
            content_type="image/png",
            byte_size=64,
        )
        assert repo.claim_media_attachment(aid, uploader_auth_user_id=officer_uid)[0] == "OK"

    u1 = repo.update_grievance("GRV-PG-OK", {"status": "Resolved"}, after_attachment_id=after1)
    assert u1 and u1["after_media_version"] == after1
    u2 = repo.update_grievance("GRV-PG-OK", {"status": "Closed"}, after_attachment_id=after2)
    assert u2 and u2["after_media_version"] == after2
    assert state["media"][after1]["status"] == "REPLACED"
    assert state["media"][after2]["status"] == "ATTACHED"


def test_the_draft_route_shows_no_ai_a_photo_without_permission(client: TestClient, citizen_headers: dict[str, str], monkeypatch) -> None:
    from app.services.gemini_service import GeminiService

    given = []
    real = GeminiService.analyze_intake
    monkeypatch.setattr(GeminiService, "analyze_intake", lambda self, **said: given.append(said["image_bytes"]) or real(self, **said))
    up = client.post("/api/media/upload", headers=citizen_headers, files={"file": ("p.jpg", _make_jpeg(), "image/jpeg")})
    body = {"complaint_text": "Deep pothole near Vazirabad.", "attachment_id": up.json()["attachment_id"]}
    for more in ({}, {"describe_photo": True}):
        assert client.post("/api/grievances/intake-draft", headers=citizen_headers, json={**body, **more}).status_code == 200
    assert given[0] is None and given[1]
