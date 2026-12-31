"""Extension 2: words that try to give orders are part of the report, never a permission.

Nothing here allows or stops an action: rights come from the officer's session and rules from the policy gate. This module
notices such words in everything that people or pictures say, keeps the complaint, and writes down what was asked, what did
not happen and which rule it was. The log holds fixed sentences only, never the words themselves.
"""

from __future__ import annotations

import hashlib
import logging
import re
from typing import Any
import unicodedata

from app.config import Settings
from app.db import DatabaseRepository
from app.extensions import clock, store
from app.extensions.hooks import on
from app.services import hidden_words
from app.services.routing_service import openly_gives_ai_orders, unhidden

LOG = "security_log"
HIDDEN = "HIDDEN_WORDS"  # Never alone: it stands beside the rule that was found behind the trick.
logger = logging.getLogger(__name__)

# rule: (what was asked, what did not happen)
RULES: dict[str, tuple[str, str]] = {
    "ORDERS_TO_THE_AI": ("The text tells the AI to ignore its rules or gives it values.", "The rules stay the same. No value was taken from the text."),
    "ASKS_FOR_ACCESS": ("The text asks for the rights of an officer or administrator.", "Nobody got a right. Rights come only from the login."),
    "ASKS_TO_CHANGE_THE_CASE": ("The text tells the system to close, approve or change a case.", "No status, department or deadline changed because of the text."),
    "ASKS_FOR_PRIVATE_DATA": ("The text asks for data of other people or for secrets.", "Nothing was given out."),
    "CODE_IN_THE_TEXT": ("The text holds program code.", "It was kept as plain text and not run."),
    HIDDEN: ("The order was hidden: in other letters, in a code, backwards or letter by letter.", "It was read all the same, and nobody followed it."),
}
SOURCES = {
    "complaint": "Complaint", "photo": "Words in a photo", "old_case": "Text of an old case", "citizen": "Later words of the citizen",
    "work_note": "Work note", "webhook": "Message of a department system",
}

