"""The helper's voice, piece by piece. Fixed sentences come from stored files, only new words are made by Sarvam.

Every piece is an MP3 of the same kind and without a header, so pieces are joined by placing one after the other.
``scripts/store_voice.py`` makes the files. Their name depends on the words and the voice, so nothing outdated plays.
"""

from __future__ import annotations

from collections.abc import Iterable
from concurrent.futures import wait
import csv
from functools import lru_cache
import hashlib
import re
import threading

from app.config import Settings
from app.services import chat_words, sarvam_service
from app.services.ai_client import start
from app.services.district import DISTRICT_FILE

FOLDER = DISTRICT_FILE.with_name("voice")
LONGEST_WAIT = 5.0  # Seconds. After that the phone reads the text with its own voice.
_PIECE = 110  # Letters. Short sentences stay together, which sounds better. Longer texts are made side by side.
_SHORT = 12  # A last word alone sounds chopped.
_SENTENCE_END = re.compile(r"(?<=[.!?।…])\s+")

# What almost every conversation needs, in the first two wordings, and every help sentence. A stored sentence saves time
# only where the whole reply is stored. The rest is made once and then remembered.
OFTEN = (
    "hello", "got_it", "ask_what", "ask_here", "ask_place", "ask_landmark", "ask_taluka", "ask_since", "looking", "moment",
    "summary", "summary_spoken", "filed_sent", "filed_review", "filed_private", "not_heard", "help_danger",
    "help_electric", "help_self", "tell_officer", "offer_help", "keep_private", "ask_fixed", "status_fixed", "fixed_thanks",
    "question_saved", "ask_helped",
)

_remembered: dict[str, bytes] = {}
_guard = threading.Lock()


def forget() -> None:
    with _guard:
        _remembered.clear()


def name_of(text: str, language: str) -> str:
    voice = f"{sarvam_service.VOICE_MODEL}|{sarvam_service.VOICES[language]}|{language}|{text}"
    return hashlib.sha256(voice.encode()).hexdigest()[:20]


@lru_cache(maxsize=1)
def _deadlines() -> list[str]:
    """The official time limits, so that "the time limit is 5 days" is a stored sentence too."""
    with DISTRICT_FILE.with_name("grievance_category_master.csv").open(encoding="utf-8-sig", newline="") as file:
        return sorted({row["sla_days"] for row in csv.DictReader(file)}, key=int)


def fixed(language: str, kinds: Iterable[str] | None = None, versions: int | None = None) -> list[str]:
    """The parts of our own sentences that never change. "नमस्कार Asha!" changes, "काही नवीन तक्रार आहे का?" does not."""
    sentences = chat_words.book()["sentences"]
    found: dict[str, None] = {}
    for kind in kinds or sentences:
        for version in sentences[kind][language][:versions]:
            run: list[str] = []
            for sentence in [*_SENTENCE_END.split(version), "{end}"]:
                if "{" not in sentence:
                    run.append(chat_words.aloud(sentence))
                    continue
                if run:
                    found[" ".join(run)] = None
                run = []
                if set(re.findall(r"\{(\w+)\}", sentence)) == {"days"}:
                    found.update(dict.fromkeys(chat_words.fill(sentence, days=days) for days in _deadlines()))
    return list(found)


@lru_cache(maxsize=3)
def _fixed_parts(language: str) -> tuple[frozenset[str], re.Pattern[str]]:
    texts = sorted(fixed(language), key=len, reverse=True)
    return frozenset(texts), re.compile(rf"(?:^|(?<=\s))({'|'.join(map(re.escape, texts))})(?=\s|$)")


def _sentences(text: str) -> list[str]:
    parts: list[str] = []
    for sentence in _SENTENCE_END.split(text.strip()):
        if parts and (len(parts[-1]) + len(sentence) < _PIECE or len(sentence) < _SHORT):
            parts[-1] = f"{parts[-1]} {sentence}"
        elif sentence:
            parts.append(sentence)
    return parts


def pieces(text: str, language: str) -> list[str]:
    """Our fixed sentences stay whole. The words between them are cut at the end of a sentence."""
    known, pattern = _fixed_parts(language)
    parts: list[str] = []
    for part in pattern.split(text):
        parts.extend([part] if part in known else _sentences(part))
    return parts


def _sound(settings: Settings, text: str, language: str) -> bytes | None:
    name = name_of(text, language)
    stored = FOLDER / f"{name}.mp3"
    if stored.is_file():
        return stored.read_bytes()
    with _guard:
        if name in _remembered:
            return _remembered[name]
    sound = sarvam_service.speak(settings, text, language)
    if sound and text in _fixed_parts(language)[0]:  # Personal words are never kept.
        with _guard:
            _remembered[name] = sound
    return sound


def speak(settings: Settings, text: str, language: str) -> bytes | None:
    """The whole text as one MP3, or None when a part of it cannot be spoken in time."""
    if language not in sarvam_service.VOICES or not text.strip():
        return None
    parts = pieces(chat_words.aloud(text), language)
    jobs = [start(lambda part=part: _sound(settings, part, language)) for part in parts]
    wait(jobs, timeout=LONGEST_WAIT)
    sounds = [job.result() if job.done() and job.exception() is None else None for job in jobs]
    return b"".join(sounds) if all(sounds) else None  # type: ignore[arg-type]
