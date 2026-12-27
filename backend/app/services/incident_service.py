"""Decides whether two reports are probably about the same problem in the same place.

The answer is only a suggestion: every person keeps their own case and an officer confirms the group.
Place matters more than wording. Two leaks described with the same words at a school and at a hospital
are separate, and one leak described in Marathi and in English is the same.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import re
from typing import Any
import unicodedata

from app.services.district import DISTRICT
from app.services.geo_service import PLACE_NOT_TOLD, PLACE_ON_MAP
from app.services.routing_service import concepts_in

_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_LANDMARKS = {
    "bus stand": r"\bbus\s?(?:stand|stop|depot|station)|\bst (?:stand|depot)|बस\s?स्थानक|बस\s?स्ट[ॅैे]?[ंँ]?[डण]|बस\s?डेपो|बस\s?थांब",
    "railway station": r"\brail(?:way)? station|\btrain station|रेल्वे स्टेशन|रेल्वे स्थानक|रेलवे स्टेशन",
    "school": r"\bschool|\banganwadi|शाळ|स्कूल|विद्यालय(?!ीन)|अंगणवाडी",
    "college": r"\bcollege|महाविद्यालय|कॉलेज",
    "hospital": r"\bhospital|\bhealth cent|\bclinic|\bphc\b|दवाखान|रुग्णालय|अस्पताल|आरोग्य केंद्र|स्वास्थ्य केंद्र",
    "market": r"\bmarket|\bbazaa?r|बाजार|मार्केट|मंडी",
    "temple": r"\btemple|\bmandir|मंदिर",
    "mosque": r"\bmosque|\bmasjid|मशीद|मस्जिद",
    "gurudwara": r"\bgurudwara|गुरुद्वार",
    "police station": r"\bpolice (?:station|chowky)|पोलीस (?:ठाण|स्टेशन|चौकी)|पुलिस (?:थान|स्टेशन|चौकी)",
    "court": r"\bcourt\b|न्यायालय|कोर्ट",
    "bridge": r"\bbridge|\bflyover|(?<![\u0900-\u097f])पू?ल(?![\u0900-\u097f])|पुलाजवळ|उड्डाणपूल",
    "post office": r"\bpost office|पोस्ट ऑफिस|टपाल कार्यालय|डाकघर",
    "petrol pump": r"\bpetrol pump|\bfuel station|पेट्रोल पंप",
    "bank": r"\bbank\b|(?<![\u0900-\u097f])बँक|(?<![\u0900-\u097f])बैंक",
    "panchayat office": r"\bpanchayat|पंचायत",
    "park": r"\bpark\b|\bgarden|उद्यान|पार्क",
}
_LANDMARK_RE = {name: re.compile(words, re.IGNORECASE) for name, words in _LANDMARKS.items()}
_NUMBERED = re.compile(
    r"(sector|ward|block|lane|gali|gully|plot|सेक्टर|वॉर्ड|वार्ड|प्रभाग|ब्लॉक|गल्ली|गली)\s*(?:no\.?|number|क्र\.?|क्रमांक|नंबर)?\s*[-#]?\s*(\d+)",
    re.IGNORECASE,
)
_AREA_KIND = {
    "सेक्टर": "sector", "वॉर्ड": "ward", "वार्ड": "ward", "प्रभाग": "ward", "ब्लॉक": "block",
    "गल्ली": "lane", "गली": "lane", "gali": "lane", "gully": "lane",
}
# Words that describe any place, so sharing one proves nothing.
_COMMON_WORDS = set(
    "near opposite outside behind front beside next main road street the in at of on to and from by old new area"
    " town village city ward sector block lane gali gully galli nagar chowk colony peth society naka no number"
    " corner side highway taluka district"
    " जवळ समोर मागे शेजारी बाहेर मध्ये मुख्य रस्ता रोड नगर चौक कॉलनी गाव गांव शहर परिसर वॉर्ड वार्ड सेक्टर प्रभाग"
    " गल्ली गली पेठ के की का में पास सामने पीछे बाहर तालुका जिल्हा ज़िला".split()
) | {DISTRICT.english_name.lower(), *DISTRICT.name.mr.split(), *DISTRICT.name.hi.split()}
_CONSONANTS = {
    **dict.fromkeys("कख", "k"), **dict.fromkeys("गघ", "g"), **dict.fromkeys("चछ", "c"),
    **dict.fromkeys("जझ", "j"), **dict.fromkeys("टठतथ", "t"), **dict.fromkeys("डढदध", "d"),
    **dict.fromkeys("णनङञं", "n"), **dict.fromkeys("पफ", "p"), **dict.fromkeys("बभ", "b"),
    "म": "m", "र": "r", **dict.fromkeys("लळ", "l"), "व": "v", **dict.fromkeys("शषस", "s"),
}


@dataclass(frozen=True)
class PlaceMatch:
    value: str  # "same", "different" or "unknown"
    strong: bool = False  # the same landmark or almost the same coordinates


def _sound(word: str) -> str:
    """The consonants of a name, equal for its Latin and Devanagari spelling: Vazirabad = वजिराबाद."""
    if re.search(r"[\u0900-\u097f]", word):
        plain = unicodedata.normalize("NFD", word).replace("\u093c", "")
        plain = re.sub(r"(.)\u094d\1", r"\1", plain)
        return "".join(_CONSONANTS.get(ch, "") for ch in plain)
    word = re.sub(r"([a-z])\1", r"\1", word)
    word = re.sub(r"c(?=[eiy])", "s", word)
    word = re.sub(r"c(?!h)", "k", word).replace("ph", "p").replace("sh", "s").replace("x", "ks")
    word = word.translate(str.maketrans({"f": "p", "z": "j", "w": "v", "q": "k"}))
    return re.sub(r"[^bcdgjklmnprstv]", "", word)


def _names(case: dict[str, Any]) -> set[str]:
    if case.get("broad_location_locality") == PLACE_ON_MAP:
        return set()  # Our own words, not a name.
    locality = str(case.get("broad_location_locality") or "").lower()
    for pattern in _LANDMARK_RE.values():
        locality = pattern.sub(" ", locality)
    skip = _COMMON_WORDS | set(str(case.get("broad_location_taluka") or "").lower().split())
    skip_sounds = {_sound(str(case.get("broad_location_taluka") or "").lower())}
    sounds = {_sound(w) for w in re.findall(r"[a-z]+|[\u0900-\u097f]+", locality) if w not in skip}
    return {s for s in sounds if len(s) >= 2} - skip_sounds


def _names_meet(a: set[str], b: set[str]) -> bool:
    return any(
        x == y or (min(len(x), len(y)) >= 4 and (x.startswith(y) or y.startswith(x))) for x in a for y in b
    )


def _text(case: dict[str, Any]) -> str:
    keys = ("broad_location_locality", "raw_complaint_text", "english_complaint_text")
    return " ".join(str(case.get(key) or "") for key in keys).translate(_DIGITS)


def _numbered_areas(text: str) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for kind, number in _NUMBERED.findall(text):
        found.setdefault(_AREA_KIND.get(kind.lower(), kind.lower()), set()).add(str(int(number)))
    return found


def _metres(a: dict[str, Any], b: dict[str, Any]) -> float | None:
    """Distance, only when both people shared an exact point. Hidden cases have a rounded one."""
    points = []
    for case in (a, b):
        if case.get("location_precision") != "EXACT_CIVIC" or case.get("geo_lat") is None or case.get("geo_lng") is None:
            return None
        points.append((math.radians(float(case["geo_lat"])), math.radians(float(case["geo_lng"]))))
    (lat1, lng1), (lat2, lng2) = points
    east = (lng2 - lng1) * math.cos((lat1 + lat2) / 2)
    return 6_371_000 * math.hypot(lat2 - lat1, east)


def compare_places(a: dict[str, Any], b: dict[str, Any]) -> PlaceMatch:
    metres = _metres(a, b)
    if metres is not None and metres > 1500:
        return PlaceMatch("different")
    text_a, text_b = _text(a), _text(b)
    areas_a, areas_b = _numbered_areas(text_a), _numbered_areas(text_b)
    if any(areas_a[kind].isdisjoint(areas_b[kind]) for kind in areas_a.keys() & areas_b.keys()):
        return PlaceMatch("different")
    marks_a = {name for name, pattern in _LANDMARK_RE.items() if pattern.search(text_a)}
    marks_b = {name for name, pattern in _LANDMARK_RE.items() if pattern.search(text_b)}
    if marks_a and marks_b and marks_a.isdisjoint(marks_b):
        return PlaceMatch("different")
    if metres is not None and metres <= 300:
        return PlaceMatch("same", strong=metres <= 100)
    names_a, names_b = _names(a), _names(b)
    if names_a and names_b:
        if _names_meet(names_a, names_b):
            return PlaceMatch("same", strong=bool(marks_a & marks_b))
        return PlaceMatch("unknown" if marks_a & marks_b else "different")
    if marks_a & marks_b:
        return PlaceMatch("same", strong=True)
    return PlaceMatch("unknown")


def _alike(new: dict[str, Any], old: dict[str, Any]) -> float:
    """How alike the problems are. Across scripts, shared meanings count when the words cannot."""
    score = float(old.get("similarity") or 0.0)
    texts = [str(case.get("raw_complaint_text") or "") for case in (new, old)]
    if len({bool(re.search(r"[\u0900-\u097f]", text)) for text in texts}) == 2:
        a, b = (concepts_in(text) for text in texts)
        score = max(score, len(a & b) / max(len(a | b), 1))
    return score


def same_incident(new: dict[str, Any], old: dict[str, Any], *, threshold: float) -> bool:
    if new["department_id"] != old["department_id"]:
        return False
    if PLACE_NOT_TOLD in (new.get("broad_location_locality"), old.get("broad_location_locality")):
        return False  # Two unknown places are not the same place.
    place = compare_places(new, old)
    if place.value == "different":
        return False
    alike = _alike(new, old)
    if new["category_id"] != old["category_id"]:
        return place.value == "same" and alike >= threshold
    if place.value == "same":
        return place.strong or alike >= 0.45
    return alike >= threshold
