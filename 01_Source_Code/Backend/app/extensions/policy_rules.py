"""Extension 1, the part without a database: read a policy snapshot, refuse a bad one, and say what it means for one case.

A snapshot is four CSV files that belong together. ``read`` gives either the whole snapshot or the list of its faults, never
a part of it. ``effective`` is the one place that joins the category master with the rules of a taluka.
"""

from __future__ import annotations

from collections.abc import Callable
import csv
from datetime import date, datetime, timedelta
import hashlib
import io
import json
from pathlib import Path
import re
from typing import Any

from app.services.district import DISTRICT

Snapshot = dict[str, Any]
Fault = dict[str, Any]

DEPARTMENTS, CATEGORIES, RULES, FIELDS = (
    "department_directory.csv", "grievance_category_master.csv", "local_rules.csv", "fields.csv",
)
FILES = (DEPARTMENTS, CATEGORIES, RULES, FIELDS)
ORIGINAL = "V1"  # The three files of the original data pack: no local rules and no extra questions.
DEFAULT_HOURS = (24, 12)
MOST_FAULTS = 25
MOST_BYTES = 2_000_000
VERSION = re.compile(r"V[0-9]{1,4}")

_ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,39}")
_WHOLE = re.compile(r"-?[0-9]{1,9}")
_TYPES = ("text", "integer", "boolean", "enum")
_MODES = ("before_after", "officer_note")
_PRIORITIES = ("LOW", "MEDIUM", "HIGH", "CRITICAL")
_MOST_DAYS = 3650
_COLUMNS = {
    DEPARTMENTS: (
        "department_id", "department_name", "service_scope", "jurisdiction_type", "jurisdiction_mapping",
        "contact_email_demo", "contact_channel", "mock_webhook_id", "is_real_contact", "notes",
    ),
    CATEGORIES: (
        "category_id", "category", "subcategory", "responsible_department_id", "responsible_department",
        "default_assignee", "sla_days", "sensitive", "identity_hiding", "default_priority", "auto_resolution_allowed",
        "policy_note", "required_fields",
    ),
    RULES: ("category_id", "taluka", "department_id", "sla_days", "require_review"),
    FIELDS: ("field_id", "prompt", "type", "constraint"),
}
# Column of the category master -> the version that brought it. From then on it must be there, and every row must fill it in.
_SINCE = {"evidence_mode": 3, "escalation_hours": 4}


class _Faults(list[Fault]):
    def add(self, file: str, row: int | None, reason: str, **about: Any) -> None:
        self.append({"file": file, "row": row, "reason": reason, **about})


def _named(value: Any) -> str:
    """A short ID may be shown. Anything else stays out of the message: a wrong file can hold words of a citizen."""
    return str(value) if _ID.fullmatch(str(value)) else "this value"


def _table(name: str, raw: bytes, version: str, faults: _Faults) -> list[tuple[int, dict[str, str]]]:
    """The rows by header name, each with its line in the file."""
    if len(raw) > MOST_BYTES:
        faults.add(name, None, "The file is too large for a policy file.")
        return []
    try:
        reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
        header = next(reader, [])
        later = [column for column, since in _SINCE.items() if name == CATEGORIES and int(version[1:]) >= since]
        must = [*_COLUMNS[name], *later]
        missing = [column for column in must if column not in header]
        if missing or len(set(header)) != len(header):
            faults.add(name, 1, f"Missing column: {', '.join(missing)}." if missing else "A column name is there twice.")
            return []
        rows = []
        for cells in reader:
            if not any(cell.strip() for cell in cells):
                continue
            if len(cells) != len(header):
                faults.add(name, reader.line_num, f"The row has {len(cells)} values instead of {len(header)}.")
                continue
            rows.append((reader.line_num, {column: cell.strip() for column, cell in zip(header, cells)}))
    except (UnicodeDecodeError, csv.Error):
        faults.add(name, None, "The file cannot be read as a CSV file in UTF-8.")
        return []
    if not rows:
        faults.add(name, None, "The file has no rows.")
    return rows


def _flag(file: str, line: int, row: dict[str, str], column: str, faults: _Faults) -> bool:
    if row[column] not in ("True", "False"):
        faults.add(file, line, f"{column} must be True or False.", column=column)
    return row[column] == "True"


