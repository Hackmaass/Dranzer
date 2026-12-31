"""Every message is a complaint in the making: WhatsApp, SMS, a phone call or a mail is one turn of the citizen's chat.

``receive`` finds the person, hands the words, voice, photo or place to ``chat_service`` and writes the reply as plain text.
What the app shows as buttons becomes a numbered list, and "2" is a tap on the second one. News about a case goes back the
way the person wrote to us. The ways in: ``router.py`` (WhatsApp gateway, Twilio) and ``mail.py`` (Gmail).
"""

from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import logging
import re
import threading
from typing import Any, Literal
import uuid

from app.config import Settings
from app.db import DatabaseRepository
from app.extensions import messages, store
from app.extensions.channels import calls
from app.extensions.escalation import hides_words
from app.extensions.hooks import on
from app.schemas import ChatRequest
from app.security import AuthenticatedUser, OfficerLoginRateLimiter, citizen_account_of, mask_contact, to_auth_uuid
from app.services import chat_service, chat_words, sarvam_service
from app.services.holds import is_private
from app.services.media_service import sniff_image_content_type
from app.services.notification_service import PENDING
from app.services.phone_numbers import normalize_e164_phone

logger = logging.getLogger(__name__)
Way = Literal["whatsapp", "sms", "call", "email"]
PERSON, OUTBOX = "channel", "channel_outbox"  # Kinds in the store: how we reach a person; WhatsApp news that waits.
_per_person = OfficerLoginRateLimiter(max_attempts=40, window_seconds=600)  # Also ends a talk between two machines.
_together = OfficerLoginRateLimiter(max_attempts=600, window_seconds=600)
_worker = ThreadPoolExecutor(max_workers=8, thread_name_prefix="channels")

# ------------------------------------------------------------------ our own few sentences
WELCOME = (
    "तक्रारसाथी, नांदेड जिल्हा. हे उत्तर संगणक देतो.\n"
    "मराठीसाठी लिहा: मराठी. हिंदी के लिए लिखिए: हिंदी. For English, write: English."
)
PLACE = {
    "mr": "तुमचं ठिकाण पाठवा: 📎 दाबा, मग Location. किंवा गाव आणि जवळची खूण लिहा.",
    "hi": "अपनी जगह भेजिए: 📎 दबाइए, फिर Location. या गाँव और पास की कोई पहचान लिखिए।",
    "en": "Please send your location: tap 📎, then Location. Or write the village and a landmark.",
}
CHOOSE = {"mr": "उत्तरासाठी क्रमांक पाठवा:", "hi": "जवाब के लिए नंबर भेजिए:", "en": "Send the number of your answer:"}
NUMBER = {"mr": "तक्रार क्रमांक", "hi": "शिकायत नंबर", "en": "Complaint number"}
SORRY = {
    "mr": "आत्ता काहीतरी अडचण आली. थोड्या वेळाने पुन्हा पाठवा.",
    "hi": "अभी कुछ दिक्कत आ गई। थोड़ी देर में फिर भेजिए।",
    "en": "Something went wrong here. Please send it again in a few minutes.",
}
CANNOT_READ = {
    "mr": "मला शब्द, आवाज, फोटो आणि ठिकाण समजतं. कृपया त्यातलं काही पाठवा.",
    "hi": "मैं शब्द, आवाज़, फ़ोटो और जगह समझ सकता हूँ। कृपया इनमें से कुछ भेजिए।",
    "en": "I understand words, voice messages, photos and a location. Please send one of these.",
}

_NAMES = {
    "मराठी": "mr", "marathi": "mr", "हिंदी": "hi", "हिन्दी": "hi", "hindi": "hi", "english": "en", "इंग्रजी": "en", "अंग्रेज़ी": "en",
    "अंग्रेजी": "en",
}
# Small words that belong to only one of the two languages, in both scripts.
_MARATHI = set("आहे आहेत नाही नाहीये झाले झालं आणि मध्ये माझी माझं माझे आमच्या आमचं गावात येत पाणी कचरा रस्त्यावर खड्डा ahe aahe nahi zale zala madhe majhi amchya ani yet".split())
_HINDI = set("है हैं नहीं हो गया और में मेरी मेरा हमारे हमारी गाँव गांव रहा रही पानी कूड़ा सड़क गड्ढा hai hain nahin mein mera meri hamare gaya raha rahi kya sadak".split())


@dataclass(frozen=True)
class Message:
    way: Way
    sender: str  # The phone number, or the mail address.
    id: str
    text: str = ""
    name: str = ""
    audio: str = ""  # base64
    audio_type: str = ""
    audio_seconds: float | None = None
    photo: bytes = b""
    lat: float | None = None
    lng: float | None = None
    language: str = ""  # Already known, for example chosen with a key on the phone.
    owner: str = ""  # A call that this person asked for on WhatsApp: it belongs to the same account.
    thread: dict[str, str] = field(default_factory=dict)  # Mail only: so that the answer lands in the same conversation.


