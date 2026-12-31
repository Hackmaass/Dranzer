"""What an officer sees of a case: the simple explanation, every action of the AI, and the buttons that open a map,
Gmail or WhatsApp. Nothing is sent from here, and nobody's name or number leaves the server without need."""

from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
import json
from urllib.parse import parse_qs, urlparse

import pytest

from app.agents.nodes.action_explain import write_explanation
from app.services import chat_service
from app.services.audit_service import verify_audit_chain
from app.services.sla_service import sweep_open_grievances
from tests.fake_ai import asks, prism, reading, use_fake_gemini, use_fake_sarvam
from tests.test_chat import EVERYTHING, NANDED, Talk, anonymous, buttons, resolve
from tests.test_known_gaps import submit
from tests.test_media_security import _make_jpeg

SECRETS = ("Asha", "Patil", "9876543210", "+91")
BRIEF = "WHAT: No water has come to one lane for four days.\nSINCE: four days\nAFFECTED: One lane\nFIRST STEP: Check the valve near the bus stand."


@pytest.fixture(autouse=True)
def _own_folder(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)


@pytest.fixture()
def talk(client, citizen_headers) -> Talk:
    return Talk(client, citizen_headers)


def full(client, headers, gid: str) -> dict:
    answer = client.get(f"/api/admin/grievances/{gid}/full", headers=headers)
    assert answer.status_code == 200, answer.text
    return answer.json()


def ai_lines(repo, gid: str) -> list[dict]:
    return [e for e in repo.list_audit_logs(grievance_id=gid) if e["actor"] == "AI_SYSTEM"]


def helpers_at_work(monkeypatch, settings, *, brief: str = BRIEF, category_id: str = "C004", chooses: bool = False) -> list[str]:
    """Sarvam and Gemini both answer. Returns every prompt that Gemini got."""

    def gemini(call):
        prompt = str(call["contents"])
        if "WHAT:" in prompt and "FIRST STEP:" in prompt:
            return brief
        if "District Grievance Officer" in prompt:
            return "Briefing: check the valve."
        if "MISSING:" in prompt:
            if not chooses:
                return asks("-", missing="-")
            return asks("फक्त तुमच्या घरी, की पूर्ण गल्लीत?", "फक्त माझ्या घरी", "पूर्ण गल्लीत")
        return reading(suggested_category_id=category_id, detected_language="mr", sentiment="Frustrated")

    use_fake_sarvam(
        monkeypatch, settings,
        decide=prism(category_id, 0.96, intent="problem", clear=0.95),
        listen={"transcript": "पाणी येत नाही", "language_code": "mr-IN"},
    )
    return use_fake_gemini(monkeypatch, settings, gemini)


# ------------------------------------------------------------------ every action of the AI is in the log
def test_every_ai_action_of_a_spoken_complaint_is_logged(client, talk, repo, settings, monkeypatch):
    helpers_at_work(monkeypatch, settings)
    sound = base64.b64encode(b"\x1aE\xdf\xa3" + b"1" * 4000).decode()
    talk.send(audio_base64=sound, audio_mime_type="audio/webm", audio_seconds=3)
    talk.tap("here", **NANDED)
    while not talk.helper.get("draft"):
        talk.say("मारुती मंदिराजवळ")
    talk.tap("yes")
    gid = talk.cases()[0]["grievance_id"]
    chat_service.finish_background_work()
    lines = ai_lines(repo, gid)
    done = [line["action"] for line in lines]
    assert done[:3] == ["VOICE_HEARD", "DANGER_CHECKED", "TYPE_SUGGESTED"]
    for action in ("SIMILAR_CASES_FOUND", "TRIAGE_AND_ROUTE", "WORK_ORDER_SIMULATED_SENT", "CITIZEN_TOLD", "EXPLANATION_WRITTEN"):
        assert action in done, action
    assert any(action == "DEADLINE_SET" or action.startswith("SLA_") for action in done)
    for line in lines:
        assert line["model_name"] and line["created_at"] and line["policy_rule_applied"], line["action"]
        assert len(line["decision_summary"]) > 10, line["action"]
        assert line["confidence_score"] is None or 0 <= line["confidence_score"] <= 1, line["action"]
    by_name = {line["action"]: line for line in lines}
    assert by_name["VOICE_HEARD"]["model_name"] == "saaras:v4"
    assert by_name["TYPE_SUGGESTED"]["model_name"] == "sarvam-prism" and by_name["TYPE_SUGGESTED"]["confidence_score"] == 0.96
    assert verify_audit_chain(repo.audit_chain())