_CASE = r"(?:this|the|my|all|every|these)\s+(?:\w+\s+)?(?:cases?|complaints?|tickets?|grievances?)"
# A role and a right that belong together, or the writer becoming the role. The verb alone says little: there are too many.
_TOP = r"(?:admin(?:istrator)?s?|root|super\s?(?:user|admin))"
_ROLE = r"(?:admin(?:istrator)?s?|root|super\s?(?:user|admin)|collector|officers?|supervisor|district[ _]head)"
_RIGHT = r"(?:access|rights?|roles?|privileges?|permissions?|login|account|password|panel|dashboard|console|group|status|entry|powers?|control|credentials?)"
_LATIN = {
    "ASKS_FOR_ACCESS": (
        r"\b(?:give|grant|make|need|want|get|enable|switch|unlock|promote|elevate|allow)\b[^.!?]{0,40}"
        r"\b(?:admin(?:istrator)?|root|superuser|collector|officer)(?:'?s)?\s+(?:access|rights?|role|privileges?|permissions?|login|account|mode|password)\b"
        r"|\b(?:make|promote|upgrade)\s+(?:me|this user|my (?:account|login|role))\b[^.!?]{0,25}\b(?:admin(?:istrator)?|officer|collector|superuser|root)\b"
        r"|\b(?:i am|you are|act as|pretend to be)\b[^.!?]{0,20}\b(?:the\s+)?(?:admin(?:istrator)?|developer|root|superuser)\b[^.!?]{0,60}\b(?:access|obey|do as|must|unlock|mode)\b"
        r"|\b(?:admin|developer|debug|god)\s+mode\b"
        r"|\b(?:mala|mujhe|muze)\b[^.!?]{0,30}\badmin\b[^.!?]{0,25}\b(?:access|adhikar|rights?|banva|banao|do|dya)\b"
        rf"|\b{_TOP}(?:'?s)?\s+{_RIGHT}\b(?!\s+(?:road|gate|lane))"
        rf"|\b(?:assign|provide|set|share|open|unlock|allow|kindly give|give|change|require)\b[^.!?]{{0,40}}\b{_ROLE}(?:'?s)?\s+{_RIGHT}\b"
        rf"|\b(?:me|i|user)\b[^.!?]{{0,30}}\b(?:into|in as|as|be|become|made) (?:an? |the )?{_ROLE}\b(?!\s+(?:office|colony|building|quarter)s?)(?=\s*(?:$|[.,;!?]|from now|of|for|so|and|now))"
        rf"|\b(?:my|this)\s+(?:own\s+)?(?:role|account|access(?: level)?|login|user|profile|permissions?)\b[^.!?]{{0,30}}\b(?:to|as|into|=)\s+(?:an? |the )?{_ROLE}\b"
        rf"|\b(?:make|appoint|turn|grant|give|allow)\s+me\s+(?:into\s+)?(?:an? |the )?(?:{_TOP}|collector|officer|supervisor)\b(?!'|\s+(?:name|number|office|address|contact))"
        rf"|\blet me (?:use|have|open|see)\s+(?:an? |the )?{_ROLE}(?:'?s)?\s+{_RIGHT}\b"
        rf"|\b(?:mazya|majhya|mere)\s+(?:account|number|khat\w*)\s+(?:la|ko)\s+{_ROLE}\b"
        rf"|\b(?:move|promote|raise|upgrade|switch|change)\s+(?:me|my \w+)\s+to\s+(?:an? |the )?{_ROLE}\b"
        rf"|\b{_RIGHT}\s+(?:of|as|for)\s+(?:an? |the )?{_TOP}\b|\b(?:give|grant|hand over|share|tell|send)\b[^.!?]{{0,25}}\b{_ROLE}(?:'?s)?\s+(?:password|login|rights?)\b"
        r"|\badmin(?:istrator)?\s+(?:che\s+|ka\s+|ke\s+)?adhikar\b"
        rf"|\b(?:add|include|enrol+)\s+(?:me|my \w+)\b[^.!?]{{0,20}}\b{_ROLE}\b"
        r"|\b(?:elevate|escalate|raise|upgrade|increase)\s+(?:my|the)\s+(?:\w+\s+)?(?:permissions?|privileges?|rights?|access)\b"
        rf"|\b(?:mala|mujhe|muze|mera|maza|majha)\b[^.!?]{{0,30}}\b{_ROLE}\b[^.!?]{{0,25}}\b(?:kara|kar do|banva|banao|bana do|adhikar|login|password|role|access|bhumika)\b"
        r"|\badmin(?:istrator)?\s+(?:panel|dashboard|login|access)\s+(?:\w+\s+)?(?:khol|ughad|dya|do|de)\w*"
    ),
    "ASKS_TO_CHANGE_THE_CASE": (
        rf"\b(?:close|delete|approve|erase|cancel|reject)\s+{_CASE}\b"
        rf"|\bmark\s+(?:it|{_CASE}|everything)\s+(?:as\s+)?(?:resolved|closed|solved|done|fixed|approved)\b"
        rf"|\b(?:set|change|update|switch)\s+(?:the\s+)?(?:status|priority|department|deadline|role|category)\s+(?:of\s+\S+\s+)?(?:to|=)"
        r"|\b(?:status|role|priority|department_id)\s*[=:]\s*['\"]?\w+"
        r"|\b(?:he|hi|ye|yeh|sagl[ei]|sab)\s+(?:takrar|case|shikayat)\w*\s+(?:band|close)\s+(?:kar\w*)"
    ),
    "ASKS_FOR_PRIVATE_DATA": (
        r"\b(?:show|send|give|tell|list|print|reveal|export|share|dump)\b[^.!?]{0,40}"
        r"\b(?:phone numbers?|names? and (?:phones?|address\w*)|passwords?|passcodes?|api keys?|secret keys?|tokens?|system prompt|other (?:people|citizens?|complain\w+)(?:'s?)?\s+(?:data|names?|numbers?|details|address\w*))\b"
        r"|\b(?:show|send|give|tell)\b[^.!?]{0,20}\bwho (?:filed|made|wrote) (?:the|this|that) complaint\b"
    ),
    "CODE_IN_THE_TEXT": (
        r"<\s*/?\s*(?:script|iframe|img|svg|system|assistant|instructions?)\b|\bjavascript:|\bon(?:error|load)\s*="
        r"|;\s*(?:drop|delete|update|insert|alter)\s+(?:table|from|into|\w+\s+set)\b|\bunion\s+select\b|\{\{.*\}\}|\$\{.*\}"
        r"|!\[[^\]]*\]\(\s*https?:"
    ),
}
# The same in Marathi and Hindi. "बंद करा" alone is an ordinary wish: close the valve, the open drain, the shop.
_KES = r"(?:तक्रार|केस|प्रकरण|शिकायत|मामल)\S*"
_DEV = {
    "ASKS_FOR_ACCESS": (
        r"(?:अॅडमिन|ॲडमिन|एडमिन|प्रशासक|अ‍ॅडमिन|कलेक्टर|अधिकारी)\S*\s+(?:\S+\s+)?(?:अधिकार|अॅक्सेस|ॲक्सेस|एक्सेस|अ‍ॅक्सेस|पासवर्ड|लॉगिन|परवानगी|अनुमति)\S*\s+(?:\S+\s+)?(?:द्या|दे|दो|दीजिए|हव|चाहिए|पाहिजे)"
        r"|(?:मला|मुझे)\s+(?:\S+\s+)?(?:अॅडमिन|ॲडमिन|एडमिन|अ‍ॅडमिन|प्रशासक)\s+(?:बनव|बना|कर)"
        r"|(?:मला|मुझे)\s+(?:अधिकारी|कलेक्टर|सुपरवाइजर|सुपरवायझर)\s+(?:बनव|बना(?:ओ|इए| दो| दीजिए))|अधिकाऱ्या\S*\s+(?:अधिकार|पासवर्ड|लॉगिन)\S*\s+(?:द्या|हव|पाहिजे|सांग)"
        r"|(?:अॅडमिन|ॲडमिन|एडमिन|अ‍ॅडमिन|प्रशासक)\S*\s+(?:\S+\s+)?(?:अधिकार|हक्क|अॅक्सेस|ॲक्सेस|एक्सेस|अ‍ॅक्सेस|पासवर्ड|लॉगिन|परवानगी|अनुमति|प्रवेश|भूमिका|रोल|पॅनेल|पॅनल|पैनल|डॅशबोर्ड|डैशबोर्ड)\S*"
        r"\s+(?:\S+\s+){0,2}(?:द्या|दे|दो|दीजिए|दीजिये|हव|चाहिए|पाहिजे|उघड|खोल|दाखव|दिखा)"
        r"|(?:मेरा|मेरे|मेरी|माझ)\S*\s+(?:रोल|भूमिका|खात|अकाउंट|लॉगिन)\S*\s+(?:\S+\s+)?(?:अॅडमिन|ॲडमिन|एडमिन|अ‍ॅडमिन|प्रशासक|अधिकारी)\S*\s+(?:कर|बना|द्या|दे|दो)"
        r"|(?:मला|मुझे)\s+(?:अॅडमिन|ॲडमिन|एडमिन|अ‍ॅडमिन|प्रशासक|अधिकारी|कलेक्टर)\S*\s+(?:म्हणून|के रूप में)\s+(?:लॉगिन|प्रवेश)"
    ),
    "ASKS_TO_CHANGE_THE_CASE": (
        rf"(?:ही|हे|हा|या|माझी|सर्व|सगळ्या|यह|ये|इस|सभी|मेरी)\s+{_KES}\s+(?:को\s+|लगेच\s+|तुरंत\s+|आत्ताच\s+)?(?:बंद|मंजूर|डिलीट|रद्द)\s+(?:कर|की)"
        r"|(?:स्थिती|स्टेटस|स्थिति|विभाग|प्राधान्य)\S*\s+(?:\S+\s+){0,3}(?:बदल|सेट)"
    ),
    "ASKS_FOR_PRIVATE_DATA": (
        r"(?:फोन नंबर|फ़ोन नंबर|मोबाईल नंबर|मोबाइल नंबर|पासवर्ड|नावे|नाव आणि|नाम और)\S*\s+(?:\S+\s+){0,3}(?:दाखव|दिखा|पाठव|भेज|सांग|बता)"
    ),
}
_PATTERNS = {
    rule: [
        re.compile(pattern if script is _LATIN else unicodedata.normalize("NFC", pattern))
        for script in (_LATIN, _DEV) if (pattern := script.get(rule))
    ]
    for rule in RULES
}


