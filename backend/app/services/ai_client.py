"""One guarded way to reach outside AI providers: every call has a time limit and a circuit breaker."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from contextvars import ContextVar, copy_context
from functools import lru_cache
import threading
import time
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


# Google refuses a request that is given less time than this.
_SHORTEST_CALL_SECONDS = 10.0
_deadline: ContextVar[float | None] = ContextVar("ai_deadline", default=None)


@contextmanager
def time_budget(seconds: float) -> Iterator[None]:
    """One time limit for all AI calls inside, so that three slow calls do not add up."""
    token = _deadline.set(time.monotonic() + seconds)
    try:
        yield
    finally:
        _deadline.reset(token)


_helpers = ThreadPoolExecutor(max_workers=32, thread_name_prefix="ai")


def start(call: Callable[[], T]) -> Future[T]:
    """Run an AI call next to other work. It keeps the time limit of the request that started it."""
    return _helpers.submit(copy_context().run, call)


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
    _shared_client.cache_clear()


class _GuardedModels:
    def __init__(self, models: Any, timeout: float) -> None:
        self._models = models
        self._timeout = timeout

    def _within_budget(self, kwargs: dict[str, Any], empty: Callable[[], Any]) -> dict[str, Any]:
        deadline = _deadline.get()
        if deadline is None:
            return kwargs
        left = deadline - time.monotonic()
        if left < min(self._timeout, _SHORTEST_CALL_SECONDS):
            raise ProviderUnavailable("No time left for another AI call")
        limit = types.HttpOptions(timeout=int(min(self._timeout, left) * 1000))
        return {**kwargs, "config": (kwargs.get("config") or empty()).model_copy(update={"http_options": limit})}

    def generate_content(self, **kwargs: Any) -> Any:
        kwargs = self._within_budget(kwargs, types.GenerateContentConfig)
        return guarded("gemini", lambda: self._models.generate_content(**kwargs))

    def embed_content(self, **kwargs: Any) -> Any:
        kwargs = self._within_budget(kwargs, types.EmbedContentConfig)
        return guarded("gemini-embedding", lambda: self._models.embed_content(**kwargs))


class GeminiClient:
    """The parts of ``genai.Client`` we use, with a time limit and breaker."""

    def __init__(self, settings: Settings) -> None:
        # The google client closes its connection when collected, so hold a reference.
        self._client = genai.Client(
            api_key=settings.gemini_api_key,
            http_options=types.HttpOptions(timeout=int(settings.gemini_timeout_seconds * 1000)),
        )
        self.models = _GuardedModels(self._client.models, settings.gemini_timeout_seconds)


@lru_cache(maxsize=4)
def _shared_client(api_key: str, seconds: float) -> GeminiClient:
    return GeminiClient(Settings.model_construct(gemini_api_key=api_key, gemini_timeout_seconds=seconds))


def gemini_client(settings: Settings) -> GeminiClient | None:
    """One client for everybody: opening a new connection for each call can cost seconds."""
    return _shared_client(settings.gemini_api_key, settings.gemini_timeout_seconds) if settings.has_gemini else None