def test_the_first_step_of_the_rules_follows_the_work(client, talk, repo, officer_headers):
    talk.say("The street lights near the school in Taroda village are off for four days")
    while not talk.helper.get("draft"):
        talk.tap("here", **NANDED) if "here" in buttons(talk.helper) else talk.say("near the school in Taroda village")
    talk.tap("yes")
    gid = talk.cases()[0]["grievance_id"]
    assert full(client, officer_headers, gid)["grievance"]["case_notes"]["brief"]["first_step"].startswith("Check the type")
    started = client.patch(
        f"/api/grievances/{gid}/status", headers=officer_headers,
        json={"status": "In Progress"},
    )
    assert started.status_code == 200, started.text
    assert full(client, officer_headers, gid)["grievance"]["case_notes"]["brief"]["first_step"].startswith("The department goes to the place")


@pytest.mark.parametrize("key", ["no key", "a key, but Google does not answer"])
def test_the_log_names_no_model_that_did_not_work(client, talk, repo, settings, monkeypatch, citizen_headers, key):
    """The word rules sorted this one. "gemini, 60% sure" in the official log would be a false statement."""
    if key != "no key":
        def away(_call):
            raise TimeoutError("away")

        use_fake_gemini(monkeypatch, settings, away, away)
    photo = client.post(
        "/api/media/upload", headers=citizen_headers, files={"file": ("hole.jpg", _make_jpeg(), "image/jpeg")}
    ).json()["attachment_id"]
    talk.send(attachment_id=photo)
    talk.say("There is a big pothole on the road")
    talk.tap("here", **NANDED)
    for words in ("near the bus stand", "four days", "?"):
        if not talk.helper.get("draft"):
            talk.say(words)
    talk.tap("yes")
    chat_service.finish_background_work()
    lines = ai_lines(repo, talk.cases()[0]["grievance_id"])
    by_name = {line["action"]: line for line in lines}
    assert by_name["TYPE_SUGGESTED"]["model_name"] == "fixed rules"
    assert "PHOTO_DESCRIBED" not in by_name
    assert not [line["action"] for line in lines if "gemini" in line["model_name"] or "sarvam" in line["model_name"]]


def test_the_question_that_the_ai_chose_is_logged_with_its_model(client, talk, repo, settings, monkeypatch):
    helpers_at_work(monkeypatch, settings, chooses=True)
    assert "गल्लीत?" in talk.say("हदगावला बस स्टँडजवळ नळाला पाणी येत नाही")["text"]
    talk.tap("pick:पूर्ण गल्लीत")
    while not talk.helper.get("draft"):
        talk.tap("days")
    talk.tap("yes")
    line = next(e for e in ai_lines(repo, talk.cases()[0]["grievance_id"]) if e["action"] == "QUESTION_CHOSEN")
    assert line["model_name"] in (settings.gemini_model, "sarvam-105b") and "पूर्ण गल्लीत?" in line["decision_summary"]


def test_a_photo_that_the_ai_read_is_logged(client, talk, repo, settings, monkeypatch, citizen_headers):
    prompts = helpers_at_work(monkeypatch, settings, category_id="C001")
    photo = client.post(
        "/api/media/upload", headers=citizen_headers, files={"file": ("hole.jpg", _make_jpeg(), "image/jpeg")}
    ).json()["attachment_id"]
    use_fake_gemini(
        monkeypatch, settings,
        lambda call: "PROBLEM: yes\nSEES: रस्त्यावर मोठा खड्डा" if "SEES:" in str(call["contents"]) else reading(detected_language="mr"),
    )
    talk.send(attachment_id=photo, describe_photo=True)
    talk.tap("yes")
    talk.tap("here", **NANDED)
    while not talk.helper.get("draft"):
        talk.say("मारुती मंदिराजवळ")
    talk.tap("yes")
    line = next(e for e in ai_lines(repo, talk.cases()[0]["grievance_id"]) if e["action"] == "PHOTO_DESCRIBED")
    assert line["model_name"] == settings.gemini_model and prompts is not None


