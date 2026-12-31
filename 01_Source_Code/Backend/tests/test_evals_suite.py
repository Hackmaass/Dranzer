"""Automated evaluation gate, voice/MIME normalization, and localized TTS tests."""

from __future__ import annotations

from app.config import Settings
from app.db import DatabaseRepository
from app.services.gemini_service import GeminiService
from app.services.media_service import decode_audio_payload, normalize_audio_mime
from app.services.tts_service import localize_tts_text
from evals.eval_suite import run_all_evals


def test_normalize_audio_mime_and_decode_strip_codec_parameters() -> None:
    assert normalize_audio_mime("audio/webm;codecs=opus") == "audio/webm"
    assert normalize_audio_mime("audio/mp4; codecs=mp4a.40.2") == "audio/mp4"
    assert normalize_audio_mime("audio/m4a") == "audio/mp4"
    assert normalize_audio_mime("audio/mp3") == "audio/mpeg"
    assert normalize_audio_mime(None) == "audio/mp4"

    decoded = decode_audio_payload("data:audio/webm;codecs=opus;base64,ZmFrZWF1ZGlv", "audio/webm;codecs=opus")
    assert decoded == (b"fakeaudio", "audio/webm")


def test_empty_audio_fallback_never_defaults_to_c001_potholes(
    settings: Settings,
    repo: DatabaseRepository,
) -> None:
    gemini = GeminiService(settings)
    draft = gemini.analyze_intake(
        complaint_text="",
        categories=repo.get_categories(),
        taluka="Nanded",
        locality="Vazirabad",
        language="mr",
        audio_base64="ZmFrZS1hdWRpby1jbGlwLWJ5dGVz",
        audio_mime_type="audio/webm;codecs=opus",
    )
    assert draft["suggested_category_id"] != "C001"
    assert float(draft["confidence_score"]) < settings.auto_resolve_confidence_threshold
    assert draft["missing_details"]


def test_localize_tts_text_translates_templates_and_scrubs_pii() -> None:
    mr = localize_tts_text("Ticket GRV-2026-00010 submitted. Current status is Submitted.", language="mr")
    hi = localize_tts_text("Ticket GRV-2026-00010 submitted. Current status is Submitted.", language="hi")
    assert "GRV-2026-00010" in mr and any("\u0900" <= c <= "\u097f" for c in mr)
    assert "GRV-2026-00010" in hi and any("\u0900" <= c <= "\u097f" for c in hi)

    safe_mr = localize_tts_text("Call +919876543210 regarding issue.", language="mr")
    assert "+919876543210" not in safe_mr


def test_offline_eval_suite_all_safety_and_baseline_gates_pass() -> None:
    report = run_all_evals(live_gemini=False)
    assert report["all_gates_passed"] is True, report["gates"]
    assert report["classification_and_safety"]["sensitive_false_auto_close"] == 0
    assert report["audio_and_tts"]["c001_silent_fallback_bugs"] == 0
