"""The doors: the WhatsApp gateway (``/whatsapp`` in this repository) with its secret, and Twilio with its signature."""

from __future__ import annotations

import base64
import binascii
from concurrent.futures import Future, TimeoutError as StillWorking
import hmac
import logging
import re
import threading
import time
from typing import Literal
from xml.sax.saxutils import quoteattr

from fastapi import APIRouter, Depends, Form, Header, HTTPException, Query, Response, status
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.extensions import messages, store
from app.extensions.channels import OUTBOX, SORRY, Message, Reply, _worker, receive
from app.routers.grievances import verify_twilio_request
from app.security import AuthenticatedUser, require_officer
from app.services import chat_words
from app.services.access import require_supervisor
from app.services.notification_service import PENDING
from app.services.update_calls import spoken

logger = logging.getLogger(__name__)
router = APIRouter(tags=["channels"])
_gateway: dict[str, float] = {}  # When the gateway last asked for news. In memory, like the single worker.


# ------------------------------------------------------------------ WhatsApp
def gateway_only(authorization: str = Header(default=""), cfg: Settings = Depends(get_settings)) -> None:
    """Whoever holds the secret speaks for every number, so a short one opens nothing."""
    secret = cfg.whatsapp_gateway_secret.strip()
    if len(secret) < 24:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    if not hmac.compare_digest(authorization.encode(), f"Bearer {secret}".encode()):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="The secret is not right.")


class WhatsAppIn(BaseModel):
    id: str = Field(min_length=4, max_length=200)
    phone: str = Field(min_length=5, max_length=20)
    name: str = Field(default="", max_length=200)
    text: str = Field(default="", max_length=70_000)
    audio_base64: str = Field(default="", max_length=8_000_000)
    audio_type: str = Field(default="", max_length=60)
    audio_seconds: float | None = Field(default=None, ge=0)
    photo_base64: str = Field(default="", max_length=14_000_000)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)


class WhatsAppOut(BaseModel):
    text: str = ""
    audio_base64: str = ""


class Outbox(BaseModel):
    sent: list[str] = Field(default_factory=list, max_length=100)
    failed: list[str] = Field(default_factory=list, max_length=100)


@router.post("/whatsapp", dependencies=[Depends(gateway_only)])
def whatsapp(body: WhatsAppIn, cfg: Settings = Depends(get_settings), repo: DatabaseRepository = Depends(get_repo)) -> WhatsAppOut:
    try:
        photo = base64.b64decode(body.photo_base64, validate=True)
    except binascii.Error:
        raise HTTPException(status_code=422, detail="The photo is not valid base64.") from None
    if body.audio_seconds and body.audio_seconds > 120:
        body = body.model_copy(update={"audio_base64": "", "audio_seconds": None})  # The chat takes two minutes at most.
    reply = receive(repo, cfg, Message(
        way="whatsapp", sender=body.phone, id=body.id, text=body.text, name=body.name, audio=body.audio_base64,
        audio_type=body.audio_type, audio_seconds=body.audio_seconds, photo=photo, lat=body.lat, lng=body.lng,
    ))
    return WhatsAppOut(text=reply.text, audio_base64=reply.sound) if reply else WhatsAppOut()


@router.post("/whatsapp/outbox", dependencies=[Depends(gateway_only)])
def whatsapp_outbox(body: Outbox, repo: DatabaseRepository = Depends(get_repo)) -> dict:
    """The gateway says what it has sent, and gets what still waits. A lost answer means that the message is offered again."""
    _gateway["seen"] = time.time()
    for ids, outcome in ((body.sent, messages.SENT), (body.failed, messages.FAILED)):
        for id in ids:
            if store.get(repo, OUTBOX, id):
                store.put(repo, OUTBOX, id, {"waits": False})  # The number and the words are not kept any longer.
                repo.update_notification_status(id, outcome, only_from=PENDING)
    waiting = [row for row in store.find(repo, OUTBOX) if row["data"]["waits"]][:20]
    return {"messages": [{"id": row["key"], "phone": row["data"]["to"], "text": row["data"]["text"]} for row in waiting]}