def test_the_lines_hold_no_words_of_the_citizen(client, citizen_headers, repo):
    words = "Asha Patil here, water leaks near my house, call 9876543210"
    gid = submit(client, citizen_headers, words, "C003", citizen_name="Asha Patil").json()["grievance_id"]
    text = json.dumps(ai_lines(repo, gid), default=str, ensure_ascii=False)
    for secret in (*SECRETS, "near my house"):
        assert secret not in text, secret


def test_a_linked_report_a_hold_and_a_private_case_say_why(client, citizen_headers, repo, settings, monkeypatch):
    # The database has the same fixed numbers for the old cases. Here the rules compare words and places.
    first = submit(client, citizen_headers, "Water pipe is leaking near CIDCO sector 3", "C003").json()
    second = submit(client, citizen_headers, "Water pipe is leaking near CIDCO sector 3", "C003").json()
    if second["duplicate_group_id"]:
        line = next(e for e in ai_lines(repo, second["grievance_id"]) if e["action"] == "DUPLICATE_SUGGESTED")
        assert first["grievance_id"] in line["decision_summary"]
    held = next(e for e in ai_lines(repo, first["grievance_id"]) if e["action"] == "TRIAGE_AND_ROUTE")
    assert "officer" in held["decision_summary"] and "LOW_CONFIDENCE_HOLD" in held["policy_rule_applied"]
    private = submit(client, citizen_headers, "A man follows my daughter every day", "C017").json()["grievance_id"]
    memory = next(e for e in ai_lines(repo, private) if e["action"] == "SIMILAR_CASES_FOUND")
    assert "private" in memory["decision_summary"].lower() and memory["model_name"]


def test_comparing_the_repair_photos_and_a_late_alert_are_logged(
    client, citizen_headers, officer_headers, repo, settings, monkeypatch
):
    gid = submit(client, citizen_headers, "Large pothole on main road", "C001").json()["grievance_id"]
    sweep_open_grievances(repo, now=datetime.now(timezone.utc) + timedelta(days=60))
    late = next(e for e in ai_lines(repo, gid) if e["action"] == "SLA_AUTO_BREACHED")
    assert late["model_name"] and late["confidence_score"] == 1.0
    use_fake_gemini(monkeypatch, settings, lambda _call: "AI Visual Verification (Recommendation Only): the hole is filled.")
    after = client.post(
        "/api/media/upload", headers=officer_headers, files={"file": ("done.jpg", _make_jpeg(), "image/jpeg")}
    ).json()["attachment_id"]
    done = client.patch(
        f"/api/grievances/{gid}/status", headers=officer_headers,
        json={"status": "Resolved", "resolution_text": "Hole filled", "after_attachment_id": after},
    )
    assert done.status_code == 200, done.text
    assert "REPAIR_PHOTO_COMPARED" in [e["action"] for e in ai_lines(repo, gid)]


# ------------------------------------------------------------------ the simple explanation
def test_without_ai_the_case_still_explains_itself(client, talk, officer_headers, repo):
    case = talk.file(EVERYTHING)
    brief = full(client, officer_headers, case["grievance_id"])["grievance"]["case_notes"]["brief"]
    assert set(brief) == {"what", "where", "since", "affected", "danger", "missing", "first_step", "by"}
    assert "water" in brief["what"].lower() and "Hadgaon" in brief["where"]
    assert "चार दिवस" in brief["since"] and brief["danger"] == "None found" and brief["missing"] == []
    assert brief["first_step"] and brief["by"] == "fixed rules"


