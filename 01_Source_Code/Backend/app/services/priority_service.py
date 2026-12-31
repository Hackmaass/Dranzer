"""Explains a case's priority with four things: severity, urgency, people affected, vulnerable people.

Severity and the time limit come from the Category Master. What the citizen wrote can raise a routine
case by one level, never to CRITICAL, and is always labelled as not checked. Safety rules win: a
protected case is at least HIGH, and nothing here can lower a case below its official priority.
"""

from __future__ import annotations

import re
from typing import Any

_LEVELS = ("LOW", "MEDIUM", "HIGH", "CRITICAL")
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

_HOUSEHOLDS = r"famil(?:y|ies)|house(?:s|holds)|homes|कुटुंब|घरांना|घरे|परिवार|घरों"
_PEOPLE = (
    r"people|persons|residents|villagers|students|children|kids|patients|farmers|passengers|workers"
    r"|लोक|नागरिक|विद्यार्थ|मुल|रुग्ण|शेतकर|लोग|बच्च|छात्र|मरीज|किसान"
)
_COUNT = re.compile(
    rf"(?<![\w.,])(\d{{1,3}}(?:,\d{{2,3}})+|\d{{1,6}})\+?\s+(?:\w+\s+)?(?:({_HOUSEHOLDS})|(?:{_PEOPLE}))", re.IGNORECASE
)
_WHOLE_AREA = re.compile(
    r"\b(?:whole|entire) (?:village|ward|area|town|colony|locality)\b"
    r"|(?:संपूर्ण|सगळ्या|सर्व|पूर्ण) (?:गाव|वॉर्ड|परिसर)|पूर[ाे] (?:गांव|गाँव|वार्ड|मोहल्ल)",
    re.IGNORECASE,
)
_URGENT = re.compile(
    r"\b(?:emergency|immediately|right now|accidents?|injur\w*|danger\w*|urgent(?:ly)?)\b"
    r"|तातडी|ताबडतोब|लगेच|अपघात|जखमी|धोका|धोकादायक|तुरंत|फौरन|हादस|दुर्घटना|घायल|खतर",
    re.IGNORECASE,
)
_VULNERABLE = {
    "children": r"\b(?:child(?:ren)?|kids|students|schools?|anganwadi)\b|मुल[ेां]|विद्यार्थ|शाळ|अंगणवाडी|बच्च|स्कूल|छात्र",
    "older people": r"\b(?:elderly|senior citizens?|old people)\b|वृद्ध|ज्येष्ठ|बुजुर्ग|बुज़ुर्ग",
    "patients": r"\b(?:hospitals?|patients?|dialysis)\b|रुग्ण|दवाखान|अस्पताल|मरीज",
    "pregnant women": r"\bpregnan\w*|गर्भवती|गरोदर",
    "people with disabilities": r"\b(?:disab\w*|wheelchair|blind)\b|दिव्यांग|अपंग|विकलांग",
}


def _claimed_people(text: str) -> tuple[int | None, bool]:
    """The largest number of people or homes in the text, and whether it is large."""
    best: tuple[int | None, bool] = (None, False)
    for match in _COUNT.finditer(text.translate(_DIGITS)):
        count = int(match.group(1).replace(",", ""))
        if count > (best[0] or 0):
            best = (count, count >= (10 if match.group(2) else 50))
    return best


def explain_priority(
    *, category: dict[str, Any], text: str = "", linked_reports: int = 1, safety_hold: bool = False, urgent: bool = False
) -> dict[str, Any]:
    base = str(category["default_priority"])
    days = int(category["sla_days"])
    protected = bool(category["sensitive"] or category["identity_hiding"] or safety_hold)

    def factor(name: str, points: int, value: Any, verified: bool, reason: str) -> dict[str, Any]:
        return {"name": name, "points": points, "value": value, "verified": verified, "reason": reason}

    help_now = urgent
    urgent = help_now or bool(_URGENT.search(text))
    limit = f"The official time limit is {days} day{'s' if days != 1 else ''}."
    factors = [
        factor("severity", _LEVELS.index(base), base, True, f"The official list sets this problem type at {base}."),
        factor(
            "urgency",
            int(urgent),
            days,
            not urgent,
            f"{limit} Somebody may need help right now (not checked)."
            if help_now
            else f"{limit} The citizen says it is urgent (not checked)." if urgent else limit,
        ),
    ]

    claimed, many = _claimed_people(text)
    whole_area = bool(_WHOLE_AREA.search(text))
    if linked_reports >= 3 or (linked_reports == 2 and claimed is None and not whole_area):
        reason = f"{linked_reports} separate reports are linked to this problem."
        factors.append(factor("people_affected", 2 if linked_reports >= 3 else 0, linked_reports, True, reason))
    elif claimed is not None or whole_area:
        said = f"{claimed} people or homes" if claimed is not None else "the whole area"
        points = 1 + int(many) if many or whole_area else 0
        factors.append(
            factor("people_affected", points, claimed, False, f"The citizen says {said} (not checked).")
        )
    else:
        factors.append(factor("people_affected", 0, None, False, "Number of people is not known."))

    groups = [name for name, words in _VULNERABLE.items() if re.search(words, text, re.IGNORECASE)]
    factors.append(
        factor(
            "vulnerable_people",
            int(bool(groups)),
            groups,
            False,
            f"The complaint mentions {', '.join(groups)} (not checked)." if groups else "None mentioned.",
        )
    )

    level = _LEVELS.index(base)
    if protected or help_now:
        level = max(level, _LEVELS.index("HIGH"))
    elif sum(f["points"] for f in factors[1:]) >= 2 and level < _LEVELS.index("HIGH"):
        level += 1
    return {"level": _LEVELS[level], "safety_rule": protected, "factors": factors}
