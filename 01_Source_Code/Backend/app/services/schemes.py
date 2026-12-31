"""The government schemes that a citizen can apply to, and the fixed rules that say which ones may fit.

The facts stand in ``data/schemes.json``, each taken from the official page that it names. The rules decide, never a
model. The answers of a person are used for one request and are not saved on the server.
"""

from __future__ import annotations

from functools import lru_cache
import json
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.config import REPO_ROOT

Scheme = dict[str, Any]
Fit = Literal["likely", "ask", "no"]


class About(BaseModel):
    """What a person tells about themselves. Everything may stay empty."""

    model_config = ConfigDict(extra="forbid")

    age: int | None = Field(default=None, ge=0, le=120)
    gender: Literal["woman", "man", "other"] | None = None
    area: Literal["village", "town"] | None = None
    work: Literal["farmer", "vendor", "artisan", "student", "other"] | None = None
    home: Literal["own", "none", "rent"] | None = None
    income: Literal["21k", "250k", "more"] | None = None
    bpl: Literal["yes", "no"] | None = None
    category: Literal["sc", "other"] | None = None
    # An empty list is an answer too: nothing of this is true.
    life: list[Literal["pregnant", "small_child", "widow", "disabled", "ill", "earner_lost"]] | None = Field(default=None, max_length=6)


FIELDS = tuple(About.model_fields)


@lru_cache(maxsize=1)
def _catalogue() -> dict[str, Any]:
    return json.loads((REPO_ROOT / "Other_Files" / "data" / "schemes.json").read_text(encoding="utf-8"))


def checked_on() -> str:
    return _catalogue()["checked_on"]


def all_schemes() -> list[Scheme]:
    return _catalogue()["schemes"]


def get(scheme_id: str) -> Scheme | None:
    return next((scheme for scheme in all_schemes() if scheme["id"] == scheme_id), None)


def _true(condition: dict[str, Any], about: About) -> bool | None:
    """None: the person has not said it."""
    value = getattr(about, condition["field"])
    if value is None:
        return None
    if "in" in condition:
        return any(one in condition["in"] for one in (value if isinstance(value, list) else [value]))
    return condition.get("min", value) <= value <= condition.get("max", value)


def fit(scheme: Scheme, about: About) -> tuple[Fit, list[str]]:
    """How the scheme fits, and which answers are still missing. A soft rule never says no: only the office can tell."""
    missing: list[str] = []
    unsure = False
    for rule in scheme["rules"]:
        found = [(condition["field"], _true(condition, about)) for condition in rule["any"]]
        if any(true for _, true in found):
            continue
        open_fields = [field for field, true in found if true is None]
        if open_fields:
            missing += [field for field in open_fields if field not in missing]
        elif rule.get("soft"):
            unsure = True
        else:
            return "no", []
    return ("ask" if missing or unsure else "likely"), missing


def next_question(found: list[tuple[Fit, list[str]]]) -> str | None:
    """The one answer that most of the open schemes wait for."""
    count = {field: sum(field in missing for _, missing in found) for field in FIELDS}
    best = max(FIELDS, key=lambda field: count[field])
    return best if count[best] else None


_ORDER = {"likely": 0, "ask": 1, "no": 2}


def match(about: About) -> dict[str, Any]:
    found = [(scheme, *fit(scheme, about)) for scheme in all_schemes()]
    found.sort(key=lambda row: (_ORDER[row[1]], len(row[2])))
    return {
        "results": [{"id": scheme["id"], "fit": how, "missing": missing} for scheme, how, missing in found],
        "next": next_question([(how, missing) for _, how, missing in found]),
    }


_WORD = re.compile(r"[a-z0-9]+|[\u0900-\u097f]+")
# They stand in nearly every question and say nothing about the scheme.
_EMPTY = set(
    "a an and any are can do does for from get give how i in is it me my of on or scheme schemes yojana the there to what which who with you"
    " योजना योजनेची योजनेसाठी मला माझ्या माझे आहे आहेत का काय कोणती कोणत्या कसे कसा कशी मिळेल मिळते साठी आणि मुझे मेरे मेरी मेरा है हैं क्या"
    " कौन कौनसी सी कैसे मिलेगी मिलेगा मिलती के की को में से लिए और सरकारी government".split()
)


def _words(text: str) -> list[str]:
    return [word for word in _WORD.findall(text.lower()) if word not in _EMPTY and len(word) > 1]


def _same(a: str, b: str) -> bool:
    """शेतकऱ्यांना and शेतकरी: the endings differ, the beginning says what it is."""
    if a == b:
        return True
    long = 4 if a[0] >= "\u0900" else 5
    return min(len(a), len(b)) >= long and a[:long] == b[:long]


def search(text: str, limit: int = 5) -> list[Scheme]:
    """By words, in all three languages at once. The name counts most."""
    asked = _words(text)
    scored = []
    for scheme in all_schemes():
        name = _words(" ".join(scheme["name"].values()))
        topic = _words(scheme["words"])
        rest = _words(" ".join([*scheme["gives"].values(), *scheme["who"].values()]))
        score = sum(
            6 * any(_same(word, own) for own in name) + 4 * any(_same(word, own) for own in topic) + any(_same(word, own) for own in rest)
            for word in asked
        )
        if score:
            scored.append((score, scheme))
    scored.sort(key=lambda row: -row[0])
    # One weak word in a long text is no answer beside a clear hit.
    return [scheme for score, scheme in scored[:limit] if score * 3 >= scored[0][0]]