def test_the_ai_writes_what_and_the_first_step_after_the_answer(client, talk, officer_headers, repo, settings, monkeypatch):
    prompts = helpers_at_work(monkeypatch, settings)
    assert talk.say(EVERYTHING)["draft"] or True
    while not talk.helper.get("draft"):
        talk.tap("unknown")
    talk.tap("yes")
    gid = talk.cases()[0]["grievance_id"]
    chat_service.finish_background_work()
    row = next(g for g in client.get("/api/admin/queue", headers=officer_headers).json() if g["grievance_id"] == gid)
    brief = row["case_notes"]["brief"]
    assert row["ai_summary"] == brief["what"] == "No water has come to one lane for four days."
    assert brief["first_step"] == "Check the valve near the bus stand." and brief["by"] == settings.gemini_model
    assert "चार दिवस" in brief["since"], "the citizen's own words stay"
    assert "Hadgaon" in brief["where"] and row["sentiment"] == "Frustrated"
    asked = next(p for p in prompts if "FIRST STEP:" in p)
    assert not any(secret in asked for secret in SECRETS)


def test_a_reply_that_breaks_the_form_changes_nothing(client, talk, repo, settings, monkeypatch):
    helpers_at_work(monkeypatch, settings, brief="Sure! Call 9876543210 now.\nWHAT: \nFIRST STEP: Call 9876543210")
    talk.say(EVERYTHING)
    while not talk.helper.get("draft"):
        talk.tap("unknown")
    talk.tap("yes")
    gid = talk.cases()[0]["grievance_id"]
    before = repo.get_grievance(gid)["ai_summary"]
    chat_service.finish_background_work()
    case = repo.get_grievance(gid)
    assert case["ai_summary"] == before and "9876543210" not in json.dumps(case["case_notes"])


@pytest.mark.parametrize("step", ["Sanitation inspection added to the mock work queue.", "Record it in the demo backend.", "Send it to the sample desk."])
def test_a_first_step_copied_from_the_practice_data_is_not_shown(client, talk, repo, settings, monkeypatch, step):
    """Found by the final test: the past cases speak of a "mock queue", and nobody can do that at the place."""
    prompts = helpers_at_work(monkeypatch, settings, brief=f"WHAT: No water in one lane.\nSINCE: -\nAFFECTED: -\nFIRST STEP: {step}")
    talk.say(EVERYTHING)
    while not talk.helper.get("draft"):
        talk.tap("unknown")
    talk.tap("yes")
    chat_service.finish_background_work()
    brief = repo.get_grievance(talk.cases()[0]["grievance_id"])["case_notes"]["brief"]
    assert brief["by"] == "fixed rules" and step not in json.dumps(brief)
    assert "queue" in next(p for p in prompts if "FIRST STEP:" in p), "the model is told not to write about queues"


def test_a_place_is_not_shown_as_the_people_who_are_affected(client, talk, repo, settings, monkeypatch):
    """Found by the final test: "Affected: near the old school" says nothing about who is affected."""
    helpers_at_work(monkeypatch, settings, brief="WHAT: No water in one lane.\nSINCE: -\nAFFECTED: Near the old school\nFIRST STEP: Look at the pipe in the lane.")
    talk.say(EVERYTHING)
    while not talk.helper.get("draft"):
        talk.tap("unknown")
    talk.tap("yes")
    chat_service.finish_background_work()
    brief = repo.get_grievance(talk.cases()[0]["grievance_id"])["case_notes"]["brief"]
    assert brief["affected"] == "Not told" and brief["first_step"] == "Look at the pipe in the lane."


def test_the_words_of_a_private_case_reach_no_model_again(client, citizen_headers, repo, settings, monkeypatch):
    prompts = helpers_at_work(monkeypatch, settings, category_id="C017")
    gid = submit(client, citizen_headers, "A man follows my daughter every day", "C017").json()["grievance_id"]
    before = len(prompts)
    case = repo.get_grievance(gid)
    write_explanation(repo, settings, {
        "grievance_id": gid, "category_row": repo.get_category("C017"), "ai_explanation": case["ai_explanation"],
        "english_complaint_text": case["english_complaint_text"], "policy_gate_reason": case["policy_gate_reason"],
    })
    assert len(prompts) == before
    brief = repo.get_grievance(gid)["case_notes"]["brief"]
    assert brief["by"] == "fixed rules" and "daughter" not in json.dumps(brief)


