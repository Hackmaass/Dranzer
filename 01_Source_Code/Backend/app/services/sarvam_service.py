"""Sarvam: listens, speaks, decides and writes. Returns None when it cannot help, so a fallback runs.

https://docs.sarvam.ai/api-reference-docs/speech-to-text/transcribe
https://docs.sarvam.ai/api-reference-docs/text-to-speech/convert
Limits per minute, for the whole account: https://docs.sarvam.ai/api/getting-started/rate-limits
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import json
import logging
import math
from typing import Any

import httpx

from app.config import Settings
from app.security import scrub_pii
from app.services.ai_client import ask_twice_if_slow, guarded
from app.services.geo_service import TALUKA_CENTROIDS

logger = logging.getLogger(__name__)

_LANGUAGES = {"mr": "mr-IN", "hi": "hi-IN", "en": "en-IN"}
# Without a voice, Sarvam uses a Hindi-English advertising voice for every language.
# https://docs.sarvam.ai/api/api-guides-tutorials/text-to-speech/voices
VOICE_MODEL = "bulbul:v4-flash"
LISTENER, WRITER = "saaras:v4", "sarvam-105b"
# Soham and Shubh are men, Aparna is a woman: the words of chat_words.json and chat_writer.py fit to them.
VOICES = {"mr": "soham_mr_narration", "hi": "shubh_hi_customer", "en": "aparna_en_companion"}
_EXTENSIONS = {
    "audio/mp4": "m4a",
    "audio/webm": "webm",
    "audio/mpeg": "mp3",
    "audio/ogg": "ogg",
    "audio/aac": "aac",
    "audio/flac": "flac",
    "audio/wav": "wav",
}
MAX_CLIP_SECONDS = 30  # Limit of the direct API. Longer recordings go to Gemini.
MAX_SPOKEN_CHARACTERS = 2500
# Seconds until a request that hangs is asked a second time. Most decisions take 0.1 to 0.5, most sentences 0.4 to 1.
PATIENCE = 0.9
_VOICE_PATIENCE, _VOICE_SECONDS = 1.6, 5.0
# Our request, or a full minute (429): their service works, so do not pause the provider.
_NOT_THEIR_FAULT = {400, 404, 413, 415, 422, 429}


@dataclass(frozen=True)
class Heard:
    text: str
    language: str | None


@lru_cache(maxsize=1)
def _client() -> httpx.Client:
    """Keeps connections open. A new one to India costs about half a second."""
    return httpx.Client(limits=httpx.Limits(max_connections=40, max_keepalive_connections=20, keepalive_expiry=120))


def _send(
    settings: Settings, path: str, *, provider: str = "sarvam", seconds: float | None = None, **body: Any
) -> httpx.Response | None:
    def call() -> httpx.Response:
        response = _client().post(
            f"https://api.sarvam.ai/{path}",
            headers={"api-subscription-key": settings.sarvam_api_key.strip()},
            timeout=httpx.Timeout(seconds or settings.sarvam_timeout_seconds, connect=3.0),
            **body,
        )
        if response.status_code not in _NOT_THEIR_FAULT:
            response.raise_for_status()
        return response

    try:
        response = guarded(provider, call)
    except Exception as exc:  # The message could hold request details, so only the type is logged.
        logger.warning("Sarvam %s failed (%s)", path, type(exc).__name__)
        return None
    if not response.is_success:
        logger.warning("Sarvam %s answered %s", path, response.status_code)
        return None
    return response


def _post(settings: Settings, path: str, **request: Any) -> dict[str, Any] | None:
    response = _send(settings, path, **request)
    try:
        payload = response.json() if response else None
    except ValueError:
        return None
    return payload if isinstance(payload, dict) else None


def decide(
    settings: Settings, text: str, questions: dict[str, dict[str, Any]], *, seconds: float, provider: str = "sarvam-prism"
) -> dict[str, Any] | None:
    """Ask Sarvam Prism questions about a text. It only picks from the answers we allow; it writes nothing."""
    if not settings.has_sarvam or not text.strip():
        return None

    def ask() -> dict[str, Any] | None:
        payload = _post(
            settings,
            "v2/systemone",
            provider=provider,
            seconds=seconds,
            json={"model": "sarvam-prism", "state": text, "questions": questions},
        )
        answers = (payload or {}).get("answers")
        return answers if isinstance(answers, dict) else None

    return ask_twice_if_slow(ask, patience=PATIENCE, seconds=seconds)


def _sure(value: Any) -> float:
    usable = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    return min(1.0, max(0.0, float(value))) if usable else 0.0


def yes(answers: dict[str, Any] | None, name: str) -> float:
    """How sure Prism is that the answer to this question is yes, from 0 to 1."""
    answer = (answers or {}).get(name)
    return _sure(answer.get("noul")) if isinstance(answer, dict) else 0.0


def chosen(answers: dict[str, Any] | None, name: str) -> tuple[str | None, float]:
    """The option Prism picked for this question, and how sure it is."""
    answer = (answers or {}).get(name)
    if not isinstance(answer, dict) or not isinstance(answer.get("choice"), str):
        return None, 0.0
    return answer["choice"], _sure(answer.get("confidence"))


def write(settings: Settings, prompt: str, *, seconds: float, longest: int = 300) -> str | None:
    """A short text by Sarvam-105B. It keeps to simple labelled lines; its JSON is often broken."""
    if not settings.has_sarvam:
        return None
    payload = _post(
        settings,
        "v1/chat/completions",
        provider="sarvam-writer",
        seconds=seconds,
        json={
            "model": WRITER,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.4,
            "max_tokens": longest,
            "reasoning_effort": None,
        },
    )
    try:
        text = (payload or {})["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return None
    return text.strip() or None if isinstance(text, str) else None


def transcribe(
    settings: Settings, audio: bytes, mime_type: str, language: str, *, seconds: float | None = None
) -> Heard | None:
    """Turn a short recording into text. Empty text means silence; None: too long, or the service is away."""
    if not settings.has_sarvam or len(audio) < 128 or mime_type not in _EXTENSIONS:
        return None
    if seconds is not None and seconds > MAX_CLIP_SECONDS:
        return None
    payload = _post(
        settings,
        "speech-to-text",
        data={
            "model": LISTENER,
            "mode": "transcribe",
            "language_code": _LANGUAGES.get(language, "unknown"),
            "keyterms": json.dumps(list(TALUKA_CENTROIDS)[:50]),
        },
        files={"file": (f"clip.{_EXTENSIONS[mime_type]}", audio, mime_type)},
    )
    if payload is None:
        return None
    text = scrub_pii(str(payload.get("transcript") or "")).strip()
    spoken = str(payload.get("language_code") or "").split("-")[0]
    return Heard(text, spoken if spoken in _LANGUAGES else None)


def speak(
    settings: Settings, text: str, language: str, *, patience: float = _VOICE_PATIENCE, seconds: float = _VOICE_SECONDS
) -> bytes | None:
    """Return MP3 audio, or None so that the phone's own voice reads the text. After ``patience`` it asks a second time."""
    if not settings.has_sarvam or language not in _LANGUAGES or not 0 < len(text) <= MAX_SPOKEN_CHARACTERS:
        return None

    def ask() -> bytes | None:
        # This address is quicker than the plain one, and the smaller sound also plays on a weak connection.
        response = _send(
            settings,
            "text-to-speech/stream",
            provider="sarvam-voice",
            seconds=seconds,
            json={
                "model": VOICE_MODEL,
                "text": text,
                "language_code": _LANGUAGES[language],
                "speaker": VOICES[language],
                "output_audio_codec": "mp3",
                "output_audio_bitrate": "64k",
                "enable_preprocessing": True,  # Reads numbers and dates as words.
            },
        )
        audio = response.content if response else b""
        is_mp3 = audio[:3] == b"ID3" or (len(audio) > 1 and audio[0] == 0xFF and audio[1] & 0xE0 == 0xE0)
        return audio if is_mp3 else None

    return ask_twice_if_slow(ask, patience=patience, seconds=seconds)
