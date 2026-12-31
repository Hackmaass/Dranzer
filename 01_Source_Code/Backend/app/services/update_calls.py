"""Outgoing update calls: Twilio rings, Sarvam speaks, and the citizen answers by voice or with key 1 or 2.

Separate from the friend's calls (``dispatch_custom_outreach`` and ``/voice-gather``). Only our fixed sentences are read, in
the language of the case, never an officer's note and never a name. One row with the channel CALL is one call, and its
status says what really happened. In mock mode nobody is called.
"""

from __future__ import annotations

from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import logging
import re
import threading
from typing import Any
from xml.sax.saxutils import escape, quoteattr

import httpx

from app.config import Settings
from app.db import DatabaseRepository
from app.extensions import clock
from app.security import clean_place, mask_contact, scrub_pii
from app.services import ai_log, chat_words, voice_store
from app.services.audit_service import record_audit_events
from app.services.chat_rules import fold, guess_intent
from app.services.district import DISTRICT
from app.services.local_names import service_name
from app.services.notification_service import PENDING, UNKNOWN, was_refused
from app.services.open_links import contact_of, in_words, update_sentence
from app.services.stages import FIXED_STATUSES, stage_of

logger = logging.getLogger(__name__)

CHANNEL = "CALL"
SIMULATED = "SIMULATED_SENT"
CALLING = "CALLING"  # Twilio took the call. It rings, or somebody talks.
ANSWERED = "ANSWERED"  # Somebody picked up.
NOT_REACHED = "NOT_REACHED"  # Busy, switched off, or nobody picked up.
FAILED = "FAILED"  # Twilio could not be reached, so no phone rang.
MOST_TURNS = 2  # An unclear answer is asked about once more. Then the app is the place to answer.

# Twilio's own voices, for when Sarvam has no sound ready (https://www.twilio.com/docs/voice/twiml/say/text-speech).
_TWILIO_VOICES = {"mr": "Google.mr-IN-Wavenet-B", "hi": "Google.hi-IN-Wavenet-B", "en": "Google.en-IN-Wavenet-E"}
_SAID_ONE = {"1", "one", "ek", "एक"}
_SAID_TWO = {"2", "two", "to", "don", "do", "दोन", "दो"}

_ringer = ThreadPoolExecutor(max_workers=4, thread_name_prefix="update-call")
_sounds: OrderedDict[str, bytes] = OrderedDict()  # ponytail: in memory, which matches the enforced single worker.
_guard = threading.Lock()


class CallRefused(ValueError):
    """Nobody may be called. The message is for the officer."""


def _hour_in_india() -> int:
    return datetime.now(chat_words.INDIA).hour


# ------------------------------------------------------------------ may we, and what do we say
def question_of(case: dict[str, Any]) -> str:
    """What the call asks: "fixed", "place", "since", or nothing."""
    return "fixed" if stage_of(case) == "fixed" else str((case.get("case_notes") or {}).get("question") or "")


def why_not(repo: DatabaseRepository, settings: Settings, case: dict[str, Any], vault: dict[str, Any] | None) -> str | None:
    """The reason why nobody may be called about this case, or None."""
    contact = contact_of(repo, case, vault)
    if case["sensitive"] or case["identity_hiding"]:
        return "A private case, or one with a hidden name, is never called."
    if not contact["checked"]:
        return "Only a number that was checked with a code by SMS may be called."
    if stage_of(case) == "closed" or case["ai_auto_closed"]:
        return "This case is closed. There is nothing to tell or to ask."
    if not settings.is_live:
        return None  # Only simulated.
    if not settings.has_twilio_calls:
        return "The server has no complete Twilio settings, so it cannot call."
    if not settings.may_contact(vault["phone"]):
        return "In the first phase only the numbers in TEST_CONTACTS are called."
    if settings.contacts_everyone and not 8 <= _hour_in_india() < 21:
        return "It is night. Calls are made between 8 in the morning and 9 in the evening."
    return None


def words_of(case: dict[str, Any], category: dict[str, Any], language: str, *, now: datetime) -> list[str]:
    hello = chat_words.pick("call_hello", language, [], district=getattr(DISTRICT.name, language))
    ask = question_of(case)
    if ask in ("place", "since"):
        return [hello, chat_words.pick(f"officer_asks_{ask}", language, [], service=service_name(category, language))]
    news = update_sentence(case, category, language, now=now)
    return [hello, news, chat_words.pick("call_keys" if ask == "fixed" else "call_bye", language, [])]


