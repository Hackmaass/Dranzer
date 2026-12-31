"""How far a case is, in the five words that the citizen reads in the chat and on WhatsApp, and hears in a call."""

from __future__ import annotations

from datetime import datetime
from typing import Any

FIXED_STATUSES = frozenset({"Resolved", "Auto-Resolved"})
_STAGES = {
    "Closed": "closed", "Resolved": "fixed", "Auto-Resolved": "fixed", "Disputed": "reopened", "In Progress": "working",
}


def stage_of(case: dict[str, Any]) -> str:
    """received, working, fixed, closed or reopened."""
    return _STAGES.get(case["status"], "received")


def due_of(case: dict[str, Any]) -> datetime:
    return case["due_at"] if isinstance(case["due_at"], datetime) else datetime.fromisoformat(case["due_at"])


def is_late(case: dict[str, Any], now: datetime) -> bool:
    """``now`` comes from ``clock.now(repo)``, so every role sees the same. From the exact due time on, as in ``sla_service``."""
    return stage_of(case) not in ("fixed", "closed") and due_of(case) <= now
