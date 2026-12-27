"""The five kinds of officer: what each one sees, and what each one may do.

``Scope`` is the one rule for "may this officer see this case?". It is written twice, once for a case in memory and once
for the database. ``tests/test_officer_roles.py`` checks that both always agree.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.services.holds import INTEGRITY_HOLD, SAFETY_HOLD, is_private, waits_for_supervisor

FIELD_WORKER = "field_worker"

# start: begin or escalate the work. order: a work order to a department. field: give the work to a field worker.
_FOLLOW_UP = frozenset({"start", "order", "contact", "field"})
_DESK = _FOLLOW_UP | {"sort", "move", "resolve", "groups"}
_DISTRICT = _DESK | {"supervise"}


@dataclass(frozen=True)
class Role:
    title: str
    may: frozenset[str]
    limited_to: str = ""  # What an account of this role must have, because it limits what the person sees.


ROLES = {
    "district_head": Role("District head", _DISTRICT | {"accounts"}),
    "grievance_officer": Role("Grievance officer", _DISTRICT),
    "tahsildar": Role("Tahsildar", _FOLLOW_UP, "taluka"),
    "department_officer": Role("Department officer", _DESK, "department_id"),
    FIELD_WORKER: Role("Field worker", frozenset(), "department_id"),
}


@dataclass(frozen=True)
class Scope:
    """The part of the district that one officer sees. Nothing filled in means all of it."""

    department_id: str | None = None
    taluka: str | None = None
    officer_id: str | None = None  # Only the cases given to this person.

    @property
    def everything(self) -> bool:
        return not (self.department_id or self.taluka or self.officer_id)

    @property
    def values(self) -> dict[str, str | None]:
        """Goes with ``sql`` and ``records_sql``."""
        return {"in_department": self.department_id, "in_taluka": self.taluka, "of_officer": self.officer_id}

    def allows(self, case: dict[str, Any]) -> bool:
        return self.everything or (
            not waits_for_supervisor(case)
            and self.department_id in (None, case.get("department_id"))
            and (not self.taluka or case.get("broad_location_taluka") == self.taluka and not is_private(case))
            and (not self.officer_id or str(case.get("assigned_officer_id")) == self.officer_id)
        )

    @property
    def sql(self) -> str:
        """The same rule for the table ``grievances``."""
        rules = []
        if not self.everything:
            rules.append(f"policy_gate_reason NOT LIKE '%%{INTEGRITY_HOLD}%%'")
        if self.department_id:
            rules.append("department_id = %(in_department)s")
        if self.taluka:
            rules.append(
                "broad_location_taluka = %(in_taluka)s AND NOT sensitive "
                f"AND policy_gate_reason NOT LIKE '%%{SAFETY_HOLD}%%'"
            )
        if self.officer_id:
            rules.append("assigned_officer_id = %(of_officer)s::uuid")
        return " AND ".join(rules) or "TRUE"

    def allows_record(self, record: dict[str, Any]) -> bool:
        """One of the old records. A field worker has no use for them."""
        return self.everything or (
            not self.officer_id
            and self.department_id in (None, record.get("department_id"))
            and (
                not self.taluka
                or record.get("broad_location_taluka") == self.taluka
                and not (record.get("sensitive") or record.get("identity_hiding"))
            )
        )

    @property
    def records_sql(self) -> str:
        """The same rule for the table ``historical_grievances``."""
        rules = ["FALSE"] if self.officer_id else []
        if self.department_id:
            rules.append("department_id = %(in_department)s")
        if self.taluka:
            rules.append("broad_location_taluka = %(in_taluka)s AND NOT sensitive AND NOT identity_hiding")
        return " AND ".join(rules) or "TRUE"


EVERYTHING = Scope()


def scope_of(role: str, *, officer_id: str, department_id: str | None, taluka: str | None) -> Scope:
    if role == FIELD_WORKER:
        return Scope(officer_id=officer_id)
    limit = ROLES[role].limited_to
    return Scope(**{limit: {"department_id": department_id, "taluka": taluka}[limit]}) if limit else EVERYTHING
