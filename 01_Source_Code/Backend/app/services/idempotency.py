"""A retried submit on a weak network returns the first ticket instead of making a second."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable
import threading
import time


class IdempotencyStore:
    # ponytail: in memory, which matches the enforced single worker; move to Redis with more workers.
    def __init__(self, ttl_seconds: int = 86400, max_keys: int = 10000) -> None:
        self._ttl = ttl_seconds
        self._max = max_keys
        self._guard = threading.Lock()
        self._entries: OrderedDict[tuple[str, str], tuple[float, threading.Lock, list[str]]] = OrderedDict()

    def run(self, owner: str, key: str, create: Callable[[], str]) -> tuple[str, bool]:
        """Return (value, created). A second caller with the same key waits for the first."""
        now = time.monotonic()
        with self._guard:
            while self._entries and (
                len(self._entries) >= self._max or next(iter(self._entries.values()))[0] < now - self._ttl
            ):
                self._entries.popitem(last=False)
            _, lock, result = self._entries.setdefault((owner, key), (now, threading.Lock(), []))
        with lock:
            if result:
                return result[0], False
            # If this raises, nothing is stored and the citizen can try again.
            value = create()
            result.append(value)
            return value, True