# ------------------------------------------------------------------ making the call
def call(repo: DatabaseRepository, settings: Settings, case: dict[str, Any]) -> dict[str, Any]:
    """Ring the citizen about the newest change. Every change is called about once; only a call that certainly did not
    get through can be made again."""
    vault = repo.get_citizen_vault(str(case["vault_id"])) if case.get("vault_id") else None
    reason = why_not(repo, settings, case, vault)
    if reason:
        raise CallRefused(reason)
    gid, language, ask = case["grievance_id"], in_words(case), question_of(case)
    category = repo.get_category(case["category_id"])
    if not category:
        raise CallRefused("The complaint type could not be found, so nobody was called.")
    words = "\n".join(words_of(case, category, language, now=clock.now(repo)))
    key = f"{gid}:{CHANNEL}:{stage_of(case)}:{ask}:{int(case.get('dispute_count') or 0)}"
    with repo.transaction():
        # Saved before it rings, so a crash or a second press can never call twice.
        row = repo.create_notification(
            grievance_id=gid, channel=CHANNEL, recipient_masked=mask_contact(vault["phone"]), message_body=words,
            status=PENDING if settings.is_live else SIMULATED, dedupe_key=key,
        )
        if not row:
            row = repo.get_notification(dedupe_key=key)
            if not row:
                raise CallRefused("Could not confirm the call record. Please try again in a moment.")
            did_not_arrive = was_refused(row["status"]) or row["status"] in (NOT_REACHED, FAILED)
            if not (did_not_arrive and settings.is_live and repo.update_notification_status(str(row["id"]), PENDING, only_from=row["status"])):
                raise CallRefused("The citizen was already called about this. After the next change you can call again.")
            row = {**row, "status": PENDING}
        record_audit_events(repo, gid, [ai_log.update_call(ask, live=settings.is_live)])
        if settings.is_live:
            repo.after_commit(lambda: _ringer.submit(_ring, repo, settings, row, vault["phone"], ask, language))
    return repo.get_notification(notification_id=str(row["id"])) or row


def call_by_itself(repo: DatabaseRepository, settings: Settings, case: dict[str, Any]) -> None:
    """After "Resolved" the citizen is asked without an officer's help. Only in live mode, and never a reason to fail."""
    if not settings.is_live:
        return
    try:
        call(repo, settings, case)
    except CallRefused as reason:
        logger.info("No update call about %s: %s", case["grievance_id"], reason)
    except Exception as exc:
        logger.error("The update call about %s failed (%s)", case["grievance_id"], type(exc).__name__)


def _ring(repo: DatabaseRepository, settings: Settings, row: dict[str, Any], phone: str, ask: str, language: str) -> None:
    call_id = str(row["id"])
    base = settings.public_base_url.strip().rstrip("/")
    digits = re.sub(r"\D", "", phone)
    try:
        twiml = _twiml(settings, call_id, row["message_body"].split("\n"), ask, language, turn=1)  # Makes the sounds first.
        answer = httpx.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{settings.twilio_account_sid}/Calls.json",
            data={
                "From": settings.twilio_from_number,
                "To": f"+91{digits}" if len(digits) == 10 else f"+{digits}",
                "Twiml": twiml,
                "Timeout": "25",  # Hang up before a mailbox answers.
                "StatusCallback": f"{base}/api/calls/{call_id}/ended",
            },
            auth=(settings.twilio_account_sid, settings.twilio_auth_token),
            timeout=10.0,
        )
        outcome = CALLING if answer.is_success else f"LIVE_FALLBACK_{answer.status_code}" if answer.is_client_error else UNKNOWN
    except (httpx.ConnectError, httpx.ConnectTimeout):
        outcome = FAILED
    except httpx.HTTPError:
        outcome = UNKNOWN  # No clear answer. The phone may be ringing, so it is never repeated.
    except Exception as exc:
        logger.error("Update call %s could not start (%s)", call_id, type(exc).__name__)
        outcome = FAILED
    try:
        repo.update_notification_status(call_id, outcome, only_from=PENDING)
    except Exception as exc:
        logger.error("Could not save outcome for update call %s (%s)", call_id, type(exc).__name__)


# ------------------------------------------------------------------ the sound
def sound(name: str) -> bytes | None:
    with _guard:
        return _sounds.get(name)


def _sound_of(settings: Settings, text: str, language: str) -> str | None:
    """The name of the MP3 with Sarvam's voice, or None when Twilio's own voice has to speak."""
    name = voice_store.name_of(text, language)
    if sound(name):
        return name
    mp3 = voice_store.speak(settings, text, language)
    if not mp3:
        return None
    with _guard:
        _sounds[name] = mp3
        while len(_sounds) > 300:
            _sounds.popitem(last=False)
    return name


