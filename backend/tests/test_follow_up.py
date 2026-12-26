"""An unclear complaint gets one short question in the citizen's language, then goes to an officer."""

from __future__ import annotations

import pytest

from tests.test_known_gaps import submit


def draft(client, headers, text: str, **extra):
    res = client.post(
        "/api/grievances/intake-draft",
        headers=headers,
        json={"complaint_text": text, "taluka": "Nanded", "locality": "Vazirabad", **extra},
    )
    assert res.status_code == 200, res.text
    return res.json()


@pytest.mark.parametrize(
    "language,text,word",
    [("en", "Please help, this is very bad", "What"), ("mr", "खूप त्रास होतो आहे", "काय"), ("hi", "बहुत परेशानी है", "क्या")],
)
def test_unclear_complaint_gets_one_question_in_the_citizens_language(client, citizen_headers, language, text, word):
    question = draft(client, citizen_headers, text, language=language)["follow_up_question"]
    assert word in question and question.count("?") == 1 and len(question) < 160


def test_language_is_detected_when_the_app_does_not_say(client, citizen_headers):
    assert "काय" in draft(client, citizen_headers, "खूप त्रास होतो आहे")["follow_up_question"]


def test_a_clear_answer_finds_the_department(client, citizen_headers):
    body = draft(
        client, citizen_headers, "Please help, this is very bad", follow_up_answer="The water pipe is leaking"
    )
    assert body["follow_up_question"] is None
    assert body["suggested_category_id"] == "C003"
    assert "this is very bad" in body["transcript_text"] and "pipe is leaking" in body["transcript_text"]


def test_still_unclear_is_accepted_and_an_officer_reads_it(client, citizen_headers):
    body = draft(client, citizen_headers, "Please help, this is very bad", follow_up_answer="It is just bad")
    assert body["follow_up_question"] is None, "never ask twice"
    assert body["requires_human_review_preview"] is True
    case = submit(
        client, citizen_headers, body["transcript_text"], body["suggested_category_id"], draft_token=body["draft_token"]
    )
    assert case.status_code == 201
    assert case.json()["status"] == "In Review"
    assert case.json()["department_id"] == "D020"


def test_clear_or_dangerous_complaints_are_not_delayed_by_a_question(client, citizen_headers):
    for text in ("Large pothole on the road", "My husband beats me every day", "माझा नवरा मला मारहाण करतो"):
        assert draft(client, citizen_headers, text)["follow_up_question"] is None


def test_unheard_recording_asks_the_citizen_to_say_it_again(client, citizen_headers):
    body = draft(client, citizen_headers, "", language="hi", audio_base64="AAAA", audio_mime_type="audio/mp4")
    assert "दोबारा" in body["follow_up_question"]
