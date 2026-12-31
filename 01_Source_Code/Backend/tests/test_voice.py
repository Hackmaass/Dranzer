"""Step 4 of the chat plan: a quick, natural voice. Fixed sentences are stored, slow services are overtaken."""

from __future__ import annotations

import json
import time

import pytest

from app.services import ai_client, chat_words, sarvam_service, voice_store
from tests.fake_ai import use_fake_gemini, use_fake_sarvam

MP3 = b"\xff\xf3\x80\xc4"
ASK_SINCE = chat_words.book()["sentences"]["ask_since"]["mr"][0]
SUMMARY = chat_words.book()["sentences"]["summary"]["mr"][0]


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(voice_store, "FOLDER", tmp_path)
    voice_store.forget()
    yield tmp_path
    voice_store.forget()


def store(folder, text: str, sound: bytes, language: str = "mr") -> None:
    (folder / f"{voice_store.name_of(text, language)}.mp3").write_bytes(sound)


def spoken(calls) -> list[str]:
    return [body["json"]["text"] for path, body in calls if path == "text-to-speech/stream"]


def sound_of(body: dict) -> bytes:
    return MP3 + body["text"].encode()


def test_a_fixed_sentence_needs_no_service_and_no_key(folder, settings):
    store(folder, ASK_SINCE, MP3 + b"stored")
    assert voice_store.speak(settings, ASK_SINCE, "mr") == MP3 + b"stored"


def test_only_the_new_part_of_a_reply_is_made(folder, settings, monkeypatch):
    calls = use_fake_sarvam(monkeypatch, settings, speak=sound_of)
    store(folder, SUMMARY, MP3 + b"stored")
    mine = "चार दिवस पाणी नाही? खूप त्रास होत असेल."
    assert voice_store.speak(settings, f"{mine} {SUMMARY}", "mr") == sound_of({"text": mine}) + MP3 + b"stored"
    assert spoken(calls) == [mine]


def test_the_greeting_is_stored_and_only_the_name_is_new(folder, settings, monkeypatch):
    calls = use_fake_sarvam(monkeypatch, settings, speak=sound_of)
    hello = chat_words.pick("hello", "mr", [], name=" Asha")
    name, rest = hello.split("! ")
    store(folder, rest, MP3 + b"rest")
    assert voice_store.speak(settings, hello, "mr") == sound_of({"text": f"{name}!"}) + MP3 + b"rest"
    assert spoken(calls) == [f"{name}!"]


def test_a_fixed_sentence_is_paid_once_and_personal_words_are_not_kept(settings, monkeypatch):
    calls = use_fake_sarvam(monkeypatch, settings, speak=sound_of)
    for _ in range(2):
        assert voice_store.speak(settings, ASK_SINCE, "mr") == sound_of({"text": ASK_SINCE})
    assert spoken(calls) == [ASK_SINCE]
    for _ in range(2):
        voice_store.speak(settings, "आशाच्या घरासमोर खड्डा आहे.", "mr")
    assert spoken(calls)[1:] == ["आशाच्या घरासमोर खड्डा आहे."] * 2


def test_when_one_part_fails_the_phone_reads_everything(folder, settings, monkeypatch):
    store(folder, SUMMARY, MP3)
    use_fake_sarvam(monkeypatch, settings, speak=500)
    assert voice_store.speak(settings, f"खूप त्रास होत असेल. {SUMMARY}", "mr") is None


def test_a_slow_voice_does_not_keep_the_person_waiting(settings, monkeypatch):
    monkeypatch.setattr(voice_store, "LONGEST_WAIT", 0.3)
    use_fake_sarvam(monkeypatch, settings, speak=lambda body: time.sleep(1) or sound_of(body))
    began = time.monotonic()
    assert voice_store.speak(settings, "खूप त्रास होत असेल.", "mr") is None
    assert time.monotonic() - began < 0.8


def test_short_sentences_stay_together_and_long_texts_are_made_side_by_side(settings, monkeypatch):
    short = "गावात पाणी बंद आहे. खूप त्रास होत असेल. सांगा."
    assert voice_store.pieces(short, "mr") == [short]
    long = " ".join(f"हे गावातलं {n} नंबरचं मोठं वाक्य आहे, ते ऐकायला थोडा वेळ लागतो." for n in range(6)) + " हो?"
    parts = voice_store.pieces(long, "mr")
    assert " ".join(parts) == long and len(parts) > 2 and all(12 < len(part) < 130 for part in parts)
    use_fake_sarvam(monkeypatch, settings, speak=lambda body: time.sleep(0.3) or sound_of(body))
    began = time.monotonic()
    assert voice_store.speak(settings, long, "mr") == b"".join(sound_of({"text": part}) for part in parts)
    assert time.monotonic() - began < 0.8


