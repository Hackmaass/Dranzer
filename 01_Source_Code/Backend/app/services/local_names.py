"""Marathi and Hindi words for the official English names, from ``data/local_names.json``.

A name that is not in the file is shown in English, so a new Category Master never breaks anything.
"""

from __future__ import annotations

from functools import lru_cache
import json
from typing import Any

from app.services.district import DISTRICT, DISTRICT_FILE


@lru_cache(maxsize=1)
def _names() -> dict[str, dict[str, dict[str, str]]]:
    path = DISTRICT_FILE.with_name("local_names.json")
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def service_name(category: dict[str, Any], language: str) -> str:
    english = str(category["subcategory"])
    return _names().get("services", {}).get(english, {}).get(language, english)


def department_name(department: dict[str, Any] | None, language: str) -> str:
    english = str((department or {}).get("department_name") or "")
    return _names().get("departments", {}).get(english, {}).get(language, english)


def taluka_name(name: str, language: str) -> str:
    if language == "en":
        return name
    return next((t.local_name for t in DISTRICT.talukas if t.name == name), name)
