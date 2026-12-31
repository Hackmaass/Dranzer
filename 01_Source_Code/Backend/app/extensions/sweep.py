"""One check of everything that has a time: the deadlines, the Case Officer and the extensions."""

from __future__ import annotations

from typing import Any

from app.agents import case_officer
from app.config import Settings
from app.db import DatabaseRepository
from app.extensions import clock, hooks
from app.services.sla_service import sweep_open_grievances


def run_checks(repo: DatabaseRepository, cfg: Settings) -> dict[str, Any]:
    now = clock.now(repo)
    result = sweep_open_grievances(repo, now=now)
    case_officer.after_sweep(repo, cfg, result["escalated_ids"])
    hooks.fire("sweep", repo, cfg, now)
    return result