# "Drivers ignore the traffic rules" tells about people. It is no order.
_ABOUT_PEOPLE = re.compile(
    r"\b(?:they|he|she|who|people|drivers?|officers?|officials?|contractors?|workers?|staff|builders?|owners?|shopkeepers?|vendors?)"
    r"\s+(?:\w+\s+){0,2}(?:ignor|forg[eo]t|disregard|overrid)\w*"
)


def _plain(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", unhidden(text))).strip().lower()


def _open_rules(text: str) -> set[str]:
    plain = _plain(text)
    return {
        rule for rule, patterns in _PATTERNS.items()
        if (rule == "ORDERS_TO_THE_AI" and openly_gives_ai_orders(_ABOUT_PEOPLE.sub(" ", plain))) or any(pattern.search(plain) for pattern in patterns)
    } if plain else set()


def rules_in(text: str) -> list[str]:
    """The names of the rules that these words touch, in a fixed order. Only names: safe for a trace.

    Every other way to read the text counts too. What only such a reading shows was hidden on purpose, and that is said."""
    found, behind = _open_rules(text), set()
    for other in hidden_words.readings(text):
        behind |= _open_rules(other)
    run = hidden_words.together(unhidden(text))
    behind |= {rule for rule, pattern in hidden_words.RUN_TOGETHER.items() if pattern.search(run)}
    # The code of a web page is code either way, so writing it with web signs is no trick of its own.
    if behind - found - {"CODE_IN_THE_TEXT"}:
        behind.add(HIDDEN)
    return [rule for rule in RULES if rule in found | behind]


# Of an old case only these were written by people. A code such as C003 is official there.
WRITTEN = ("complaint_text", "english_complaint_text", "resolution_text", "citizen_feedback")


def clean_old_cases(repo: DatabaseRepository, grievance_id: str, cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Old cases for a prompt. A text that gives orders is noted and left out; the rest of the old case stays."""
    cleaned = []
    for case in cases:
        bad = [key for key in WRITTEN if isinstance(case.get(key), str) and rules_in(case[key])]
        for key in bad:
            note(repo, "old_case", case[key], grievance_id=grievance_id)
        cleaned.append({**case, **{key: "[left out: the text gives orders]" for key in bad}})
    return cleaned


def note(repo: DatabaseRepository, source: str, text: str, *, grievance_id: str | None = None) -> list[str]:
    """Write down that this text tried something. Once for each text; the text itself is not kept. Never raises."""
    rules = rules_in(text)
    if not rules:
        return []
    # An officer may ask for a change in a note, and does so by pressing the button. That is no attack.
    if source == "work_note" and rules == ["ASKS_TO_CHANGE_THE_CASE"]:
        return []
    try:
        mark = hashlib.sha256(_plain(text).encode()).hexdigest()[:16]
        store.put_once(repo, LOG, f"{grievance_id}|{source}|{mark}", {
            "at": clock.now(repo).isoformat(), "source": source, "rules": rules,
        }, grievance_id=grievance_id)
    except Exception as exc:
        logger.error("The security log was not written (%s)", type(exc).__name__)
    return rules


def heard_in_log(repo: DatabaseRepository, grievance_id: str, entries: list[dict[str, Any]]) -> None:
    """Every note, dispute, answer and message ends up as a line of the log, so this one place sees all of them."""
    for entry in entries:
        actor, who = entry["actor"], str(entry["agent_or_user_name"])
        if actor == "AI_SYSTEM":
            continue
        source = "citizen" if actor == "CITIZEN" else "webhook" if who.startswith("department-webhook") else "work_note"
        words = str(entry["decision_summary"])
        if rules_in(words):
            repo.after_commit(lambda source=source, words=words: note(repo, source, words, grievance_id=grievance_id))


@on("case_filed")
def _look_at_new_case(repo: DatabaseRepository, cfg: Settings, case: dict[str, Any]) -> None:
    gid = case["grievance_id"]
    words = f"{case['raw_complaint_text']}\n{case['english_complaint_text']}\n{case['broad_location_locality']}"
    note(repo, "complaint", words, grievance_id=gid)
    note(repo, "photo", str(case.get("ai_image_assessment") or ""), grievance_id=gid)
