"""Media upload (with privacy EXIF stripping) and ElevenLabs TTS endpoints."""

from __future__ import annotations

from fastapi import HTTPException, APIRouter, Depends, File, Form, Response, UploadFile

from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.schemas import TTSRequest, TranscriptionRequest
from app.security import AuthenticatedUser, get_current_user
from app.services.media_service import process_uploaded_image, MAX_IMAGE_BYTES, decode_audio_payload
from app.services.indic_speech import SpeechUnavailable, transcribe
from app.services.routing import assess
from app.services.tts_service import TTSService

router = APIRouter(prefix="/api", tags=["media"])


@router.post("/media/upload")
def upload_media(
    file: UploadFile = File(...),
    hide_identity: bool = Form(default=False),
    _user: AuthenticatedUser = Depends(get_current_user),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Store a metadata-free demo copy. Do not preserve original file names or EXIF."""
    raw = file.file.read(MAX_IMAGE_BYTES + 1)
    processed = process_uploaded_image(
        raw,
        file.content_type,
        strip_exif=True, webp_copy=True,
    )
    filename = f"attachment.{processed.extension}"
    stored_url = repo.upload_attachment_bytes(filename, processed.data, processed.content_type)
    return {
        "image_url": stored_url,
        "content_type": processed.content_type,
        "exif_lat": processed.exif_lat,
        "exif_lng": processed.exif_lng,
        "exif_stripped": processed.exif_stripped,
    }


@router.post("/media/transcribe")
def transcribe_clip(
    body: TranscriptionRequest,
    response: Response,
    user: AuthenticatedUser = Depends(get_current_user),
    cfg: Settings = Depends(get_settings),
) -> dict:
    """Short clips only. No submission, translation or routing in this step."""
    response.headers["Cache-Control"] = "no-store"
    if user.role != "citizen" or body.anonymous or not body.media_consent:
        raise HTTPException(403, "Use device dictation or type this complaint.")
    decoded = decode_audio_payload(body.audio_base64, body.audio_mime_type)
    if not decoded:
        raise HTTPException(422, "Select a valid audio recording.")
    try:
        return transcribe(cfg, decoded[0], decoded[1], body.language)
    except ValueError:
        raise HTTPException(422, "No clear speech. Re-record a short clip or type.") from None
    except SpeechUnavailable:
        raise HTTPException(503, "Use device dictation or type. Your draft is still editable.") from None


@router.post("/tts")
def text_to_speech(
    body: TTSRequest,
    _user: AuthenticatedUser = Depends(get_current_user),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> Response:
    """Only synthesize consented public text. A 204 requests a device voice."""
    headers = {"X-TTS-Language": body.language, "Cache-Control": "no-store"}
    if (body.media_consent and cfg.allow_cloud_media and not body.private
            and not assess(body.text, repo.get_categories()).private):
        audio, mime, provider = TTSService(cfg).synthesize(text=body.text, language=body.language)
        if audio:
            return Response(content=audio, media_type=mime, headers={**headers, "X-TTS-Provider": provider})
    return Response(status_code=204, headers={**headers, "X-TTS-Provider": "device_required"})