# ------------------------------------------------------------------ SMS
@router.post("/sms", dependencies=[Depends(verify_twilio_request)])
def sms(
    From: str = Form(max_length=40), Body: str = Form(default="", max_length=4000), MessageSid: str = Form(min_length=4, max_length=64),
    cfg: Settings = Depends(get_settings), repo: DatabaseRepository = Depends(get_repo),
) -> Response:
    """The answer follows as an SMS of its own, because Twilio waits only 15 seconds."""
    _worker.submit(_answer_sms, repo, cfg, Message(way="sms", sender=From, id=MessageSid, text=Body))
    return _xml("")


def _answer_sms(repo: DatabaseRepository, cfg: Settings, message: Message) -> None:
    reply = receive(repo, cfg, message)
    if not reply:
        return
    if not (cfg.is_live and messages.can_sms(cfg) and cfg.may_contact(message.sender)):
        logger.info("An SMS was read. No answer went out: messages are not live, or the number is not in TEST_CONTACTS.")
        return
    outcome = messages._twilio(cfg, messages.SMS, message.sender, reply.text)
    if outcome != messages.SENT:
        logger.error("The answer to an SMS did not go out (%s)", outcome)


# ------------------------------------------------------------------ a phone call
_ASK_LANGUAGE = {
    "mr": "नमस्कार! तक्रारसाथी, नांदेड जिल्हा. मराठीसाठी एक दाबा.", "hi": "हिंदी के लिए दो दबाइए।", "en": "For English, press three.",
}
_START = {
    "mr": "हा संगणकाचा आवाज आहे. कुणाला धोका असेल तर 1 1 2 वर फोन करा. आता सांगा, काय अडचण आहे?",
    "hi": "यह कंप्यूटर की आवाज़ है। किसी को ख़तरा हो तो 1 1 2 पर फ़ोन कीजिए। अब बताइए, क्या दिक्कत है?",
    "en": "This is a computer voice. If somebody is in danger, call 1 1 2. Now tell me, what is the problem?",
}
_KEY = {"mr": "{label}: {n} दाबा.", "hi": "{label}: {n} दबाइए।", "en": "{label}: press {n}."}
_NOT_HEARD = {"mr": "मला ऐकू आलं नाही. पुन्हा सांगाल का?", "hi": "मुझे सुनाई नहीं दिया। फिर से बताएँगे?", "en": "I did not hear you. Can you say it again?"}
_NOTE = {"mr": "तुमचा तक्रार क्रमांक लिहून घ्या.", "hi": "अपना शिकायत नंबर लिख लीजिए।", "en": "Please write down your complaint number."}
_BYE = {"mr": "धन्यवाद!", "hi": "धन्यवाद!", "en": "Thank you. Goodbye."}
_MOST_TURNS, _MOST_WAITS, _PATIENCE = 16, 4, 9.0  # Twilio hangs up when an answer takes 15 seconds.
_thinking: dict[str, Future[Reply | None]] = {}
_guard = threading.Lock()
Language = Literal["mr", "hi", "en"]


def _xml(inside: str) -> Response:
    return Response(content=f'<?xml version="1.0" encoding="UTF-8"?><Response>{inside}</Response>', media_type="application/xml")


def _door(cfg: Settings, **more: str | int) -> str:
    query = "&".join(f"{name}={value}" for name, value in more.items())
    return quoteattr(f"{cfg.public_base_url.strip().rstrip('/')}/api/extensions/channels/call/turn?{query}")


def _listen(cfg: Settings, lines: list[str], language: str, turn: int, silent: int = 0) -> Response:
    said = "".join(spoken(cfg, line, language) for line in lines)
    return _xml(
        f'<Gather input="dtmf speech" language="{language}-IN" numDigits="1" timeout="6" speechTimeout="auto" actionOnEmptyResult="true" '
        f'method="POST" action={_door(cfg, language=language, turn=turn, silent=silent)}>{said}</Gather>'
    )