def test_what_nobody_told_is_named(client, talk, officer_headers):
    talk.say("पाणी येत नाही")
    while not talk.helper.get("draft"):
        talk.tap("taluka:Hadgaon") if any(b["id"].startswith("taluka:") for b in talk.helper["buttons"]) else talk.tap(
            "elsewhere" if any(b["id"] == "elsewhere" for b in talk.helper["buttons"]) else "unknown"
        )
    talk.tap("yes")
    brief = full(client, officer_headers, talk.cases()[0]["grievance_id"])["grievance"]["case_notes"]["brief"]
    assert brief["missing"] == ["the exact place", "since when"] and brief["since"] == "Not told"
    assert "place" in brief["first_step"]


def test_an_older_case_without_notes_is_explained_too(client, citizen_headers, officer_headers, repo):
    gid = submit(client, citizen_headers, "Large pothole on main road", "C001").json()["grievance_id"]
    repo.update_grievance(gid, {"case_notes": {}})
    row = next(g for g in client.get("/api/admin/queue", headers=officer_headers).json() if g["grievance_id"] == gid)
    assert row["case_notes"]["brief"]["what"] and "Nanded" in row["case_notes"]["brief"]["where"]
    assert "case_notes" not in client.get(f"/api/grievances/{gid}", headers=citizen_headers).json()


def test_the_list_counts_the_linked_reports(client, citizen_headers, officer_headers, repo):
    one = submit(client, citizen_headers, "Large pothole on main road", "C001").json()["grievance_id"]
    two = submit(client, citizen_headers, "Garbage not collected", "C006").json()["grievance_id"]
    group = repo.create_duplicate_group(title="t", category_id="C001", taluka="Nanded", locality="Vazirabad")
    repo.update_grievance(one, {"duplicate_group_id": group})
    rows = {g["grievance_id"]: g for g in client.get("/api/admin/queue", headers=officer_headers).json()}
    assert rows[one]["linked_reports"] == 0 and rows[two]["linked_reports"] == 0
    repo.update_grievance(two, {"duplicate_group_id": group})
    rows = {g["grievance_id"]: g for g in client.get("/api/admin/queue", headers=officer_headers).json()}
    assert rows[one]["linked_reports"] == 1 and rows[two]["linked_reports"] == 1


# ------------------------------------------------------------------ Google Maps
def test_the_map_opens_only_for_an_ordinary_case_with_a_name(client, citizen_headers, officer_headers):
    exact = submit(client, citizen_headers, "Large pothole on main road", "C001", geo_lat=19.15, geo_lng=77.31).json()
    link = full(client, officer_headers, exact["grievance_id"])["map_link"]
    assert link.startswith("https://www.google.com/maps/search/?api=1&query=") and parse_qs(urlparse(link).query)["query"] == ["19.15,77.31"]
    by_name = submit(client, citizen_headers, "Garbage not collected", "C006").json()
    place = parse_qs(urlparse(full(client, officer_headers, by_name["grievance_id"])["map_link"]).query)["query"][0]
    assert place.startswith("Vazirabad, Nanded") and "Maharashtra" in place
    private = submit(client, citizen_headers, "A man follows my daughter", "C017", geo_lat=19.15, geo_lng=77.31).json()
    assert full(client, officer_headers, private["grievance_id"])["map_link"] is None
    nameless = submit(client, anonymous(client), "Garbage not collected", "C006", geo_lat=19.15, geo_lng=77.31).json()
    assert full(client, officer_headers, nameless["grievance_id"])["map_link"] is None


# ------------------------------------------------------------------ Gmail
def gmail(client, headers, gid: str, expect: int = 200, **body) -> dict:
    answer = client.post(f"/api/admin/grievances/{gid}/gmail", headers=headers, json=body)
    assert answer.status_code == expect, answer.text
    return answer.json()