def spoken(settings: Settings, text: str, language: str, *, make: bool = True) -> str:
    """One sentence as TwiML: Sarvam's voice, or Twilio's own when Sarvam has none ready.

    Without ``make`` only a sound that is there already counts, for answers that cannot wait."""
    name = voice_store.name_of(text, language)
    name = _sound_of(settings, text, language) if make else name if sound(name) else None
    if name:
        return f"<Play>{settings.public_base_url.strip().rstrip('/')}/api/calls/sounds/{name}.mp3</Play>"
    return f'<Say language="{language}-IN" voice="{_TWILIO_VOICES[language]}">{escape(chat_words.aloud(text))}</Say>'


def _twiml(settings: Settings, call_id: str, lines: list[str], ask: str, language: str, *, turn: int) -> str:
    base = settings.public_base_url.strip().rstrip("/")
    said = "".join(spoken(settings, text, language) for text in lines)
    if not ask:
        return f"<Response>{said}</Response>"
    action = quoteattr(f"{base}/api/calls/{call_id}/answer?ask={ask}&language={language}&turn={turn}")
    return (
        f'<Response><Gather input="{"dtmf speech" if ask == "fixed" else "speech"}" language="{language}-IN" numDigits="1" '
        f'timeout="7" speechTimeout="auto" actionOnEmptyResult="true" method="POST" action={action}>{said}</Gather></Response>'
    )


# ------------------------------------------------------------------ the answer
def _is_fixed(digits: str, speech: str) -> bool | None:
    """None: not clear. A case is never closed or opened on a guess."""
    words = fold(speech).strip(" .")
    if digits == "1" or words in _SAID_ONE:
        return True
    if digits == "2" or words in _SAID_TWO:
        return False
    meaning = guess_intent(speech, "fixed") if words else ""
    return {"fixed": True, "yes": True, "not_fixed": False, "no": False}.get(meaning)


def hear(
    repo: DatabaseRepository, settings: Settings, row: dict[str, Any], *, ask: str, language: str, digits: str, speech: str, turn: int
) -> str:
    """What the citizen said or pressed. Returns what the voice says next."""
    from app.agents import case_officer
    from app.services import missing_detail
    from app.services.case_lifecycle import LifecycleError, confirm_fixed, reopen_for_citizen

    call_id = str(row["id"])
    picked_up(repo, call_id)
    case = repo.get_grievance(row["grievance_id"])
    vault = repo.get_citizen_vault(str(case["vault_id"])) if case.get("vault_id") else None
    who = (vault or {}).get("anonymized_alias") or "citizen"

    def say(*kinds: str, again: bool = False) -> str:
        lines = [chat_words.pick(kind, language, []) for kind in kinds]
        return _twiml(settings, call_id, lines, ask if again else "", language, turn=turn + 1)

    if ask == "fixed":
        fixed = _is_fixed(digits, speech)
        if fixed is None:
            return say("call_unclear", again=True) if turn < MOST_TURNS else say("call_bye")
        try:
            if fixed:
                confirm_fixed(
                    repo, case, who=who, action="CITIZEN_CONFIRMED_BY_PHONE", via=" by phone",
                    summary="The citizen said in the update call that it is fixed.",
                )
            elif case["status"] in (*FIXED_STATUSES, "Closed"):
                reopen_for_citizen(
                    repo, case, who=who, action="CITIZEN_DISPUTED_BY_PHONE", via=" by phone",
                    reason="The citizen said in the update call that it is not fixed.",
                )
                case_officer.wake(repo, settings, case["grievance_id"], case_officer.DISPUTED)
            elif case["status"] != "Disputed":
                return say("call_bye")  # Somebody works on it again. Twilio repeats a request when our answer got lost.
        except LifecycleError:
            return say("call_bye")
        return say("fixed_thanks" if fixed else "reopened")
    names, phones = ([value] if value else [] for value in ((vault or {}).get("full_name"), (vault or {}).get("phone")))
    told = clean_place(scrub_pii(speech, known_phones=phones), known_names=names)
    if not told:
        return say(f"call_unclear_{ask}", again=True) if turn < MOST_TURNS else say("call_bye")
    if not missing_detail.save(repo, case, told, who=who, action="CITIZEN_ANSWERED_BY_PHONE"):
        return say("call_bye")
    return say("detail_saved")


def picked_up(repo: DatabaseRepository, call_id: str) -> None:
    _move_on(repo, call_id, ANSWERED)


def ended(repo: DatabaseRepository, call_id: str, call_status: str) -> None:
    """Twilio's last word about the call: completed, busy, no-answer, failed or canceled."""
    _move_on(repo, call_id, ANSWERED if call_status == "completed" else NOT_REACHED)


def _move_on(repo: DatabaseRepository, call_id: str, outcome: str) -> None:
    # The report can arrive before our own note that Twilio took the call, or after a lost answer.
    for before in (CALLING, PENDING, UNKNOWN):
        if repo.update_notification_status(call_id, outcome, only_from=before):
            return