@pytest.mark.parametrize("language", ["mr", "hi", "en"])
def test_stored_sentences_belong_to_the_words_and_the_voice_of_today(language, monkeypatch):
    """After a change of words or voice, ``scripts/store_voice.py`` makes the missing files. Nothing outdated plays."""
    from pathlib import Path

    real = Path(voice_store.__file__).resolve().parents[3] / "Other_Files" / "data" / "voice"
    stored = {path.stem for path in real.glob("*.mp3")}
    wanted = {voice_store.name_of(text, language) for text in voice_store.fixed(language, voice_store.OFTEN, 2)}
    assert wanted <= stored
    everything = {voice_store.name_of(t, lang) for lang in ("mr", "hi", "en") for t in voice_store.fixed(lang)}
    assert stored <= everything


@pytest.mark.parametrize("language", ["mr", "hi", "en"])
def test_the_answer_after_the_yes_is_stored_for_every_official_deadline(language):
    texts = voice_store.fixed(language, ["filed_sent"])
    reply = chat_words.pick("filed_sent", language, [], days=5)
    assert all(part in texts for part in voice_store.pieces(reply, language))


@pytest.mark.parametrize("language", ["mr", "hi", "en"])
@pytest.mark.parametrize("kind", ["help_danger", "help_electric", "help_self", "no_officer"])
def test_a_help_number_is_said_digit_by_digit_and_from_a_file(folder, settings, monkeypatch, kind, language):
    """Without internet to Sarvam the number must still be heard, and as "1 1 2"."""
    text = chat_words.pick(kind, language, [])
    calls = use_fake_sarvam(monkeypatch, settings, speak=500)
    for part in voice_store.fixed(language, [kind]):
        assert "112" not in part and "14416" not in part
        store(folder, part, MP3 + b"stored", language)
    assert voice_store.speak(settings, text, language), "the app may send the written text"
    assert voice_store.speak(settings, chat_words.aloud(text), language), "or the text as it is spoken"
    assert spoken(calls) == []


def test_the_app_bridges_a_long_wait_with_a_stored_sentence():
    from pathlib import Path

    app = Path(voice_store.__file__).resolve().parents[3] / "Frontend" / "citizen-app" / "src" / "i18n" / "translations.ts"
    words = app.read_text(encoding="utf-8")
    for language, (sentence, *_) in chat_words.book()["sentences"]["moment"].items():
        assert f'oneMoment: "{sentence}"' in words, language


def test_one_day_is_not_one_days():
    assert "limit is 1 day." in chat_words.pick("filed_sent", "en", [], days=1)
    assert "limit is 1 day," in chat_words.pick("directory_office", "en", [], department="Office", days=1)
    assert "limit is 15 days." in chat_words.pick("filed_sent", "en", [], days=15)
    assert not any("1 days" in text and "15" not in text for text in voice_store.fixed("en"))


# ------------------------------------------------------------------ the yes is answered quickly
def test_the_officers_text_is_written_after_the_answer(client, citizen_headers, settings, monkeypatch, repo):
    from app.services import chat_service
    from tests.fake_ai import prism, reading
    from tests.test_chat import EVERYTHING, Talk

    asked: list[str] = []

    def gemini(call):
        prompt = str(call["contents"])
        if "District Grievance Officer" in prompt:
            asked.append("explanation")
            time.sleep(0.8)
            return "Briefing: check the valve."
        return reading(suggested_category_id="C004", detected_language="mr")

    vectors: list[str] = []
    use_fake_sarvam(monkeypatch, settings, decide=prism("C004", 0.96, intent="problem", clear=0.95))
    use_fake_gemini(monkeypatch, settings, gemini, vector=lambda call: vectors.append(str(call["contents"])) or [0.1] * 768)
    talk = Talk(client, citizen_headers)
    assert talk.say(EVERYTHING)["draft"]
    time.sleep(0.3)  # The person reads the summary. Similar cases are looked up meanwhile.
    prepared = len(vectors)
    began = time.monotonic()
    talk.tap("yes")
    assert time.monotonic() - began < 0.7
    assert prepared == 1 and len(vectors) == 1, "the search text is prepared once and used"
    gid = talk.cases()[0]["grievance_id"]
    assert "check the valve" not in repo.get_grievance(gid)["ai_explanation"]
    chat_service.finish_background_work()
    case = repo.get_grievance(gid)
    assert "check the valve" in case["ai_explanation"] and "SLA Watchdog" in case["ai_explanation"]
    log = next(e for e in repo.list_audit_logs(grievance_id=gid) if e["action"] == "EXPLANATION_WRITTEN")
    assert log["actor"] == "AI_SYSTEM" and log["model_name"] == settings.gemini_model


# ------------------------------------------------------------------ slow services are overtaken
def test_a_slow_first_answer_is_overtaken():
    slow = lambda: time.sleep(1) or "slow"  # noqa: E731
    began = time.monotonic()
    assert ai_client.first_answer([slow, lambda: "quick"], patience=0.1, seconds=3) == "quick"
    assert time.monotonic() - began < 0.6


