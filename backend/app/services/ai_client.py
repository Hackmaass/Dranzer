"""One guarded way to reach outside AI providers: every call has a time limit and a circuit breaker."""

from __future__ import annotations

from collections.abc import Callable
import threading
from typing import Any, TypeVar

from google import genai
from google.genai import types

from app.config import Settings
from app.services.modal_client import ModalCircuitBreaker

T = TypeVar("T")

_lock = threading.Lock()
_breakers: dict[str, ModalCircuitBreaker] = {}


class ProviderUnavailable(RuntimeError):
    """The provider failed repeatedly, so calls are skipped until it recovers."""


def guarded(provider: str, call: Callable[[], T]) -> T:
    """Run ``call`` unless ``provider`` has just failed three times in a row."""
    with _lock:
        breaker = _breakers.setdefault(provider, ModalCircuitBreaker(3, 30))
    allowed, _ = breaker.allow_request()
    if not allowed:
        raise ProviderUnavailable(f"{provider} is paused after repeated failures")
    try:
        result = call()
    except Exception:
        breaker.record_failure()
        raise
    breaker.record_success()
    return result


def provider_health() -> dict[str, Any]:
    with _lock:
        return {name: breaker.snapshot()["state"] for name, breaker in _breakers.items()}


def reset_providers() -> None:
    with _lock:
        _breakers.clear()


class _GuardedModels:
    def __init__(self, models: Any) -> None:
        self._models = models

    def generate_content(self, **kwargs: Any) -> Any:
        return guarded("gemini", lambda: self._models.generate_content(**kwargs))

    def embed_content(self, **kwargs: Any) -> Any:
        return guarded("gemini-embedding", lambda: self._models.embed_content(**kwargs))


class GeminiClient:
    """The parts of ``genai.Client`` we use, with a time limit and breaker."""

    def __init__(self, settings: Settings) -> None:
        # The google client closes its connection when collected, so hold a reference.
        self._client = genai.Client(
            api_key=settings.gemini_api_key,
            http_options=types.HttpOptions(timeout=int(settings.gemini_timeout_seconds * 1000)),
        )
        self.models = _GuardedModels(self._client.models)


def gemini_client(settings: Settings) -> GeminiClient | None:
    return GeminiClient(settings) if settings.has_gemini else None
