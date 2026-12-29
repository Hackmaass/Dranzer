"""Reference data endpoints for categories, departments, and historical grievances."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.db import DatabaseRepository, get_repo
from app.extensions import policy_link
from app.services.reference_cache import directory_rows
from app.schemas import CategoryOut, DepartmentOut, HistoricalGrievanceOut
from app.security import AuthenticatedUser, require_officer
from app.services.district import DISTRICT, District

router = APIRouter(prefix="/api", tags=["reference"])


@router.get("/district")
def get_district() -> District:
    """Names, talukas and coordinates for the app and the dashboard."""
    return DISTRICT


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(repo: DatabaseRepository = Depends(get_repo)) -> list[dict]:
    """Return the categories in the active policy."""
    if repo.settings.redis_rest_url and policy_link.active(repo):
        return repo.get_categories()
    return directory_rows(repo.settings, "categories", repo.get_categories)


@router.get("/departments", response_model=list[DepartmentOut])
def list_departments(repo: DatabaseRepository = Depends(get_repo)) -> list[dict]:
    """Return the active synthetic departments and mock webhook mappings."""
    if repo.settings.redis_rest_url and policy_link.active(repo):
        return repo.get_departments()
    return directory_rows(repo.settings, "departments", repo.get_departments)


@router.get("/grievances/history", response_model=list[HistoricalGrievanceOut])
def list_historical_grievances(
    category_id: str | None = Query(default=None),
    taluka: str | None = Query(default=None),
    status: str | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=800),
    offset: int = Query(default=0, ge=0),
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> list[dict]:
    """Query the 800 seeded historical grievance records (officer access)."""
    return repo.list_historical_grievances(
        category_id=category_id,
        taluka=taluka,
        status=status,
        q=q,
        limit=limit,
        offset=offset,
        scope=officer.scope,
    )
