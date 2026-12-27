"""Sarvam listens and speaks when it can. Gemini and the phone's own voice take over when it cannot."""

from __future__ import annotations

import base64
from types import SimpleNamespace

import httpx
import pytest

from app.services import ai_client, sarvam_service
from app.services.tts_service import SpeechUnavailable, TTSService
from tests.test_follow_up import draft

AUDIO = base64.b64encode(b"\x00" * 4000).decode()
MP3 = b"ID3" + b"\x00" * 200


@pytest.fixture(autouse=True)
def _fresh_providers():
    ai_client.reset_providers()
    yield
    ai_client.reset_providers()


@pytest.fixture()
def sarvam(settings, monkeypatch):
    """A fake Sarvam. Tests set the reply (JSON or raw sound); every request is recorded."""
    settings.sarvam_api_key = "fake-key"
    calls: list[tuple[str, dict]] = []
    replies: dict[str, tuple[int, dict | bytes]] = {}

    def post(url, **kwargs):
        calls.append((url, kwargs))
        name = url.removeprefix("https://api.sarvam.ai/")
        if name not in replies:
            raise httpx.ConnectTimeout("timeout")
        code, body = replies[name]
        content = {"content": body} if isinstance(body, bytes) else {"json": body}
        return httpx.Response(code, **content, request=httpx.Request("POST", url))

    monkeypatch.setattr(sarvam_service, "_client", lambda: SimpleNamespace(post=post))
    return calls, replies


def speak_to_app(client, headers, **extra):
    return draft(client, headers, "", audio_base64=AUDIO, audio_mime_type="audio/mp4", **extra)


@pytest.mark.parametrize(
    "language,code,words,category",
    [
        ("mr", "mr-IN", "बाजाराजवळ पाण्याची पाईप फुटली आहे", "C003"),
        ("hi", "hi-IN", "सड़क पर बड़ा गड्ढा है", "C001"),
        ("en", "en-IN", "The streetlight is not working", "C009"),
        ("auto", "unknown", "रस्त्यावर मोठा खड्डा आहे", "C001"),
    ],
)
def test_speech_becomes_text_in_three_languages(client, citizen_headers, sarvam, language, code, words, category):
    calls, replies = sarvam
    replies["speech-to-text"] = (200, {"transcript": words, "language_code": "mr-IN" if code == "unknown" else code})
    body = speak_to_app(client, citizen_headers, language=language, audio_seconds=12)
    assert body["transcript_text"] == words and body["suggested_category_id"] == category
    assert body["detected_language"] == ("mr" if language == "auto" else language)
    url, sent = calls[0]
    assert url == "https://api.sarvam.ai/speech-to-text"
    assert sent["data"]["language_code"] == code and sent["data"]["model"] == "saaras:v4"
    assert sent["headers"] == {"api-subscription-key": "fake-key"}


def test_long_recordings_go_to_gemini(settings, sarvam):
    calls, replies = sarvam
    replies["speech-to-text"] = (200, {"transcript": "cut short", "language_code": "en-IN"})
    assert sarvam_service.transcribe(settings, b"\x00" * 4000, "audio/mp4", "en", seconds=31) is None
    assert calls == []


@pytest.mark.parametrize("reply", [(402, {}), (429, {}), (500, {}), (400, {}), (200, {"transcript": "  "}), (200, {}), None])
def test_listening_problems_fall_back_and_never_invent_words(client, citizen_headers, sarvam, reply):
    calls, replies = sarvam
    if reply:
        replies["speech-to-text"] = reply
    body = speak_to_app(client, citizen_headers, language="mr", audio_seconds=5)
    assert len(calls) == 1
    # No Gemini key in tests, so the citizen is asked to say it again.
    assert "पुन्हा" in body["follow_up_question"]


def test_gemini_hears_the_recording_when_sarvam_fails(client, citizen_headers, sarvam, monkeypatch):
    from app.services.gemini_service import GeminiService

    seen: list[str | None] = []
    original = GeminiService.analyze_intake
    monkeypatch.setattr(
        GeminiService, "analyze_intake", lambda self, **kw: seen.append(kw["audio_base64"]) or original(self, **kw)
    )
    speak_to_app(client, citizen_headers, audio_seconds=5)
    assert seen == [AUDIO]


def test_names_and_numbers_in_speech_are_removed(settings, sarvam):
    sarvam[1]["speech-to-text"] = (200, {"transcript": "Call me on 9876543210", "language_code": "en-IN"})
    heard = sarvam_service.transcribe(settings, b"\x00" * 4000, "audio/mp4", "en", seconds=5)
    assert heard and "9876543210" not in heard.text


def test_bad_audio_does_not_pause_the_service(settings, sarvam):
    calls, replies = sarvam
    replies["speech-to-text"] = (400, {})
    for _ in range(5):
        assert sarvam_service.transcribe(settings, b"\x00" * 4000, "audio/mp4", "en", seconds=5) is None
    assert len(calls) == 5


@pytest.mark.parametrize("language,code", [("mr", "mr-IN"), ("hi", "hi-IN"), ("en", "en-IN")])
def test_text_is_spoken_in_three_languages(client, citizen_headers, sarvam, language, code):
    calls, replies = sarvam
    replies["text-to-speech/stream"] = (200, MP3)
    text = "Status is known." if language == "en" else "नमस्कार"
    res = client.post("/api/tts", headers=citizen_headers, json={"text": text, "language": language})
    assert res.status_code == 200 and res.content == MP3
    assert res.headers["X-TTS-Provider"] == "sarvam" and res.headers["content-type"] == "audio/mpeg"
    assert calls[0][1]["json"]["language_code"] == code
    # Without a voice, Sarvam uses a Hindi-English advertising voice for every language.
    assert f"_{language}_" in calls[0][1]["json"]["speaker"]


@pytest.mark.parametrize("reply", [(402, {}), (429, {}), (200, b""), (200, b"not audio"), None])
def test_the_phone_speaks_when_sarvam_cannot(client, citizen_headers, sarvam, reply):
    if reply:
        sarvam[1]["text-to-speech/stream"] = reply
    res = client.post("/api/tts", headers=citizen_headers, json={"text": "नमस्कार", "language": "mr"})
    assert res.status_code == 503
    assert res.json()["detail"] == {"code": "SPEECH_UNAVAILABLE", "text": "नमस्कार", "language": "mr"}


def test_marathi_is_never_read_by_a_voice_that_does_not_know_it(settings, monkeypatch):
    speech = TTSService(settings)
    monkeypatch.setattr(speech, "_client", object())  # ElevenLabs is set up, but does not list Marathi.
    with pytest.raises(SpeechUnavailable):
        speech.synthesize(text="नमस्कार", language="mr")
    assert ai_client.provider_health().get("elevenlabs") is None


def test_nothing_is_sent_without_a_key(settings, monkeypatch):
    monkeypatch.setattr(sarvam_service, "_client", lambda: pytest.fail("no key, no call"))
    assert sarvam_service.transcribe(settings, b"\x00" * 4000, "audio/mp4", "mr", seconds=5) is None
    assert sarvam_service.speak(settings, "नमस्कार", "mr") is None