def _days(file: str, line: int, row: dict[str, str], faults: _Faults) -> int:
    value = int(row["sla_days"]) if _WHOLE.fullmatch(row["sla_days"]) else None
    if value is None:
        faults.add(file, line, "sla_days must be a whole number.", column="sla_days")
    elif not 0 < value <= _MOST_DAYS:
        faults.add(file, line, "sla_days must be more than 0." if value <= 0 else "sla_days is far too long.", column="sla_days")
    return value or 0


def _once(file: str, line: int, key: Any, seen: dict[Any, int], says: str, faults: _Faults) -> bool:
    if key in seen:
        faults.add(file, line, f"{says} is there twice. The first one is in row {seen[key]}.")
        return False
    seen[key] = line
    return True


def _id_of(file: str, line: int, row: dict[str, str], column: str, faults: _Faults) -> str | None:
    if not _ID.fullmatch(row[column]):
        faults.add(file, line, f"{column} is empty or no valid ID.", column=column)
        return None
    return row[column]


def _range(constraint: str) -> tuple[int, int] | None:
    found = re.fullmatch(r"(-?[0-9]{1,9})\.\.(-?[0-9]{1,9})", constraint)
    low, high = (int(found[1]), int(found[2])) if found else (1, 0)
    return (low, high) if low <= high else None


def _read_fields(rows: list[tuple[int, dict[str, str]]], faults: _Faults) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    seen: dict[Any, int] = {}
    for line, row in rows:
        field = _id_of(FIELDS, line, row, "field_id", faults)
        if not field or not _once(FIELDS, line, field, seen, field, faults):
            continue
        kind, constraint = row["type"], row["constraint"]
        if kind not in _TYPES:
            faults.add(FIELDS, line, f"The type must be one of {', '.join(_TYPES)}.", column="type")
        elif kind == "integer" and not _range(constraint):
            faults.add(FIELDS, line, "An integer needs a range such as 1..500.", column="constraint")
        elif kind == "enum" and (len(choices := constraint.split("|")) < 2 or "" in choices or len(set(choices)) != len(choices)):
            faults.add(FIELDS, line, "An enum needs different choices with | between them.", column="constraint")
        if not row["prompt"]:
            faults.add(FIELDS, line, "The question is empty.", column="prompt")
        fields[field] = {"prompt": row["prompt"], "type": kind, "constraint": constraint}
    return fields


def _read_departments(rows: list[tuple[int, dict[str, str]]], faults: _Faults) -> dict[str, Any]:
    found: dict[str, Any] = {}
    seen: dict[Any, int] = {}
    for line, row in rows:
        key = _id_of(DEPARTMENTS, line, row, "department_id", faults)
        if not key or not _once(DEPARTMENTS, line, key, seen, key, faults):
            continue
        for column in ("department_name", "mock_webhook_id"):
            if not row[column]:
                faults.add(DEPARTMENTS, line, f"{column} is empty.", column=column)
        found[key] = {
            **{column: row[column] for column in _COLUMNS[DEPARTMENTS]},
            "is_real_contact": _flag(DEPARTMENTS, line, row, "is_real_contact", faults),
        }
    return found


