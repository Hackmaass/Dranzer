"""Step 6: every change of a case reaches the citizen in the chat by itself, once, in simple words of their language."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from tests.test_chat import NANDED, Talk, anonymous, buttons, resolve

LIGHTS = "The street lights near the school in Taroda village are off for four days"


@pytest.fixture(autouse=True)
def _own_folder(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)


def file_one(talk: Talk, words: str = LIGHTS) -> str:
    known = {c["grievance_id"] for c in talk.cases()}
    talk.say(words)
    for _ in range(6):
        if talk.helper["draft"]:
            break
        talk.tap("here", **NANDED) if "here" in buttons(talk.helper) else talk.say("near the school in Taroda village")
    talk.tap("yes")
    return next(c["grievance_id"] for c in talk.cases() if c["grievance_id"] not in known)


def start_work(client, officer_headers, gid: str) -> None:
    done = client.patch(f"/api/grievances/{gid}/status", headers=officer_headers, json={"status": "In Progress"})
    assert done.status_code == 200, done.text


@pytest.fixture()
def talk(client, citizen_headers) -> Talk:
    return Talk(client, citizen_headers, "en")


def test_every_change_appears_in_the_chat_by_itself(client, talk, officer_headers):
    gid = file_one(talk)
    before = len(talk.history())
    start_work(client, officer_headers, gid)
    news = talk.history()[before:]
    assert [m["from"] for m in news] == ["helper"] and news[0]["case"]["stage"] == "working"
    assert "the department has it" in news[0]["text"] and news[0]["case"]["grievance_id"] == gid
    resolve(client, officer_headers, gid)
    news = talk.history()[before + 1:]
    assert len(news) == 1 and "Is it really fixed?" in news[0]["text"]
    assert buttons(news[0]) == [f"fixed:{gid}", f"not_fixed:{gid}"]


def test_the_same_change_is_told_once(client, talk, officer_headers):
    gid = file_one(talk)
    start_work(client, officer_headers, gid)
    first = talk.history()
    assert talk.history() == first and talk.history() == first


def test_the_person_can_answer_the_news_in_words(client, talk, officer_headers, repo):
    gid = file_one(talk)
    resolve(client, officer_headers, gid)
    assert "Is it really fixed?" in talk.history()[-1]["text"]
    talk.say("No, it is still not fixed")
    assert repo.get_grievance(gid)["status"] == "Disputed"
    told = len(talk.history())
    assert "again" in talk.history()[-1]["text"], "what the person did is not news for them"
    resolve(client, officer_headers, gid)
    assert len(talk.history()) == told + 1 and buttons(talk.history()[-1]) == [f"fixed:{gid}", f"not_fixed:{gid}"]


@pytest.mark.parametrize(("language", "words"), [("mr", "खरंच झालं का?"), ("hi", "क्या सच में हो गया?")])
def test_the_news_is_in_the_language_of_the_person(client, talk, officer_headers, language, words):
    gid = file_one(talk)
    resolve(client, officer_headers, gid)
    messages = client.get(f"/api/chat?language={language}", headers=talk.headers).json()["messages"]
    assert words in messages[-1]["text"]


def test_a_late_case_is_told_with_the_true_reason(client, talk, officer_headers, repo):
    gid = file_one(talk)
    start_work(client, officer_headers, gid)
    talk.history()
    repo.update_grievance(gid, {"due_at": datetime.now(timezone.utc) - timedelta(hours=2)})
    news = talk.history()[-1]
    assert news["case"]["late"] and "time limit ended" in news["text"]


def test_news_waits_until_the_open_complaint_is_finished(client, talk, officer_headers):
    gid = file_one(talk)
    talk.say("There is a big pothole on the road")
    question = talk.helper
    assert not question["draft"] and buttons(question)
    resolve(client, officer_headers, gid)
    assert talk.history()[-1]["id"] == question["id"], "its buttons must stay the last ones"
    for _ in range(6):
        if talk.helper["draft"]:
            break
        talk.tap("here", **NANDED) if "here" in buttons(talk.helper) else talk.say("near the big temple in Vazirabad")
    talk.tap("yes")
    assert "Is it really fixed?" in talk.history()[-1]["text"]


def test_a_private_case_names_no_type_in_the_news(client, talk, officer_headers, repo):
    talk.say("My husband beats me every day")
    for button in ("yes", "taluka:Nanded", "yes"):
        if not talk.cases():
            talk.tap(button)
    gid = talk.cases()[0]["grievance_id"]
    resolve(client, officer_headers, gid)
    news = talk.history()[-1]
    said = f"{news['text']} {news['case']['service']}".lower()
    assert "really fixed" in said and not any(word in said for word in ("women", "violence", "husband", "abuse", "safety"))


def test_a_person_without_a_number_also_gets_the_news(client, officer_headers):
    talk = Talk(client, anonymous(client), "en")
    gid = file_one(talk)
    resolve(client, officer_headers, gid)
    assert "Is it really fixed?" in talk.history()[-1]["text"]


def test_nobody_gets_the_news_of_another_person(client, talk, officer_headers):
    gid = file_one(talk)
    other = Talk(client, anonymous(client), "en")
    file_one(other, "There is a big pothole on the road near the school in Taroda village for four days")
    before = other.history()
    resolve(client, officer_headers, gid)
    assert other.history() == before


def test_old_cases_do_not_flood_the_chat_after_an_update_of_the_app(client, talk, officer_headers, repo):
    """A conversation that was saved before this existed does not know what was told."""
    gid = file_one(talk)
    resolve(client, officer_headers, gid)
    auth_id = str(repo.get_citizen_vault(str(repo.get_grievance(gid)["vault_id"]))["auth_user_id"])
    version, state = repo.get_chat(auth_id)
    state.pop("told", None)
    assert repo.save_chat(auth_id, state, version)
    before = len(state["messages"])
    assert len(talk.history()) == before
    start_work(client, officer_headers, gid)
    assert len(talk.history()) == before + 1


def test_after_deleting_the_chat_new_changes_still_arrive(client, talk, officer_headers):
    gid = file_one(talk)
    assert client.delete("/api/chat", headers=talk.headers).status_code == 204
    assert len(talk.history()) == 1, "only the greeting"
    resolve(client, officer_headers, gid)
    assert "Is it really fixed?" in talk.history()[-1]["text"]


def test_the_officer_sees_that_the_app_shows_the_update(client, talk, officer_headers, repo):
    """Nothing is called "sent" that was not sent. The app shows it, and that is what the case says."""
    gid = file_one(talk)
    start_work(client, officer_headers, gid)
    rows = repo.list_notifications(gid)
    assert {row["channel"] for row in rows} == {"PUSH"} and {row["status"] for row in rows} == {"IN_APP"}
    assert len(rows) == 2


# ------------------------------------------------------------------ the officer asks for one missing detail
NO_PLACE = "There is no water in our lane for four days"


def ask(client, officer_headers, gid: str, about: str, expect: int = 204) -> None:
    answer = client.post(f"/api/admin/grievances/{gid}/ask", headers=officer_headers, json={"about": about})
    assert answer.status_code == expect, answer.text


def file_without_place(talk: Talk) -> str:
    talk.say(NO_PLACE)
    for _ in range(6):
        if talk.helper["draft"]:
            break
        ways = buttons(talk.helper)
        talk.tap("elsewhere" if "elsewhere" in ways else "taluka:Nanded" if "taluka:Nanded" in ways else "unknown")
    talk.tap("yes")
    return talk.cases()[0]["grievance_id"]


def test_the_officers_question_appears_in_the_chat_and_the_answer_on_the_case(client, talk, officer_headers, repo):
    gid = file_without_place(talk)
    assert "the exact place" in repo.get_grievance(gid)["case_notes"]["brief"]["missing"]
    ask(client, officer_headers, gid, "place")
    news = talk.history()[-1]
    assert "Where exactly is it?" in news["text"] and news["case"]["grievance_id"] == gid
    assert talk.history()[-1]["id"] == news["id"], "asked once"
    reply = talk.say("Behind the Hanuman temple in Taroda village")
    assert "told the officer" in reply["text"]
    case = repo.get_grievance(gid)
    assert "Hanuman temple" in case["broad_location_locality"] and len(talk.cases()) == 1
    notes = case["case_notes"]
    assert "question" not in notes and notes["brief"]["missing"] == []
    assert notes["asked"][-1] == {"question": "Where exactly is it?", "answer": "Behind the Hanuman temple in Taroda village"}
    shown = client.get(f"/api/admin/grievances/{gid}/full", headers=officer_headers).json()["grievance"]
    assert "Hanuman temple" in shown["case_notes"]["brief"]["where"]
    actions = [(e["actor"], e["action"]) for e in repo.list_audit_logs(gid)]
    assert ("HUMAN_OFFICER", "DETAIL_ASKED") in actions and ("CITIZEN", "DETAIL_TOLD") in actions
    assert talk.history()[-1]["text"] == reply["text"], "the answer is not told back as news"


@pytest.mark.parametrize(("answer", "saved"), [
    ({"text": "since last Monday"}, "since last Monday"), ({"button": "weeks"}, "A few weeks"),
    ({"button": "unknown"}, "The citizen does not know."), ({"text": "I don't know"}, "The citizen does not know."),
])
def test_since_when_can_be_answered_in_words_or_with_a_button(client, talk, officer_headers, repo, answer, saved):
    gid = file_one(talk)
    ask(client, officer_headers, gid, "since")
    assert "Since when" in talk.history()[-1]["text"] and "weeks" in buttons(talk.history()[-1])
    talk.send(**answer)
    notes = repo.get_grievance(gid)["case_notes"]
    assert notes["asked"][-1]["answer"] == saved and "question" not in notes


def test_a_new_problem_is_not_taken_as_the_answer(client, talk, officer_headers, repo, settings, monkeypatch):
    from tests.fake_ai import prism, use_fake_sarvam

    gid = file_one(talk)
    ask(client, officer_headers, gid, "since")
    talk.history()
    use_fake_sarvam(monkeypatch, settings, decide=prism("C001", 0.96, intent="problem", clear=0.95))
    talk.say("There is also a big pothole on the main road")
    assert repo.get_grievance(gid)["case_notes"]["question"] == "since"
    assert not repo.get_grievance(gid)["case_notes"].get("asked")


def test_danger_in_the_answer_is_not_lost(client, talk, officer_headers, repo):
    gid = file_one(talk)
    ask(client, officer_headers, gid, "place")
    talk.history()
    reply = talk.say("My husband beats me every day")
    assert "112" in str(reply["help"]) and repo.get_grievance(gid)["case_notes"]["question"] == "place"


def test_names_and_numbers_in_the_answer_do_not_reach_the_officer(client, talk, officer_headers, repo):
    gid = file_one(talk)
    ask(client, officer_headers, gid, "place")
    talk.history()
    talk.say("Behind the Hanuman temple, call Asha Patil on 9876543210")
    case = repo.get_grievance(gid)
    assert "Hanuman" in case["broad_location_locality"]
    assert not any(word in str(case) + str(repo.list_audit_logs(gid)) for word in ("9876543210", "Asha", "Patil"))


def test_the_question_is_only_for_an_open_and_ordinary_complaint(client, talk, officer_headers, login, repo):
    gid = file_one(talk)
    case = repo.get_grievance(gid)
    worker = login("field_worker", department_id=case["department_id"])
    ask(client, worker, gid, "place", expect=403)
    ask(client, officer_headers, gid, "phone number", expect=422)
    repo.update_grievance(gid, {"sensitive": True})
    ask(client, officer_headers, gid, "place", expect=409)
    repo.update_grievance(gid, {"sensitive": False, "status": "Closed"})
    ask(client, officer_headers, gid, "place", expect=409)


def test_asking_what_happened_also_repeats_the_officers_question(client, talk, officer_headers, repo):
    gid = file_one(talk)
    ask(client, officer_headers, gid, "place")
    reply = talk.say("What happened to my complaint?")
    assert "Where exactly is it?" in reply["text"]
    talk.say("Behind the Hanuman temple in Taroda village")
    assert "Hanuman" in repo.get_grievance(gid)["broad_location_locality"]


def test_the_question_can_also_be_asked_by_phone(client, talk, officer_headers, settings, repo, monkeypatch):
    gid = file_one(talk)
    ask(client, officer_headers, gid, "place")
    made = client.post(f"/api/admin/grievances/{gid}/call", headers=officer_headers).json()
    assert made["status"] == "SIMULATED_SENT" and "Where exactly is it?" in made["words"]
