"""Graceful Modal GPU inference client with strict timeout & circuit breaker.

Ensures slow Modal GPU cold starts or outages never block citizen grievance intake:
calls fail fast at ``modal_timeout_seconds`` and trip a thread-safe circuit breaker
that automatically delegates back to Gemini/Pillow until Modal recovers.
"""

from __future__ import annotations

from dataclasses import dataclass
import threading
import time
from typing import Any, Callable, TypeVar

import httpx

from app.config import Settings

T = TypeVar("T")


@dataclass(frozen=True)
class ModalCallResult:
    """Envelope describing whether Modal GPU or local fallback answered."""

    data: Any
    provider: str
    fallback_used: bool
    circuit_state: str
    reason: str | None = None


class ModalCircuitBreaker:
    """Thread-safe three-state circuit breaker (CLOSED -> OPEN -> HALF_OPEN)."""

    def __init__(self, failure_threshold: int = 3, recovery_seconds: int = 60) -> None:
        self.failure_threshold = max(1, int(failure_threshold))
        self.recovery_seconds = max(1, int(recovery_seconds))
        self._lock = threading.Lock()
        self._state = "CLOSED"
        self._failures = 0
        self._opened_until = 0.0
        self._half_open_probe_inflight = False

    def allow_request(self) -> tuple[bool, str]:
        now = time.monotonic()
        with self._lock:
            if self._state == "CLOSED":
                return True, "CLOSED"
            if self._state == "OPEN":
                if now >= self._opened_until:
                    self._state = "HALF_OPEN"
                    self._half_open_probe_inflight = True
                    return True, "HALF_OPEN"
                return False, "OPEN"
            # HALF_OPEN: allow a single probe request while fast-failing concurrent calls
            if not self._half_open_probe_inflight:
                self._half_open_probe_inflight = True
                return True, "HALF_OPEN"
            return False, "HALF_OPEN"

    def record_success(self) -> str:
        with self._lock:
            self._state = "CLOSED"
            self._failures = 0
            self._opened_until = 0.0
            self._half_open_probe_inflight = False
            return self._state

    def record_failure(self) -> str:
        now = time.monotonic()
        with self._lock:
            self._half_open_probe_inflight = False
            if self._state == "HALF_OPEN":
                self._state = "OPEN"
                self._opened_until = now + self.recovery_seconds
                return self._state
            self._failures += 1
            if self._failures >= self.failure_threshold:
                self._state = "OPEN"
                self._opened_until = now + self.recovery_seconds
            return self._state

    def snapshot(self) -> dict[str, Any]:
        now = time.monotonic()
        with self._lock:
            retry_after = max(0, int(self._opened_until - now)) if self._state == "OPEN" else 0
            return {
                "state": self._state,
                "failures": self._failures,
                "retry_after_seconds": retry_after,
            }


class ModalInferenceClient:
    """HTTP client calling Modal GPU workers with automatic circuit-breaker fallback."""

    def __init__(
        self,
        settings: Settings,
        breaker: ModalCircuitBreaker | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.settings = settings
        self.breaker = breaker or ModalCircuitBreaker(
            failure_threshold=settings.modal_cb_failure_threshold,
            recovery_seconds=settings.modal_cb_recovery_seconds,
        )
        self._transport = transport

    def invoke_with_fallback(
        self,
        route: str,
        payload: dict[str, Any],
        fallback_fn: Callable[[], T],
    ) -> ModalCallResult:
        if not self.settings.has_modal:
            return ModalCallResult(
                data=fallback_fn(),
                provider="fallback",
                fallback_used=True,
                circuit_state=self.breaker.snapshot()["state"],
                reason="modal_not_configured",
            )

        allowed, state = self.breaker.allow_request()
        if not allowed:
            return ModalCallResult(
                data=fallback_fn(),
                provider="fallback",
                fallback_used=True,
                circuit_state=state,
                reason="circuit_open",
            )

        base = self.settings.modal_ml_endpoint.rstrip("/")
        clean_route = route.lstrip("/")
        url = f"{base}/{clean_route}" if clean_route else base
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self.settings.modal_api_token.strip():
            headers["Authorization"] = f"Bearer {self.settings.modal_api_token.strip()}"

        try:
            with httpx.Client(
                timeout=max(0.5, float(self.settings.modal_timeout_seconds)),
                transport=self._transport,
            ) as client:
                resp = client.post(url, json=payload, headers=headers)
                resp.raise_for_status()
                body = resp.json()
            new_state = self.breaker.record_success()
            return ModalCallResult(
                data=body,
                provider="modal",
                fallback_used=False,
                circuit_state=new_state,
            )
        except Exception as exc:
            new_state = self.breaker.record_failure()
            return ModalCallResult(
                data=fallback_fn(),
                provider="fallback",
                fallback_used=True,
                circuit_state=new_state,
                reason=type(exc).__name__,
            )
