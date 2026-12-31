"""Extension 5 in the conversation itself: the citizen reads the reminder, and a report that was begun is not forgotten."""

from __future__ import annotations

import pytest

from app.extensions import silence, store
from tests.extensions.test_silence import move
from tests.test_chat import NO_WATER, Talk, buttons, resolve

pytestmark = pytest.mark.usefixtures("_own_folder")


@pytest.fixture()
def _own_folder(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)


@pytest.fixture()
def talk(client, citizen_headers) -> Talk:
    return Talk(client, citizen_headers)


def told(talk: Talk, question: str) -> list[dict]:
    return [m for m in talk.history() if silence.CHAT_TEXT[question][talk.language] in m["text"]]


def draft_waits(repo) -> list[dict]:
    return [row["data"] for row in store.find(repo, silence.WAIT) if row["data"]["question"] == "unfinished_report"]


def test_a_reminder_about_a_repair_is_read_in_the_chat_once_and_has_its_buttons(client, talk, officer_headers, repo):
    gid = talk.file()["grievance_id"]
    resolve(client, officer_headers, gid)
    assert buttons(talk.history()[-1]) == [f"fixed:{gid}", f"not_fixed:{gid}"]
    assert not told(talk, "fixed")

    move(client, officer_headers, 25)
    assert len(told(talk, "fixed")) == 1 and len(told(talk, "fixed")) == 1  # Looking twice adds nothing.
    assert buttons(talk.history()[-1]) == [f"fixed:{gid}", f"not_fixed:{gid}"]
    move(client, officer_headers, 48)
    assert len(told(talk, "fixed")) == 2
    move(client, officer_headers, 24 * 30)
    assert len(told(talk, "fixed")) == 2 and repo.get_grievance(gid)["status"] == "Resolved"

    talk.tap(f"fixed:{gid}")
    assert repo.get_grievance(gid)["status"] == "Closed" and silence.waiting_for(repo, gid) is None


def test_who_looks_only_after_the_reminder_is_not_told_the_same_thing_twice(client, talk, officer_headers):
    gid = talk.file()["grievance_id"]
    before = len(talk.history())
    resolve(client, officer_headers, gid)
    move(client, officer_headers, 25)
    assert len(talk.history()) == before + 1 and not told(talk, "fixed")


@pytest.mark.parametrize("language", ["mr", "hi", "en"])
def test_an_unfinished_report_is_brought_back_and_goes_on_where_it_stopped(client, citizen_headers, officer_headers, repo, language):
    talk = Talk(client, citizen_headers, language)
    talk.say({"en": "There is no water in our lane"}.get(language, NO_WATER))
    open_question = talk.helper["text"]
    assert [row["status"] for row in draft_waits(repo)] == ["waiting"]
    move(client, officer_headers, 25)
    assert len(told(talk, "unfinished_report")) == 1 == len(told(talk, "unfinished_report"))
    assert buttons(talk.history()[-1]) == ["resume", "stop"]
    assert not talk.cases()  # Silence sends nothing.

    talk.tap("resume")
    assert talk.helper["text"] and (talk.helper["buttons"] or talk.helper["text"] == open_question or talk.helper.get("draft"))
    assert len([row for row in draft_waits(repo) if not row["answered_at"]]) == 1  # It is open again, so it is waited for again.


def test_a_report_that_was_sent_stopped_or_erased_is_not_waited_for(client, talk, officer_headers, repo):
    talk.file()
    assert all(row["answered_at"] for row in draft_waits(repo))
    talk.say("आमच्या गावात रस्त्यावर मोठा खड्डा आहे")
    assert sum(not row["answered_at"] for row in draft_waits(repo)) == 1
    talk.tap("stop")
    assert all(row["answered_at"] for row in draft_waits(repo))
    talk.tap("resume")
    assert sum(not row["answered_at"] for row in draft_waits(repo)) == 1
    client.delete("/api/chat", headers=talk.headers)
    assert all(row["answered_at"] for row in draft_waits(repo))
    move(client, officer_headers, 100)
    assert not told(talk, "unfinished_report")


def test_no_word_of_an_unfinished_report_is_kept_in_the_wait(talk, repo):
    talk.say(NO_WATER)
    assert NO_WATER not in str(draft_waits(repo)) and draft_waits(repo)[0]["prompt"] == ""


def test_a_failing_reminder_never_costs_the_message(talk, monkeypatch):
    monkeypatch.setattr(silence, "start_waiting", lambda *a, **k: 1 / 0)
    assert talk.say(NO_WATER)["text"]


def test_the_question_of_an_officer_is_reminded_too_and_ends_with_the_answer(client, talk, officer_headers, repo):
    gid = talk.file()["grievance_id"]
    notes = repo.get_grievance(gid).get("case_notes") or {}
    repo.update_grievance(gid, {"case_notes": {**notes, "question": "place"}})
    talk.history()
    move(client, officer_headers, 1)  # The check finds the question and starts to wait.
    assert silence.waiting_for(repo, gid)["question"] == "missing_detail"
    move(client, officer_headers, 25)
    assert len(told(talk, "missing_detail")) == 1
    talk.say("शाळेच्या मागे")
    move(client, officer_headers, 1)
    assert silence.waiting_for(repo, gid) is None
