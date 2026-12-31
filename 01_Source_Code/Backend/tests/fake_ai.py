"""Stand-ins for Gemini and Sarvam. Tests see every request and choose every answer; nothing leaves the computer."""

from __future__ import annotations

from collections.abc import Callable
import json
from types import SimpleNamespace
from typing import Any

import httpx

from app.services import ai_client, command_assistant, embedding_service, gemini_service, sarvam_service, scheme_helper, tts_service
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


def _refuse(*_args: Any, **_kwargs: Any) -> Any:
    raise AssertionError("A test tried to call the real Gemini")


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
    monkeypatch.setattr(tts_service, "gemini_client", lambda _settings: fake)
    monkeypatch.setattr(scheme_helper, "gemini_client", lambda _settings: fake)
    # Anything that still builds its own client fails here instead of calling Google.
    monkeypatch.setattr(ai_client.genai, "Client", _refuse)
    reset_providers()
    return prompts


def prism(choice: str = "none", sure: float = 0.95, **by_name: Any) -> Callable[[dict[str, Any]], dict[str, Any]]:
    """Answers of Sarvam Prism: one type, and the named questions with a high answer. Everything else is "no".

    A name with a word, for example ``intent="yes"``, is the choice for the question of that name.
    """

    def reply(body: dict[str, Any]) -> dict[str, Any]:
        answers: dict[str, Any] = {}
        for name, question in body["questions"].items():
            if question["type"] == "choice":
                picked = by_name.get(name, choice)
                answers[name] = {"type": "choice", "choice": picked, "confidence": sure, "probabilities": {picked: sure}}
            else:
                answers[name] = {"type": "noul", "noul": by_name.get(name, 0.03)}
        return {"answers": answers}

    return reply


def brain(**sentences: dict[str, Any]) -> Callable[[dict[str, Any]], dict[str, Any]]:
    """Prism that knows a few sentences. Each value holds ``words`` (a part of the message) and its answers."""

    def reply(body: dict[str, Any]) -> dict[str, Any]:
        said = body["state"].rsplit("The person answered:", 1)[-1]
        for known in sentences.values():
            if known["words"] in said:
                answers = {k: v for k, v in known.items() if k not in {"words", "type"}}
                return prism(known.get("type", "none"), **answers)(body)
        return prism(intent="answer")(body)

    return reply


def wrote(**lines: str) -> dict[str, Any]:
    """What a chat model of Sarvam returns: one labelled line for each thing we asked."""
    parts = {"what": "-", "place": "-", "since": "-", "say": "-", "ask": "-", **lines}
    text = "\n".join(f"{name.upper()}: {value}" for name, value in parts.items())
    return {"choices": [{"message": {"role": "assistant", "content": text}}]}


def asks(question: str, *picks: str, missing: str = "how far it reaches", answered: str = "-") -> str:
    """What a model returns when it may choose a question of its own."""
    return f"TOLD: a problem\nMISSING: {missing}\nASK: {question}\nPICK: {' | '.join(picks) or '-'}\nANSWERED: {answered}"


def use_fake_sarvam(monkeypatch: Any, settings: Any, **replies: Any) -> list[tuple[str, dict[str, Any]]]:
    """Switch the fake on. Returns the list that collects every request as (address, content).

    ``decide``, ``write``, ``listen`` and ``speak`` are each a function of the request, a ready answer, a status
    number, or an exception to raise. An address without a reply behaves like a service that cannot be reached.
    """
    names = {
        "v2/systemone": "decide",
        "v1/chat/completions": "write",
        "speech-to-text": "listen",
        "text-to-speech/stream": "speak",
    }
    calls: list[tuple[str, dict[str, Any]]] = []

    def post(url: str, **request: Any) -> httpx.Response:
        path = url.removeprefix("https://api.sarvam.ai/")
        calls.append((path, request))
        reply = replies.get(names[path], httpx.ConnectTimeout("no answer"))
        if callable(reply):
            reply = reply(request.get("json") or request.get("data"))
        if isinstance(reply, Exception):
            raise reply
        request_sent = httpx.Request("POST", url)
        if isinstance(reply, bytes):
            return httpx.Response(200, content=reply, request=request_sent)
        status, body = (reply, {}) if isinstance(reply, int) else (200, reply)
        return httpx.Response(status, json=body, request=request_sent)

    monkeypatch.setattr(settings, "sarvam_api_key", "fake-key-for-tests")
    monkeypatch.setattr(sarvam_service, "_client", lambda: SimpleNamespace(post=post))
    reset_providers()
    return calls
