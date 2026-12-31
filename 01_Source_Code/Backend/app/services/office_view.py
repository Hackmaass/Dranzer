"""What the office sees on top of a saved case: the simple explanation, the field worker and the linked reports."""

from __future__ import annotations

from typing import Any

from app.db import DatabaseRepository
from app.services import case_brief
from app.services.field_work import add_field_workers
from app.services.roles import Scope


def for_office(repo: DatabaseRepository, cases: list[dict[str, Any]], scope: Scope) -> list[dict[str, Any]]:
    """For the list and for one case. Counts only the reports that this officer may see."""
    kinds = {c["category_id"]: c for c in repo.get_categories()} if cases else {}
    groups = {}
    if any(case.get("duplicate_group_id") for case in cases):
        groups = {str(group["group_id"]): len(group["tickets"]) for group in repo.list_duplicate_groups(scope)}
    for case in cases:
        notes = case.get("case_notes") or {}
        case["case_notes"] = {**notes, "brief": case_brief.of(case, kinds.get(case["category_id"]))}
        case["linked_reports"] = max(0, groups.get(str(case.get("duplicate_group_id")), 0) - 1)
    return add_field_workers(repo, cases)
