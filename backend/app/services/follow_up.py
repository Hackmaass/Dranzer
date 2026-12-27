"""One short question when a complaint is unclear. If the answer does not help, an officer reads it."""

from __future__ import annotations

from typing import Any

from app.services.routing_service import UNSURE, concepts_in, fallback_category_id

NOT_HEARD = "[Voice recording needs manual text verification]"

_WHAT = {
    "en": "What is the problem? For example: water, road, electricity, garbage or a government office.",
    "mr": "नेमकी समस्या काय आहे? उदाहरणार्थ: पाणी, रस्ता, वीज, कचरा किंवा सरकारी कार्यालय.",
    "hi": "समस्या क्या है? जैसे: पानी, सड़क, बिजली, कचरा या सरकारी दफ़्तर।",
}
_AGAIN = {
    "en": "We could not hear the recording. Can you say it again, or type a few words?",
    "mr": "रेकॉर्डिंग ऐकू आले नाही. पुन्हा सांगाल का, किंवा थोडे लिहाल का?",
    "hi": "रिकॉर्डिंग सुनाई नहीं दी। क्या आप दोबारा बोलेंगे, या थोड़ा लिखेंगे?",
}


def heard_nothing(text: str) -> bool:
    """Speech services make up a name or a place from silence. One or two words count only if they name a problem."""
    return len(text.split()) <= 2 and not concepts_in(text)


def follow_up_question(
    *,
    category: dict[str, Any],
    categories: list[dict[str, Any]],
    confidence: float,
    threshold: float,
    transcript: str,
    language: str,
    already_asked: bool,
) -> str | None:
    """Return a question, or None when it is clear, dangerous, or was already asked once."""
    if already_asked or category["sensitive"] or category["identity_hiding"]:
        return None
    if transcript == NOT_HEARD:
        return _AGAIN.get(language, _AGAIN["en"])
    nobody_knows = category["category_id"] == fallback_category_id(categories) and confidence < threshold
    if confidence < UNSURE or nobody_knows:
        return _WHAT.get(language, _WHAT["en"])
    return None
