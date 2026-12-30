"""Media upload (rate-limited, quota-enforced, mandatory sanitization) & ElevenLabs TTS."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile, status

from app.config import Settings, get_settings
from app.db import AttachmentQuotaExceededError, DatabaseRepository, get_repo
from app.schemas import TTSRequest, TranscriptionRequest
from app.services import indic_speech
from app.services.routing import assess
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
    ProcessedImage,
    decode_audio_payload,
    fingerprint_of,
    generate_object_key,
    process_uploaded_image,
    read_bounded_upload,
    with_capture_details,
)
from app.services.tts_service import SpeechUnavailable, TTSService

router = APIRouter(prefix="/api", tags=["media"])


def keep_photo(
    repo: DatabaseRepository, cfg: Settings, user: AuthenticatedUser, raw: bytes, content_type: str | None
) -> tuple[str, ProcessedImage]:
    """Check and clean a photo and save it for its owner. Also used for photos that come by WhatsApp or email."""
    uploader_uuid = to_auth_uuid(user.user_id)
    max_unattached = max(1, int(cfg.max_unattached_attachments_per_user))
    if repo.count_unattached_media_attachments(uploader_uuid) >= max_unattached:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Unattached media quota exceeded ({max_unattached}). Submit existing drafts before uploading more.",
        )

    processed = process_uploaded_image(raw, content_type)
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
    return attachment_id, processed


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

    raw = await read_bounded_upload(file)
    attachment_id, processed = keep_photo(repo, cfg, user, raw, file.content_type)
    if user.role == "officer":  # Only for a photo of a repair. Nothing is kept from a citizen's photo.
        keep_details(repo, attachment_id, with_capture_details(processed, raw))
    return {
        "attachment_id": attachment_id,
        "content_type": processed.content_type,
        "byte_size": len(processed.data),
        "exif_stripped": processed.exif_stripped,
    }


@router.post("/media/transcribe", dependencies=[Depends(limit_ai_use)])
def transcribe_clip(
    body: TranscriptionRequest,
    response: Response,
    user: AuthenticatedUser = Depends(get_current_user),
    cfg: Settings = Depends(get_settings),
) -> dict:
    """Short clips only. No submission, translation or routing in this step."""
    response.headers["Cache-Control"] = "no-store"
    if user.role != "citizen" or user.is_anonymous or body.anonymous or not body.media_consent:
        raise HTTPException(403, "Use device dictation or type this complaint.")
    decoded = decode_audio_payload(body.audio_base64, body.audio_mime_type)
    if not decoded:
        raise HTTPException(422, "Select a valid audio recording.")
    try:
        return indic_speech.transcribe(cfg, decoded[0], decoded[1], body.language)
    except ValueError:
        raise HTTPException(422, "No clear speech. Re-record a short clip or type.") from None
    except indic_speech.SpeechUnavailable:
        raise HTTPException(503, "Use device dictation or type. Your draft is still editable.") from None


@router.post("/tts", dependencies=[Depends(limit_ai_use)])
def text_to_speech(
    body: TTSRequest,
    _user: AuthenticatedUser = Depends(get_current_user),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> Response:
    """Support explicit media consent as well as the existing app's speech provider."""
    headers = {"Cache-Control": "no-store", "X-TTS-Language": body.language}
    if body.private or body.media_consent is not None:
        if body.media_consent and cfg.allow_cloud_media and not (body.private or _user.is_anonymous):
            if not assess(body.text, repo.get_categories()).private:
                try:
                    audio = indic_speech.speak(cfg, body.text, body.language)
                    return Response(audio, media_type="audio/mpeg", headers={**headers, "X-TTS-Provider": "sarvam"})
                except indic_speech.SpeechUnavailable:
                    pass
        return Response(status_code=204, headers={**headers, "X-TTS-Provider": "device_required"})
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
