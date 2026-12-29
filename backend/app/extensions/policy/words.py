"""The questions of a policy in the three languages, and what a typed or spoken answer means."""

from __future__ import annotations

import re
from typing import Any

_ASK = {
    "mr": "{service}: नियम बदलले आहेत, म्हणून एक माहिती हवी आहे. {question}",
    "hi": "{service}: नियम बदले हैं, इसलिए एक जानकारी चाहिए। {question}",
    "en": "{service}: the rules now need one more detail. {question}",
}
# A question of a later update that is not in this list is asked with the prompt from fields.csv.
_QUESTIONS = {
    "landmark": {"mr": "जवळची ओळखीची सार्वजनिक जागा कोणती?", "hi": "पास की पहचान वाली सार्वजनिक जगह कौन सी है?", "en": "What is the nearest public landmark?"},
    "affected_sites": {"mr": "किती ठिकाणी ही समस्या आहे? आकडा सांगा.", "hi": "कितनी जगहों पर यह समस्या है? संख्या बताइए।", "en": "How many sites are affected? Tell me a number."},
    "recurring": {"mr": "हे आधीही झाले आहे का?", "hi": "क्या यह पहले भी हुआ है?", "en": "Has this happened before?"},
    "impact": {"mr": "ही समस्या किती भागात आहे?", "hi": "यह समस्या कितने इलाके में है?", "en": "How widespread is the issue?"},
    "time_band": {"mr": "हे कोणत्या वेळी झाले?", "hi": "यह किस समय हुआ?", "en": "When did it occur?"},
    "access_blocked": {"mr": "रस्ता किंवा वाट बंद झाली आहे का?", "hi": "क्या रास्ता बंद हो गया है?", "en": "Is access blocked?"},
    "days_seen": {"mr": "हे किती दिवसांपासून आहे? आकडा सांगा.", "hi": "यह कितने दिनों से है? संख्या बताइए।", "en": "How many days has it persisted? Tell me a number."},
    "channel": {"mr": "तुम्हाला उत्तर कसे हवे?", "hi": "आपको जवाब कैसे चाहिए?", "en": "How would you like the reply?"},
}
_CHOICES = {
    "single": {"mr": "एकच जागा", "hi": "एक ही जगह", "en": "One place"},
    "street": {"mr": "पूर्ण गल्ली", "hi": "पूरी गली", "en": "The street"},
    "area": {"mr": "पूर्ण परिसर", "hi": "पूरा इलाका", "en": "The area"},
    "district": {"mr": "पूर्ण जिल्हा", "hi": "पूरा जिला", "en": "The district"},
    "morning": {"mr": "सकाळी", "hi": "सुबह", "en": "Morning"},
    "afternoon": {"mr": "दुपारी", "hi": "दोपहर", "en": "Afternoon"},
    "night": {"mr": "रात्री", "hi": "रात", "en": "Night"},
    "portal": {"mr": "या अ‍ॅपमध्ये", "hi": "इस ऐप में", "en": "In this app"},
    "sms": {"mr": "एसएमएस", "hi": "एसएमएस", "en": "SMS"},
    "email": {"mr": "ईमेल", "hi": "ईमेल", "en": "Email"},
}
_YES_NO = {True: {"mr": "हो", "hi": "हाँ", "en": "Yes"}, False: {"mr": "नाही", "hi": "नहीं", "en": "No"}}
_YES = re.compile(r"^(?:yes|yeah|yep|ho|haa?n?|हो|होय|हाँ|हां|जी)(?![\w\u0900-\u097f])", re.IGNORECASE)
_NO = re.compile(r"^(?:no|nope|not|nahi?n?|नाही|नाय|नहीं|नही)(?![\w\u0900-\u097f])", re.IGNORECASE)
AGAIN = {
    "text": {"mr": "कृपया दोन-तीन शब्दांत सांगा.", "hi": "कृपया दो-तीन शब्दों में बताइए।", "en": "Please tell me in a few words."},
    "integer": {"mr": "कृपया {low} ते {high} मधला आकडा सांगा.", "hi": "कृपया {low} से {high} के बीच की संख्या बताइए।", "en": "Please tell me a number from {low} to {high}."},
    "boolean": {"mr": "कृपया हो किंवा नाही सांगा.", "hi": "कृपया हाँ या नहीं बताइए।", "en": "Please answer yes or no."},
    "enum": {"mr": "कृपया यापैकी एक निवडा.", "hi": "कृपया इनमें से एक चुनिए।", "en": "Please choose one of these."},
}
CHANGED = {
    "mr": "{ref}: नवीन नियमांनुसार आता {department} हे काम पाहील. मुदत: {due}. तुमचा क्रमांक तोच आहे.",
    "hi": "{ref}: नए नियमों के अनुसार अब {department} यह काम देखेगा। समय सीमा: {due}। आपका नंबर वही है।",
    "en": "{ref}: under the new rules {department} now does this work. Deadline: {due}. Your number stays the same.",
}


def language_of(value: Any) -> str:
    return value if value in ("mr", "hi", "en") else "en"


def question(name: str, field: dict[str, Any], language: str) -> str:
    return _QUESTIONS.get(name, {}).get(language) or field["prompt"]


def ask(name: str, field: dict[str, Any], language: str, *, service: str) -> str:
    return _ASK[language].format(service=service, question=question(name, field, language))


def again(field: dict[str, Any], language: str) -> str:
    low, _, high = field["constraint"].partition("..") if field["type"] == "integer" else ("", "", "")
    return AGAIN[field["type"]][language].format(low=low, high=high)


def choices(field: dict[str, Any], language: str) -> list[dict[str, Any]]:
    """The answers that a button can give. Empty for words and numbers."""
    if field["type"] == "boolean":
        return [{"value": value, "label": _YES_NO[value][language]} for value in (True, False)]
    if field["type"] == "enum":
        return [{"value": value, "label": _CHOICES.get(value, {}).get(language, value)} for value in field["constraint"].split("|")]
    return []


def value_of(field: dict[str, Any], said: str) -> Any:
    """What the person said, as the kind of answer that the question wants. The words themselves when it does not fit."""
    said = said.strip()
    if field["type"] == "boolean":
        return True if _YES.match(said) else False if _NO.match(said) else said
    if field["type"] == "integer":
        numbers = re.findall(r"(?<![\d.])-?\d+(?![\d.]*\d)", said)
        return int(numbers[0]) if len(numbers) == 1 and len(numbers[0]) < 10 else said
    if field["type"] == "enum":
        low = said.casefold()
        for value in field["constraint"].split("|"):
            if low == value.casefold() or low in {label.casefold() for label in _CHOICES.get(value, {}).values()}:
                return value
    return said
