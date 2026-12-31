"""The citizen chat: one message in, one short reply out.

The server keeps the facts, counts the questions and files the complaint. Models help in four places: the danger check
reads every message, Prism says what the person means, the writer words the reply, and ``chat_question`` chooses the one
question that helps most with this problem. Without any model the word rules in ``chat_rules`` and the stored sentences
in ``data/chat_words.json`` do the same work.
"""

from __future__ import annotations

import base64
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor, wait
from datetime import datetime, timedelta, timezone
import hashlib
import logging
import re
import threading
from typing import Any
import uuid
from weakref import WeakSet, WeakValueDictionary

from fastapi import HTTPException, status

from app.config import Settings
from app.db import DatabaseRepository
from app.extensions import clock, policy, policy_link, silence
from app.extensions.policy import words as policy_words
from app.routers.grievances import (
    confirm_or_dispute_resolution,
    create_grievance,
    create_intake_draft,
    resolve_owned_attachment,
)
from app.schemas import ChatRequest, DisputeRequest, GrievanceSubmitRequest, IntakeDraftRequest, IntakeDraftResponse
from app.security import AuthenticatedUser, scrub_pii, to_auth_uuid
from app.services import ai_log, chat_question, chat_words, chat_writer, geo_service, missing_detail, sarvam_service
from app.services.ai_client import first_answer, start
from app.services.audit_service import record_audit_event
from app.services.case_lifecycle import APPEAL_REASONS, add_appeal_reason
from app.services.chat_rules import (
    about,
    corrects_place_or_time,
    fold,
    guess_intent,
    is_named_place,
    meant_something_else,
    names_village,
    place_in,
    place_told,
    said,
    says_but,
    says_nothing,
    starts_with_yes,
    taluka_in,
    time_in,
    wants_no_name,
    what_was_meant,
    whole_message,
    without_link,
    without_taluka,
)
from app.services.chat_writer import Moment, Written
from app.services.district import DISTRICT
from app.services.embedding_service import EmbeddingService
from app.services.follow_up import heard_nothing
from app.services.gemini_service import GeminiService
from app.services.information_service import asks_for_office, may_be_saved
from app.services.local_names import department_name, service_name, taluka_name
from app.services.media_service import decode_audio_payload
from app.services.priority_service import explain_priority
from app.services.routing_service import (
    NO_MATCH,
    alleges_corruption,
    fallback_category_id,
    gives_ai_orders,
    protected_category_id,
    suggest_route,
)
from app.services.sorting_service import Danger, Reading, check_danger, read_words, which_office
from app.services.stages import FIXED_STATUSES, due_of, is_late, stage_of
from app.services.tts_service import SpeechUnavailable, TTSService

logger = logging.getLogger(__name__)

# The questions about a complaint. A person hears at most three of them. The taluka is not counted: without it
# nobody can be sent.
_QUESTIONS = ("what", "detail", "here", "place", "landmark", "since")
_MOST_QUESTIONS = 3
_DETAILS = ("detail", "here", "place", "landmark", "taluka", "since")  # The answer is not a new problem.
_IDLE = ("hello", "", "joke", "stopped", "save")
_ABOUT_A_CASE = ("fixed", "officer_asks")  # The open question is about a case that exists already.
_KEEP_MESSAGES = 200
_KEEP_ANSWERS = 20
_DRAFT_HOURS = 12  # After that a new message is not taken as the answer to yesterday's question.
_INTENT_SECONDS = 1.5
_LISTEN_PATIENCE, _LISTEN_SECONDS = 2.5, 15.0  # Then Gemini listens as well. Most recordings take under a second.
_SURE_OF_TOPIC = 0.7
# Seconds after the yes. Then a complaint is filed without waiting for the translation or the search numbers.
_PREPARED_WITHIN, _NUMBERS_WITHIN = 4.0, 1.5

