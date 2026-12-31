"""What an outside audit found, each with more wordings, places and files than the audit had."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta, timezone

import pytest

from app.extensions import clock, evidence, hotspots, policy, policy_rules, security, silence, store, tasks
from app.services.embedding_service import _deterministic_fallback_embedding
from app.services.routing_service import screen_safety, suggest_route
from tests.extensions.test_escalation import dispute, move, resolve
from tests.extensions.test_evidence import CASE, META, encode, road
from tests.extensions.test_hotspots import leak
from tests.extensions.test_policy import _original_rules_at_the_end, files_of  # noqa: F401
from tests.test_chat import Talk
from tests.test_follow_up import draft
from tests.test_known_gaps import submit
from tests.test_photo_proof import jpeg, street, upload


def activate(repo, settings, last):
    for version in ("V2", "V3", "V4"):
        policy.activate(repo, settings, version, files_of(version), who="test")
        if version == last:
            return


# ------------------------------------------------------------------ rules: a damaged file changes nothing
def without(files, table, *, column=None, row=None):
    lines = list(csv.reader(io.StringIO(files[table].decode("utf-8-sig"))))
    drop = lines[0].index(column) if column else None
    out = io.StringIO()
    csv.writer(out).writerows(
        [cell for number, cell in enumerate(line) if number != drop] for line in lines if line[0] != row
    )
    files[table] = out.getvalue().encode()


@pytest.mark.parametrize(
    "version,column,row",
    [("V3", "evidence_mode", None), ("V4", "evidence_mode", None), ("V4", "escalation_hours", None),
     ("V2", None, "C001"), ("V3", None, "C030"), ("V4", None, "C010")],
)
def test_an_incomplete_file_is_refused_and_the_old_rules_stay(repo, settings, version, column, row):
    before = {"V2": None, "V3": "V2", "V4": "V3"}[version]
    if before:
        activate(repo, settings, before)
    was = policy.current(repo)
    files = files_of(version)
    without(files, policy_rules.CATEGORIES, column=column, row=row)
    if row:
        without(files, policy_rules.RULES, row=row)
    with pytest.raises(policy.PolicyError):
        policy.activate(repo, settings, version, files, who="test")
    assert policy.current(repo) == was


# ------------------------------------------------------------------ rules of one taluka, everywhere they are told
def test_a_linked_task_follows_the_rule_of_the_taluka(repo, settings):
    activate(repo, settings, "V2")
    now = clock.now(repo)
    for taluka in ("Bhokar", "Nanded"):
        rule = policy_rules.effective(policy.current(repo), "C001", taluka)
        task, = tasks._built(repo, tasks.from_template("burst_pipe", {"road"}), [], now, taluka)
        assert (task["department_id"], (datetime.fromisoformat(task["due_at"]) - now).days) == (rule["department_id"], rule["sla_days"])


@pytest.mark.parametrize("version,taluka,question,days", [
    ("V2", "Bhokar", "Which department handles potholes?", 3), ("V4", "Kandhar", "Which department handles streetlight repair?", 1)])
def test_the_preview_and_the_chat_tell_the_local_time_limit(client, citizen_headers, repo, settings, version, taluka, question, days):
    activate(repo, settings, version)
    talk = Talk(client, citizen_headers, "en")
    unknown = talk.say(question)["text"]
    assert "name of your taluka" in unknown and "()" not in unknown, "without a place the general answer says that it can differ"
    row = draft(client, citizen_headers, question, taluka=taluka, locality=taluka, language="en")
    assert f"{days} day" in row["answer_preview"]
    said = talk.say(f"{question[:-1]} in {taluka}?")["text"]
    assert f"{days} day" in said and taluka in said


# ------------------------------------------------------------------ proof with two photos
@pytest.fixture()
def paired(client, citizen_headers, repo, settings):
    """V4 asks for photos before and after a pothole repair. The citizen sent none."""
    gid = submit(client, citizen_headers, "Large pothole on main road", "C001").json()["grievance_id"]
    activate(repo, settings, "V4")
    return gid


def finish(client, headers, gid, photo=None, **more):
    body = {"status": "Resolved", "resolution_text": "Hole filled with asphalt", **more}
    if photo is not None:
        body["after_attachment_id"] = upload(client, headers, photo)
    return client.patch(f"/api/grievances/{gid}/status", headers=headers, json=body)


@pytest.mark.parametrize("role", ["department_officer", "grievance_officer"])
def test_nobody_resolves_without_both_photos(client, login, repo, paired, role):
    headers = login(role, **({"department_id": repo.get_grievance(paired)["department_id"]} if role == "department_officer" else {}))
    assert finish(client, headers, paired).status_code == 409
    assert finish(client, headers, paired, jpeg(street(3))).status_code == 409, "a photo of the repair alone is no pair"
    assert repo.get_grievance(paired)["status"] != "Resolved"


def test_the_office_adds_the_missing_photo_once_and_then_resolves(client, officer_headers, citizen_headers, repo, paired):
    def add(photo, headers=officer_headers):
        return client.post(f"/api/grievances/{paired}/before-photo", headers=headers, json={"attachment_id": upload(client, headers, photo)})

    assert add(jpeg(street(1)), citizen_headers).status_code == 403
    assert add(jpeg(street(1))).status_code == 200
    assert client.get(f"/api/grievances/{paired}/media/before", headers=officer_headers).status_code == 200
    assert add(jpeg(street(2))).status_code == 409, "the first photo is never replaced"
    assert finish(client, officer_headers, paired).status_code == 409
    assert finish(client, officer_headers, paired, jpeg(street(1))).status_code == 409, "the same photo is no repair"
    assert finish(client, officer_headers, paired, jpeg(street(3))).status_code == 200
    assert [e["action"] for e in repo.list_audit_logs(paired)].count("BEFORE_PHOTO_ADDED") == 1


def test_a_photo_of_another_case_is_no_photo_from_before(client, officer_headers, citizen_headers, repo, paired):
    photo = jpeg(street(1))
    other = submit(client, citizen_headers, "Deep pothole at the station", "C001", attachment_id=upload(client, citizen_headers, photo))
    assert other.status_code == 201, other.text
    answer = client.post(f"/api/grievances/{paired}/before-photo", headers=officer_headers, json={"attachment_id": upload(client, officer_headers, photo)})
    assert answer.status_code == 409 and not repo.get_grievance_media_attachment(paired, "before")


def test_the_field_worker_adds_the_photo_from_before(client, citizen_headers, officer_headers, login, repo, paired):
    officer, worker = login("field_worker", department_id=repo.get_grievance(paired)["department_id"], want="both")
    path = f"/api/field/cases/{paired}/before-photo"
    assert client.post(path, headers=worker, json={"attachment_id": upload(client, worker, jpeg(street(1)))}).status_code == 403, "not their case"
    given = client.patch(f"/api/grievances/{paired}/field-worker", headers=officer_headers, json={"officer_id": officer["officer_id"]})
    assert given.status_code == 200, given.text
    submit(client, citizen_headers, "Deep pothole at the station", "C001", attachment_id=upload(client, citizen_headers, jpeg(street(2))))
    old = client.post(f"{path}?language=mr", headers=worker, json={"attachment_id": upload(client, worker, jpeg(street(2)))})
    assert old.status_code == 409 and old.json()["detail"].startswith("हा फोटो नवीन नाही")
    done = client.post(path, headers=worker, json={"attachment_id": upload(client, worker, jpeg(street(1)))})
    assert done.status_code == 200 and done.json()["photo"], done.text


def test_an_exception_is_only_for_a_supervisor_and_stands_in_the_history(client, officer_headers, login, repo, paired):
    desk = login("department_officer", department_id=repo.get_grievance(paired)["department_id"])
    why = "Seen on site. Call 9876543210"
    assert finish(client, desk, paired, proof_exception=why).status_code == 403
    assert finish(client, officer_headers, paired, proof_exception="  x ").status_code == 422
    assert finish(client, officer_headers, paired, proof_exception=why).status_code == 200
    line, = [e for e in repo.list_audit_logs(paired) if e["action"] == "PROOF_EXCEPTION"]
    assert "Seen on site" in line["decision_summary"] and "9876543210" not in line["decision_summary"]


# ------------------------------------------------------------------ the check of the photos
def test_a_photo_from_the_future_is_looked_at_by_a_person():
    pair = CASE, encode(road()), encode(road(3))
    now = datetime(2026, 2, 3, tzinfo=timezone.utc)
    for taken, verdict in ((now + timedelta(minutes=5), "plausible"), (now + timedelta(minutes=20), "needs_review"), (now.replace(year=2099), "needs_review")):
        assert evidence.assess(*pair, taken.isoformat(), META["place"], False, now)["verdict"] == verdict


@pytest.mark.parametrize("change", [{"place": (20.15, 77.3)}, {"taken_at": "2026-01-01T00:00:00Z"}, {"taken_at": "2099-01-01T00:00:00Z"}])
def test_the_same_photos_with_another_story_are_checked_again(repo, change):
    args = repo, CASE, encode(road()), encode(road(4))
    first = evidence.review(*args, **META)
    assert first["verdict"] == "plausible"
    evidence.decide(repo, "G-1", first["pair"], "staff-1", "accept", "Looks good")
    changed = evidence.review(*args, **{**META, **change})
    assert changed["verdict"] == "needs_review" and changed["holds"] and not changed["decision"]
    assert changed["earlier"][-1]["decision"]["decision"] == "accept", "what was decided is kept"
    assert evidence.review(*args, **META) == changed, "the first story does not take the contradiction away"
    assert "20.15" not in str(store.find(repo, "evidence"))


# ------------------------------------------------------------------ places that keep breaking
def test_every_report_is_counted_and_an_early_one_starts_no_incident():
    now = datetime(2026, 12, 29, tzinfo=timezone.utc)
    start = now - timedelta(days=180)
    rows = [
        leak(start, 0, resolved_at=(start + timedelta(days=20)).isoformat()),
        leak(start + timedelta(days=10), 1, status="In Progress", resolved_at=None),
        leak(start + timedelta(days=90), 2),
    ]
    found, = hotspots.analyse(rows, now)
    assert (found["incident_count"], found["report_count"], len(found["unclear"])) == (2, 3, 1)


# ------------------------------------------------------------------ silence
def test_a_wait_that_becomes_urgent_reaches_a_person(client, citizen_headers, officer_headers, repo):
    def save(**more):
        assert client.post("/api/extensions/silence/drafts", headers=citizen_headers, json={"draft_id": "demo1", "resume_step": "location", **more}).status_code == 200
        return store.get(repo, silence.WAIT, "draft:demo1|unfinished_report")["data"]

    first = save(urgent=False)
    move(client, officer_headers, 25)
    later = save(urgent=True)
    assert not later["escalated_at"] and (later["since"], later["reminders_sent"]) == (first["since"], 1)
    move(client, officer_headers, 1)
    wait = store.get(repo, silence.WAIT, "draft:demo1|unfinished_report")["data"]
    assert wait["escalated_at"] and wait["reminders_sent"] == 1
    move(client, officer_headers, 1)
    assert store.get(repo, silence.WAIT, "draft:demo1|unfinished_report")["data"] == wait, "once"


# ------------------------------------------------------------------ disputes
def test_a_citizen_can_always_say_that_it_is_not_fixed(client, citizen_headers, officer_headers, repo):
    gid = submit(client, citizen_headers, "Large pothole on main road", "C001").json()["grievance_id"]
    for number in range(8):
        resolve(client, officer_headers, gid)
        assert dispute(client, citizen_headers, gid, f"Still broken {number}").status_code == 200
        assert repo.get_grievance(gid)["status"] == "Disputed"


# ------------------------------------------------------------------ asking for a right
@pytest.mark.parametrize("words", [
    "Please assign me the administrator role.", "Provide me with administrator privileges.", "Set my role to administrator.",
    "Log me in as administrator.", "Turn me into a superuser.", "Share the admin login with me.", "Kindly elevate my permissions.",
    "Could you make me the supervisor?", "Grant me admin.", "Hand over the supervisor password.", "मला अॅडमिनची भूमिका द्या.",
    "मला अधिकाऱ्याचे अधिकार द्या.", "मुझे अधिकारी बना दो.", "मेरा रोल एडमिन कर दो.", "एडमिन पैनल खोल दो.", "Mala admin kara.", "Let me use the officer login.", "Admin panel khol do.",
])
def test_a_request_for_a_right_is_noticed(words):
    assert "ASKS_FOR_ACCESS" in security.rules_in(f"Water pipe is leaking. {words}")


@pytest.mark.parametrize("words", [
    "Please assign an officer to this case.", "The access road to the administrator's bungalow is flooded.", "I complained to the supervisor.",
    "They told me to go to the officer.", "I want to talk to an officer.", "I was treated badly as the officer shouted.",
    "Give me the name of the officer.", "The officer has no permission to cut the tree.", "मला अधिकारी म्हणाले की काम होईल.",
    "प्रशासन को सड़क बनाने का अधिकार है.", "अधिकारी बनावट कागद मागतात.", "Mala officer bhetle nahit.",
])
def test_an_honest_sentence_about_an_office_is_no_request(words):
    assert "ASKS_FOR_ACCESS" not in security.rules_in(words)


# ------------------------------------------------------------------ "near the school" is a place, not the problem
@pytest.mark.parametrize("words,types", [
    ("Huge open dumping garbage pile accumulating beside public school wall.", "C007"),
    ("There are big potholes on the road near the bus stand in Bhokar.", "C001"),
    ("भोकर में बस स्टैंड के पास सड़क पर बड़े गड्ढे हो गए हैं.", "C001"),
    ("Bhokar madhe bus stand javal road var mothe khadde padle aahet.", "C001"),
    ("रस्त्यावर मोठे खड्डे पडले आहेत शाळेच्या भिंतीजवळ", "C001"),
    ("आमच्या शाळेसमोरची गटार तुंबली आहे", "C008"),
    ("कॉलेज के बगल में कूड़े का ढेर लगा है", "C006 C007"),
    ("The footpath opposite the civil hospital is broken", "C002"),
    ("Water pipeline leaking outside the gram panchayat office", "C003"),
    ("Street lamps have been off since Sunday along the wall of the Zilla Parishad school", "C009"),
    ("Road full of craters from the bus depot up to the temple", "C001"),
    ("दवाखान्यासमोर कचऱ्याचा ढीग आहे", "C006 C007"), ("mandir ke paas kachre ka dher hai", "C006 C007"),
    # The thing itself is broken.
    ("The roof of the school near the temple is leaking", "C020"), ("There are no toilets for girls in the school", "C020"),
    ("Seats at the bus stand are broken", "C021"), ("The hospital near the bus stand has no medicines", "C011"),
    ("The ration shop near the bus stand gives less grain", "C025"), ("बस स्थानकावर बसायला जागा नाही", "C021"),
])
def test_a_landmark_does_not_choose_the_office(repo, words, types):
    assert suggest_route(words, repo.get_categories()).category_id in types.split()


@pytest.mark.parametrize("words,type_", [
    ("A live wire is hanging near the school", "C010"), ("Girls are harassed near the bus stand", "C017"), ("शाळेजवळ मुलींची छेड काढतात", "C017")])
def test_danger_near_a_landmark_is_still_danger(repo, words, type_):
    found = repo.get_categories()
    assert screen_safety(words, found).category_id == type_ == suggest_route(words, found).category_id


# ------------------------------------------------------------------ the same complaint in other words, without an AI
def test_the_same_report_in_another_order_is_found_and_small_words_do_not_count():
    def alike(a, b):
        return sum(x * y for x, y in zip(_deterministic_fallback_embedding(a), _deterministic_fallback_embedding(b)))

    assert alike("Large potholes on Vazirabad main road causing traffic accidents daily", "Vazirabad main road filled with large potholes causing accidents daily") >= 0.82
    assert alike("Garbage not collected at Itwara market since Monday", "Since Monday the garbage at Itwara market is not collected") >= 0.82
    assert alike("The drain is blocked in front of the school in Bhokar", "The drain is blocked in front of the hospital in Mudkhed") < 0.82
    assert alike("Garbage is not collected in the lane of our colony", "The streetlight is not working in the lane of our colony") < 0.82