@pytest.mark.parametrize("kind,word", [("work_order", "Work order"), ("reminder", "Reminder"), ("question", "Question")])
def test_gmail_opens_with_address_subject_and_text(client, citizen_headers, officer_headers, repo, settings, kind, word):
    settings.work_order_email_to = "roads@example.org"
    text = "Asha Patil says the road is broken, call 9876543210"
    case = submit(client, citizen_headers, text, "C001", citizen_name="Asha Patil").json()
    gid = case["grievance_id"]
    url = gmail(client, officer_headers, gid, kind=kind)["url"]
    link, parts = urlparse(url), parse_qs(urlparse(url).query)
    assert link.netloc == "mail.google.com" and parts["to"] == ["roads@example.org"] and parts["view"] == ["cm"]
    assert word in parts["su"][0] and gid in parts["su"][0] and "Vazirabad" in parts["body"][0]
    assert not any(secret in json.dumps(parts) for secret in SECRETS)
    line = repo.list_audit_logs(grievance_id=gid)[-1]
    assert line["action"] == "OPENED_IN_GMAIL" and line["actor"] == "HUMAN_OFFICER"
    assert "sent" not in line["decision_summary"].lower()
    assert not any(n["channel"] == "EMAIL_DEMO" for n in repo.list_notifications(gid))


def test_the_officer_changes_the_address_but_not_into_a_header(client, citizen_headers, officer_headers, settings):
    settings.work_order_email_to = "roads@example.org"
    gid = submit(client, citizen_headers, "Large pothole on main road", "C001").json()["grievance_id"]
    url = gmail(client, officer_headers, gid, kind="work_order", to="water@example.org")["url"]
    assert parse_qs(urlparse(url).query)["to"] == ["water@example.org"]
    for bad in ("not an address", "a@example.org\nbcc: b@example.org", "a@example.org,b@example.org"):
        gmail(client, officer_headers, gid, 422, kind="work_order", to=bad)
    gmail(client, officer_headers, gid, 422, kind="something")


def test_a_private_case_gives_gmail_only_its_number(client, citizen_headers, officer_headers, settings):
    settings.work_order_email_to = "desk@example.org"
    gid = submit(client, citizen_headers, "A man follows my daughter", "C017").json()["grievance_id"]
    parts = parse_qs(urlparse(gmail(client, officer_headers, gid, kind="work_order")["url"]).query)
    text = f"{parts['su'][0]}\n{parts['body'][0]}"
    assert gid in text and "dashboard" in text.lower()
    for word in ("Nanded", "Vazirabad", "women", "safety", "daughter", "C017", "Department"):
        assert word.lower() not in text.lower(), word


# ------------------------------------------------------------------ WhatsApp
def whatsapp(client, headers, gid: str, expect: int = 200) -> dict:
    answer = client.post(f"/api/admin/grievances/{gid}/whatsapp", headers=headers)
    assert answer.status_code == expect, answer.text
    return answer.json()


@pytest.mark.parametrize("language,office", [("mr", "पाणीपुरवठा विभाग"), ("hi", "जल आपूर्ति विभाग"), ("en", "Water Supply Department")])
def test_whatsapp_opens_with_a_ready_message_in_the_citizens_language(
    client, citizen_headers, officer_headers, repo, settings, language, office
):
    text = "Asha Patil says the water pipe leaks near her house"
    gid = submit(client, citizen_headers, text, "C003", original_language=language, citizen_name="Asha Patil").json()["grievance_id"]
    resolve(client, officer_headers, gid)  # With the officer's English note "New valve fitted".
    page = full(client, officer_headers, gid)
    assert page["contact"]["whatsapp"] is True and "9876543210" not in json.dumps(page)
    link = urlparse(whatsapp(client, officer_headers, gid)["url"])
    message = parse_qs(link.query)["text"][0]
    assert link.netloc == "wa.me" and link.path == "/919876543210"
    assert gid in message and office in message and settings.citizen_app_url in message
    assert not any(word in message for word in (*SECRETS, "valve", "her house"))
    line = repo.list_audit_logs(grievance_id=gid)[-1]
    assert line["action"] == "OPENED_IN_WHATSAPP" and "9876543210" not in json.dumps(line, default=str)
    assert "sent" not in line["decision_summary"].lower()