def test_a_failed_first_answer_starts_the_next_at_once():
    def broken():
        raise RuntimeError("away")

    began = time.monotonic()
    assert ai_client.first_answer([broken, lambda: None, lambda: "third"], patience=2, seconds=5) == "third"
    assert time.monotonic() - began < 1


def test_nobody_waits_longer_than_the_limit():
    began = time.monotonic()
    assert ai_client.first_answer([lambda: time.sleep(1.5) or "late"], patience=0.1, seconds=0.3) is None
    assert time.monotonic() - began < 0.8


def test_the_first_call_alone_is_enough_when_it_is_quick():
    asked = []
    assert ai_client.first_answer([lambda: "first", lambda: asked.append(1)], patience=1, seconds=2) == "first"
    assert asked == []


def test_one_hanging_decision_is_asked_again(settings, monkeypatch):
    monkeypatch.setattr(sarvam_service, "PATIENCE", 0.1)
    answers = {"answers": {"a": {"type": "noul", "noul": 0.9}}}
    calls = use_fake_sarvam(
        monkeypatch, settings, decide=lambda _body: (time.sleep(2) if len(calls) == 1 else None) or answers
    )
    began = time.monotonic()
    answer = sarvam_service.decide(settings, "पाणी नाही", {"a": {"type": "noul", "text": "?"}}, seconds=3)
    assert sarvam_service.yes(answer, "a") == 0.9 and len(calls) == 2
    assert time.monotonic() - began < 1.5


def test_gemini_listens_when_sarvam_hangs(client, settings, monkeypatch):
    from app.services import chat_service
    from tests.test_chat import Talk, clip

    monkeypatch.setattr(chat_service, "_LISTEN_PATIENCE", 0.1)
    use_fake_sarvam(monkeypatch, settings, listen=lambda _body: time.sleep(1.5) or {"transcript": "late"})
    use_fake_gemini(monkeypatch, settings, lambda _call: "HEARD: आमच्या गल्लीत चार दिवस झाले पाणी नाही")
    headers = {"Authorization": f"Bearer {client.post('/api/auth/citizen/anonymous').json()['access_token']}"}
    talk = Talk(client, headers)
    began = time.monotonic()
    talk.send(**clip())
    assert "पाणी नाही" in json.dumps(talk.turn, ensure_ascii=False) and time.monotonic() - began < 1.4


def test_a_request_for_search_numbers_that_hangs_is_asked_again(settings, monkeypatch):
    from app.services import embedding_service

    monkeypatch.setattr(embedding_service, "_PATIENCE", 0.2)
    asked: list[str] = []

    def vector(call):
        asked.append(str(call["contents"]))
        time.sleep(2 if len(asked) == 1 else 0)
        return [0.2] * 768

    use_fake_gemini(monkeypatch, settings, vector=vector)
    began = time.monotonic()
    assert embedding_service.EmbeddingService(settings).embed_complaint(english_text="No water") == [0.2] * 768
    assert time.monotonic() - began < 1 and len(asked) == 2


def test_the_yes_does_not_wait_for_a_service_that_hangs(client, citizen_headers, settings, monkeypatch, repo):
    """The complaint is filed without the search numbers. They are added after the reply."""
    from app.services import chat_service
    from tests.fake_ai import prism, reading
    from tests.test_chat import EVERYTHING, Talk

    monkeypatch.setattr(chat_service, "_NUMBERS_WITHIN", 0.2)
    use_fake_sarvam(monkeypatch, settings, decide=prism("C004", 0.96, intent="problem", clear=0.95))
    use_fake_gemini(
        monkeypatch, settings, lambda _c: reading(suggested_category_id="C004", detected_language="mr"),
        vector=lambda _call: time.sleep(1.5) or [0.3] * 768,
    )
    talk = Talk(client, citizen_headers)
    talk.say(EVERYTHING)
    began = time.monotonic()
    talk.tap("yes")
    assert time.monotonic() - began < 1
    gid = talk.cases()[0]["grievance_id"]

    def closeness() -> float:
        found = repo.match_live_grievances([0.3] * 768, "Hadgaon", category_id="C004")
        return next(case["similarity"] for case in found if case["grievance_id"] == gid)

    assert closeness() == 0, "no numbers yet, and never made-up ones that look real"
    chat_service.finish_background_work()
    assert closeness() == pytest.approx(1.0)


def test_a_broken_service_gives_no_made_up_numbers(settings, monkeypatch):
    from app.services.embedding_service import EmbeddingService

    def broken(_call):
        raise ConnectionError("away")

    use_fake_gemini(monkeypatch, settings, vector=broken)
    assert EmbeddingService(settings).embed_complaint(english_text="No water") is None
