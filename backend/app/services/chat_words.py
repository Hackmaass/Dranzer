"""The helper's fixed sentences, from ``data/chat_words.json``. A model may word a reply; these are always there."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
import json
import re
from typing import Any

from app.services.district import DISTRICT_FILE

INDIA = timezone(timedelta(hours=5, minutes=30))


@lru_cache(maxsize=1)
def book() -> dict[str, Any]:
    return json.loads(DISTRICT_FILE.with_name("chat_words.json").read_text(encoding="utf-8"))


def fill(sentence: str, **slots: Any) -> str:
    """The sentence with its details. English says "1 day", not "1 days"."""
    return re.sub(r"\b1 days\b", "1 day", sentence.format(**slots))


def aloud(text: str) -> str:
    """As it is spoken: a help number digit by digit, "1 1 2" and not "one hundred and twelve"."""
    return re.sub(rf"\b(?:{'|'.join(book()['help'])})\b", lambda number: " ".join(number.group()), text)


def pick(kind: str, language: str, recent: list[str], **slots: Any) -> str:
    """A version of this sentence that the person has not just heard."""
    versions = [fill(version, **slots) for version in book()["sentences"][kind][language]]

    def last_heard(version: str) -> int:
        return max((n for n, text in enumerate(recent) if version in text), default=-1)

    return min(versions, key=last_heard)


def label(name: str, language: str) -> str:
    return book()["buttons"][name][language]


def button(name: str, language: str, *, id: str = "") -> dict[str, str]:
    """``id`` is what the app sends back. The same answer can carry different words: "yes" or "yes, register it"."""
    return {"id": id or name, "label": label(name, language)}


def help_line(number: str, language: str) -> dict[str, str]:
    return {"number": number, "label": book()["help"][number][language]}


def day(value: datetime | date | str, language: str) -> str:
    """A date the way people say it: 5 जानेवारी."""
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    if isinstance(value, datetime):
        value = value.astimezone(INDIA).date()
    return f"{value.day} {book()['months'][language][value.month - 1]}"
