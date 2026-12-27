"""Answers one kind of question by itself: which department does this work, and how long may it take?

Every fact comes from the Category Master and the department directory, never from a model. The rules
are strict on purpose. Anything that sounds like a problem, or is not clearly a question, returns
None and goes to a department like any other complaint.
"""

from __future__ import annotations

import re
from typing import Any

from app.services.local_names import department_name, service_name
from app.services.routing_service import alleges_corruption, screen_safety, suggest_route

_QUESTION = re.compile(
    r"\b(?:which|what) (?:department|office|section)\b"
    r"|\bwho (?:handles|looks after|is responsible for|takes care of)\b"
    r"|\bhow (?:many days|long)\b.{0,60}\b(?:take|need|require)s?\b"
    r"|कोणता विभाग|कोणते कार्यालय|किती दिवस (?:लागत|लागू)"
    r"|कौन ?सा विभाग|कौन ?सा दफ्तर|कितने दिन (?:लगत|में)",
    re.IGNORECASE,
)
_PROBLEM = re.compile(
    r"\b(?:not|no|never|cannot|\w+n['’]t|(?:do|does|did|is|was|are|ca|wo)nt|my|our|we|us|me|i|near|outside|since|still|stay|today|yesterday|ago"
    r"|broken|leak\w*|damaged|dirty|dark|blocked|overflow\w*|stuck|pending|delay\w*|wait\w*|ignor\w*|refus\w*"
    r"|problem|complain\w*|urgent|help)\b"
    r"|माझ|मला|आमच|आम्ह|नाही|बंद|तुट|फुट|गळत|खराब|त्रास|समस्या|तक्रार|पासून|जवळ|समोर|झाल|आहेत"
    r"|मेर|मुझ|हमार|हमें|नहीं|टूट|फूट|रिसाव|परेशान|शिकायत|पास |सामने|हो गय|हैं",
    re.IGNORECASE,
)
_MAX_WORDS = 20

_ANSWER = {
    "en": "{service}: this is handled by the {department}. The time limit is {days} days. "
    "Source: the district's department directory and service list.",
    "mr": "{service}: हे काम {department} पाहतो. कामाची मुदत {days} दिवस आहे. "
    "माहितीचा स्रोत: जिल्ह्याची विभाग यादी आणि सेवा यादी.",
    "hi": "{service}: यह काम {department} देखता है। समय सीमा {days} दिन है। "
    "जानकारी का स्रोत: ज़िले की विभाग सूची और सेवा सूची।",
}


def asks_for_office(text: str) -> bool:
    """"Which department looks after water complaints?" Also when the word complaint is in it."""
    return bool(len(text.split()) <= 12 and _QUESTION.search(text)) and "how" not in text.lower() and "किती" not in text and "कितने" not in text


def _is_plain_question(text: str) -> bool:
    text = text.strip()
    sentences = [part for part in re.split(r"[.?!।\n]+", text) if part.strip()]
    return bool(
        len(sentences) == 1
        and len(text.split()) <= _MAX_WORDS
        and _QUESTION.search(text)
        and not _PROBLEM.search(text)
    )


def official_answer(
    *,
    raw_text: str,
    english_text: str,
    category: dict[str, Any],
    categories: list[dict[str, Any]],
    departments: list[dict[str, Any]],
    language: str,
    has_photo: bool,
) -> str | None:
    """The official answer in the citizen's language, or None when a person should look at it."""
    combined = f"{raw_text}\n{english_text}"
    if (
        has_photo
        or category["sensitive"]
        or category["identity_hiding"]
        or not category["auto_resolution_allowed"]
        or not _is_plain_question(raw_text)
        or _PROBLEM.search(english_text)
        or screen_safety(combined, categories)
        or alleges_corruption(combined)
    ):
        return None
    topic = suggest_route(combined, categories)
    department = next(
        (d for d in departments if d["department_id"] == category["responsible_department_id"]), None
    )
    if not topic.clear or topic.category_id != category["category_id"] or not department:
        return None
    return _ANSWER.get(language, _ANSWER["en"]).format(
        service=service_name(category, language),
        department=department_name(department, language),
        days=category["sla_days"],
    )
