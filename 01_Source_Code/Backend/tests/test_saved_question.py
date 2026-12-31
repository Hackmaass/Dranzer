"""A simple question is answered from the official list, and kept as an answered case after the person's clear yes."""

from __future__ import annotations

import pytest

from tests.fake_ai import prism, use_fake_sarvam
from tests.test_chat import EVERYTHING, NANDED, Talk, buttons

WATER = {
    "mr": "पाण्याची तक्रार कोणता विभाग बघतो?",
    "hi": "पानी की शिकायत कौन सा विभाग देखता है?",
    "en": "Which department looks after water complaints?",
}


def asks(office: str = "D002", kind: str = "C004", sure: float = 0.9, **more):
    """Prism understands a question. ``office`` is its answer to "which office does this?"."""
    return prism(kind, sure, intent="question", asks=0.95, office=office, **more)


@pytest.fixture()
def talk(client, citizen_headers) -> Talk:
    return Talk(client, citizen_headers)


def answered(repo, talk) -> dict:
    return repo.get_grievance(talk.cases()[0]["grievance_id"])


@pytest.mark.parametrize("language", ["mr", "hi", "en"])
def test_a_question_becomes_an_answered_case_after_a_clear_yes(client, citizen_headers, settings, monkeypatch, repo, language):
    use_fake_sarvam(monkeypatch, settings, decide=asks())
    talk = Talk(client, citizen_headers, language)
    reply = talk.say(WATER[language])
    office = {"mr": "पाणीपुरवठा विभाग", "hi": "जल आपूर्ति विभाग", "en": "Water Supply Department"}[language]
    assert office in reply["text"] and "5" in reply["text"] and reply["text"].count("?") == 1
    assert buttons(reply) == ["yes", "no"] and talk.cases() == [], "nothing is saved before the yes"

    where = talk.tap("yes")
    assert "taluka:Nanded" in buttons(where) and talk.cases() == []
    done = talk.tap("taluka:Nanded")
    case = answered(repo, talk)
    assert case["status"] == "Auto-Resolved" and case["resolution_actor"] == "AI_SYSTEM"
    assert case["policy_gate_reason"].startswith("INFORMATION_ANSWERED") and case["category_id"] == "C004"
    assert office in case["resolution_text"] and case["raw_complaint_text"] == WATER[language]
    assert case["broad_location_taluka"] == "Nanded" and case["duplicate_group_id"] is None
    assert repo.list_work_orders(grievance_id=case["grievance_id"]) == [], "nobody is sent out for a question"
    gid = case["grievance_id"]
    assert buttons(done) == [f"helped:{gid}", f"not_helped:{gid}"] and done["case"]["answered"] is True
    policy = next(e for e in repo.list_audit_logs(grievance_id=gid) if e["action"] == "TRIAGE_AND_ROUTE")
    assert policy["actor"] == "AI_SYSTEM" and "INFORMATION_ANSWERED" in policy["policy_rule_applied"]


def test_the_person_says_whether_the_answer_helped(talk, settings, monkeypatch, repo):
    use_fake_sarvam(monkeypatch, settings, decide=asks())
    for button, status in (("helped", "Closed"), ("not_helped", "Disputed")):
        talk.say(WATER["mr"])
        talk.tap("yes")
        if "taluka:Nanded" in buttons(talk.helper):
            talk.tap("taluka:Nanded")
        gid = buttons(talk.helper)[0].split(":")[1]
        reply = talk.tap(f"{button}:{gid}")
        assert repo.get_grievance(gid)["status"] == status
        assert "तक्रार" not in reply["text"], "it was a question, not a complaint"


def test_a_typed_yes_counts_and_the_known_taluka_is_not_asked_again(talk, settings, monkeypatch, repo):
    talk.file(EVERYTHING)  # In Hadgaon.
    use_fake_sarvam(monkeypatch, settings, decide=asks())
    talk.say(WATER["mr"])
    talk.say("हो")
    saved = next(c for c in map(lambda c: repo.get_grievance(c["grievance_id"]), talk.cases()) if c["ai_auto_closed"])
    assert saved["broad_location_taluka"] == "Hadgaon" and saved["status"] == "Auto-Resolved"


def test_no_saves_nothing_and_a_problem_is_a_complaint(talk, settings, monkeypatch):
    use_fake_sarvam(monkeypatch, settings, decide=asks())
    talk.say(WATER["mr"])
    talk.tap("no")
    assert talk.cases() == []
    talk.say(WATER["mr"])
    use_fake_sarvam(monkeypatch, settings, decide=prism("C004", 0.95, intent="problem", clear=0.95))
    talk.say(EVERYTHING)
    assert talk.helper["draft"]["taluka"] == "हदगाव"
    talk.tap("yes")
    assert [c["status"] for c in talk.cases()] != ["Auto-Resolved"] and len(talk.cases()) == 1


@pytest.mark.parametrize("words", ["बघू", "कदाचित", "हो पण नको"])
def test_an_unclear_yes_saves_nothing(talk, settings, monkeypatch, words):
    use_fake_sarvam(monkeypatch, settings, decide=asks())
    talk.say(WATER["mr"])
    use_fake_sarvam(monkeypatch, settings, decide=prism(intent="yes"))
    talk.say(words)
    assert talk.cases() == [] and not any(b.startswith("taluka:") for b in buttons(talk.helper))


