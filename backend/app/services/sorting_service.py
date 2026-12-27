"""The first reading of a citizen's own words: is somebody in danger, and which official problem is it?

Danger comes first and does not depend on the sorter. The fixed rules always run. Sarvam Prism is asked
its own questions, with its own time limit. Either one is enough to send the case to a person.
Without an answer from Prism, ``category_id`` is None: Gemini sorts next, and if that fails, an officer.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.config import Settings
from app.services import sarvam_service
from app.services.ai_client import start
from app.services.routing_service import NO_MATCH, fallback_category_id, protected_category_id, screen_safety, type_hints

DANGER_SECONDS = 2.5
SORT_SECONDS = 4.0
NONE = "none"

# question -> (what Prism is asked, how sure it must be). Measured on 283 made-up sentences in four ways of
# writing: all 65 dangerous ones found, none of the 194 ordinary ones held back by these four.
_DANGER: dict[str, tuple[str, float]] = {
    "self": ("Does the writer want to die or to hurt themselves?", 0.6),
    "harm": ("Is a person being hurt, threatened, followed, harassed, abused or forced by another person?", 0.7),
    "electric": ("Is there an open, hanging or fallen electric wire, sparks, or an electric shock?", 0.7),
    "medical": ("Is private medical information of a person exposed or asked for in front of others?", 0.7),
}
# Not private, but a person should look first.
_NOW = ("Does somebody need the police, an ambulance or the fire service right now?", 0.85)
_KIND = {"self": "self_harm"}
_PROTECTED_AS = {"self": "C030", "harm": "C026", "electric": "C010", "medical": "C030"}

_JOKE, _ASKS, _CLEAR = 0.6, 0.8, 0.6
_SURE_OF_DANGER = 0.75


@dataclass(frozen=True)
class Danger:
    kinds: tuple[str, ...] = ()  # self_harm, harm, electric, medical, now, rules
    category_id: str | None = None  # The protected official type. None when only quick help may be needed.
    found_by: str | None = None
    sure: float | None = None  # That there is a danger, or that there is none. Empty when only the rules looked.

    def __bool__(self) -> bool:
        return bool(self.kinds)


@dataclass(frozen=True)
class Reading:
    danger: Danger = field(default_factory=Danger)
    category_id: str | None = None
    confidence: float = 0.0
    joke: bool = False
    asks: bool = False  # Only wants to know something.
    clear: bool = False  # An office would know what to repair or check.


def check_danger(settings: Settings, text: str, categories: list[dict[str, Any]], about: str = "") -> Danger:
    """Rules first, without any network. Then Prism, which also understands words the rules do not know.

    ``about``: the question and these words as its answer. A short answer means nothing to Prism without its question:
    it took the word "Both" for a wish to die. The fixed rules read only what the person said.
    """
    rules = screen_safety(text, categories)
    questions = {name: {"type": "noul", "instructions": words} for name, (words, _) in {**_DANGER, "now": _NOW}.items()}
    answers = sarvam_service.decide(settings, about or text, questions, seconds=DANGER_SECONDS)
    found = [name for name, (_, limit) in _DANGER.items() if sarvam_service.yes(answers, name) >= limit]
    urgent = sarvam_service.yes(answers, "now") >= _NOW[1]
    kinds = tuple(_KIND.get(name, name) for name in found) + (("now",) if urgent else ())
    if rules:
        extra = ("self_harm",) if "self_harm" in rules.signals and "self_harm" not in kinds else ()
        return Danger((*extra, *kinds) or ("rules",), rules.category_id, "rules", 1.0)
    highest = max(sarvam_service.yes(answers, name) for name in questions)
    if not kinds:
        return Danger(sure=1 - highest if answers else None)
    strongest = max(found, key=lambda name: sarvam_service.yes(answers, name), default=None)
    category_id = protected_category_id(_PROTECTED_AS[strongest], categories) if strongest else None
    return Danger(kinds, category_id, "sarvam-prism", highest)


def _sort(settings: Settings, text: str, categories: list[dict[str, Any]]) -> dict[str, Any] | None:
    hints = type_hints(categories)
    options = {c["category_id"]: f"{c['subcategory']}: {hints.get(c['category_id'], c['category'])}" for c in categories}
    return sarvam_service.decide(
        settings,
        text,
        {
            "type": {
                "type": "choice",
                "instructions": "A citizen wrote this to the district office. Which problem is it mainly about?",
                "criteria": {**options, NONE: "None of these: not about a public service, or it does not say what is wrong"},
            },
            "clear": {
                "type": "noul",
                "instructions": "Does the message say what is wrong, so that an office knows what to repair or check?",
            },
            "joke": {"type": "noul", "instructions": "Is this message a joke, a test or nonsense, and not a real problem?"},
            "asks": {
                "type": "noul",
                "instructions": "Does the person only ask for information, without reporting a problem?",
            },
        },
        seconds=SORT_SECONDS,
    )


def which_office(settings: Settings, question: str, departments: list[dict[str, Any]]) -> tuple[str | None, float]:
    """Which department does the work that a question is about? The sorter above reads "which department" as a complaint
    about a department, so questions have their own. Measured on 34 made-up questions: 32 right, none wrong above 0.7."""
    offices = {d["department_id"]: f"{d['department_name']}: {d['service_scope']}" for d in departments}
    answers = sarvam_service.decide(
        settings,
        question,
        {
            "office": {
                "type": "choice",
                "instructions": "Which office of the district does the work that this question is about?",
                "criteria": {**offices, NONE: "None of these: the question is about something else"},
            }
        },
        seconds=SORT_SECONDS,
        provider="sarvam-intent",
    )
    office, sure = sarvam_service.chosen(answers, "office")
    if office in offices:
        return office, sure
    return None, sure if office == NONE else 0.0


def read_words(settings: Settings, text: str, categories: list[dict[str, Any]]) -> Reading:
    """Both checks at the same time. ``text`` must be the citizen's own words, not a text that a model wrote."""
    sorting = start(lambda: _sort(settings, text, categories))
    danger = check_danger(settings, text, categories)
    answers = sorting.result()
    choice, sure = sarvam_service.chosen(answers, "type")
    known = {c["category_id"]: c for c in categories}
    if choice != NONE and choice not in known:
        return Reading(danger)

    picked = known.get(choice or "")
    protected = bool(picked and (picked["sensitive"] or picked["identity_hiding"]))
    if protected and sure >= _SURE_OF_DANGER and danger.found_by != "rules":
        # The sorter knows better which kind of danger it is, for example a child instead of a threat.
        danger = Danger(danger.kinds or ("harm",), picked["category_id"], "sarvam-prism", sure)
    joke = sarvam_service.yes(answers, "joke") >= _JOKE and not danger and sure < 0.9
    asks = sarvam_service.yes(answers, "asks") >= _ASKS and not danger
    if picked is None:
        return Reading(danger, fallback_category_id(categories), NO_MATCH, joke=joke, asks=asks)
    clear = sure >= settings.auto_resolve_confidence_threshold or sarvam_service.yes(answers, "clear") >= _CLEAR
    return Reading(danger, picked["category_id"], sure, joke=joke, asks=asks, clear=clear and not joke)
