"""Only a simple question about the official directory is answered by the system. Repairs never are."""

from __future__ import annotations

import re

import pytest

from tests.test_follow_up import draft
from tests.test_known_gaps import submit


def ask(client, headers, text: str, language: str = "en", category_id: str | None = None):
    body = draft(client, headers, text, language=language)
    case = submit(
        client,
        headers,
        body["transcript_text"],
        category_id or body["suggested_category_id"],
        original_language=language,
        draft_token=body["draft_token"],
        answer_acknowledged=bool(body["answer_preview"]),
    )
    assert case.status_code == 201, case.text
    return body, case.json()


@pytest.mark.parametrize(
    "language,text,facts",
    [
        ("en", "Which department handles streetlight repair?", ["Electricity Distribution Department", "5 days"]),
        ("en", "How many days does a land record correction take?", ["Revenue Department", "15 days"]),
        ("mr", "रस्त्यावरील खड्डे कोणता विभाग पाहतो?", ["खड्डे / खराब रस्ते", "सार्वजनिक बांधकाम विभाग", "5 दिवस"]),
        ("hi", "राशन कार्ड का काम कौन सा विभाग देखता है?", ["राशन दुकान की शिकायत", "खाद्य एवं नागरिक आपूर्ति विभाग", "7 दिन"]),
    ],
)
def test_a_directory_question_is_answered_from_official_data(client, citizen_headers, repo, language, text, facts):
    body, case = ask(client, citizen_headers, text, language)
    assert body["follow_up_question"] is None
    for fact in facts:
        assert fact in body["answer_preview"] and fact in case["resolution_text"]
    if language != "en":
        assert not re.search("[A-Za-z]", body["answer_preview"]), "no English inside a Marathi or Hindi answer"
    assert case["status"] == "Auto-Resolved", "answered, but only the citizen closes it"
    assert case["ai_auto_closed"] is True and case["resolution_actor"] == "AI_SYSTEM"
    assert case["policy_gate_reason"].startswith("INFORMATION_ANSWERED")
    assert repo.list_work_orders(grievance_id=case["grievance_id"]) == [], "nobody is sent out for a question"
    assert case["duplicate_group_id"] is None


def test_the_citizen_accepts_or_disputes_the_answer(client, citizen_headers):
    _, case = ask(client, citizen_headers, "Which department handles streetlight repair?")
    path = f"/api/grievances/{case['grievance_id']}/dispute"
    closed = client.post(path, headers=citizen_headers, json={"action": "confirm"}).json()
    assert closed["status"] == "Closed"
    again = client.post(path, headers=citizen_headers, json={"action": "dispute", "reason": "Wrong office"}).json()
    assert again["status"] == "Disputed" and again["ai_auto_closed"] is False
    assert again["resolution_actor"] == "NOT_RESOLVED"


@pytest.mark.parametrize(
    "text",
    [
        "My streetlight is broken, which department handles it?",
        "The water pipe is leaking. Which department handles it?",
        "How long will the road stay broken?",
        "Large pothole on the main road",
        "आमच्या गल्लीत रस्त्यावर खड्डे आहेत, कोणता विभाग पाहतो?",
        "हमारी सड़क पर गड्ढे हैं, कौन सा विभाग देखता है?",
        "Which department handles harassment by a husband who beats his wife?",
        "Which office takes the bribe for a land record correction?",
        "Which department handles confidential medical records?",
        "Which department handles the exposed electric wire?",
    ],
)
def test_repairs_and_private_matters_are_never_auto_resolved(client, citizen_headers, text):
    body, case = ask(client, citizen_headers, text)
    assert body["answer_preview"] is None
    assert case["status"] in {"In Review", "In Progress"} and case["ai_auto_closed"] is False


def test_a_photo_means_it_is_a_problem_not_a_question(repo):
    from app.services.information_service import official_answer

    question = "Which department handles streetlight repair?"
    args = dict(raw_text=question, english_text=question, category=repo.get_category("C009"), language="en",
                categories=repo.get_categories(), departments=repo.get_departments())
    assert official_answer(**args, has_photo=False)
    assert official_answer(**args, has_photo=True) is None
    assert official_answer(**{**args, "departments": []}, has_photo=False) is None, "no official record, no answer"
    assert official_answer(**{**args, "category": repo.get_category("C001")}, has_photo=False) is None


def test_the_app_cannot_claim_an_answer(client, citizen_headers):
    case = submit(client, citizen_headers, "Large pothole on the main road", "C001", answer_preview="Fixed").json()
    assert case["status"] != "Auto-Resolved"
