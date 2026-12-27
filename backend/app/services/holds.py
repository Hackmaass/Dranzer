"""Which cases need extra care: private ones, and complaints about bribery that wait for the district supervisor."""

from __future__ import annotations

from typing import Any

INTEGRITY_HOLD = "INTEGRITY_HOLD"
SAFETY_HOLD = "SAFETY_SCREEN_HOLD"


def _reason(case: dict[str, Any]) -> str:
    return str(case.get("policy_gate_reason") or "")


def is_private(case: dict[str, Any]) -> bool:
    return bool(case.get("sensitive") or SAFETY_HOLD in _reason(case))


def waits_for_supervisor(case: dict[str, Any]) -> bool:
    """It accuses somebody of taking a bribe, so the accused department does not see it."""
    return INTEGRITY_HOLD in _reason(case)


def visible_department(case: dict[str, Any]) -> str | None:
    """The desk that may see this case. None means only the district supervisor."""
    return None if waits_for_supervisor(case) else case.get("department_id")


def released_reason(case: dict[str, Any]) -> str:
    return (
        f"INTEGRITY_RELEASED ({case['category_id']}): The district supervisor read the bribery or corruption "
        "allegation and released the case."
    )
