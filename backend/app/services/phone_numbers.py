"""One way of writing a phone number."""

from __future__ import annotations

import re

_E164_RE = re.compile(r"^\+[1-9]\d{7,14}$", re.ASCII)


def normalize_e164_phone(raw_phone: str) -> str:
    """Normalize local Indian or international phone input into strict E.164 format."""
    cleaned = re.sub(r"[\s().-]+", "", (raw_phone or "").strip())
    if not cleaned:
        raise ValueError("Phone number is required.")
    if cleaned.startswith("+"):
        normalized = cleaned
    elif len(cleaned) == 10 and cleaned[0] in "6789" and cleaned.isdigit():
        normalized = f"+91{cleaned}"
    elif len(cleaned) == 11 and cleaned.startswith("0") and cleaned[1] in "6789" and cleaned.isdigit():
        normalized = f"+91{cleaned[1:]}"
    elif len(cleaned) == 12 and cleaned.startswith("91") and cleaned[2] in "6789" and cleaned.isdigit():
        normalized = f"+{cleaned}"
    else:
        raise ValueError("Enter a valid E.164 phone number (e.g. +919876543210).")
    if not _E164_RE.fullmatch(normalized):
        raise ValueError("Enter a valid E.164 phone number (e.g. +919876543210).")
    return normalized
