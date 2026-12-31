"""Idempotent legacy evidence migration from /uploads and supabase:// to media_attachments."""

from __future__ import annotations

from dataclasses import dataclass, field
import uuid

from app.config import Settings
from app.db import DatabaseRepository
from app.services.media_service import (
    generate_object_key,
    parse_legacy_media_reference,
    process_uploaded_image,
    sniff_image_content_type,
)


@dataclass
class LegacyMigrationSummary:
    dry_run: bool
    inspected: int = 0
    migrated: int = 0
    already_migrated: int = 0
    rejected: int = 0
    missing_bytes: int = 0
    failed: int = 0
    details: list[dict[str, str]] = field(default_factory=list)


def migrate_legacy_grievance_media(
    repo: DatabaseRepository,
    settings: Settings,
    *,
    apply: bool = False,
) -> LegacyMigrationSummary:
    """Safely backfill legacy /uploads/ and supabase:// grievance media into media_attachments."""
    summary = LegacyMigrationSummary(dry_run=not apply)
    candidates = repo.list_grievances_with_legacy_media()

    for item in candidates:
        gid = str(item["grievance_id"])
        for media_kind, field_name in (("before", "image_url"), ("after", "after_image_url")):
            raw_ref = item.get(field_name)
            if not raw_ref or str(raw_ref).startswith(f"/api/grievances/{gid}/media/{media_kind}"):
                continue

            summary.inspected += 1
            canonical_url = f"/api/grievances/{gid}/media/{media_kind}"

            existing_att = repo.get_grievance_media_attachment(gid, media_kind)
            if existing_att:
                if apply:
                    repo.update_grievance(gid, {field_name: canonical_url})
                summary.already_migrated += 1
                summary.details.append({"grievance_id": gid, "kind": media_kind, "status": "already_migrated"})
                continue

            try:
                storage_backend, legacy_key = parse_legacy_media_reference(
                    str(raw_ref), expected_bucket=settings.supabase_storage_bucket
                )
            except ValueError as exc:
                summary.rejected += 1
                summary.details.append(
                    {"grievance_id": gid, "kind": media_kind, "status": "rejected", "reason": str(exc)}
                )
                continue

            raw_bytes = repo.read_legacy_attachment_bytes(storage_backend, legacy_key)
            if raw_bytes is None:
                summary.missing_bytes += 1
                summary.details.append({"grievance_id": gid, "kind": media_kind, "status": "missing_bytes"})
                continue

            try:
                detected_mime = sniff_image_content_type(raw_bytes)
                sanitized = process_uploaded_image(raw_bytes, detected_mime)
            except Exception as exc:
                summary.failed += 1
                summary.details.append(
                    {"grievance_id": gid, "kind": media_kind, "status": "sanitize_failed", "reason": str(exc)}
                )
                continue

            if not apply:
                summary.migrated += 1
                summary.details.append(
                    {"grievance_id": gid, "kind": media_kind, "status": "would_migrate", "backend": storage_backend}
                )
                continue

            new_key = generate_object_key(sanitized.extension)
            new_att_id = str(uuid.uuid4())
            stored_backend: str | None = None
            try:
                stored_backend = repo.store_attachment_bytes(
                    new_key, sanitized.data, sanitized.content_type
                )
                outcome = repo.bind_legacy_media_attachment(
                    attachment_id=new_att_id,
                    grievance_id=gid,
                    media_kind=media_kind,
                    canonical_url=canonical_url,
                    storage_backend=stored_backend,
                    object_key=new_key,
                    content_type=sanitized.content_type,
                    byte_size=len(sanitized.data),
                )
                if outcome == "ALREADY_MIGRATED":
                    repo.delete_attachment_bytes(stored_backend, new_key)
                    summary.already_migrated += 1
                    summary.details.append({"grievance_id": gid, "kind": media_kind, "status": "already_migrated"})
                elif outcome == "NOT_FOUND":
                    repo.delete_attachment_bytes(stored_backend, new_key)
                    summary.failed += 1
                    summary.details.append({"grievance_id": gid, "kind": media_kind, "status": "grievance_missing"})
                else:
                    summary.migrated += 1
                    summary.details.append({"grievance_id": gid, "kind": media_kind, "status": "migrated"})
            except Exception as exc:
                if stored_backend:
                    repo.delete_attachment_bytes(stored_backend, new_key)
                summary.failed += 1
                summary.details.append(
                    {"grievance_id": gid, "kind": media_kind, "status": "failed", "reason": str(exc)}
                )

    return summary