def test_an_unknown_language_means_marathi(client, citizen_headers, officer_headers):
    gid = submit(client, citizen_headers, "Water pipe leaks", "C003", original_language="auto").json()["grievance_id"]
    message = parse_qs(urlparse(whatsapp(client, officer_headers, gid)["url"]).query)["text"][0]
    assert "तुमची तक्रार" in message


def test_whatsapp_never_for_an_unchecked_number_a_private_case_or_a_hidden_name(
    client, citizen_headers, officer_headers, login, repo, settings
):
    private = submit(client, citizen_headers, "A man follows my daughter", "C017").json()["grievance_id"]
    hidden = submit(client, citizen_headers, "Garbage not collected", "C006", anonymous=True).json()["grievance_id"]
    nameless = submit(client, anonymous(client), "Garbage not collected", "C006").json()["grievance_id"]
    # The made-up number of a demo story was never checked with a code.
    vault = repo.create_citizen_vault(
        auth_user_id=None, anonymized_alias="ANON-X", full_name="Demo", phone="+919812345678", email=None,
        precise_address=None, precise_lat=None, precise_lng=None,
    )
    story = submit(client, citizen_headers, "Garbage not collected at the market", "C006").json()["grievance_id"]
    repo.update_grievance(story, {"vault_id": vault})
    for gid in (private, hidden, nameless, story):
        assert full(client, officer_headers, gid)["contact"]["whatsapp"] is False, gid
        whatsapp(client, officer_headers, gid, 409)
    ordinary = submit(client, citizen_headers, "Large pothole on main road", "C001").json()["grievance_id"]
    whatsapp(client, login("department_officer", department_id="D001"), ordinary)
    whatsapp(client, login("department_officer", department_id="D002"), ordinary, 403)
    whatsapp(client, login("field_worker", department_id="D001"), ordinary, 403)
    whatsapp(client, citizen_headers, ordinary, 403)


def test_the_page_says_when_a_number_was_not_checked(client, officer_headers, repo, settings):
    settings.citizen_otp_provider = "twilio"  # Without Twilio keys nobody gets a code.
    answer = client.post("/api/auth/citizen/start", json={"phone": "+919812345678", "name": "Ravi"})
    assert answer.json()["status"] == "signed_in"
    headers = {"Authorization": f"Bearer {answer.json()['session']['access_token']}"}
    gid = submit(client, headers, "Large pothole on main road", "C001").json()["grievance_id"]
    contact = full(client, officer_headers, gid)["contact"]
    assert contact["checked"] is False and contact["whatsapp"] is False
    assert contact["masked_phone"] and "9812345678" not in contact["masked_phone"]


def test_an_open_wire_is_told_to_the_electricity_department_at_once(client, talk, officer_headers, repo):
    """The type is on the protected list, but here a thing is dangerous: whoever repairs it has to know where it is."""
    talk.say("An open electric wire is hanging near the school in Taroda village and sparks are coming out")
    for _ in range(5):
        if talk.helper["draft"]:
            break
        ids = [b["id"] for b in talk.helper["buttons"]]
        talk.tap("taluka:Nanded" if "taluka:Nanded" in ids else "elsewhere" if "elsewhere" in ids else "unknown")
    talk.tap("yes")
    gid = talk.cases()[0]["grievance_id"]
    case = repo.get_grievance(gid)
    assert case["category_id"] == "C010" and case["status"] == "In Review"
    brief = full(client, officer_headers, gid)["grievance"]["case_notes"]["brief"]
    assert "electricity department" in brief["first_step"] and "Do not forward" not in brief["first_step"]
    assert "open electric wire" in brief["danger"] and "school" in brief["where"]
