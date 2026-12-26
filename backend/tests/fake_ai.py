"""A stand-in for Gemini. Tests see every prompt and choose every answer; nothing leaves the computer."""

from __future__ import annotations

from collections.abc import Callable
import json
from types import SimpleNamespace
from typing import Any

from app.services import command_assistant, embedding_service, gemini_service
from app.services.ai_client import reset_providers


def reading(**changes: Any) -> str:
    """What Gemini returns for an ordinary pothole complaint."""
    return json.dumps(
        {
            "detected_language": "en",
            "transcript_text": "Large pothole on main road",
            "english_complaint_text": "Large pothole on main road",
            "suggested_category_id": "C001",
            "urgency": "MEDIUM",
            "sentiment": "Concerned",
            "confidence_score": 0.95,
            "missing_details": [],
            "ai_summary": "Pothole on the main road.",
            "ai_image_assessment": None,
            **changes,
        }
    )


def use_fake_gemini(
    monkeypatch: Any,
    settings: Any,
    answer: Callable[[dict[str, Any]], str] = lambda _call: reading(),
    vector: Callable[[dict[str, Any]], list[float]] = lambda _call: [0.1] * 768,
) -> list[str]:
    """Switch the fake on. Returns the list that collects every prompt."""
    prompts: list[str] = []

    def generate(**call: Any) -> Any:
        prompts.append(str(call["contents"]))
        return SimpleNamespace(text=answer(call))

    def embed(**call: Any) -> Any:
        return SimpleNamespace(embeddings=[SimpleNamespace(values=vector(call))])

    fake = SimpleNamespace(models=SimpleNamespace(generate_content=generate, embed_content=embed))
    monkeypatch.setattr(settings, "gemini_api_key", "fake-key-for-tests")
    monkeypatch.setattr(gemini_service, "gemini_client", lambda _settings: fake)
    monkeypatch.setattr(embedding_service, "gemini_client", lambda _settings: fake)
    monkeypatch.setattr(command_assistant, "GeminiClient", lambda _settings: fake)
    reset_providers()
    return prompts
