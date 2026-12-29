"""Media upload (rate-limited, quota-enforced, mandatory sanitization) & ElevenLabs TTS."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile, status

from app.config import Settings, get_settings
from app.db import AttachmentQuotaExceededError, DatabaseRepository, get_repo
from app.schemas import TTSRequest
from app.security import (
    AuthenticatedUser,
    OfficerLoginRateLimiter,
    extract_client_ip,
    get_current_user,
    limit_ai_use,
    to_auth_uuid,
)
from app.extensions.join import keep_details
from app.services.media_service import (
    fingerprint_of,
    generate_object_key,
    process_uploaded_image,
    read_bounded_upload,
    with_capture_details,
)
from app.services.tts_service import SpeechUnavailable, TTSService

router = APIRouter(prefix="/api", tags=["media"])


@router.post("/media/upload")
async def upload_media(
    request: Request,
    file: UploadFile = File(...),
    hide_identity: bool = Form(default=False),
    user: AuthenticatedUser = Depends(get_current_user),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Validate uploaded photo with bounded reads, strip metadata, and enforce quota/ownership."""
    del hide_identity  # All uploaded images are stripped unconditionally; EXIF GPS is never returned.
    uploader_uuid = to_auth_uuid(user.user_id)
    ip_limiter: OfficerLoginRateLimiter | None = getattr(
        request.app.state, "media_upload_ip_limiter", None
    )
    user_limiter: OfficerLoginRateLimiter | None = getattr(
        request.app.state, "media_upload_user_limiter", None
    )
    if ip_limiter is not None and user_limiter is not None:
        client_ip = extract_client_ip(request, cfg)
        allowed, retry_after = OfficerLoginRateLimiter.check_and_record_pair(
            ip_limiter,
            f"media:{client_ip}",
            user_limiter,
            f"media:{uploader_uuid}",
        )
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many media upload requests. Please wait before retrying.",
                headers={"Retry-After": str(retry_after)},
            )

    max_unattached = max(1, int(cfg.max_unattached_attachments_per_user))
    if repo.count_unattached_media_attachments(uploader_uuid) >= max_unattached:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Unattached media quota exceeded ({max_unattached}). Submit existing drafts before uploading more.",
        )

    raw = await read_bounded_upload(file)
    processed = process_uploaded_image(raw, file.content_type)
    attachment_id = str(uuid.uuid4())
    object_key = generate_object_key(processed.extension)

    try:
        storage_backend = repo.store_attachment_bytes(
            object_key, processed.data, processed.content_type
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to store attachment in media backend.",
        ) from exc

    try:
        repo.create_media_attachment(
            attachment_id=attachment_id,
            uploader_auth_user_id=uploader_uuid,
            uploader_role=user.role,
            provenance_source="authenticated_upload",
            storage_backend=storage_backend,
            object_key=object_key,
            content_type=processed.content_type,
            byte_size=len(processed.data),
            fingerprint=fingerprint_of(processed.data),
            max_unattached_per_user=max_unattached,
        )
    except AttachmentQuotaExceededError as exc:
        repo.delete_attachment_bytes(storage_backend, object_key)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        repo.delete_attachment_bytes(storage_backend, object_key)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to persist attachment metadata.",
        ) from exc

    if user.role == "officer":  # Only for a photo of a repair. Nothing is kept from a citizen's photo.
        keep_details(repo, attachment_id, with_capture_details(processed, raw))
    return {
        "attachment_id": attachment_id,
        "content_type": processed.content_type,
        "byte_size": len(processed.data),
        "exif_stripped": processed.exif_stripped,
    }


@router.post("/tts", dependencies=[Depends(limit_ai_use)])
def text_to_speech(
    body: TTSRequest,
    _user: AuthenticatedUser = Depends(get_current_user),
    cfg: Settings = Depends(get_settings),
) -> Response:
    """Generate on-demand spoken audio via ElevenLabs for citizen accessibility."""
    svc = TTSService(cfg)
    try:
        audio_bytes, media_type, provider = svc.synthesize(text=body.text, language=body.language)
    except SpeechUnavailable as exc:
        # The app reads this text aloud with the phone's own voice.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "SPEECH_UNAVAILABLE", "text": exc.text, "language": exc.language},
        ) from exc
    return Response(
        content=audio_bytes,
        media_type=media_type,
        headers={"X-TTS-Provider": provider, "X-TTS-Language": body.language},
    )
