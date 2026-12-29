"""The rules of a case. The only place that will know about extension 1 (live policies) once it is merged."""

from __future__ import annotations

from typing import Any

from app.db import DatabaseRepository

SUPERVISOR_HOURS, SENIOR_HOURS = 24, 12


def rules_for(repo: DatabaseRepository, case: dict[str, Any]) -> dict[str, Any]:
    """evidence_mode: None means that no policy asks for a special proof. escalation_hours: supervisor, senior officer."""
    category = repo.get_category(case["category_id"]) or {}
    return {
        "department_id": case["department_id"],
        "sla_days": int(case.get("sla_days") or category.get("sla_days") or 7),
        "evidence_mode": None,
        "escalation_hours": (SUPERVISOR_HOURS, SENIOR_HOURS),
    }
