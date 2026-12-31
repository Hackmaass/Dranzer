"""Request ID, one JSON log line, and p50/p95/p99 latency per route."""

from __future__ import annotations

from collections import defaultdict, deque
import json
import logging
import re
import threading
import time
from typing import Any
import uuid

logger = logging.getLogger("takrarsathi.request")
_SAFE_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")


class RequestMetrics:
    """Keeps the last 500 timings per route in memory. Route templates only, so no case IDs."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._timings: dict[str, deque[float]] = defaultdict(lambda: deque(maxlen=500))
        self._errors: dict[str, int] = defaultdict(int)

    def record(self, route: str, milliseconds: float, status_code: int) -> None:
        with self._lock:
            self._timings[route].append(milliseconds)
            if status_code >= 500:
                self._errors[route] += 1

    def snapshot(self) -> list[dict[str, Any]]:
        with self._lock:
            copy = {route: sorted(values) for route, values in self._timings.items()}
            errors = dict(self._errors)

        def at(values: list[float], share: float) -> float:
            return round(values[min(len(values) - 1, int(len(values) * share))], 1)

        return sorted(
            (
                {
                    "route": route,
                    "samples": len(v),
                    "p50_ms": at(v, 0.50),
                    "p95_ms": at(v, 0.95),
                    "p99_ms": at(v, 0.99),
                    "server_errors": errors.get(route, 0),
                }
                for route, v in copy.items()
            ),
            key=lambda row: -row["p95_ms"],
        )


class RequestLogMiddleware:
    """Plain ASGI, so live event streams are not buffered."""

    def __init__(self, app: Any, metrics: RequestMetrics) -> None:
        self.app = app
        self.metrics = metrics

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        supplied = dict(scope["headers"]).get(b"x-request-id", b"").decode("latin-1")
        request_id = supplied if _SAFE_ID.match(supplied) else uuid.uuid4().hex
        started = time.perf_counter()
        status_code = 500
        streaming = False

        async def send_with_id(message: dict[str, Any]) -> None:
            nonlocal status_code, streaming
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = list(message.get("headers", []))
                streaming = any(
                    k == b"content-type" and v.startswith(b"text/event-stream") for k, v in headers
                )
                message = {**message, "headers": [*headers, (b"x-request-id", request_id.encode())]}
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            elapsed = (time.perf_counter() - started) * 1000
            route = getattr(scope.get("route"), "path", None) or "unmatched"
            if not streaming:
                self.metrics.record(f"{scope['method']} {route}", elapsed, status_code)
            logger.info(
                json.dumps(
                    {
                        "request_id": request_id,
                        "method": scope["method"],
                        "route": route,
                        "status": status_code,
                        "duration_ms": round(elapsed, 1),
                    }
                )
            )