def _read_categories(
    rows: list[tuple[int, dict[str, str]]], departments: dict[str, Any], fields: dict[str, Any],
    original: dict[str, Any], faults: _Faults,
) -> dict[str, Any]:
    found: dict[str, Any] = {}
    seen: dict[Any, int] = {}
    for line, row in rows:
        key = _id_of(CATEGORIES, line, row, "category_id", faults)
        if not key or not _once(CATEGORIES, line, key, seen, key, faults):
            continue
        fault = lambda reason, column: faults.add(CATEGORIES, line, f"{key}: {reason}", column=column)  # noqa: E731, B023
        for column in ("category", "subcategory", "responsible_department", "default_assignee"):
            if not row[column]:
                fault(f"{column} is empty.", column)
        if row["responsible_department_id"] not in departments:
            fault(f"Department {_named(row['responsible_department_id'])} is not in the department directory.", "responsible_department_id")
        days = _days(CATEGORIES, line, row, faults)
        flags = {name: _flag(CATEGORIES, line, row, name, faults) for name in ("sensitive", "identity_hiding", "auto_resolution_allowed")}
        if (flags["sensitive"] or flags["identity_hiding"]) and flags["auto_resolution_allowed"]:
            fault("A protected type may never be closed automatically.", "auto_resolution_allowed")
        before = original.get(key) or {}
        for name in ("sensitive", "identity_hiding"):
            if before.get(name) and not flags[name]:
                fault(f"The original protection {name} may not be removed.", name)
        if row["default_priority"] not in _PRIORITIES:
            fault(f"default_priority must be one of {', '.join(_PRIORITIES)}.", "default_priority")
        asks = row["required_fields"].split("|") if row["required_fields"] else []
        for field in asks:
            if field not in fields:
                fault(f"The question {_named(field)} is not in fields.csv.", "required_fields")
        if len(set(asks)) != len(asks):
            fault("The same question is asked twice.", "required_fields")
        mode, hours = row.get("evidence_mode"), None
        if mode is not None and mode not in _MODES:
            fault(f"evidence_mode must be one of {', '.join(_MODES)}.", "evidence_mode")
        if (written := row.get("escalation_hours")) is not None:
            parts = written.split("|")
            if len(parts) == 2 and all(_WHOLE.fullmatch(part) and 0 < int(part) <= 24 * _MOST_DAYS for part in parts):
                hours = [int(part) for part in parts]
            else:
                fault("escalation_hours needs two numbers above 0, such as 24|12.", "escalation_hours")
        found[key] = {
            **{column: row[column] for column in _COLUMNS[CATEGORIES]}, **flags,
            "sla_days": days, "required_fields": asks, "evidence_mode": mode, "escalation_hours": hours,
        }
    return found


def _read_rules(
    rows: list[tuple[int, dict[str, str]]], departments: dict[str, Any], categories: dict[str, Any], faults: _Faults
) -> dict[str, Any]:
    talukas = {taluka.name for taluka in DISTRICT.talukas}
    found: dict[str, Any] = {}
    seen: dict[Any, int] = {}
    for line, row in rows:
        kind, taluka = row["category_id"], row["taluka"]
        if kind not in categories:
            faults.add(RULES, line, f"Type {_named(kind)} is not in the category master.", column="category_id")
        if taluka not in talukas:
            faults.add(RULES, line, "This taluka is not in the district.", column="taluka")
            continue
        if row["department_id"] not in departments:
            faults.add(RULES, line, f"Department {_named(row['department_id'])} is not in the department directory.", column="department_id")
        if _once(RULES, line, (kind, taluka), seen, f"The rule for {_named(kind)} in {taluka}", faults):
            found[f"{kind}|{taluka}"] = {
                "department_id": row["department_id"], "sla_days": _days(RULES, line, row, faults),
                "require_review": _flag(RULES, line, row, "require_review", faults),
            }
    return found


def read(version: str, files: dict[str, bytes], original: Snapshot) -> tuple[Snapshot | None, list[Fault]]:
    """The whole snapshot, or every fault with its file, row and reason. A fault never repeats words of the file."""
    faults = _Faults()
    if not VERSION.fullmatch(version):
        faults.add("", None, "The version must look like V2.")
    for name in FILES:
        if name not in files:
            faults.add(name, None, "This file is missing. The four files belong together.")
    if faults:
        return None, faults
    tables = {name: _table(name, files[name], version, faults) for name in FILES}
    if faults:  # Every later message would only repeat that a file is broken.
        return None, faults[:MOST_FAULTS]
    departments = _read_departments(tables[DEPARTMENTS], faults)
    fields = _read_fields(tables[FIELDS], faults)
    categories = _read_categories(tables[CATEGORIES], departments, fields, original["categories"], faults)
    rules = _read_rules(tables[RULES], departments, categories, faults)
    # An update may add types and departments. The original ones stay, or a protected type could vanish without a word.
    for name, kept, found in ((DEPARTMENTS, original["departments"], departments), (CATEGORIES, original["categories"], categories)):
        if gone := sorted(set(kept) - set(found)):
            faults.add(name, None, f"Missing from the original list: {', '.join(gone)}.")
    if faults:
        return None, faults[:MOST_FAULTS]
    return sealed({"version": version, "departments": departments, "categories": categories, "rules": rules, "fields": fields}), []