@pytest.mark.parametrize(
    "words, office, kind",
    [
        ("माझ्या गल्लीत पाणी येत नाही, कोणता विभाग बघतो?", "D002", "C004"),
        ("The street light in our lane is broken, who repairs it?", "D005", "C009"),
        ("नवरा मारतो तर कोणता विभाग बघतो?", "D017", "C017"),
        ("तलाठी लाच मागतो, कोणता विभाग बघतो?", "D006", "C013"),
        ("Which department handles harassment by a husband?", "D017", "C017"),
    ],
)
def test_a_problem_a_bribe_or_a_private_matter_is_never_offered_as_answered(client, citizen_headers, settings, monkeypatch, words, office, kind):
    use_fake_sarvam(monkeypatch, settings, decide=asks(office, kind))
    talk = Talk(client, citizen_headers, "en" if words.isascii() else "mr")
    assert buttons(talk.say(words)) != ["yes", "no"]
    talk.say("yes" if words.isascii() else "हो")
    assert talk.cases() == []


def test_an_office_that_is_not_sure_is_not_named(talk, settings, monkeypatch):
    use_fake_sarvam(monkeypatch, settings, decide=asks("D002", "none", 0.4))
    reply = talk.say("हे कोण बघतं?")
    assert "विभाग" not in reply["text"] and not reply["buttons"]


def test_without_a_sure_type_the_office_and_the_range_of_its_deadlines_are_named(talk, settings, monkeypatch):
    use_fake_sarvam(monkeypatch, settings, decide=asks("D002", "C028", 0.9))  # The word "department" misleads the sorter.
    reply = talk.say(WATER["mr"])
    assert "पाणीपुरवठा विभाग" in reply["text"] and "2 ते 5" in reply["text"]


def test_a_danger_found_when_saving_goes_to_a_person(talk, settings, monkeypatch, repo):
    use_fake_sarvam(monkeypatch, settings, decide=asks())
    talk.say(WATER["mr"])
    talk.tap("yes")
    use_fake_sarvam(monkeypatch, settings, decide=asks(harm=0.95))
    talk.tap("taluka:Nanded")
    case = answered(repo, talk)
    assert case["status"] == "In Review" and case["ai_auto_closed"] is False and case["sensitive"] is True


def test_a_question_in_the_middle_of_a_complaint_is_only_answered(talk, settings, monkeypatch):
    talk.say("नळाला पाणी येत नाही")
    use_fake_sarvam(monkeypatch, settings, decide=asks())
    reply = talk.say(WATER["mr"])
    assert "here" in buttons(reply), "the complaint goes on"


def test_the_status_of_an_answered_question(talk, settings, monkeypatch):
    use_fake_sarvam(monkeypatch, settings, decide=asks())
    talk.say(WATER["mr"])
    talk.tap("yes")
    talk.tap("here", **NANDED)
    gid = talk.cases()[0]["grievance_id"]
    reply = talk.tap("status")
    assert buttons(reply) == [f"helped:{gid}", f"not_helped:{gid}"] and "काम झालं" not in reply["text"]
    talk.tap(f"helped:{gid}")
    assert "प्रश्न" in talk.tap("status")["text"]


def test_a_new_message_instead_of_the_taluka_is_not_added_to_the_question(talk, settings, monkeypatch):
    use_fake_sarvam(monkeypatch, settings, decide=asks())
    talk.say(WATER["mr"])
    talk.tap("yes")
    use_fake_sarvam(monkeypatch, settings, decide=prism("C001", 0.95, intent="adds", clear=0.95))
    talk.say("रस्त्यावर मोठा खड्डा पडलाय")
    assert "here" in buttons(talk.helper) and talk.cases() == []
    use_fake_sarvam(monkeypatch, settings, decide=asks())


# ------------------------------------------------------------------ the two other cases that the organizers ask for
def test_two_people_with_the_same_problem_are_linked_and_both_are_kept(client, talk, settings, monkeypatch, repo):
    from tests.test_chat import anonymous

    use_fake_sarvam(monkeypatch, settings, decide=prism("C003", 0.95, intent="problem", clear=0.95))
    pipe = "देगलूरला मारुती मंदिराजवळ दोन दिवसांपासून पाईप फुटलाय, पाणी वाया जातंय"
    first = talk.file(pipe)
    other = Talk(client, anonymous(client))
    second = other.file("देगलूर, मारुती मंदिराजवळ पाण्याचा पाईप फुटला आहे, दोन दिवस झाले")
    assert first["grievance_id"] != second["grievance_id"]
    one, two = (repo.get_grievance(c["grievance_id"]) for c in (first, second))
    assert two["duplicate_group_id"] and one["duplicate_group_id"] == two["duplicate_group_id"]
    assert two["status"] == "In Review" and two["policy_gate_reason"].startswith("DUPLICATE_CLUSTER_ALERT")
    assert "अजून" in other.helper["text"], "the person hears that others reported it too"


def test_a_sensitive_story_waits_for_a_person_and_stays_private(talk, repo):
    talk.say("माझा नवरा मला रोज मारतो")
    talk.tap("here", **NANDED)
    talk.tap("yes")
    case = answered(repo, talk)
    assert case["sensitive"] and case["identity_hiding"] and case["status"] == "In Review" and not case["ai_auto_closed"]
    assert case["geo_lat"] is None or case["location_precision"] != "EXACT_CIVIC"
    assert case["langfuse_trace_url"] is None
    assert repo.get_citizen_vault(str(case["vault_id"]))["full_name"] is None