@dataclass(frozen=True)
class Reply:
    text: str
    language: str
    raw: dict[str, Any] = field(default_factory=dict)  # The helper's message, for the voice on the phone.
    sound: str = ""  # base64 MP3


# ------------------------------------------------------------------ who is it, and which language
def person_of(repo: DatabaseRepository, cfg: Settings, message: Message) -> AuthenticatedUser:
    """WhatsApp and the network vouch for the number, so it is the same account as after the code in the app.

    A caller's number and the sender of a mail can be made up. They get an identity of their own that opens nothing else:
    a new one for every call, and one for each address that writes.
    """
    if message.owner and (row := store.get(repo, PERSON, message.owner)):
        return _known(row["data"])
    name = " ".join(message.name.split())[:60] or "Citizen"
    if message.way in ("whatsapp", "sms"):
        try:
            phone = normalize_e164_phone(message.sender)
            return AuthenticatedUser(
                user_id=citizen_account_of(repo, phone, cfg), role="citizen", display_name=name, phone=phone, auth_type="registered")
        except ValueError:
            pass  # A short number or a sender name. It is served like an unchecked one.
    known_by = message.id.split("|")[0] if message.way == "call" else message.sender.strip().lower()
    secret = hmac.new(cfg.effective_citizen_pepper().encode(), f"{message.way}:{known_by}".encode(), hashlib.sha256).hexdigest()
    phone = None
    if message.way == "call":
        try:
            phone = normalize_e164_phone(message.sender)
        except ValueError:
            phone = None  # A hidden number.
    return AuthenticatedUser(
        user_id=str(uuid.uuid5(uuid.NAMESPACE_URL, secret)), role="citizen", display_name=name, contact_phone=phone, auth_type="unverified")


def _known(person: dict[str, Any]) -> AuthenticatedUser:
    return AuthenticatedUser(
        user_id=person["user_id"], role="citizen", display_name=person["name"], phone=person["phone"],
        auth_type="registered" if person["phone"] else "unverified",
    )


def named_language(text: str) -> str:
    return _NAMES.get(text.strip(" .!\n").lower(), "")


def language_of(text: str, before: str = "") -> str:
    """The language of these words. Few or unclear words keep the language of before."""
    if named := named_language(text):
        return named
    words = re.findall(r"[a-z]+|[\u0900-\u0963\u0970-\u097f]+", text.lower())
    marathi, hindi = sum(w in _MARATHI for w in words), sum(w in _HINDI for w in words)
    if "ळ" in text:
        marathi += 1
    indian = any("\u0900" <= letter <= "\u0963" for letter in text)
    if marathi != hindi and (indian or max(marathi, hindi) >= 2 or not before):
        return "mr" if marathi > hindi else "hi"
    if indian:
        return before if before in ("mr", "hi") else "mr"
    return before if before and len(words) < 5 else "en" if words else before or "mr"


# ------------------------------------------------------------------ the reply as text
def _buttons(repo: DatabaseRepository, owner: str) -> list[dict[str, str]]:
    _, state = repo.get_chat(owner) or (0, {"messages": []})
    last = next((m for m in reversed(state["messages"]) if m["from"] == "helper"), {})
    return last.get("buttons") or []


def _tapped(text: str, buttons: list[dict[str, str]]) -> str:
    """The button that a number or its exact words stand for. One button alone has no number: "4" may be the answer itself."""
    said = text.strip(" .)\n")
    if len(buttons) > 1 and re.fullmatch(r"\d{1,2}", said) and 1 <= int(said) <= len(buttons):
        return buttons[int(said) - 1]["id"]
    return next((b["id"] for b in buttons if b["label"].lower() == said.lower()), "")


def written(message: dict[str, Any], language: str, way: Way) -> str:
    # With a summary card, ``say`` is the sentence that also holds the facts of the card.
    lines = [message.get("say") or message["text"] if message.get("draft") else message["text"]]
    if message.get("needs") == "location":
        lines = [PLACE[language]]
    lines += [f"{help['number']}: {help['label']}" for help in message.get("help") or []]
    if case := message.get("case"):
        lines.append(f"{NUMBER[language]}: {case['grievance_id']}")
    buttons = message.get("buttons") or []
    if len(buttons) > 1 and not (way == "sms" and len(buttons) > 5):  # Sixteen talukas are many SMS. The name is enough.
        lines += ["", CHOOSE[language], *(f"{n}. {b['label']}" for n, b in enumerate(buttons, 1))]
    return "\n".join(lines)


