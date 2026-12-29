"""Optional server-only speech adapter. No audio storage or automatic provider retries."""
from __future__ import annotations

import base64
import httpx

from app.config import Settings
from app.security import scrub_pii

_LOCALES = {"en": "en-IN", "hi": "hi-IN", "mr": "mr-IN"}
_EXTENSIONS = {"audio/mp4": "m4a", "audio/webm": "webm", "audio/mpeg": "mp3",
               "audio/ogg": "ogg", "audio/aac": "aac", "audio/flac": "flac", "audio/wav": "wav"}


class SpeechUnavailable(Exception):
    """Report an actionable client fallback without leaking vendor payloads."""


def _request(cfg: Settings, path: str, **params) -> dict:
    if not cfg.allow_cloud_media or not cfg.sarvam_api_key.strip():
        raise SpeechUnavailable
    try:
        response = httpx.post(
            "https://api.sarvam.ai/" + path, headers={"api-subscription-key": cfg.sarvam_api_key},
            timeout=httpx.Timeout(12, connect=3), follow_redirects=False, **params,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise SpeechUnavailable
        return payload
    except (httpx.HTTPError, ValueError):
        raise SpeechUnavailable from None


def transcribe(cfg: Settings, audio: bytes, mime: str, language: str) -> dict:
    if mime not in _EXTENSIONS or not 128 <= len(audio) <= 6_000_000:
        raise ValueError("Invalid audio")
    fields = {"model": "saaras:v4", "mode": "codemix"}
    if language in _LOCALES:
        fields["language_code"] = _LOCALES[language]
    result = _request(cfg, "speech-to-text", data=fields,
                      files={"file": ("clip." + _EXTENSIONS[mime], audio, mime)})
    text = result.get("transcript")
    if not isinstance(text, str) or not text.strip() or len(text) > 8000:
        raise ValueError("No usable speech")
    detected = str(result.get("language_code") or "auto").split("-")[0]
    return {"transcript_text": scrub_pii(text.strip()),
            "detected_language": detected if detected in _LOCALES else language,
            "provider": "saaras:v4", "confirmation_required": True}


def speak(cfg: Settings, text: str, language: str) -> bytes:
    payload = _request(cfg, "text-to-speech", json={
        "model": "bulbul:v4-flash", "text": scrub_pii(text),
        "language_code": _LOCALES[language], "output_audio_codec": "mp3",
    })
    try:
        clips = payload["audios"]
        if not isinstance(clips, list) or len(clips) != 1:
            raise SpeechUnavailable
        audio = base64.b64decode(clips[0], validate=True)
        if len(audio) <= 44 or not (audio.startswith(b"ID3") or
                                    audio[0] == 255 and audio[1] & 0xE0 == 0xE0):
            raise SpeechUnavailable
        return audio
    except (KeyError, ValueError, TypeError):
        raise SpeechUnavailable from None
