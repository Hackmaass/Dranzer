"""A complaint about bribery waits for the district supervisor, away from the department it accuses."""

from __future__ import annotations

from typing import Any

INTEGRITY_HOLD = "INTEGRITY_HOLD"


def waits_for_supervisor(case: dict[str, Any]) -> bool:
    return INTEGRITY_HOLD in str(case.get("policy_gate_reason") or "")


def visible_department(case: dict[str, Any]) -> str | None:
    """The desk that may see this case. None means only the district supervisor."""
    return None if waits_for_supervisor(case) else case.get("department_id")


def released_reason(case: dict[str, Any]) -> str:
    return (
        f"INTEGRITY_RELEASED ({case['category_id']}): The district supervisor read the bribery or corruption "
        "allegation and released the case."
    )
