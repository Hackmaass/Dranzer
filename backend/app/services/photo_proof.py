"""An old photo is no proof of a new repair. Every photo from after a repair is compared with the photos that are saved
already. No AI and no key is needed. It never calls a person dishonest: it only says where the same photo was seen.
"""

from __future__ import annotations

import base64
import binascii
from typing import Any
import uuid

from fastapi import HTTPException

from app.db import DatabaseRepository
from app.security import to_auth_uuid
from app.services import ai_log
from app.services.audit_service import record_audit_events
from app.services.event_bus import get_event_bus
from app.services.holds import is_private, waits_for_supervisor
from app.services.media_service import (
    ProcessedImage,
    fingerprint_of,
    generate_object_key,
    process_uploaded_image,
    same_picture,
    sniff_image_content_type,
    with_capture_details,
)

TAKE_A_NEW_ONE = {
    "en": "This photo is not new. Please take a new one at the place.",
    "mr": "हा फोटो नवीन नाही. कृपया त्या ठिकाणी जाऊन नवीन फोटो काढा.",
    "hi": "यह फ़ोटो नई नहीं है। कृपया उस जगह जाकर नई फ़ोटो लें।",
}


def seen_before(repo: DatabaseRepository, case: dict[str, Any], photo: bytes) -> str | None:
    """Where the same photo was used already, as a fixed sentence. None for a new photo.

    shortcut: a strongly cut photo is not recognised, and photos that were replaced are deleted after a while. Compares
    with every saved photo: use an index of picture vectors when there are more than some ten thousand.
    """
    new, grievance_id = fingerprint_of(photo), case["grievance_id"]
    if not new:
        return None
    before = repo.get_grievance_media_attachment(grievance_id, "before")
    if before and not before.get("fingerprint"):  # Uploaded before there were fingerprints.
        data = repo.read_attachment_bytes(before["storage_backend"], before["object_key"])
        if data and same_picture(new, fingerprint_of(data)):
            return "It is the photo from before the repair."
    found = [row for row in repo.list_photo_fingerprints() if same_picture(new, row["fingerprint"])]
    # The own case first: that is the clearest answer.
    for row in sorted(found, key=lambda row: row["grievance_id"] != grievance_id):
        after = row["media_kind"] == "after"
        if row["grievance_id"] == grievance_id:
            return "It was sent for an earlier repair of this case." if after else "It is the photo from before the repair."
        other = repo.get_grievance(row["grievance_id"])
        group = case.get("duplicate_group_id")
        if after and other and group and str(other.get("duplicate_group_id")) == str(group):
            continue  # Two people reported one problem, so one photo can show the repair for both.
        if not other or is_private(other) or other["identity_hiding"] or waits_for_supervisor(other):
            return "It belongs to another case."
        return f"It is the photo {'of a repair' if after else 'of the problem'} in {other['grievance_id']}."
    return None


def note_old_photo(repo: DatabaseRepository, case: dict[str, Any], where: str, *, alert: bool = True) -> None:
    """Write it down, and tell the supervisor."""
    grievance_id = case["grievance_id"]
    record_audit_events(repo, grievance_id, [ai_log.line(
        ai_log.ACTION, "PHOTO_USED_BEFORE",
        f"I compared the photo of the repair with the saved photos. The photo is not new. {where} It does not count as proof.",
        model=ai_log.RULES, rule="OLD_PHOTO_IS_NO_PROOF",
    )])
    if alert:
        level = "BREACHED" if case["sla_alert_status"] == "BREACHED" else "ESCALATED"
        repo.create_supervisor_alert(grievance_id, level, int(case.get("dispute_count") or 0), again=True)
        # Without ``cases`` only the supervisors hear it.
        repo.after_commit(lambda: get_event_bus().publish("supervisor_alert", {
            "grievance_id": grievance_id, "level": level, "message": f"{grievance_id}: an old photo was sent as proof of a repair.",
        }))


# ------------------------------------------------------------------ a photo in the message of a department
def read_photo(encoded: str) -> ProcessedImage:
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=422, detail="The photo must be a JPEG, PNG or WebP in base64.") from exc
    return with_capture_details(process_uploaded_image(raw, sniff_image_content_type(raw)), raw)


def keep_photo(repo: DatabaseRepository, department_id: str, photo: ProcessedImage) -> str:
    """Save the picture for the department. Returns the attachment, ready to be linked with the case."""
    owner = f"department:{department_id}"
    attachment_id = save_photo(repo, photo, owner, "officer")
    repo.claim_media_attachment(attachment_id, uploader_auth_user_id=to_auth_uuid(owner))
    return attachment_id


def save_photo(repo: DatabaseRepository, photo: ProcessedImage, owner: str, role: str) -> str:
    key, attachment_id = generate_object_key(photo.extension), str(uuid.uuid4())
    storage = repo.store_attachment_bytes(key, photo.data, photo.content_type)
    try:
        repo.create_media_attachment(
            attachment_id=attachment_id, uploader_auth_user_id=to_auth_uuid(owner), uploader_role=role, storage_backend=storage,
            object_key=key, content_type=photo.content_type, byte_size=len(photo.data), fingerprint=fingerprint_of(photo.data),
        )
    except Exception:
        repo.delete_attachment_bytes(storage, key)
        raise
    return attachment_id
