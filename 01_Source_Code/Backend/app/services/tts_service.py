"""Text to speech: stored sentences and Sarvam first, then ElevenLabs, then the phone's own voice."""

from __future__ import annotations

import logging
import re
from typing import Any

from elevenlabs.client import ElevenLabs
from google.genai import types

from app.config import Settings
from app.security import scrub_pii
from app.services import voice_store
from app.services.ai_client import gemini_client, guarded

logger = logging.getLogger(__name__)

_STATUS_TRANSLATIONS: dict[str, dict[str, str]] = {
    "mr": {
        "Submitted": "नोंदवली आहे",
        "In Review": "तपासणीत आहे",
        "In Progress": "कार्यवाही सुरू आहे",
        "Auto-Resolved": "स्वयंचलित निकाली काढली आहे",
        "Resolved": "निकाली काढली आहे",
        "Closed": "बंद केली आहे",
        "Disputed": "नागरिकाने पुन्हा उघडली आहे",
        "Escalated": "वरिष्ठांकडे वर्ग केली आहे",
    },
    "hi": {
        "Submitted": "दर्ज की गई है",
        "In Review": "समीक्षा में है",
        "In Progress": "कार्रवाई जारी है",
        "Auto-Resolved": "स्वचालित रूप से निपटाई गई है",
        "Resolved": "हल की गई है",
        "Closed": "बंद की गई है",
        "Disputed": "नागरिक द्वारा फिर खोली गई है",
        "Escalated": "उच्च अधिकारियों को भेजी गई है",
    },
}


class SpeechUnavailable(RuntimeError):
    """No audio could be made. Carries the text so the phone can speak it with its own voice."""

    def __init__(self, text: str, language: str) -> None:
        super().__init__("Speech service unavailable")
        self.text = text
        self.language = language


def _offline_localize_template(clean_text: str, language: str) -> str:
    """Deterministic Marathi/Hindi template translation for status & draft confirmation prompts."""
    status_map = _STATUS_TRANSLATIONS.get(language, {})
    ticket_match = re.match(
        r"^Ticket\s+([A-Za-z0-9-]+)\s+submitted\.\s+Current status is\s+(.+?)\.?$",
        clean_text,
        flags=re.IGNORECASE,
    )
    if ticket_match:
        gid, status_val = ticket_match.group(1), ticket_match.group(2).strip()
        loc_status = status_map.get(status_val, status_val)
        if language == "mr":
            return f"तक्रार क्रमांक {gid} नोंदवली आहे. सध्याची स्थिती {loc_status}."
        if language == "hi":
            return f"शिकायत संख्या {gid} दर्ज हो गई है। वर्तमान स्थिति {loc_status}।"

    draft_match = re.match(
        r"^Draft ready\.\s+Category\s+(.+?)\.\s+Location\s+(.+?)\.?$",
        clean_text,
        flags=re.IGNORECASE,
    )
    if draft_match:
        cat_name, loc_name = draft_match.group(1), draft_match.group(2).strip()
        if language == "mr":
            return f"तक्रारीचा मसुदा तयार आहे. विभाग {cat_name}. ठिकाण {loc_name}."
        if language == "hi":
            return f"शिकायत का मसौदा तैयार है। श्रेणी {cat_name}। स्थान {loc_name}।"

    if language == "mr":
        return f"तक्रारसाथी सूचना: {clean_text}"
    if language == "hi":
        return f"तक्रारसाथी सूचना: {clean_text}"
    return clean_text


def localize_tts_text(
    text: str,
    language: str = "en",
    *,
    gemini_client: Any = None,
    gemini_model: str = "gemini-3.5-flash-lite",
) -> str:
    """Prepare PII-scrubbed, language-appropriate text for speech synthesis."""
    clean_text = scrub_pii(text).strip()
    if not clean_text:
        if language == "mr":
            return "सारांश मजकूर उपलब्ध नाही."
        if language == "hi":
            return "सारांश पाठ उपलब्ध नहीं है।"
        return "No summary text provided."

    if language not in {"mr", "hi"}:
        return clean_text

    # Already written in Devanagari script — keep intact without extra translation call.
    if any("\u0900" <= ch <= "\u097f" for ch in clean_text):
        return clean_text

    if gemini_client is not None:
        lang_label = "Marathi (Devanagari script)" if language == "mr" else "Hindi (Devanagari script)"
        prompt = (
            f"Translate this concise civic grievance confirmation/summary into natural spoken {lang_label}. "
            "Keep ticket IDs like GRV-... intact and include ZERO personal info. Return plain text only:\n"
            f"{clean_text}"
        )
        try:
            resp = gemini_client.models.generate_content(
                model=gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.1),
            )
            translated = scrub_pii((resp.text or "").strip())
            if translated:
                return translated
        except Exception:
            pass

    return _offline_localize_template(clean_text, language)


class TTSService:
    """Converts citizen summaries/confirmations into localized audio on demand."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client = (
            ElevenLabs(api_key=settings.elevenlabs_api_key, timeout=settings.tts_timeout_seconds)
            if settings.has_elevenlabs
            else None
        )
        self._gemini = gemini_client(settings)

    def synthesize(self, *, text: str, language: str = "en") -> tuple[bytes, str, str]:
        """Return (audio_bytes, media_type, provider_name), or raise SpeechUnavailable."""
        localized = localize_tts_text(
            text,
            language=language,
            gemini_client=self._gemini,
            gemini_model=self.settings.gemini_model,
        )
        # Without a translation the text is still English, so it must not be read in a Marathi voice.
        english = localize_tts_text(text)
        spoken, spoken_language = localized, language
        if language != "en" and localized != english and localized.endswith(english):
            spoken, spoken_language = english, "en"
        audio = voice_store.speak(self.settings, spoken, spoken_language)
        if audio:
            return audio, "audio/mpeg", "sarvam"
        # ElevenLabs does not list Marathi, so the phone's own voice is the better reader.
        if self._client is None or spoken_language == "mr":
            raise SpeechUnavailable(spoken, spoken_language)

        try:
            audio = guarded(
                "elevenlabs",
                lambda: b"".join(
                    self._client.text_to_speech.convert(
                        voice_id=self.settings.elevenlabs_voice_id,
                        text=spoken,
                        model_id=self.settings.elevenlabs_model_id,
                        output_format="mp3_44100_128",
                    )
                ),
            )
        except Exception as exc:
            logger.warning("ElevenLabs speech failed (%s)", type(exc).__name__)
            raise SpeechUnavailable(spoken, spoken_language) from exc
        if not audio:
            raise SpeechUnavailable(spoken, spoken_language)
        return audio, "audio/mpeg", "elevenlabs"
