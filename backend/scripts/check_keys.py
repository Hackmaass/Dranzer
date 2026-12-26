"""Say which provider keys in .env work. Never prints a key or a provider's error text."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
import sys

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings, is_placeholder_secret  # noqa: E402


def main() -> int:
    cfg = get_settings()
    gemini = "https://generativelanguage.googleapis.com/v1beta/models"
    google = {"x-goog-api-key": cfg.gemini_api_key.strip()}
    part = {"parts": [{"text": "Reply with OK"}]}
    checks: list[tuple[str, str, Callable[[], httpx.Response]]] = [
        (
            f"Gemini ({cfg.gemini_model})",
            cfg.gemini_api_key,
            lambda: httpx.post(
                f"{gemini}/{cfg.gemini_model}:generateContent", headers=google, json={"contents": [part]}, timeout=20
            ),
        ),
        (
            f"Gemini similar-report search ({cfg.gemini_embedding_model})",
            cfg.gemini_api_key,
            lambda: httpx.post(
                f"{gemini}/{cfg.gemini_embedding_model}:embedContent", headers=google, json={"content": part}, timeout=20
            ),
        ),
        (
            "Sarvam speech",
            cfg.sarvam_api_key,
            lambda: httpx.post(
                "https://api.sarvam.ai/text-to-speech",
                headers={"api-subscription-key": cfg.sarvam_api_key.strip()},
                json={"text": "नमस्कार", "language_code": "mr-IN", "model": "bulbul:v4-flash"},
                timeout=20,
            ),
        ),
        (
            "ElevenLabs speech",
            cfg.elevenlabs_api_key,
            lambda: httpx.post(
                f"https://api.elevenlabs.io/v1/text-to-speech/{cfg.elevenlabs_voice_id}",
                headers={"xi-api-key": cfg.elevenlabs_api_key.strip()},
                json={"text": "OK", "model_id": cfg.elevenlabs_model_id},
                timeout=20,
            ),
        ),
        (
            "Langfuse traces",
            cfg.langfuse_public_key and cfg.langfuse_secret_key,
            lambda: httpx.get(
                f"{cfg.langfuse_host.rstrip('/')}/api/public/projects",
                auth=(cfg.langfuse_public_key.strip(), cfg.langfuse_secret_key.strip()),
                timeout=20,
            ),
        ),
    ]
    failed = False
    for name, key, call in checks:
        if not (key or "").strip() or is_placeholder_secret(key):
            print(f"{name}: not set")
            continue
        try:
            code = call().status_code
        except Exception as exc:  # The message could contain request details, so only the type is shown.
            print(f"{name}: could not connect ({type(exc).__name__})")
            failed = True
            continue
        print(f"{name}: {'works' if code == 200 else f'refused (HTTP {code})'}")
        failed = failed or code != 200
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
