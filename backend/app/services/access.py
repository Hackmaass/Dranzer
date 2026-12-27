"""Which cases an officer may open, and what the role may do with them.

Who the officer is comes from the open session only. Every officer route goes through one of these helpers, so a filter
or a missing button in the browser is never what protects a case.
"""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status

from app.db import DatabaseRepository
from app.security import AuthenticatedUser
from app.services.holds import is_private as is_private


def _refuse(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


def can_open(user: AuthenticatedUser, case: dict[str, Any]) -> bool:
    return user.role == "officer" and user.scope.allows(case)


def officer_case(repo: DatabaseRepository, grievance_id: str, officer: AuthenticatedUser) -> dict[str, Any]:
    """Load a case for an officer, or stop with 404 or 403."""
    case = repo.get_grievance(grievance_id)
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grievance not found")
    if not can_open(officer, case):
        raise _refuse("This case belongs to somebody else or waits for the supervisor.")
    return case


def require_may(officer: AuthenticatedUser, action: str) -> None:
    """``action`` is one of the words in ``roles.ROLES``."""
    if not officer.may(action):
        raise _refuse("Your login cannot do this.")


def require_supervisor(officer: AuthenticatedUser) -> None:
    if not officer.may("supervise"):
        raise _refuse("Only the district supervisor can do this.")


def require_mover(officer: AuthenticatedUser, case: dict[str, Any], department_id: str) -> None:
    """A private case is not handed around between desks, whichever button is used."""
    if is_private(case) and department_id != case["department_id"]:
        require_supervisor(officer)