# ------------------------------------------------------------------ one message
def receive(repo: DatabaseRepository, cfg: Settings, message: Message) -> Reply | None:
    """One message in, one reply out. None: there is nothing to say. Never fails: the person always gets an answer."""
    language = message.language or language_of(message.text)
    if not _together.consume_attempt("all")[0] or not _per_person.consume_attempt(f"{message.way}:{message.owner or message.sender}")[0]:
        logger.warning("Too many messages by %s. This one gets no answer.", message.way)
        return None
    try:
        user = person_of(repo, cfg, message)
        owner = to_auth_uuid(user.user_id)
        row = store.get(repo, PERSON, owner)
        known: dict[str, Any] = row["data"] if row else {}
        language = message.language or _language(cfg, message, known.get("language", ""))
        if message.way != "call":
            store.put(repo, PERSON, owner, {
                "seen": datetime.now(timezone.utc).isoformat(), **known, "way": message.way, "to": message.sender, "language": language,
                "user_id": user.user_id, "name": user.display_name, "phone": user.phone, "thread": message.thread,
            })
        reply = _answer(repo, cfg, message, user, owner, language)
        if not known and message.way != "call":
            reply = Reply(f"{WELCOME}\n\n{reply.text}", language, reply.raw, reply.sound)
        return reply
    except Exception as exc:  # Also a refusal such as "too many photos". The log names the kind, never the words.
        logger.error("A message by %s could not be answered (%s)", message.way, type(exc).__name__)
        return Reply(SORRY[language], language)


def _language(cfg: Settings, message: Message, before: str) -> str:
    if message.text:
        return language_of(message.text, before)
    if message.audio and not before:  # The first words of a stranger are spoken: ask the listener which language it is.
        heard = sarvam_service.transcribe(cfg, base64.b64decode(message.audio), _sound_type(message), "", seconds=message.audio_seconds)
        return heard.language if heard and heard.language else "mr"
    return before or "mr"


def _sound_type(message: Message) -> str:
    return message.audio_type.split(";")[0].strip().lower()


def _answer(
    repo: DatabaseRepository, cfg: Settings, message: Message, user: AuthenticatedUser, owner: str, language: str
) -> Reply:
    from app.routers.media import keep_photo

    if named_language(message.text) and not message.photo:
        return Reply(_with_hint(cfg, message, chat_words.pick("greet", language, []), language), language)
    key = hashlib.sha256(f"{message.way}|{message.id}".encode()).hexdigest()[:40]
    said: dict[str, Any] = {"text": message.text[:4000]}

    def ask(id: str, speak: bool = False, **said: Any) -> tuple[dict[str, Any], str]:
        turn = chat_service.answer(ChatRequest(message_id=id, language=language, speak=speak, **said), user, cfg, repo, in_app=False)  # type: ignore[arg-type]
        return next(m for m in reversed(turn["messages"]) if m["from"] == "helper"), (turn["speech"] or {}).get("audio_base64", "")

    if message.way == "whatsapp" and user.phone and not message.photo and calls.is_asked(message.text):
        open_question = _open_question(repo, owner)
        if open_question and open_question.get("needs") == "location" and calls.is_possible(cfg, user.phone):
            open_question, _ = ask(f"{key}-p", button="here", place_refused=True)  # Nobody can send a map by voice.
        text = calls.ring(
            repo, cfg, owner=owner, phone=user.phone, message_id=message.id, language=language, open_question=open_question)
        return Reply(text, language)
    if message.photo:
        said["attachment_id"], _ = keep_photo(repo, cfg, user, message.photo, sniff_image_content_type(message.photo))
    elif message.audio:
        said = {"audio_base64": message.audio, "audio_mime_type": message.audio_type or None, "audio_seconds": message.audio_seconds}
    elif message.lat is not None:
        said = {"button": "here", "lat": message.lat, "lng": message.lng}
    elif button := _tapped(message.text, _buttons(repo, owner)):
        said = {"button": button}
    elif not message.text.strip():
        return Reply(CANNOT_READ[language], language)
    speak = bool(message.audio) and message.way == "whatsapp"  # Who speaks to us may not read well.
    raw, sound = ask(key, speak, **said)
    if raw.get("needs") == "location" and message.way != "whatsapp":
        raw, sound = ask(f"{key}-p", button="here", place_refused=True)  # No map here, so it asks for the place in words.
    text = written(raw, language, message.way)
    if message.owner and raw.get("case"):  # Filed during the call. The number also comes in writing.
        gid = raw["case"]["grievance_id"]
        _queue(repo, cfg, gid, str(user.phone), written(raw, language, "whatsapp"), f"FILED:{gid}")
    return Reply(text if raw.get("case") else _with_hint(cfg, message, text, language), language, raw, sound)