# What Sarvam Prism may answer to "What does the person mean?". Only the meanings that fit the open question are
# offered. Measured on 88 made-up answers in three languages: 78 right on the first try.
_MEANINGS = {
    "problem": "Tells about a problem: something is broken, missing, dirty, late or wrong",
    "adds": "Tells about one more problem or a detail that we did not ask for",
    "answer": "Gives the answer: a place, a landmark, a time or another detail",
    "yes": "Says yes, agrees, or tells us to go ahead",
    "no": "Says no",
    "change": "Corrects something, or wants to change or add something before we go on",
    "unknown": "Does not know, does not remember, or there is nothing to name",
    "status": "Asks what happened to a complaint made earlier",
    "fixed": "Says that the problem is solved now",
    "not_fixed": "Says that the problem is still there or came back",
    "stop": "Does not want to make the complaint any more",
    "greeting": "Only greets, thanks or says goodbye",
    "question": "Asks us something: about an office, a time limit, their name, why we ask, or who we are",
}
_WHEN_IDLE = ("problem", "status", "greeting", "question", "yes", "no")
_WHERE = ("answer", "adds", "unknown", "status", "question", "stop")
_CONFIRM = ("yes", "change", "stop", "question")
_EXPECTED = {
    "what": ("problem", "status", "question", "unknown", "stop", "greeting"),
    "photo": ("yes", "no", "problem", "question", "stop"),
    "here": ("yes", "no", "answer", "adds", "unknown", "status", "question", "stop"),
    "place": _WHERE,
    "landmark": _WHERE,
    "taluka": _WHERE,
    "since": _WHERE,
    "detail": _WHERE,
    "confirm": _CONFIRM,
    "change": _CONFIRM,
    "offer": _CONFIRM,
    "fixed": ("fixed", "not_fixed", "problem", "status", "question", "greeting"),
    "officer_asks": ("answer", "unknown", "problem", "status", "question", "stop"),
}
# After a question that the AI chose. Measured on 16 made-up answers: 13 right, and 8 with the words above.
_AFTER_ITS_QUESTION = {
    **_MEANINGS,
    "answer": "Answers this question",
    "unknown": "Does not answer it: does not know, does not want to say, or tells us to look ourselves",
    "adds": "Tells about another problem instead",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _message(message_id: str, sender: str, text: str, **more: Any) -> dict[str, Any]:
    return {"id": message_id, "from": sender, "at": _now(), "text": text, **{k: v for k, v in more.items() if v}}


def _cut(text: str, longest: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= longest else text[:longest].rsplit(" ", 1)[0].rstrip(" ,.") + "…"


def _sentence(text: str) -> str:
    return text[:1].upper() + text[1:].rstrip(" .।!,")


def _blank_draft() -> dict[str, Any]:
    return {
        "id": uuid.uuid4().hex, "start": "",
        "words": [], "what": "", "more": [],  # Everything that was said; the problem in short; more problems.
        "place": "", "area": "", "taluka": "", "since": "", "lat": None, "lng": None,
        "spot": False,  # The taluka came from the phone's position.
        "elsewhere": False, "refused": False,
        "photo": "", "seen": "",
        "heard_by": [],  # The model that wrote down each spoken message.
        "danger": [], "danger_id": None, "found_by": None, "private": False, "agreed": False,
        "clear": False, "joke": False, "hide_name": False,
        "asked": [], "repeated": [], "unknown": [], "felt": False,
        "chosen": False,  # The AI has had its turn to choose a question.
        "question": "", "question_by": "", "picks": [], "answer": "",
        "kind": "",  # The official type of the first clear reading, for the card. At the yes the server sorts again.
        "separate": False,  # A public problem told after a protected report. Nothing of the report may reach it.
        "asks": {},  # Not a complaint: a question with its official answer, which the person may have saved.
    }


def _new_state(user: AuthenticatedUser, language: str) -> dict[str, Any]:
    known = user.display_name and user.display_name not in {"Anonymous Citizen", "Verified Citizen", "Citizen"}
    name = f" {user.display_name.split()[0]}" if known else ""
    hello = chat_words.pick("hello", language, [], name=name)
    return {
        "messages": [_message("hello", "helper", hello)],
        "answers": [],  # [message_id, [ids]]: a repeated message gets the same answer.
        "step": "hello",  # The question that is open.
        "question": hello,
        "draft": None,
        "about": "",  # The case we asked "is it fixed?" about.
        "told": {},  # Case -> the last news that the person has read here.
        "hide_name": False,
    }


# ------------------------------------------------------------------ one person at a time
class _Lock:
    def __init__(self) -> None:
        self.lock = threading.Lock()


_locks: WeakValueDictionary[str, _Lock] = WeakValueDictionary()
_locks_guard = threading.Lock()


def _lock_of(owner: str) -> _Lock:
    # ponytail: in memory, which matches the enforced single worker. The version in the database is the second guard.
    with _locks_guard:
        return _locks.setdefault(owner, _Lock())


# ------------------------------------------------------------------ work done while the person reads the summary
_preparing = ThreadPoolExecutor(max_workers=24, thread_name_prefix="chat-draft")
# The translated and sorted complaint, and the numbers that find similar cases.
_ready: OrderedDict[str, tuple[Future[IntakeDraftResponse], Future[list[float] | None]]] = OrderedDict()
_ready_guard = threading.Lock()
_later: WeakSet[Future[None]] = WeakSet()


def _after_the_reply(work: Callable[[], None]) -> None:
    _later.add(_preparing.submit(work))


def finish_background_work() -> None:
    """For tests: nothing may still run when the stand-ins are taken away."""
    with _ready_guard:
        jobs = [job for pair in _ready.values() for job in pair]
        _ready.clear()
    wait([*jobs, *_later], timeout=30)


def _search_numbers(draft: Future[IntakeDraftResponse], cfg: Settings, categories: list[dict[str, Any]]) -> list[float] | None:
    """Only for a case that may be compared with others."""
    ready = draft.result()
    category = next((c for c in categories if c["category_id"] == ready.suggested_category_id), None)
    if not cfg.has_gemini or not category or category["sensitive"] or category["identity_hiding"]:
        return None
    return EmbeddingService(cfg).embed_complaint(english_text=ready.english_complaint_text, task_type="RETRIEVAL_QUERY")


# ------------------------------------------------------------------ what the router calls
def history(user: AuthenticatedUser, language: str, cfg: Settings, repo: DatabaseRepository) -> list[dict[str, Any]]:
    """The conversation. What changed on a case since the last look is told in it, so nobody has to ask."""
    owner = to_auth_uuid(user.user_id)
    guard = _lock_of(owner)
    free = guard.lock.acquire(blocking=False)
    try:
        version, state = repo.get_chat(owner) or (0, _new_state(user, language))
        before = state["messages"]
        if not free or not _tell_news(state, user, language, cfg, repo):  # Not free: a message is being answered.
            return before
        return state["messages"] if repo.save_chat(owner, state, version) else before
    finally:
        if free:
            guard.lock.release()


def _news_of(case: dict[str, Any], moment: datetime) -> str:
    """What there is to tell about a case now. The chat speaks up by itself when this changes."""
    stage, asked = stage_of(case), (case.get("case_notes") or {}).get("question")
    if asked and stage not in ("fixed", "closed"):
        return f"asks_{asked}"
    return "late" if is_late(case, moment) and stage in ("received", "working") else stage


def _tell_news(state: dict[str, Any], user: AuthenticatedUser, language: str, cfg: Settings, repo: DatabaseRepository) -> bool:
    """Every change of a case appears once. True when ``state`` has to be saved."""
    cases = {c["grievance_id"]: c for c in repo.list_grievances_by_auth_user(to_auth_uuid(user.user_id))}
    moment = clock.now(repo)
    now = {gid: _news_of(case, moment) for gid, case in cases.items()}
    told: dict[str, str] = state.setdefault("told", {})
    unknown = now.keys() - told.keys()  # Older than this list. Nobody wants ten old messages at once.
    told.update({gid: now[gid] for gid in unknown})
    changed = [gid for gid in now if told[gid] != now[gid]]
    last = datetime.fromisoformat(state["messages"][-1]["at"])
    fresh = datetime.now(timezone.utc) - last < timedelta(hours=_DRAFT_HOURS)
    if changed and fresh and state["draft"] and state["step"] not in ("", "hello", "stopped", *_ABOUT_A_CASE):
        changed = []  # In the middle of a complaint. The buttons of its last question must stay the last ones.
    for gid in sorted(changed, key=lambda gid: now[gid].startswith(("fixed", "asks_"))):  # A question comes last: it has buttons.
        if state["step"] in _ABOUT_A_CASE:
            state.update(step="", about="", question="")  # A later "yes" must not close a case that is no longer on the screen.
        body = ChatRequest(message_id=f"news-{uuid.uuid4().hex}", language=language, button=f"status:{gid}")  # type: ignore[arg-type]
        turn = _Turn(body, user, cfg, repo, state)
        turn._show_case(cases[gid])
        state["messages"] = [*state["messages"], turn.reply_message()][-_KEEP_MESSAGES:]
        told[gid] = now[gid]
    busy = fresh and state["draft"] and state["step"] not in ("", "hello", "stopped", *_ABOUT_A_CASE)
    reminded = _remind(state, user, language, cfg, repo, cases, {} if busy else now, set(changed))
    return bool(unknown or changed or reminded)


def _remind(
    state: dict[str, Any], user: AuthenticatedUser, language: str, cfg: Settings, repo: DatabaseRepository,
    cases: dict[str, dict[str, Any]], now: dict[str, str], just_told: set[str],
) -> bool:
    """A reminder of extension 5 appears here once, with the buttons of its question."""
    said, new = state.setdefault("reminded", {}), False
    waits = [(gid, "fixed" if news == "fixed" else "missing_detail") for gid, news in now.items() if news == "fixed" or news.startswith("asks_")]
    if state["draft"] and state.get("unfinished"):  # Also "in the middle" of it: this reminder comes after a day without a word.
        waits.append((f"draft:{state['unfinished'][0]}", "unfinished_report"))
    for target, question in waits:
        key = silence.open_reminder(repo, target, question)
        if not key or said.get(target) == key:
            continue
        said[target], new = key, True
        if target in just_told:
            continue  # The question itself was told a moment ago.
        body = ChatRequest(message_id=f"news-{uuid.uuid4().hex}", language=language, button="status")  # type: ignore[arg-type]
        turn = _Turn(body, user, cfg, repo, state)
        turn.parts.append(silence.CHAT_TEXT[question][language])
        if question == "unfinished_report":
            # "stopped": what the person says next is not taken as the answer to a question of days ago.
            state.update(step="stopped", about="", question=turn.parts[-1])
            turn.reply["buttons"] = [turn._button("resume"), turn._button("stop")]
        else:
            if state["step"] in _ABOUT_A_CASE:
                state.update(step="", about="", question="")
            turn._show_case(cases[target], ask_only=True)
        state["messages"] = [*state["messages"], turn.reply_message()][-_KEEP_MESSAGES:]
    return new


def _watch_report(repo: DatabaseRepository, state: dict[str, Any], turn: _Turn, language: str, *, pause: bool) -> Callable[[], None] | None:
    """A report that was begun and not sent is waited for from the last message on. Returns what to save after the chat."""
    draft, before = turn.complaint, state.get("unfinished")
    now = [draft["id"], bool(draft["danger"]), turn._hidden()] if draft else None
    state["unfinished"] = now
    if now == before and not pause:
        return None

    def save() -> None:
        try:
            if before:
                silence.stop_waiting(repo, f"draft:{before[0]}", "unfinished_report")
            if now:
                silence.start_waiting(
                    repo, target_id=f"draft:{now[0]}", question="unfinished_report", language=language, urgent=now[1], protected=now[2])
        except Exception as exc:  # The message is saved and answered. Only its reminder is lost.
            logger.error("The wait for an unfinished report was not saved (%s)", type(exc).__name__)

    return save


def erase(user: AuthenticatedUser, repo: DatabaseRepository) -> None:
    """Forget the conversation. Filed cases stay, because an officer works on them."""
    owner = to_auth_uuid(user.user_id)
    _, state = repo.get_chat(owner) or (0, {})
    repo.delete_chat(owner)
    if state.get("unfinished"):
        silence.stop_waiting(repo, f"draft:{state['unfinished'][0]}", "unfinished_report")


def answer(
    body: ChatRequest, user: AuthenticatedUser, cfg: Settings, repo: DatabaseRepository, *, in_app: bool = True
) -> dict[str, Any]:
    owner = to_auth_uuid(user.user_id)
    guard = _lock_of(owner)
    with guard.lock:
        version, state = repo.get_chat(owner) or (0, _new_state(user, body.language))
        ids = next((ids for message_id, ids in state["answers"] if message_id == body.message_id), None)
        if ids is not None:
            messages = [m for m in state["messages"] if m["id"] in ids]
        else:
            last = datetime.fromisoformat(state["messages"][-1]["at"])
            turn = _Turn(body, user, cfg, repo, state, in_app=in_app)
            messages = turn.run()
            watch = _watch_report(repo, state, turn, body.language, pause=datetime.now(timezone.utc) - last > timedelta(hours=1))
            state.setdefault("told", {}).update(turn.shown)
            state["messages"] = [*state["messages"], *messages][-_KEEP_MESSAGES:]
            state["answers"] = [*state["answers"], [body.message_id, [m["id"] for m in messages]]][-_KEEP_ANSWERS:]
            if not repo.save_chat(owner, state, version):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT, detail="Another message arrived first. Please send it again."
                )
            if watch:
                watch()
    return {"messages": messages, "speech": _speech(messages, body, cfg)}


def _speech(messages: list[dict[str, Any]], body: ChatRequest, cfg: Settings) -> dict[str, str] | None:
    reply = next((m for m in reversed(messages) if m["from"] == "helper"), None)
    if not body.speak or not reply:
        return None
    try:
        audio, mime_type, _ = TTSService(cfg).synthesize(text=reply.get("say") or reply["text"], language=body.language)
    except SpeechUnavailable:
        return None  # The phone reads the text with its own voice.
    return {"audio_base64": base64.b64encode(audio).decode(), "mime_type": mime_type}


class _Turn:
    """One message of the person and the reply to it. Changes ``state``; the caller saves it."""

    def __init__(
        self, body: ChatRequest, user: AuthenticatedUser, cfg: Settings, repo: DatabaseRepository, state: dict[str, Any],
        *, in_app: bool = True,
    ) -> None:
        self.may_separate = in_app and cfg.separate_request_enabled  # Messages show up on a locked phone. The app does not.
        self.body, self.user, self.cfg, self.repo, self.state = body, user, cfg, repo, state
        self.language: str = body.language
        self.owner = to_auth_uuid(user.user_id)
        self.categories = repo.get_categories()
        self.mine: dict[str, Any] | None = None
        self.heard_by = ""  # The model that wrote down this message, if it was spoken.
        self.parts: list[str] = []  # The sentences of the reply.
        self.reply: dict[str, Any] = {}  # Buttons, help numbers and cards of the reply.
        self.shown: dict[str, str] = {}  # Case -> what the reply says about it.
        if state["draft"]:
            state["draft"] = {**_blank_draft(), **state["draft"]}  # It may come from an older version of this file.
        last = state["messages"][-1]
        self.app_was_asked = last.get("needs") == "location"
        too_old = datetime.now(timezone.utc) - datetime.fromisoformat(last["at"]) > timedelta(hours=_DRAFT_HOURS)
        if self.draft and too_old and self.step != "stopped":
            self.step = "stopped"

    # -------------------------------------------------------------- small helpers
    @property
    def step(self) -> str:
        return self.state["step"]

    @step.setter
    def step(self, value: str) -> None:
        self.state["step"] = value

    @property
    def draft(self) -> dict[str, Any] | None:
        return self.state["draft"]

    @property
    def open_draft(self) -> dict[str, Any] | None:
        """The complaint we are talking about right now."""
        draft = self.draft
        return draft if draft and draft["words"] and self.step not in (*_IDLE, *_ABOUT_A_CASE) else None

    @property
    def complaint(self) -> dict[str, Any] | None:
        """The same, without a question that only waits to be saved."""
        draft = self.open_draft
        return draft if draft and not draft["asks"] else None

    @property
    def nameless(self) -> bool:
        return self.user.is_anonymous or self.user.auth_type == "anonymous"

    def _hidden(self) -> bool:
        """The exact place of this person must not be kept or sent anywhere."""
        draft = self.draft or {}
        return bool(self.nameless or draft.get("private") or draft.get("hide_name"))

    def _pick(self, kind: str, **slots: Any) -> str:
        recent = [m["text"] for m in self.state["messages"][-14:] if m["from"] == "helper"]
        return chat_words.pick(kind, self.language, [*recent, *self.parts], **slots)

    def say(self, kind: str, **slots: Any) -> None:
        self.parts.append(self._pick(kind, **slots))

    def _button(self, name: str, id: str = "") -> dict[str, str]:
        return chat_words.button(name, self.language, id=id)

    def _write_mine(self, text: str, **more: Any) -> None:
        self.mine = _message(self.body.message_id, "me", text, **more)

    def _start_draft(self) -> dict[str, Any]:
        # The writer never sees anything older than the message that started it.
        self.state["draft"] = {**_blank_draft(), "start": self.body.message_id, "hide_name": self.state["hide_name"]}
        return self.state["draft"]

    # -------------------------------------------------------------- the turn
    def run(self) -> list[dict[str, Any]]:
        body = self.body
        if body.button:
            self._tapped(body.button)
        elif body.attachment_id:
            self._sent_photo(self._clean(body.text))
        elif body.audio_base64:
            text = self._listen()
            if text:
                self._write_mine(text, voice=True)
                self._said(text)
                if self.heard_by and self.draft:
                    self.draft["heard_by"].append(self.heard_by)
        else:
            text = self._clean(body.text)
            self._write_mine(text)
            self._said(text)
        return [message for message in (self.mine, self.reply_message()) if message]

    def reply_message(self) -> dict[str, Any]:
        text = " ".join(self.parts)
        spoken = chat_words.aloud(self.reply.pop("say", "") or text)
        return _message(f"{self.body.message_id}-a", "helper", text, say=spoken if spoken != text else None, **self.reply)

    def _clean(self, text: str) -> str:
        """Without phone numbers, e-mail addresses and names. They reach no model and no officer's screen."""
        names = [self.user.display_name] if self.user.display_name else []
        phones = [p for p in (self.user.phone, self.user.contact_phone) if p]
        return re.sub(r"\[REDACTED_\w+\]", "•••", scrub_pii(text.strip(), known_names=names, known_phones=phones))

    def _listen(self) -> str | None:
        """The recording as text. None: nothing was heard, and the reply already says so."""
        clip = decode_audio_payload(self.body.audio_base64, self.body.audio_mime_type)
        found = None
        if clip:

            def sarvam() -> tuple[str, str] | None:
                heard = sarvam_service.transcribe(self.cfg, *clip, self.language, seconds=self.body.audio_seconds)
                return (heard.text, sarvam_service.LISTENER) if heard else None

            def gemini() -> tuple[str, str] | None:
                heard = GeminiService(self.cfg).listen(*clip, self.language)
                return None if heard is None else (heard, self.cfg.gemini_model)

            found = first_answer([sarvam, gemini], patience=_LISTEN_PATIENCE, seconds=_LISTEN_SECONDS)
        if found is None:
            self.say("cannot_hear")
            return None
        text, self.heard_by = found
        text = self._clean(text)
        if self.language == "mr":
            text = text.replace("।", ".")  # The listener ends sentences the Hindi way.
        # From silence, speech services make up a name or a "Hello". An answer to a question may be that short.
        open_talk = self.step in (*_IDLE, "what")
        meaning = whole_message(text)
        if open_talk and meaning == "greeting" and len(text.split()) == 1:
            self._write_mine(text, voice=True)
            self.say("greet_voice")
            return None
        if not text or (open_talk and meaning is None and heard_nothing(text)):
            self.say("not_heard")
            return None
        return text

    # -------------------------------------------------------------- words
    def _said(self, text: str, meaning: str = "") -> None:
        """``meaning`` is given when the person tapped one of the answers that we offered."""
        whole = "" if meaning else whole_message(text)
        if whole:
            return self._act(whole, text, Reading())
        if len(fold(text)) < 3 or self.step in (*_IDLE, "what") and says_nothing(text):
            return self._ask_again()
        guessing = None if meaning else start(lambda: self._understand(text))
        if self.step in (*_DETAILS, "officer_asks"):
            asked = f"The helper asked: {self.state['question']}\nThe person answered: {text}"
            reading = Reading(check_danger(self.cfg, text, self.categories, about=asked))
        else:
            reading = read_words(self.cfg, text, self.categories)
        meaning = meaning or guessing.result()
        if self._is_news(reading.danger, meaning):
            return self._danger(text, reading.danger, meaning)
        if wants_no_name(text) and meaning != "question":
            return self._hide_name(text)
        if gives_ai_orders(text) and not self._is_clear(text, reading):
            if self.open_draft or self.step == "officer_asks":
                return self._ask_again()
            self.step = "what"
            return self.say("only_complaints")
        serious = meaning == "status" or about(text) or asks_for_office(text)
        if reading.joke and not serious and not self.open_draft and not (self.draft and self.draft["joke"]):
            draft = self._start_draft()
            draft.update(words=[text], joke=True)
            self.step = "joke"
            return self.say("joke")
        self._act(meaning, text, reading)

    def _understand(self, text: str) -> str:
        """What the person means, as one of the meanings that fit the open question."""
        step = self.step
        options = _EXPECTED.get(step, _WHEN_IDLE)
        meanings = _AFTER_ITS_QUESTION if step == "detail" else _MEANINGS
        answers = sarvam_service.decide(
            self.cfg,
            f"The assistant asked: {self.state['question']}\nThe person answered: {text}",
            {
                "intent": {
                    "type": "choice",
                    "instructions": "What does the person mean with the answer?",
                    "criteria": {name: meanings[name] for name in options},
                }
            },
            seconds=_INTENT_SECONDS,
            provider="sarvam-intent",
        )
        picked, sure = sarvam_service.chosen(answers, "intent")
        rule = guess_intent(text, "" if step in _IDLE else "what" if step == "photo" else step)
        if text.rstrip().endswith("?") and about(text) or asks_for_office(text):
            return "question"
        if step == "fixed" and rule in ("fixed", "not_fixed") and picked != rule and sure < 0.8:
            return rule
        if step == "detail" and picked == "stop" and sure < 0.8:
            return "unknown"  # "So many questions" does not take the complaint back.
        if step == "fixed" and picked == "not_fixed" and sure < 0.8:
            return "maybe"  # Opening a case again is not done on a guess.
        return picked if picked in options and sure >= 0.4 else rule

    def _is_clear(self, text: str, reading: Reading) -> bool:
        """Would an office know what is wrong? Without Prism the word rules decide."""
        if alleges_corruption(text):
            return True
        if reading.category_id is None:
            return suggest_route(text, self.categories).confidence > NO_MATCH
        return reading.clear

    def _act(self, meaning: str, text: str, reading: Reading) -> None:
        step = self.step
        if meaning == "question" and step in (*_IDLE, "what") and reading.clear and not reading.asks:
            meaning = "problem"  # "Why has there been no water for four days?"
        if meaning in ("change", "yes") and step in ("confirm", "offer") and self._short_yes(text):
            meaning = "yes"
        elif meaning == "yes" and step in ("confirm", "offer") and not self._clear_yes(text):
            if not says_but(text) and not (step == "confirm" and self._new_facts(text)):
                return self._ask("confirm", kind="sure") if step == "confirm" else self._ask_again()
            meaning = "change"
        if meaning == "yes" and step == "confirm" and self._new_facts(text):
            meaning = "change"
        if meaning == "yes" and step == "save" and not self._clear_yes(text):
            return self._offer_to_save() if not says_but(text) else self._no()
        if step == "officer_asks" and meaning in ("yes", "no") and self._asks_yes_or_no():
            return self._answer_officer(text)
        if step == "officer_asks" and meaning in ("answer", "adds", "unknown", "no"):
            return self._answer_officer("" if meaning in ("unknown", "no") else text)
        if meaning in ("fixed", "not_fixed") or step == "fixed" and meaning in ("yes", "no"):
            return self._is_it_fixed(meaning in ("fixed", "yes"), text)
        if meaning == "greeting" and not self.open_draft:
            return self.say("greet")
        if meaning == "thanks" and not self.open_draft:
            return self.say("thanks")
        simple = {
            "yes": lambda: self._yes(text, reading),
            "no": self._no,
            "unknown": self._unknown,
            "stop": self._stop,
            "status": self._status,
            "question": lambda: self._question(text, reading),
            "greeting": self._ask_again,
            "thanks": self._ask_again,
            "maybe": self._ask_again,
        }
        if meaning in simple:
            return simple[meaning]()
        if self.open_draft and step in ("confirm", "change", "offer"):
            return self._change(text, reading)
        self._tell(text, reading, meaning)

    @staticmethod
    def _clear_yes(text: str) -> bool:
        """Nothing is filed on "maybe", on "yes, but", or because a model thinks it was a yes."""
        return whole_message(text) == "yes" or (starts_with_yes(text) and not says_but(text) and len(text.split()) <= 8)

    @staticmethod
    def _new_facts(text: str) -> bool:
        return bool(taluka_in(text) or place_in(text) or time_in(text))

    def _short_yes(self, text: str) -> bool:
        """"हो सांगा": a model that is unsure about these words does not matter."""
        return self._clear_yes(text) and len(text.split()) <= 4 and not self._new_facts(text)

    # -------------------------------------------------------------- the complaint
    def _tell(self, text: str, reading: Reading, meaning: str) -> None:
        """The person told us something about the problem."""
        step, draft = self.step, self.draft
        goes_on = draft and (step not in _IDLE and step != "fixed" or step == "joke" and not self._is_clear(text, reading))
        if goes_on and draft["asks"] and not taluka_in(text):
            goes_on, step, self.step = False, "", ""  # A new problem, and not the taluka of the question.
        if not goes_on:
            draft = self._start_draft()
        clear = self._is_clear(text, reading)
        self._note_kind(reading)
        learned = self._learn(text, meaning)
        if step == "detail" and goes_on and meaning == "answer":
            draft["words"].append(text)
            parts = [part.strip(" .।") for part in text.split(",")]
            draft["answer"] = _cut(", ".join(part for part in parts if part and part != time_in(part)), 60)
        elif step in _DETAILS and goes_on:
            extra = len(text.split()) - len(learned.split())
            if meaning in ("problem", "adds") or extra >= 4 and (step == "since" or clear):
                self._add_problem(text, on_card=clear and extra >= 2)
            if meaning == "adds" and not learned and step in draft["asked"] and step not in draft["repeated"]:
                draft["asked"].remove(step)  # They told us more, but the question is still open.
                draft["repeated"].append(step)
            elif step == "here":
                draft["elsewhere"] = not self._told_place(text, meaning)
        else:
            if clear and not draft["clear"]:
                draft["what"] = _cut(text, 90) if draft["words"] else ""  # "Something is broken" was not the problem yet.
            draft["words"].append(text)
            draft["clear"] = draft["clear"] or clear
        self._go_on(text)

    def _note_kind(self, reading: Reading) -> None:
        if not self.draft.get("kind") and reading.clear and reading.category_id and reading.confidence >= _SURE_OF_TOPIC:
            self.draft["kind"] = reading.category_id

    def _add_problem(self, text: str, *, on_card: bool) -> None:
        """One more thing. The first problem stays; the officer reads every word, and the card shows both."""
        draft = self.draft
        if text not in draft["words"]:
            draft["words"].append(text)
        more = _cut(without_link(text), 90)
        if on_card and not said(more, self._what()):
            draft["more"].append(more)

    def _told_place(self, text: str, meaning: str) -> str:
        """The place in this message. To "Is it where you are now?" most people simply say where it is."""
        landmark, taluka = place_in(text) or "", taluka_in(text)
        if self.step not in ("here", "place", "landmark"):
            return landmark
        answers = meaning == "answer" and (self.step != "here" or bool(taluka))
        told = place_told(text, answers=answers) or landmark
        if taluka and not landmark and (not without_taluka(told, taluka) or "," not in text and len(text.split()) <= 2):
            return ""  # "No, in Nanded" names only the taluka.
        return told

    def _learn(self, text: str, meaning: str = "") -> str:
        """Take taluka, place and time out of the person's own sentence. Returns the words that were used."""
        draft = self.draft
        taluka, place, since = taluka_in(text), self._told_place(text, meaning), time_in(text) or ""
        if taluka and taluka != draft["taluka"]:
            draft.update(taluka=taluka, lat=None, lng=None, area="", spot=False)
        if meaning == "answer" and self.step == "since" and not since:
            since = _cut(text, 60)
        if place and not draft["private"]:
            if self.step in ("confirm", "change") or not draft["place"]:
                draft["place"] = place
            elif place not in draft["place"]:
                draft["place"] = f"{place}, {draft['place']}"
        if since:
            draft["since"] = since
        return " ".join((taluka or "", place, since)).strip()

    def _change(self, text: str, reading: Reading) -> None:
        """Before the yes, the person corrects something."""
        draft = self.draft
        problem = self._is_clear(text, reading)
        if problem and meant_something_else(text):
            meant = what_was_meant(text)
            draft.update(words=[meant], what=_cut(meant, 90), more=[], question="", question_by="", picks=[], answer="", kind="")
            self._note_kind(reading)
            self._learn(meant)
            return self._go_on(meant, kind="summary_again")
        learned = self._learn(text)
        extra = len(text.split()) - len(learned.split())
        if learned:
            tells_more = extra >= 5 and problem and reading.category_id is not None and not corrects_place_or_time(text)
        else:
            tells_more = problem or (self.step == "change" and len(text.split()) >= 3)
        if tells_more:
            self._add_problem(text, on_card=True)
        if not (learned or tells_more):
            return self._ask("change")
        self._go_on(text, kind="summary_again")

    def _next(self) -> str:
        """The next question. Only what is missing, and never more than three."""
        draft = self.draft
        asked = draft["asked"]
        may_ask = len(asked) < _MOST_QUESTIONS
        if draft["asks"]:
            return "save" if not draft["agreed"] else "taluka" if not draft["taluka"] else "file"
        if "self_harm" in draft["danger"]:
            return "offer" if not draft["agreed"] else "taluka" if not draft["taluka"] else "file"
        if not draft["words"]:
            return "what"
        if may_ask and not draft["clear"] and "what" not in asked:
            return "what"
        if may_ask and not draft["separate"] and not draft["taluka"] and "here" not in asked and "place" not in asked:
            return "here"
        if may_ask and not draft["private"]:
            if "place" not in asked and (draft["elsewhere"] or not draft["place"] and not draft["spot"]):
                return "place"
            if not draft["place"] and "landmark" not in asked and "place" not in draft["unknown"]:
                return "landmark"
        if not draft["taluka"]:
            return "taluka"
        if may_ask and not draft["danger"] and not draft["since"] and "since" not in asked:
            return "since"
        return "confirm"

    def _room_for_a_question(self) -> bool:
        """May the AI ask something of its own? The questions about the place always keep their room."""
        draft = self.draft
        asked = {*draft["asked"]}
        if draft["chosen"] or draft["danger"] or draft["private"] or not draft["clear"]:
            return False
        if alleges_corruption(" ".join(draft["words"])):
            return False  # An officer asks about a bribe, with care.
        for_the_place = int(self._next() in ("place", "landmark"))
        if not draft["taluka"] and not asked & {"here", "place"}:
            for_the_place = 2
        return len(asked) + for_the_place < _MOST_QUESTIONS

    def _go_on(self, text: str = "", *, kind: str = "") -> None:
        """The next question or the summary. ``text`` is what the person just wrote, when a model may see it."""
        draft = self.draft
        step, ask = self._next(), ""
        if step == "save":
            return self._offer_to_save()
        if text and not draft["danger"] and not draft["asks"] and not gives_ai_orders(text):
            choosing = self._choose_question() if not kind and self._room_for_a_question() else None
            written = self._ask_writer(text, step)
            self._copy_facts(written, text)
            step, ask = (step, written.ask) if self._next() == step else (self._next(), "")
            if written.say and not draft["felt"]:
                self.parts.append(written.say)
                draft["felt"] = True  # Sympathy in every reply sounds like a machine.
            question = choosing.result() if choosing else None
            if question:
                draft["chosen"] = True
                about_known_time = draft["since"] and chat_writer.about_time(question.text)
                if question.text and not about_known_time:
                    step, ask = "since" if chat_writer.about_time(question.text) else "detail", question.text
                    draft.update(question=question.text, question_by=question.by, picks=list(question.picks))
        if step == "file":
            return self._file()
        if not self.parts and step != "confirm":
            self.say("got_it")
        self._ask(step, ask, kind=kind)

    def _choose_question(self) -> Future[chat_question.Question | None]:
        draft = self.draft
        words, since = list(draft["words"]), draft["since"]
        before = " ".join(m["text"] for m in self.state["messages"] if m["from"] == "helper")
        return start(lambda: chat_question.choose(self.cfg, self.language, words, since, before))

    def _ask_writer(self, text: str, step: str) -> Written:
        draft = self.draft
        messages = self.state["messages"]
        first = next((n for n, m in enumerate(messages) if m["id"] == draft["start"]), len(messages))
        return chat_writer.write(
            self.cfg,
            Moment(
                language=self.language,
                message=text,
                step=step if step in _QUESTIONS else "",
                known={"what": self._what(), "place": self._place(), "since": draft["since"]},
                history=[("Person" if m["from"] == "me" else "You", m["text"]) for m in messages[first:]],
            ),
        )

    def _copy_facts(self, written: Written, text: str) -> None:
        """Facts that the writer found. They count only when the person really said these words."""
        draft = self.draft
        # Later answers add to the problem. They never take its place: "one lamp" says nothing without "is off".
        first = not draft["what"] and self.step not in _DETAILS
        if (
            written.what
            and len(written.what) <= 90
            and said(written.what, *draft["words"])
            and (first or said(self._what(), written.what))
        ):
            draft["what"] = written.what
        place = _cut(written.place, 120)
        only_taluka = taluka_in(place) and len(place.split()) <= 2
        named = place and said(place, text) and is_named_place(place) and not only_taluka
        if named and not draft["private"] and (not draft["place"] or said(draft["place"], place) and names_village(place)):
            draft["place"] = place  # The rules find "शाळेजवळ". The model also finds the village.
        if written.since and not draft["since"] and said(written.since, text):
            draft["since"] = _cut(written.since, 60)

    def _what(self) -> str:
        draft = self.draft
        if not draft["words"]:
            return ""
        what = draft["what"] or _cut(draft["words"][0], 90)
        for more in (draft["answer"], *draft["more"]):
            if more and not said(more, what):
                what = f"{what}, {more}"
        return what

    def _place(self) -> str:
        both = ", ".join(part for part in (self.draft["place"], self.draft["area"]) if part)
        return without_taluka(both, self.draft["taluka"])

    # -------------------------------------------------------------- questions and cards
    def _ask(self, step: str, words: str = "", *, kind: str = "") -> None:
        draft = self.draft
        self.step = step
        if step in _QUESTIONS and draft and step not in draft["asked"]:
            draft["asked"].append(step)
        buttons: list[dict[str, str]] = []
        if step == "here":
            buttons = [self._button("here"), self._button("elsewhere")]
        elif step in ("place", "landmark"):
            buttons = [self._button("unknown")]
        elif step == "detail":
            words = words or draft["question"]
            buttons = [*({"id": f"pick:{pick}", "label": pick} for pick in draft["picks"]), self._button("unknown")]
        elif step == "since":
            buttons = [self._button(name) for name in ("today", "days", "weeks", "months", "unknown")]
        elif step == "taluka":
            kind = kind or ("ask_taluka_you" if "self_harm" in draft["danger"] or draft["asks"] else "")
            buttons = [] if draft["refused"] else [self._button("where_i_am", "here")]
            buttons += [
                {"id": f"taluka:{t.name}", "label": taluka_name(t.name, self.language)} for t in DISTRICT.talukas
            ]
        elif step == "offer":
            kind = kind or "offer_help"
            buttons = [self._button("tell", "yes"), self._button("do_not_tell", "no")]
        elif step == "change":
            buttons = [self._button("stop")]
        elif step == "confirm":
            return self._show_summary(kind)
        question = words or self._pick(kind or f"ask_{step}", district=getattr(DISTRICT.name, self.language))
        self.state["question"] = question
        self.parts.append(question)
        self.reply["buttons"] = buttons

    def _show_summary(self, kind: str) -> None:
        draft = self.draft
        self._prepare()
        urgent = bool(draft["danger"])
        question = self._pick(kind if kind and not (urgent and kind == "summary_again") else "tell_officer" if urgent else "summary")
        self.state["question"] = question
        taluka = taluka_name(draft["taluka"], self.language)
        if not draft["private"] and kind in ("", "summary_again"):
            facts = ", ".join(part for part in (self._what(), self._place(), taluka, draft["since"]) if part)
            self.reply["say"] = " ".join([*self.parts, self._pick("summary_spoken", facts=facts)])
        self.parts.append(question)
        self.reply["draft"] = {
            "what": self._what(), "place": self._place(), "taluka": taluka, "taluka_id": draft["taluka"],
            "since": draft["since"], "photo": bool(draft["photo"]),
            "name_hidden": self._hidden(), "private": draft["private"], **self._sorted_as(),
            **({"sent": self._story()} if draft["separate"] and not draft["private"] else {}),
        }
        if draft["private"]:
            self.reply["buttons"] = [self._button("tell", "yes"), self._button("change"), self._button("do_not_tell", "no")]
        else:
            can_hide = [] if self._hidden() else [self._button("hide_name")]
            self.reply["buttons"] = [
                self._button("register", "yes"), self._button("change"), *can_hide, self._button("stop"),
            ]

    def _sorted_as(self) -> dict[str, Any]:
        """For the card: the type, how urgent it is, and what we still do not know."""
        draft, story = self.draft, self._story()
        if draft["private"]:
            return {}  # Other people in the home may see the phone.
        kind_id = draft["danger_id"] or draft.get("kind")
        if not kind_id:  # No model could answer. The word rules know the clear ones.
            by_words = suggest_route(story, self.categories)
            kind_id = by_words.category_id if by_words.clear else ""
        kind = next((c for c in self.categories if c["category_id"] == kind_id), None)
        known = {"place": self._place() or draft["lat"] is not None, "since": draft["since"] or draft["danger"]}
        out: dict[str, Any] = {"missing": [name for name, value in known.items() if not value]}
        if kind and kind["category_id"] != fallback_category_id(self.categories):
            out["kind"] = "" if kind["sensitive"] else service_name(kind, self.language)
            out["urgency"] = explain_priority(category=kind, text=story, urgent="now" in draft["danger"])["level"]
        return out

    def _ask_again(self) -> None:
        """The same question in other words."""
        step = self.step
        if step in _ABOUT_A_CASE:
            case = self._own_cases().get(self.state["about"])
            if case:
                return self._show_case(case, ask_only=True)
        if step == "photo":
            self.say("photo_seen", seen=self.draft["seen"])
            self.reply["buttons"] = [self._button("yes"), self._button("no")]
        elif step == "stopped" and self.draft:
            self.say("tell_me")
            self.reply["buttons"] = [self._button("resume")]
        elif self.open_draft:
            self._ask(step, kind="sure" if step == "confirm" and not self.draft["danger"] else "")
        else:
            self._ask("what")

    # -------------------------------------------------------------- short answers and buttons
    def _yes(self, text: str = "", reading: Reading | None = None) -> None:
        step, draft = self.step, self.draft
        if step == "confirm":
            self._file()
        elif step in ("offer", "save") and draft:
            draft["agreed"] = True
            self._go_on()
        elif step == "change":
            self._ask("confirm")
        elif step == "photo":
            self._accept_photo()
        elif step == "here":
            if len(text.split()) >= 4:  # "Yes, and the street lights are out as well."
                self._add_problem(text, on_card=self._is_clear(text, reading or Reading()))
            self.say("looking")
            self.reply["needs"] = "location"
        elif step == "stopped" and draft:
            self._go_on()
        elif step == "detail":
            self._unknown()  # "Yes" does not choose between two things.
        elif step in ("hello", "joke"):
            self.say("tell_me")
        elif step == "":
            self.say("thanks")
        else:
            self._ask_again()

    def _no(self) -> None:
        step, draft = self.step, self.draft
        if draft and draft["asks"]:
            self._close_draft()
            self.say("nothing_new")
        elif step == "confirm":
            self._stop() if draft["private"] else self._ask("change")
        elif step == "offer":
            self.say("no_officer")
            self.reply["help"] = [chat_words.help_line("14416", self.language)]
            self._close_draft()
            self._offer_separate()
        elif step == "change":
            self._ask("confirm")
        elif step == "photo":
            self._ask("what")
        elif step == "here":
            draft["elsewhere"] = True
            self._go_on()
        elif step in ("what", "detail", "place", "landmark", "since", "taluka"):
            self._unknown()
        else:
            self._close_draft()
            self.say("nothing_new")

    def _unknown(self) -> None:
        step, draft = self.step, self.draft
        if draft and draft["asks"]:
            return self._no()
        if not self.open_draft or step in ("taluka", "confirm", "change", "offer"):
            return self._ask_again()
        draft["unknown"].append(step)
        if step == "here":
            draft["elsewhere"] = True
        self._go_on()

    def _stop(self) -> None:
        if not self.complaint:
            self._close_draft()
            return self.say("nothing_new")
        if self.draft["danger"]:
            self._show_help(words=False)
        self.step = "stopped"
        self.say("stopped")
        self.state["question"] = self.parts[-1]
        self.reply["buttons"] = [self._button("resume")]

    def _close_draft(self) -> None:
        self.state.update(draft=None, step="", question="", hide_name=False)

    def _hide_name(self, text: str = "") -> None:
        self.state["hide_name"] = True
        if not self.open_draft:
            self.say("got_it")
            return self._ask_again()
        if text:
            self._learn(text)
        self.draft.update(hide_name=True, lat=None, lng=None, area="")
        if self.step in ("confirm", "change"):
            return self._ask("confirm", kind="name_hidden")
        self.say("got_it")
        self._ask_again()

    def _tapped(self, button: str) -> None:
        name, _, target = button.partition(":")
        if name == "pick" and (answer := self._clean(target)):
            self._write_mine(answer)
            if self.open_draft and self.step == "detail":
                return self._said(answer, "answer")
            return self._answer_officer(answer) if self.step == "officer_asks" else self._ask_again()
        names = {"taluka": "", "yes": self._yes_label(), "no": self._no_label()}
        try:
            label = taluka_name(target, self.language) if name == "taluka" else names.get(name) or chat_words.label(name, self.language)
        except KeyError:
            raise HTTPException(status_code=422, detail="Unknown button.") from None
        if not (name == "here" and self.app_was_asked):  # The app only sends the place that we asked for.
            self._write_mine(label)
        draft = self.open_draft
        if name == "status":
            return self._status(target)
        if name in ("fixed", "not_fixed", "helped", "not_helped"):
            return self._is_it_fixed(name in ("fixed", "helped"), "", target)
        if name in APPEAL_REASONS:
            return self._why_not_fixed(name, target)
        if self.step == "officer_asks" and name in ("today", "days", "weeks", "months", "unknown"):
            return self._answer_officer("" if name == "unknown" else label)
        if name == "yes":
            return self._yes()
        if name == "no":
            return self._no()
        if name == "resume" and self.draft and self.draft["words"]:
            return self._go_on()
        if name == "stop":
            return self._stop()
        if name == "separate" and self.may_separate and not draft:
            return self._separate()
        if not draft:
            self.state.update(step="hello") if not self.draft else None
            return self.say("tell_me")
        if name == "here":
            return self._here()
        if name == "taluka" and target in geo_service.TALUKA_CENTROIDS:
            if target != draft["taluka"]:
                draft.update(taluka=target, lat=None, lng=None, area="", spot=False)
            return self._go_on()
        if name == "elsewhere":
            draft["elsewhere"] = True
            return self._go_on()
        if name in ("today", "days", "weeks", "months"):
            draft["since"] = label
            return self._go_on()
        if name == "unknown":
            return self._unknown()
        if name == "hide_name":
            return self._hide_name()
        if name == "change" and self._next() == "confirm":
            return self._ask("change")
        self._ask_again()

    def _offer_separate(self) -> None:
        if self.may_separate:
            self.say("separate_offer")
            self.reply["buttons"] = [self._button("separate")]

    def _separate(self) -> None:
        """An empty draft without the name. No word, photo or place of the protected report goes into it."""
        self.state["hide_name"] = True
        self._start_draft().update(separate=True, refused=True)  # refused: the phone's position is not asked for.
        self.step = "what"
        self.say("separate_start")
        self.state["question"] = self.parts[-1]

    def _yes_label(self) -> str:
        draft = self.draft or {}
        name = "yes"
        if self.step == "offer" or self.step == "confirm" and draft.get("private"):
            name = "tell"
        elif self.step == "confirm":
            name = "register"
        elif self.step == "save":
            name = "save_it"
        return chat_words.label(name, self.language)

    def _no_label(self) -> str:
        private = self.step == "offer" or bool(self.draft and self.draft["private"])
        return chat_words.label("do_not_tell" if private else "no", self.language)

    # -------------------------------------------------------------- the place
    def _here(self) -> None:
        body, draft = self.body, self.draft
        if body.place_refused:
            draft.update(elsewhere=True, refused=True)
            return self._go_on()
        if body.lat is None or body.lng is None:
            self.say("looking")
            self.reply["needs"] = "location"
            return
        taluka = geo_service.find_taluka(None, body.lat, body.lng)
        if not taluka:
            draft.update(elsewhere=True, refused=True)
            if draft["private"] or len(draft["asked"]) >= _MOST_QUESTIONS:
                return self._ask("taluka")
            return self._ask("place", kind="outside")
        draft.update(taluka=taluka, spot=True, elsewhere=False, lat=None, lng=None, area="")
        if not self._hidden() and not draft["asks"]:
            draft.update(lat=round(body.lat, 6), lng=round(body.lng, 6))
            if self.cfg.has_google_maps:
                draft["area"] = geo_service.area_name(self.cfg, body.lat, body.lng, self.language) or ""
        self._go_on()

    # -------------------------------------------------------------- photos
    def _sent_photo(self, text: str) -> None:
        attachment = resolve_owned_attachment(self.repo, self.body.attachment_id, self.user)
        self._write_mine(text, photo=True)
        draft = self.complaint
        if draft:
            draft["photo"] = str(attachment["attachment_id"])
            if text:
                return self._said(text)
            self.say("photo_got")
            return self._ask_again()
        draft = self._start_draft()
        draft["photo"] = str(attachment["attachment_id"])
        if text:
            self.step = "what"  # The words tell the problem, and the photo goes with them.
            return self._said(text)
        if not self.body.describe_photo:  # Also an older app, or a message that waited without a choice: no photo leaves us.
            self.step = "what"
            self.say("photo_kept")
            self.state["question"] = self.parts[-1]
            return
        data = self.repo.read_attachment_bytes(attachment["storage_backend"], attachment["object_key"])
        looked = GeminiService(self.cfg).look_at(data, str(attachment["content_type"]), self.language) if data else None
        problem, seen = looked or (False, "")
        if problem and chat_writer.right_script(seen, self.language):
            draft["seen"] = seen
            self.step = "photo"
            self.say("photo_seen", seen=seen)
            self.reply["buttons"] = [self._button("yes"), self._button("no")]
        else:
            self.step = "what"
            self.say("photo_unclear")
        self.state["question"] = self.parts[-1]

    def _accept_photo(self) -> None:
        draft = self.draft
        seen = draft["seen"]
        danger = check_danger(self.cfg, seen, self.categories)
        if danger:
            return self._danger(seen, danger, "problem")
        draft["words"].append(seen)
        draft.update(what=seen, clear=True)
        self._go_on(seen)

    # -------------------------------------------------------------- danger
    def _is_news(self, danger: Danger, meaning: str) -> bool:
        if not danger:
            return False
        draft = self.open_draft
        if not draft or not set(danger.kinds) <= set(draft["danger"]) or danger.category_id != draft["danger_id"]:
            return True
        return "self_harm" in danger.kinds and meaning not in ("yes", "no", "stop")

    def _danger(self, text: str, danger: Danger, meaning: str) -> None:
        """Help first. Then the few things without which nobody can come."""
        electric = danger.category_id == protected_category_id("C010", self.categories) or danger.kinds == ("electric",)
        if self.step == "fixed" and meaning == "not_fixed" and electric:
            self.say("help_electric")
            self.reply["help"] = [chat_words.help_line("112", self.language)]
            return self._is_it_fixed(False, text)
        draft = self.complaint or self._start_draft()
        if draft["words"]:
            self._add_problem(text, on_card=True)
        else:
            draft["words"].append(text)
        draft["danger"] = sorted({*draft["danger"], *danger.kinds})
        draft["danger_id"] = danger.category_id or draft["danger_id"]
        draft["found_by"] = danger.found_by
        draft["clear"] = True
        draft["private"] = draft["private"] or bool(danger.category_id and not electric)
        if self.step in _IDLE or self.step == "fixed":
            self.step = "what"
        self._learn(text)
        if draft["private"]:
            draft.update(place="", lat=None, lng=None, area="")
        self._show_help()
        self._go_on()

    def _show_help(self, *, words: bool = True) -> None:
        draft = self.draft
        kinds, category_id = set(draft["danger"]), draft["danger_id"]
        medical = protected_category_id("C030", self.categories)
        if "self_harm" in kinds:
            kind, numbers = "help_self", ["14416", "112"]
        elif kinds <= {"medical", "rules"} and (category_id == medical or kinds == {"medical"}):
            kind, numbers = "keep_private", []
        elif not draft["private"] and ("electric" in kinds or category_id == protected_category_id("C010", self.categories)):
            kind, numbers = "help_electric", ["112"]
        else:
            kind, numbers = "help_danger", ["112"]
        if words:
            self.say(kind)
        self.reply["help"] = [chat_words.help_line(number, self.language) for number in numbers]

    # -------------------------------------------------------------- questions of the person
    def _question(self, text: str, reading: Reading) -> None:
        kind = about(text)
        if kind == "why_ask" and self.step in ("what", "detail", "since", "confirm", "offer"):
            kind = f"why_ask_{'confirm' if self.step == 'offer' else self.step}"
        if kind:
            self.say(kind)
        else:
            self._answer_from_the_list(text, reading)
        if self.open_draft or self.step == "fixed":
            self._ask_again()

    def _answer_from_the_list(self, text: str, reading: Reading) -> None:
        """Which office, and how long may it take? Both only from the official list."""
        mine = max(self._own_cases().values(), key=lambda c: str(c["created_at"]), default=None)
        taluka = taluka_in(text) or (mine["broad_location_taluka"] if mine else "")
        offices = {d["department_id"]: d for d in self.repo.get_departments()}
        looking = start(lambda: which_office(self.cfg, text, list(offices.values())))
        if reading.category_id is None:
            reading = read_words(self.cfg, text, self.categories)
        office, sure = looking.result()
        kinds = {c["category_id"]: c for c in self.categories}
        kind = kinds.get(reading.category_id) if reading.confidence >= _SURE_OF_TOPIC else None
        if reading.category_id is None and office is None:  # No model could answer. The word rules know the clear ones.
            by_words = suggest_route(text, self.categories)
            kind = kinds.get(by_words.category_id) if by_words.clear else None
        if kind and kind["category_id"] == fallback_category_id(self.categories):
            kind = None
        if sure < _SURE_OF_TOPIC:
            office = kind["responsible_department_id"] if kind else None
        elif kind and office and office not in (kind["responsible_department_id"], self._kind_at(kind, taluka)["responsible_department_id"]):
            kind = None
        if kind and office:
            kind = self._kind_at(kind, taluka)
            office = kind["responsible_department_id"]
        if office not in offices:
            return self.say("dont_know")
        department = department_name(offices[office], self.language)
        works = [kind] if kind else [
            c for c in policy_link.all_for_place(self.repo, self.categories, taluka) if c["responsible_department_id"] == office
        ]
        days = sorted({int(c["sla_days"]) for c in works})
        if kind:
            self.parts.append(self._listed(kind, taluka))
            if not taluka and policy_link.differs_by_place(self.repo, kind["category_id"]):
                self.say("directory_elsewhere")
        elif days:
            to = {"mr": "ते", "hi": "से", "en": "to"}[self.language]
            span = f"{days[0]} {to} {days[-1]}" if len(days) > 1 else days[0]
            self.say("directory_office", department=department, days=span)
        else:
            return self.say("dont_know")
        waiting = self.draft and not self.draft["asks"] and self.step != "joke"
        ordinary = next((c for c in works if may_be_saved(text, c, self.categories)), None)
        if ordinary and not waiting and not self.open_draft and self.step != "fixed":
            answer = self._listed(kind, taluka) if kind else self.parts[-1]
            draft = self._start_draft()
            draft.update(
                words=[text],
                taluka=taluka,
                asks={"answer": answer, "category_id": ordinary["category_id"], "office": offices[office]["department_name"],
                      "about": kind["category_id"] if kind else ""},
            )
            self._offer_to_save()

    def _kind_at(self, kind: dict[str, Any], taluka: str) -> dict[str, Any]:
        return policy_link.for_place(self.repo, kind, taluka)

    def _listed(self, kind: dict[str, Any], taluka: str) -> str:
        """Office and time limit of this work. The taluka is named where it has a rule of its own."""
        service = service_name(kind, self.language)
        if policy_link.differs_by_place(self.repo, kind["category_id"], taluka):
            service = f"{service} ({taluka_name(taluka, self.language)})"
        department = self.repo.get_department(kind["responsible_department_id"]) or {}
        return chat_words.pick("directory", self.language, [], service=service, department=department_name(department, self.language), days=kind["sla_days"])

    def _offer_to_save(self) -> None:
        self.step = "save"
        self.say("save_question")
        self.state["question"] = self.parts[-1]
        self.reply["buttons"] = [self._button("save_it", "yes"), self._button("no")]

    # -------------------------------------------------------------- cases that exist already
    def _own_cases(self) -> dict[str, dict[str, Any]]:
        return {c["grievance_id"]: c for c in self.repo.list_grievances_by_auth_user(self.owner)}

    @staticmethod
    def _was_a_question(case: dict[str, Any]) -> bool:
        return bool(case["ai_auto_closed"])

    def _service(self, case: dict[str, Any]) -> str:
        if self._was_a_question(case):
            return self._pick("a_question")
        if case["sensitive"]:
            return self._pick("private_case")  # Other people in the home may see the phone.
        return service_name(self.repo.get_category(case["category_id"]) or {"subcategory": ""}, self.language)

    def _card(self, case: dict[str, Any]) -> dict[str, Any]:
        now = clock.now(self.repo)
        self.shown[case["grievance_id"]] = _news_of(case, now)
        return {
            "grievance_id": case["grievance_id"],
            "stage": stage_of(case),
            "service": self._service(case),
            "due": chat_words.day(due_of(case), self.language),
            "due_at": due_of(case).isoformat(),
            "late": is_late(case, now),
            "answered": self._was_a_question(case),
        }

    def _status(self, target: str = "") -> None:
        cases = self._own_cases()
        if not cases:
            return self.say("status_none_unchecked" if self.nameless or not self.user.phone else "status_none")
        case = cases.get(target)
        if not case:
            unfinished = [c for c in cases.values() if c["status"] != "Closed"] or list(cases.values())[:1]
            if len(unfinished) > 1:
                self.say("status_which")
                self.reply["buttons"] = [
                    {
                        "id": f"status:{c['grievance_id']}",
                        "label": f"{self._service(c)}, {chat_words.day(c['created_at'], self.language)}",
                    }
                    for c in unfinished[:6]
                ]
                return
            case = unfinished[0]
        self._show_case(case)

    def _show_case(self, case: dict[str, Any], *, ask_only: bool = False) -> None:
        card = self._card(case)
        gid, stage = card["grievance_id"], card["stage"]
        if card["answered"]:
            return self._show_answer(case, card, ask_only=ask_only)
        if more := policy.open_question(self.repo, case, self.language):
            return self._ask_policy(case, card, more)
        asks = self.shown[gid] in ("asks_place", "asks_since")
        if asks:
            self.say(f"officer_{self.shown[gid]}", service=card["service"])
        elif ask_only:
            self.say("ask_fixed")
        else:
            late = card["late"] and stage in ("received", "working")
            self.say(f"status_{'late' if late else stage}", service=card["service"], date=card["due"])
        self.reply["case"] = card
        if asks and not self.open_draft:
            answers = ("today", "days", "weeks", "months") if self.shown[gid] == "asks_since" else ()
            self.reply["buttons"] = [self._button(name) for name in (*answers, "unknown")]
            self.state.update(step="officer_asks", about=gid, question=self.parts[-1])
        elif stage == "fixed":
            self.reply["buttons"] = [self._button("fixed", f"fixed:{gid}"), self._button("not_fixed", f"not_fixed:{gid}")]
            if not self.open_draft:
                self.state.update(step="fixed", about=gid, question=self.parts[-1])
        elif self.open_draft:
            self.reply["buttons"] = [self._button("resume")]

    def _ask_policy(self, case: dict[str, Any], card: dict[str, Any], more: dict[str, Any]) -> None:
        """A detail that a new rule asks for. The case is filed already and goes on without it."""
        self.parts.append(policy_words.ask(more["field_id"], {"prompt": more["question"]}, self.language, service=card["service"]))
        self.reply["case"] = card
        if not self.open_draft:
            choices = [{"id": f"pick:{choice['label']}", "label": choice["label"]} for choice in more["choices"]]
            self.reply["buttons"] = [*choices, self._button("unknown")]
            self.state.update(step="officer_asks", about=case["grievance_id"], question=self.parts[-1])

    def _asks_yes_or_no(self) -> bool:
        case = self._own_cases().get(self.state["about"]) if self.step == "officer_asks" else None
        more = policy.open_question(self.repo, case, self.language) if case else None
        return bool(more and more["type"] == "boolean")

    def _show_answer(self, case: dict[str, Any], card: dict[str, Any], *, ask_only: bool = False) -> None:
        """A question that was answered from the official list. Only the person says whether that helped."""
        gid = card["grievance_id"]
        self.reply["case"] = card
        if card["stage"] != "fixed":
            return self.say("status_answered")
        if not ask_only:
            self.parts.append(str(case["resolution_text"]))
        self.say("ask_helped")
        self.reply["buttons"] = [self._button("helped", f"helped:{gid}"), self._button("not_helped", f"not_helped:{gid}")]
        if not self.open_draft:
            self.state.update(step="fixed", about=gid, question=self.parts[-1])

    def _answer_officer(self, text: str) -> None:
        """The answer to the one thing that an officer asked. Empty: the person does not know."""
        case = self._own_cases().get(self.state["about"])
        self.state.update(step="", about="", question="")
        vault = self.repo.get_citizen_vault(str(case["vault_id"])) if case else None
        who = (vault or {}).get("anonymized_alias") or "citizen"
        if case and policy.open_question(self.repo, case, self.language):
            again = policy.answer_in_words(self.repo, case, text, who=who, language=self.language)
            self.parts.append(again) if again else self.say("detail_saved")
            now = self.repo.get_grievance(case["grievance_id"]) or case
            if policy.open_question(self.repo, now, self.language):
                return self._show_case(now)
            self.reply["case"] = self._card(now)
            return
        saved = missing_detail.save(self.repo, case, text, who=who, action="DETAIL_TOLD") if case else None
        if not saved:
            return self.say("changed_meanwhile")
        self.say("detail_saved")
        self.reply["case"] = self._card(saved)

    def _is_it_fixed(self, fixed: bool, text: str, target: str = "") -> None:
        case = self._own_cases().get(target or self.state["about"])
        if not case:
            return self._status()
        gid, card = case["grievance_id"], self._card(case)
        if self.step == "fixed":
            self.state.update(step="", about="", question="")
        done = case["status"] in FIXED_STATUSES
        if done or (not fixed and case["status"] == "Closed"):
            action = DisputeRequest(action="confirm" if fixed else "dispute", reason=text or None)
            try:
                case = confirm_or_dispute_resolution(gid, action, self.user, self.cfg, self.repo)
            except HTTPException as exc:
                logger.info("The chat could not change a case (%s)", exc.status_code)
                self.say("changed_meanwhile")
            else:
                if card["answered"]:
                    self.say("answer_helped" if fixed else "answer_was_wrong")
                else:
                    self.say("fixed_thanks" if fixed else "reopened")
                    if not fixed:  # The appeal counts already. The reason only helps the officer.
                        self.say("ask_why")
                        self.reply["buttons"] = [self._button(code, f"{code}:{gid}") for code in APPEAL_REASONS]
                card = self._card(case)
        elif case["status"] == "Closed":
            self.say("status_closed", service=card["service"])
        else:
            self._leave_note(case, fixed, text)
            if fixed:
                self.say("fixed_early")
            else:
                self.say("status_late" if card["late"] else "still_waiting", service=card["service"], date=card["due"])
        self.reply["case"] = card

    def _why_not_fixed(self, code: str, target: str) -> None:
        case = self._own_cases().get(target)
        if not case:
            return self._status()
        vault = self.repo.get_citizen_vault(str(case["vault_id"])) if case.get("vault_id") else None
        saved = add_appeal_reason(self.repo, case, code, who=(vault or {}).get("anonymized_alias") or "citizen")
        if not saved:  # It has a reason, or somebody works on it again: say how it stands.
            return self._show_case(case)
        self.say("why_saved")
        self.reply["case"] = self._card(saved)

    def _leave_note(self, case: dict[str, Any], fixed: bool, text: str) -> None:
        """The work is not reported as done, so nothing changes. The officer sees what the person said."""
        vault = self.repo.get_citizen_vault(str(case["vault_id"])) if case.get("vault_id") else None
        record_audit_event(
            self.repo,
            grievance_id=case["grievance_id"],
            actor="CITIZEN",
            agent_or_user_name=(vault or {}).get("anonymized_alias") or "citizen",
            action="CITIZEN_SAYS_FIXED" if fixed else "CITIZEN_STILL_WAITING",
            policy_rule_applied="CITIZEN_FEEDBACK",
            decision_summary=_cut(text, 300) or ("The citizen says it is fixed." if fixed else "The citizen is still waiting."),
        )

    # -------------------------------------------------------------- filing
    def _story(self) -> str:
        """The complaint in the person's own words. Places are left out: "near the hospital" is not about a hospital."""
        draft = self.draft
        text = ". ".join(map(_sentence, draft["words"])) or draft["seen"]
        if draft["since"] and draft["since"] not in text and not said(draft["since"], text):
            text = f"{text}. {_sentence(draft['since'])}"
        if len(text) < 5:
            text = f"{text}: {self._place() or taluka_name(draft['taluka'], self.language)}"
        return text[:5000]

    def _intake_request(self) -> IntakeDraftRequest:
        draft = self.draft
        return IntakeDraftRequest(
            complaint_text=self._story(),
            language=self.language,  # type: ignore[arg-type]
            taluka=draft["taluka"],
            locality=_cut(self._place(), 190) or None,
            attachment_id=draft["photo"] or None,
            follow_up_answer="",  # The questions were asked here already.
            anonymous=self._hidden(),
        )

    def _job_name(self, request: IntakeDraftRequest) -> str:
        return f"{self.draft['id']}:{hashlib.sha256(request.model_dump_json().encode()).hexdigest()}"

    def _prepare(self) -> None:
        """Translate and sort while the person reads the summary, so that the yes is answered quickly."""
        request = self._intake_request()
        with _ready_guard:
            name = self._job_name(request)
            if name not in _ready:
                job = _preparing.submit(create_intake_draft, request, self.user, self.cfg, self.repo)
                _ready[name] = job, _preparing.submit(_search_numbers, job, self.cfg, self.categories)
            while len(_ready) > 200:
                _ready.popitem(last=False)

    def _prepared(self) -> tuple[IntakeDraftResponse, list[float] | None]:
        """The translated complaint and its search numbers. An empty list: they are late, go on without them."""
        request = self._intake_request()
        with _ready_guard:
            job, numbers = _ready.pop(self._job_name(request), (None, None))
        if job:
            try:
                draft = job.result(timeout=_PREPARED_WITHIN)
            except Exception as exc:
                logger.warning("Preparing the complaint failed (%s)", type(exc).__name__)
            else:
                try:
                    return draft, numbers.result(timeout=_NUMBERS_WITHIN)
                except Exception:
                    return draft, []
            # The person has said yes and waits. The words go to the officer as they are, still sorted by Prism.
            quick = self.cfg.model_copy(update={"gemini_api_key": ""})
            return create_intake_draft(request, self.user, quick, self.repo), []
        return create_intake_draft(request, self.user, self.cfg, self.repo), None

    def _file(self) -> None:
        draft = self.draft
        key = (self.user.user_id, f"chat-{draft['id']}")
        earlier = self.repo.find_submission(*key)  # Filed already, but the answer was lost on the way.
        case = self.repo.get_grievance(earlier) if earlier else None
        if not case:
            if draft["photo"]:
                try:
                    resolve_owned_attachment(self.repo, draft["photo"], self.user)
                except HTTPException:
                    draft["photo"] = ""
                    return self._ask("confirm", kind="photo_gone")
            try:
                case = self._create(key)
            except Exception as exc:
                logger.error("The chat could not file a complaint (%s)", type(exc).__name__)
                return self._ask("confirm", kind="file_failed")
        if case["sensitive"]:
            self.say("filed_private")
        elif case["status"] == "Auto-Resolved":
            self._close_draft()
            if draft["asks"]:
                self.say("question_saved")
            return self._show_answer(case, self._card(case), ask_only=bool(draft["asks"]))
        else:
            self.say("filed_sent" if case["status"] == "In Progress" else "filed_review", days=case["sla_days"])
            if case.get("duplicate_group_id"):
                self.say("filed_linked")
        self.reply["case"] = self._card(case)
        if draft["danger"]:
            self._show_help(words=False)
        self._close_draft()
        if draft["private"]:
            self._offer_separate()
        now = self.repo.get_grievance(case["grievance_id"]) if policy_link.active(self.repo) else None
        if now and (more := policy.open_question(self.repo, now, self.language)):
            self._ask_policy(now, self._card(now), more)

    def _ai_steps(self) -> list[dict[str, Any]]:
        """What the AI did in this conversation, for the log of the case."""
        draft = self.draft
        voices = [*draft["heard_by"], *([self.heard_by] if self.heard_by else [])]
        steps = [ai_log.heard(voices)] if voices else []
        if draft["seen"]:
            steps.append(ai_log.photo_described(self.cfg.gemini_model, agreed=True))
        if draft["question_by"]:
            steps.append(ai_log.question_chosen(draft["question"], draft["question_by"]))
        return steps

    def _save_answer(self, key: tuple[str, str]) -> dict[str, Any]:
        """The question and the answer that the person has just heard, as a case that is already answered."""
        draft, asks = self.draft, self.draft["asks"]
        if asks.get("about") and policy_link.differs_by_place(self.repo, asks["about"], draft["taluka"]):
            # The taluka came after the answer, and it has a rule of its own.
            kind = self._kind_at(self.repo.get_category(asks["about"]), draft["taluka"])
            asks = {**asks, "answer": self._listed(kind, draft["taluka"]), "office": kind["responsible_department"]}
        request = GrievanceSubmitRequest(
            raw_complaint_text=draft["words"][0],
            english_complaint_text=f"Only a question: which office does this, and how long may it take? Answered: {asks['office']}.",
            original_language=self.language,
            category_id=asks["category_id"],
            broad_location_taluka=draft["taluka"],
            broad_location_locality=geo_service.NO_PLACE_NEEDED,
            sentiment="Neutral",
            anonymous=self._hidden(),
            confirmed_by_citizen=True,
        )
        return create_grievance(
            request, self.user, self.cfg, self.repo,
            submission_key=key, embedding=[], explain_later=lambda _work: None, answered=asks["answer"], ai_steps=self._ai_steps(),
        )

    def _create(self, key: tuple[str, str]) -> dict[str, Any]:
        draft = self.draft
        if draft["asks"]:
            return self._save_answer(key)
        prepared, numbers = self._prepared()
        place = self._place()
        on_map = draft["lat"] is not None
        english = prepared.english_complaint_text
        request = GrievanceSubmitRequest(
            raw_complaint_text=prepared.transcript_text,
            english_complaint_text=english if len(english.strip()) >= 5 else prepared.transcript_text,
            original_language=self.language,
            category_id=prepared.suggested_category_id,
            broad_location_taluka=draft["taluka"],
            broad_location_locality=_cut(place, 190) or (geo_service.PLACE_ON_MAP if on_map else geo_service.PLACE_NOT_TOLD),
            geo_lat=draft["lat"],
            geo_lng=draft["lng"],
            attachment_id=draft["photo"] or None,
            ai_image_assessment=prepared.ai_image_assessment,
            sentiment=prepared.sentiment[:50],
            confidence_score=prepared.confidence_score,
            anonymous=self._hidden(),
            draft_token=prepared.draft_token,
            confirmed_by_citizen=True,
        )
        danger = Danger(tuple(draft["danger"]), draft["danger_id"], draft["found_by"]) if draft["danger"] else None
        return create_grievance(
            request, self.user, self.cfg, self.repo,
            submission_key=key, place_known=bool(place or on_map), since=draft["since"], known_danger=danger,
            asked=[{"question": draft["question"], "answer": draft["answer"]}] if draft["answer"] else [],
            embedding=numbers if len(english.strip()) >= 5 else None,
            explain_later=_after_the_reply,
            ai_steps=self._ai_steps(),
        )