@router.post("/call", dependencies=[Depends(verify_twilio_request)])
def call(cfg: Settings = Depends(get_settings)) -> Response:
    asked = "".join(spoken(cfg, text, language) for language, text in _ASK_LANGUAGE.items())
    return _xml(f'<Gather input="dtmf" numDigits="1" timeout="6" actionOnEmptyResult="true" method="POST" action={_door(cfg, turn=0)}>{asked}</Gather>')


@router.post("/call/turn", dependencies=[Depends(verify_twilio_request)])
def call_turn(
    CallSid: str = Form(min_length=4, max_length=64), From: str = Form(default="", max_length=40),
    Digits: str = Form(default="", max_length=4), SpeechResult: str = Form(default="", max_length=4000),
    language: Language = "mr", turn: int = Query(default=0, ge=0, le=50), silent: int = Query(default=0, ge=0, le=9),
    wait: int = Query(default=0, ge=0, le=9),
    cfg: Settings = Depends(get_settings), repo: DatabaseRepository = Depends(get_repo),
) -> Response:
    """One turn of the call: what the person said or pressed, and what the voice says next."""
    if turn == 0:
        chosen = {"2": "hi", "3": "en"}.get(Digits.strip(), "mr")
        return _listen(cfg, [_START[chosen]], chosen, 1)
    said, key = Digits.strip() or SpeechResult.strip(), f"{CallSid}|{turn}"
    if not wait and not said:
        if silent >= 2 or turn >= _MOST_TURNS:
            return _xml(spoken(cfg, _BYE[language], language))
        return _listen(cfg, [_NOT_HEARD[language]], language, turn, silent + 1)
    with _guard:
        job = _thinking.get(key)
        if not job:
            if wait:
                return _xml(spoken(cfg, SORRY[language], language))  # The server started anew in the middle of the call.
            for old in [k for k, done in _thinking.items() if done.done()][:-50]:
                del _thinking[old]
            job = _thinking[key] = _worker.submit(
                receive, repo, cfg, Message(way="call", sender=From, id=key, text=said, language=language))
    try:
        reply = job.result(timeout=_PATIENCE)
    except StillWorking:
        if wait >= _MOST_WAITS:
            return _xml(spoken(cfg, SORRY[language], language))
        moment = spoken(cfg, chat_words.pick("moment", language, []), language)
        return _xml(f'{moment}<Redirect method="POST">{_door(cfg, language=language, turn=turn, wait=wait + 1)[1:-1]}</Redirect>')
    if not reply:
        return _xml(spoken(cfg, SORRY[language], language))
    raw = reply.raw
    lines = [raw.get("say") or raw["text"]] if raw else [reply.text]
    lines += [f"{help['label']}: {' '.join(help['number'])}." for help in raw.get("help") or []]
    if case := raw.get("case"):
        number = " ".join(re.sub(r"\W", "", case["grievance_id"]))
        return _xml("".join(spoken(cfg, line, language) for line in (*lines, _NOTE[language], number, number, _BYE[language])))
    if turn >= _MOST_TURNS:
        return _xml("".join(spoken(cfg, line, language) for line in (*lines, _BYE[language])))
    buttons = raw.get("buttons") or []
    if 1 < len(buttons) <= 5:  # Nobody listens to a list of sixteen talukas. The name is enough.
        lines.append(" ".join(_KEY[language].format(label=b["label"], n=n) for n, b in enumerate(buttons, 1)))
    return _listen(cfg, lines, language, turn + 1)


# ------------------------------------------------------------------ for the head of the district
@router.get("/status")
def ways_in(officer: AuthenticatedUser = Depends(require_officer), cfg: Settings = Depends(get_settings)) -> dict:
    """Which ways in are open now. No secret and no number."""
    require_supervisor(officer)
    twilio = bool(cfg.twilio_auth_token.strip() and cfg.public_base_url.strip())
    return {
        "live": cfg.is_live, "whatsapp": time.time() - _gateway.get("seen", 0) < 60, "sms": twilio and messages.can_sms(cfg),
        "call": twilio, "email": cfg.reads_mail,
    }