def _with_hint(cfg: Settings, message: Message, text: str, language: str) -> str:
    offered = message.way == "whatsapp" and calls.is_possible(cfg, message.sender)
    return f"{text}\n\n{calls.HINT[language]}" if offered else text


def _open_question(repo: DatabaseRepository, owner: str) -> dict[str, Any] | None:
    """What the helper asked last about an unfinished complaint."""
    _, state = repo.get_chat(owner) or (0, None)
    if not state or not state["draft"] or state["step"] in ("", "hello", "stopped"):
        return None
    return next((m for m in reversed(state["messages"]) if m["from"] == "helper" and not m.get("case")), None)


# ------------------------------------------------------------------ news goes back the same way
def _protected(repo: DatabaseRepository, message: dict[str, Any]) -> bool:
    """Other people may see the phone. The person can still ask, and then the chat answers."""
    case = repo.get_grievance((message.get("case") or {}).get("grievance_id", ""))
    return not case or bool(hides_words(case) or is_private(case) or case.get("identity_hiding"))


def tell_news(repo: DatabaseRepository, cfg: Settings, owner: str) -> int:
    """The chat itself notices what changed on a case. Here its new sentences leave the server. Returns how many."""
    row = store.get(repo, PERSON, owner)
    if not row or cfg.contacts_everyone and messages._night():
        return 0  # At night it waits for the check in the morning.
    person = row["data"]
    user = _known(person)
    language, way = person["language"], person["way"]
    talk = chat_service.history(user, language, cfg, repo)
    news = [m for m in talk if m["id"].startswith("news-") and m["at"] > person["seen"]]
    if not news:
        return 0
    store.change(repo, PERSON, owner, lambda data: {**data, "seen": max(m["at"] for m in news)})
    count = 0
    for item in news:
        if _protected(repo, item):
            continue
        gid, text, key = item["case"]["grievance_id"], written(item, language, way), f"NEWS:{item['id']}"
        if way == "whatsapp":
            count += _queue(repo, cfg, gid, person["to"], text, key)
        else:
            channel = messages.SMS if way == "sms" else messages.MAIL
            count += messages._send(repo, cfg, gid=gid, channel=channel, to=person["to"], text=text, key=key,
                                    subject=f"Takrarsathi {gid}", allowed=way == "email" or cfg.may_contact(person["to"]))
    return count


def _queue(repo: DatabaseRepository, cfg: Settings, gid: str, to: str, text: str, key: str) -> bool:
    """The gateway fetches it (``/whatsapp/outbox``) and says when it is sent."""
    really = cfg.is_live and cfg.may_contact(to)
    with repo.transaction():
        row = repo.create_notification(
            grievance_id=gid, channel=messages.WHATSAPP, recipient_masked=mask_contact(to), message_body=text,
            status=PENDING if really else messages.SIMULATED, dedupe_key=key,
        )
        if row and really:
            store.put(repo, OUTBOX, str(row["id"]), {"to": to, "text": text, "waits": True}, grievance_id=gid)
    return bool(row)


def _soon(repo: DatabaseRepository, cfg: Settings, case: dict[str, Any]) -> None:
    vault = repo.get_citizen_vault(str(case["vault_id"])) if case.get("vault_id") else None
    owner = str((vault or {}).get("auth_user_id") or "")
    if owner and store.get(repo, PERSON, owner):
        repo.after_commit(lambda: _worker.submit(_quietly, repo, cfg, owner))


def _quietly(repo: DatabaseRepository, cfg: Settings, owner: str) -> None:
    try:
        tell_news(repo, cfg, owner)
    except Exception as exc:
        logger.error("News could not be told (%s). The next check tries again.", type(exc).__name__)


@on("status_changed")
def _changed(repo: DatabaseRepository, cfg: Settings, case: dict[str, Any], _before: str) -> None:
    _soon(repo, cfg, case)


@on("sweep")
def _sweep(repo: DatabaseRepository, cfg: Settings, _now: datetime) -> None:
    """Also what has no change of status: a question of an officer, a missed deadline, a reminder."""
    # ponytail: one look per person every five minutes. With thousands of people, keep a list of the changed cases instead.
    since = datetime.now(timezone.utc) - timedelta(days=cfg.chat_keep_days)
    for row in store.find(repo, PERSON):
        if row["updated_at"] >= since:
            _quietly(repo, cfg, row["key"])


def finish() -> None:
    """For tests: wait until everything that was started is done."""
    everyone = threading.Barrier(_worker._max_workers)  # Empty jobs alone could overtake one that still runs.
    for job in [_worker.submit(everyone.wait, 20) for _ in range(_worker._max_workers)]:
        job.result(timeout=20)