def sealed(snapshot: Snapshot) -> Snapshot:
    """With the fingerprint of its content, so the same update is known again, however its rows are ordered."""
    words = json.dumps({**snapshot, "digest": None}, sort_keys=True, ensure_ascii=False)
    return {**snapshot, "digest": hashlib.sha256(words.encode()).hexdigest()}


def original(data_dir: Path) -> Snapshot:
    """V1: the original category master and directory. Nothing was asked and no taluka had its own rule."""
    def rows(name: str) -> list[dict[str, str]]:
        with (data_dir / name).open(encoding="utf-8-sig", newline="") as file:
            return list(csv.DictReader(file))

    flags = ("sensitive", "identity_hiding", "auto_resolution_allowed")
    return sealed({
        "version": ORIGINAL,
        "departments": {row["department_id"]: {**row, "is_real_contact": row["is_real_contact"] == "True"} for row in rows(DEPARTMENTS)},
        "categories": {
            row["category_id"]: {
                **row, **{name: row[name] == "True" for name in flags}, "sla_days": int(row["sla_days"]),
                "required_fields": [], "evidence_mode": None, "escalation_hours": None,
            }
            for row in rows(CATEGORIES)
        },
        "rules": {},
        "fields": {},
    })


# ------------------------------------------------------------------ what a snapshot means for one case
def effective(snapshot: Snapshot, category_id: str, taluka: str | None) -> dict[str, Any] | None:
    """The rules for this type at this place. None: the type is not in the snapshot.

    A rule of the taluka replaces the department and the days, and it can add a review. It can never take a protection away.
    """
    kind = snapshot["categories"].get(category_id)
    if not kind:
        return None
    local = snapshot["rules"].get(f"{category_id}|{taluka}")
    department_id = local["department_id"] if local else kind["responsible_department_id"]
    name = snapshot["departments"][department_id]["department_name"]
    protected = bool(kind["sensitive"] or kind["identity_hiding"])
    return {
        "version": snapshot["version"],
        "department_id": department_id,
        "department": name,
        "assignee": f"{name} - Duty Officer (Demo)" if local else kind["default_assignee"],
        "sla_days": local["sla_days"] if local else kind["sla_days"],
        "review": protected or not kind["auto_resolution_allowed"] or bool(local and local["require_review"]),
        "local_review": bool(local and local["require_review"]),
        "protected": protected,
        "required_fields": kind["required_fields"],
        "evidence_mode": kind["evidence_mode"],
        "escalation_hours": tuple(kind["escalation_hours"] or DEFAULT_HOURS),
    }


def due(submitted: datetime | date, days: int) -> Any:
    """Calendar days after the original submission, whenever the rules changed."""
    return submitted + timedelta(days=days)


def _enum(value: Any, constraint: str) -> str | None:
    return None if isinstance(value, str) and value in constraint.split("|") else f"Choose one of: {constraint.replace('|', ', ')}."


def _integer(value: Any, constraint: str) -> str | None:
    low, high = _range(constraint) or (1, 0)
    return None if type(value) is int and low <= value <= high else f"Give a whole number from {low} to {high}."


_CHECKS: dict[str, Callable[[Any, str], str | None]] = {
    "text": lambda value, _: None if isinstance(value, str) and value.strip() else "Write a few words.",
    "integer": _integer,
    "boolean": lambda value, _: None if isinstance(value, bool) else "Answer yes or no.",
    "enum": _enum,
}


def wrong(field: dict[str, Any], value: Any) -> str | None:
    """Why this answer does not fit the question, or None."""
    return _CHECKS[field["type"]](value, field["constraint"])


def still_needed(snapshot: Snapshot, category_id: str, answers: dict[str, Any]) -> dict[str, str]:
    """The questions that are open: never answered, or answered in a way that the active rules do not accept."""
    kind = snapshot["categories"].get(category_id) or {}
    needed = {}
    for name in kind.get("required_fields") or []:
        why = wrong(snapshot["fields"][name], answers[name]) if name in answers else "Not answered yet."
        if why:
            needed[name] = why
    return needed
