"""Which cases an officer may open. A department desk sees its own; the district supervisor sees all.

The department comes from the signed login only. Every officer route goes through one of these
helpers, so a filter in the browser is never what protects a case.
"""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status

from app.db import DatabaseRepository
from app.security import AuthenticatedUser
from app.services.holds import visible_department


def can_open(user: AuthenticatedUser, case: dict[str, Any]) -> bool:
    return user.role == "officer" and user.department_id in (None, visible_department(case))


def require_access(user: AuthenticatedUser, case: dict[str, Any]) -> None:
    if not can_open(user, case):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="This case belongs to another department or waits for the supervisor.",
        )


def officer_case(repo: DatabaseRepository, grievance_id: str, officer: AuthenticatedUser) -> dict[str, Any]:
    """Load a case for an officer, or stop with 404 or 403."""
    case = repo.get_grievance(grievance_id)
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grievance not found")
    require_access(officer, case)
    return case


def is_private(case: dict[str, Any]) -> bool:
    return bool(case["sensitive"] or "SAFETY_SCREEN_HOLD" in case["policy_gate_reason"])


def require_mover(officer: AuthenticatedUser, case: dict[str, Any], department_id: str) -> None:
    """A private case is not handed around between desks, whichever button is used."""
    if is_private(case) and department_id != case["department_id"]:
        require_supervisor(officer)


def require_supervisor(officer: AuthenticatedUser) -> None:
    if officer.role != "officer" or officer.department_id is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Only the district supervisor can do this."
        )
