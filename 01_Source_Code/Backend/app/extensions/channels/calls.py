"""Somebody on WhatsApp writes "call": we ring that phone, and the same complaint goes on by voice.

The number is the one that WhatsApp vouches for and we dial it ourselves, so the call belongs to the person's own account.
Only on request, only in live mode, and only to the numbers in TEST_CONTACTS.
"""

from __future__ import annotations

import hashlib
import logging
import re
from typing import Any

import httpx

from app.config import Settings
from app.db import DatabaseRepository
from app.extensions import store
from app.security import OfficerLoginRateLimiter
from app.services.update_calls import spoken

logger = logging.getLogger(__name__)
TICKET = "channel_call"  # Kind in the store: a call that somebody asked for. Holds no number.
_often = OfficerLoginRateLimiter(max_attempts=4, window_seconds=600)
_WANTS = re.compile(
    r"(?:(?:please|pls|कृपया|मला|मुझे|mala|mujhe)\s+)*(?:call|phone|कॉल|फोन|फ़ोन)"
    r"(?:\s+(?:me|now|back|please|pls|kara|karo|kijiye|करा|करो|करें|कीजिए|लावा))*", re.IGNORECASE)

HINT = {
    "mr": "बोलून सांगणं सोपं वाटतं? लिहा: कॉल. आम्ही तुम्हाला फोन करू.",
    "hi": "बोलकर बताना आसान लगता है? लिखिए: कॉल। हम आपको फ़ोन करेंगे।",
    "en": "Easier to talk? Write: call. We will ring you.",
}
RINGING = {
    "mr": "आत्ता तुम्हाला फोन येईल. तो संगणकाचा आवाज असेल. तक्रार तिथेच पुढे सांगा.",
    "hi": "अभी आपको फ़ोन आएगा। वह कंप्यूटर की आवाज़ होगी। शिकायत वहीं आगे बताइए।",
    "en": "Your phone will ring now. It is a computer voice. Go on with your complaint there.",
}
NO_CALL = {
    "mr": "आत्ता फोन करता येत नाही. इथेच लिहून किंवा आवाजात सांगा, तक्रार इथेही पूर्ण होईल.",
    "hi": "अभी फ़ोन नहीं हो पा रहा। यहीं लिखकर या आवाज़ में बताइए, शिकायत यहाँ भी पूरी हो जाएगी।",
    "en": "We cannot ring you now. Please go on here, by text or voice message. The complaint can be completed here too.",
}
START = {
    "mr": "हा संगणकाचा आवाज आहे. कुणाला धोका असेल तर 1 1 2 वर फोन करा. आता सांगा, काय अडचण आहे?",
    "hi": "यह कंप्यूटर की आवाज़ है। किसी को ख़तरा हो तो 1 1 2 पर फ़ोन कीजिए। अब बताइए, क्या दिक्कत है?",
    "en": "This is a computer voice. If somebody is in danger, call 1 1 2. Now tell me, what is the problem?",
}
_HELLO = {"mr": "नमस्कार! तक्रारसाथी, नांदेड जिल्हा.", "hi": "नमस्कार! तक्रारसाथी, नांदेड ज़िला।", "en": "Hello! This is Takrarsathi, Nanded district."}
_GO_ON = {
    "mr": "हा संगणकाचा आवाज आहे. तुमची तक्रार पुढे नेऊया.",
    "hi": "यह कंप्यूटर की आवाज़ है। आपकी शिकायत आगे बढ़ाते हैं।",
    "en": "This is a computer voice. Let us go on with your complaint.",
}
_KEY = {"mr": "{label}: {n} दाबा.", "hi": "{label}: {n} दबाइए।", "en": "{label}: press {n}."}


def is_asked(text: str) -> bool:
    return bool(_WANTS.fullmatch(text.strip(" .!?।\n")))


def is_possible(cfg: Settings, phone: str) -> bool:
    return cfg.is_live and cfg.has_twilio_calls and cfg.may_contact(phone)


def lines_of(raw: dict[str, Any], language: str) -> list[str]:
    """What the voice says for one message of the helper. Its buttons become keys."""
    lines = [raw.get("say") or raw["text"], *(f"{help['label']}: {' '.join(help['number'])}." for help in raw.get("help") or [])]
    buttons = raw.get("buttons") or []
    if 1 < len(buttons) <= 5:  # Nobody listens to a list of sixteen talukas. The name is enough.
        lines.append(" ".join(_KEY[language].format(label=b["label"], n=n) for n, b in enumerate(buttons, 1)))
    return lines


def ring(repo: DatabaseRepository, cfg: Settings, *, owner: str, phone: str, message_id: str, language: str, open_question: dict[str, Any] | None) -> str:
    """Rings, and returns what WhatsApp answers. The same message again never rings twice."""
    if not is_possible(cfg, phone):
        return NO_CALL[language]
    ticket = hashlib.sha256(f"call|{message_id}".encode()).hexdigest()[:40]
    lines = [_HELLO[language], *([_GO_ON[language], *lines_of(open_question, language)] if open_question else [START[language]])]
    if not store.put_once(repo, TICKET, ticket, {"owner": owner, "language": language, "lines": lines}):
        return RINGING[language]
    if not _often.consume_attempt(owner)[0]:
        return NO_CALL[language]
    for line in lines:
        spoken(cfg, line, language)  # Makes the sounds before it rings: a trial account of Twilio waits only 5 seconds.
    digits = re.sub(r"\D", "", phone)
    try:
        answer = httpx.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{cfg.twilio_account_sid}/Calls.json",
            data={
                "To": f"+{digits}", "From": cfg.twilio_from_number,
                "Url": f"{cfg.public_base_url.strip().rstrip('/')}/api/extensions/channels/call/start?ticket={ticket}",
            },
            auth=(cfg.twilio_account_sid, cfg.twilio_auth_token), timeout=10.0,
        )
    except httpx.TimeoutException:
        return RINGING[language]  # No clear answer. It may be ringing, so it is not tried again.
    except httpx.HTTPError as exc:
        logger.error("Twilio could not be reached for a call (%s)", type(exc).__name__)
        return NO_CALL[language]
    if not answer.is_success:
        try:
            code = answer.json().get("code")
        except ValueError:
            code = None
        logger.error("Twilio refused a call (HTTP %d, code %s)", answer.status_code, code)
        return NO_CALL[language]
    return RINGING[language]
