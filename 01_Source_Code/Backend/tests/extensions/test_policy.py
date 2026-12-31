"""Extension 1: a new policy counts at once, a bad one changes nothing, and an open case keeps its number and its story."""

from __future__ import annotations

import csv
from datetime import date, timedelta
from functools import lru_cache
import json
from pathlib import Path

import pytest

from app.extensions import clock, policy, policy_link, policy_rules, store
from app.extensions.sweep import run_checks
from tests.test_known_gaps import submit

HERE = Path(__file__).parent / "data"
PACK = policy_rules.FILES
BASE = "/api/extensions/policy"


@pytest.fixture(autouse=True)
def _original_rules_at_the_end(repo):
    """The table of types is shared between the tests on PostgreSQL."""
    yield
    first = policy_link.original(repo)
    with repo.transaction():
        repo.replace_policy(list(first["departments"].values()), list(first["categories"].values()))


@pytest.fixture()
def use(client, officer_headers):
    def activate(version, want=200, **more):
        answer = client.post(f"{BASE}/activate", headers=officer_headers, json={"version": version, **more})
        assert answer.status_code == want, answer.text
        return answer.json()

    return activate


@pytest.fixture()
def pothole(client, citizen_headers):
    return submit(client, citizen_headers, "Large pothole on main road", "C001").json()


def files_of(version, **changed):
    folder = policy_rules_folder() / version
    files = {name: (folder / name).read_bytes() for name in PACK}
    for name, edit in changed.items():
        key = {"master": PACK[1], "rules": PACK[2], "fields": PACK[3], "departments": PACK[0]}[name]
        files[key] = edit(files[key].decode("utf-8-sig")).encode("utf-8-sig")
    return files


def policy_rules_folder():
    from app.config import get_settings

    return policy.folder(get_settings())


def orders(repo, gid):
    return [(row["department_id"], row["dispatch_status"]) for row in repo.list_work_orders(gid)]


def open_orders(repo, gid):
    return [row for row in orders(repo, gid) if row[1] not in ("REPLACED", "COMPLETED")]


def seen(client, headers, gid, **query):
    answer = client.get(f"{BASE}/cases/{gid}", headers=headers, params=query)
    assert answer.status_code == 200, answer.text
    return answer.json()


# ------------------------------------------------------------------ the demo check of the brief
def test_one_open_case_follows_every_update_and_keeps_its_number(client, repo, citizen_headers, officer_headers, use, pothole):
    gid, filed = pothole["grievance_id"], repo.get_grievance(pothole["grievance_id"])["created_at"]
    first_deadline = repo.get_grievance(gid)["due_at"].isoformat()
    assert (pothole["department_id"], pothole["sla_days"]) == ("D001", 5)
    client.patch(f"/api/grievances/{gid}/status", headers=officer_headers, json={"status": "In Progress"})
    assert open_orders(repo, gid)[0] == ("D001", "SIMULATED_SENT")
    client.post("/api/extensions/clock", headers=officer_headers, json={"advance_hours": 24})  # The next day.

    done = use("V2")
    assert (done["before"], done["result"], done["cases_changed"]) == ("V1", "activated", [gid])
    case = repo.get_grievance(gid)
    assert (case["grievance_id"], case["department_id"], case["sla_days"], case["created_at"]) == (gid, "D021", 4, filed)
    assert case["due_at"] == filed + timedelta(days=4)
    assert case["assigned_officer"] == "Road Inspection Cell - Duty Officer (Demo)"
    mine = client.get(f"{BASE}/mine/{gid}", headers=citizen_headers).json()
    assert mine["next"]["field_id"] == "landmark" and mine["next"]["question"] == "What is the nearest public landmark?"
    assert open_orders(repo, gid) == [("D021", "SIMULATED_SENT")]
    assert "Road Inspection Cell" in json.dumps(repo.list_audit_logs(gid), default=str)

    answered = client.post(f"{BASE}/mine/{gid}", headers=citizen_headers, json={"answers": {"landmark": "City library"}}).json()
    assert (answered["missing"], answered["refused"], answered["next"]) == ([], {}, None)

    for version, days, asked in (("V3", 2, ["access_blocked"]), ("V4", 3, ["access_blocked", "days_seen"])):
        use(version)
        shown = seen(client, officer_headers, gid)
        assert (shown["version"], shown["sla_days"], list(shown["missing"])) == (version, days, asked)
        assert repo.get_grievance(gid)["due_at"] == filed + timedelta(days=days)
        assert shown["answers"] == {"landmark": "City library"}  # Told once, never asked again.
        assert len(open_orders(repo, gid)) == 1
    assert [row for row in orders(repo, gid) if row[0] == "D021"] == [("D021", "SIMULATED_SENT")]  # Later updates brought no new one.
    assert [step["version"] for step in seen(client, officer_headers, gid)["steps"]] == ["V2", "V3", "V4"]
    assert (shown["evidence_mode"], shown["escalation_hours"]) == ("before_after", [12, 6])
    story = client.get(f"/api/extensions/escalation/{gid}/timeline", headers=officer_headers).json()
    assert story["original_due_at"] == first_deadline


def test_the_same_update_twice_changes_nothing(client, repo, officer_headers, use, pothole):
    gid = pothole["grievance_id"]
    use("V2")
    before = (repo.get_grievance(gid), orders(repo, gid), len(repo.list_audit_logs(gid)), len(repo.list_notifications(gid)))
    again = use("V2")
    assert (again["result"], again["cases_changed"]) == ("repeated", [])
    assert before == (repo.get_grievance(gid), orders(repo, gid), len(repo.list_audit_logs(gid)), len(repo.list_notifications(gid)))
    log = client.get(f"{BASE}/log", headers=officer_headers).json()
    assert [(row["version"], row["result"]) for row in log] == [("V2", "repeated"), ("V2", "activated")]


def test_new_complaints_follow_the_new_rules_at_once(client, repo, citizen_headers, use):
    use("V2")
    case = submit(client, citizen_headers, "Large pothole on main road", "C001").json()
    assert (case["department_id"], case["sla_days"]) == ("D021", 4)
    assert not [row for row in repo.list_audit_logs(case["grievance_id"]) if row["action"] == "POLICY_UPDATED_CASE"]
    # Bhokar has its own rule: the department and the days are other ones.
    local = submit(client, citizen_headers, "Large pothole on main road", "C001", broad_location_taluka="Bhokar").json()
    assert (local["department_id"], local["sla_days"], local["assigned_officer"]) == (
        "D001", 3, "Public Works Department - Duty Officer (Demo)")
    new = submit(client, citizen_headers, "The railing of the bridge is broken", "C031")
    assert new.status_code == 201 and new.json()["department_id"] == "D021"


def test_a_local_rule_adds_a_review_and_no_rule_takes_one_away(client, repo, citizen_headers, use):
    use("V2")
    ready = {"human_review_required": False, "status": "In Progress", "policy_gate_reason": "AUTO_WORKFLOW_APPROVED"}
    held = policy_link.with_review(ready, policy_link.for_place(repo, repo.get_category("C001"), "Hadgaon"))
    assert held["human_review_required"] and held["status"] == "In Review" and policy_link.LOCAL_REVIEW in held["policy_gate_reason"]
    assert policy_link.with_review(ready, policy_link.for_place(repo, repo.get_category("C001"), "Bhokar")) == ready
    waits = {**ready, "human_review_required": True, "status": "In Review", "policy_gate_reason": "MANDATORY_HUMAN_REVIEW"}
    assert policy_link.with_review(waits, policy_link.for_place(repo, repo.get_category("C017"), "Bhokar")) == waits
    now = policy_link.active(repo)
    protected = [key for key, kind in now["categories"].items() if kind["sensitive"] or not kind["auto_resolution_allowed"]]
    rules = [(key, taluka) for key, taluka in (name.split("|") for name in now["rules"]) if key in protected]
    assert rules and all(policy_rules.effective(now, *rule)["review"] for rule in rules)


# ------------------------------------------------------------------ a bad update
@pytest.mark.parametrize("bad, row, reason", [
    ("duplicate_id", 52, "C001 is there twice. The first one is in row 2."),
    ("unknown_department", 9, "C008: Department D999 is not in the department directory."),
    ("unknown_field", 8, "C007: The question floor_number is not in fields.csv."),
    ("unsafe_closure", 18, "C017: A protected type may never be closed automatically."),
])
def test_a_bad_master_is_refused_with_its_row_and_v2_stays(client, repo, officer_headers, use, pothole, bad, row, reason):
    use("V2")
    before, rules, categories = repo.get_grievance(pothole["grievance_id"]), policy_link.active(repo), repo.get_categories()
    said = use("V3", 422, bad_master=bad)
    assert [(fault["file"], fault["row"], fault["reason"]) for fault in said["faults"]] == [("grievance_category_master.csv", row, reason)]
    assert said["active"] == "V2" and "V2 stays active" in said["detail"]
    assert (repo.get_grievance(pothole["grievance_id"]), policy_link.active(repo), repo.get_categories()) == (before, rules, categories)
    newest = client.get(f"{BASE}/log", headers=officer_headers).json()[0]
    assert (newest["result"], newest["version"], newest["active"]) == ("refused", "V3", "V2")
    assert use("V3")["result"] == "activated"  # The good one still works afterwards.


def edited(old, new):
    def edit(text):
        assert old in text
        return text.replace(old, new, 1)

    return edit


@pytest.mark.parametrize("change, reason", [
    ({"rules": edited("C001,Bhokar,D001,3,False", "C001,Bhokar,D001,0,False")}, "sla_days must be more than 0."),
    ({"rules": edited("C001,Bhokar,D001,3,False", "C001,Bhokar,D001,-3,False")}, "sla_days must be more than 0."),
    ({"rules": edited("C001,Bhokar,D001,3,False", "C001,Bhokar,D001,3.5,False")}, "sla_days must be a whole number."),
    ({"rules": edited("C001,Bhokar,D001,3,False", "C001,Bhokar,D001,3,yes")}, "require_review must be True or False."),
    ({"rules": edited("C001,Bhokar,D001,3,False", "C001,Pune,D001,3,False")}, "This taluka is not in the district."),
    ({"rules": edited("C001,Bhokar,D001,3,False", "C999,Bhokar,D001,3,False")}, "Type C999 is not in the category master."),
    ({"rules": edited("C001,Bhokar,D001", "C001,Bhokar,D777")}, "Department D777 is not in the department directory."),
    ({"rules": edited("C001,Bhokar,D001,3,False", "C001,Bhokar,D001,3,False\r\nC001,Bhokar,D002,3,False")}, "is there twice"),
    ({"fields": edited("integer,1..500", "integer,500..1")}, "An integer needs a range such as 1..500."),
    ({"fields": edited("boolean", "date")}, "The type must be one of"),
    ({"fields": edited("single|street|area", "single|single")}, "An enum needs different choices"),
    ({"fields": edited("landmark,Nearest", "impact,Nearest")}, "impact is there twice."),
    ({"departments": edited("D021,", "D020,")}, "D020 is there twice."),
    ({"departments": edited("department_name", "name")}, "Missing column: department_name."),
    ({"master": lambda text: text.replace("1,True,True,CRITICAL,False", "1,False,False,CRITICAL,False")}, "The original protection sensitive may not be removed."),
    ({"master": lambda text: text.splitlines()[0]}, "The file has no rows."),
    ({"master": lambda text: text + "\r\nC090,only three,values"}, "The row has 3 values instead of 13."),
])
def test_every_other_fault_is_refused_too(repo, settings, change, reason):
    with pytest.raises(policy.PolicyError) as wrong:
        policy.activate(repo, settings, "V2", files_of("V2", **change), who="test")
    assert any(reason in fault["reason"] for fault in wrong.value.faults), wrong.value.faults
    assert policy_link.active(repo) is None and len(repo.get_categories()) == 30


@pytest.mark.parametrize("version, change, reason", [
    ("V3", {"master": edited("before_after", "video")}, "evidence_mode must be one of before_after, officer_note."),
    ("V4", {"master": edited("12|6", "12|0")}, "escalation_hours needs two numbers above 0"),
    ("V4", {"master": edited("12|6", "12")}, "escalation_hours needs two numbers above 0"),
])
def test_the_later_columns_are_checked(repo, settings, version, change, reason):
    with pytest.raises(policy.PolicyError) as wrong:
        policy.activate(repo, settings, version, files_of(version, **change), who="test")
    assert any(reason in fault["reason"] for fault in wrong.value.faults)


def test_a_wrong_file_never_shows_the_words_of_a_citizen(client, repo, officer_headers, use):
    files = files_of("V2")
    private = "category_id,taluka,department_id,sla_days,require_review\r\nSunita Kale 9876543210,Nanded,her husband beats her,3,False"
    files["local_rules.csv"] = private.encode()
    names = dict(zip(PACK, ("departments", "categories", "local_rules", "fields")))
    answer = client.post(f"{BASE}/upload", headers=officer_headers, data={"version": "V2"},
                         files={names[name]: (name, content, "text/csv") for name, content in files.items()})
    assert answer.status_code == 422 and answer.json()["faults"]
    log = client.get(f"{BASE}/log", headers=officer_headers).text
    for text in (answer.text, log):
        assert not any(word in text for word in ("Sunita", "9876543210", "husband"))


def test_an_unknown_version_can_be_uploaded_while_running(client, repo, officer_headers, citizen_headers):
    names = dict(zip(PACK, ("departments", "categories", "local_rules", "fields")))

    def upload(version, files):
        return client.post(f"{BASE}/upload", headers=officer_headers, data={"version": version},
                           files={names[name]: (name, content, "text/csv") for name, content in files.items()})

    five = files_of("V4", master=edited("(Demo),3,False,False,HIGH", "(Demo),9,False,False,HIGH"))
    assert upload("V5", five).json()["result"] == "activated"
    assert submit(client, citizen_headers, "Large pothole on main road", "C001").json()["sla_days"] == 9
    assert upload("V5", five).json()["result"] == "repeated"
    assert upload("V5", files_of("V4")).status_code == 409  # One name never stands for two policies.
    assert upload("V1", files_of("V2")).status_code == 422
    assert client.post(f"{BASE}/upload", headers=officer_headers, data={"version": "V6"}).status_code == 422


def test_a_fault_in_the_middle_of_saving_leaves_everything_as_it_was(repo, settings, monkeypatch):
    real = store.put

    def broken(*args, **more):
        if args[1] == policy_link.ACTIVE and args[3]["version"] == "V2":
            raise RuntimeError("The connection broke")
        return real(*args, **more)

    monkeypatch.setattr(store, "put", broken)
    with pytest.raises(RuntimeError):
        policy.activate(repo, settings, "V2", files_of("V2"), who="test")
    assert policy_link.active(repo) is None
    assert len(repo.get_categories()) == 30 and repo.get_category("C001")["responsible_department_id"] == "D001"


def test_only_a_supervisor_activates(client, login, citizen_headers):
    for headers, want in ((login("department_officer", department_id="D001"), 403), (citizen_headers, 403), ({}, 401),
                          (login("grievance_officer"), 200)):
        assert client.post(f"{BASE}/activate", headers=headers, json={"version": "V2"}).status_code == want


# ------------------------------------------------------------------ open cases
def test_a_finished_case_keeps_its_history(client, repo, citizen_headers, officer_headers, use, pothole):
    gid = pothole["grievance_id"]
    client.patch(f"/api/grievances/{gid}/status", headers=officer_headers, json={"status": "Resolved", "resolution_text": "Hole filled"})
    before = repo.get_grievance(gid)
    assert use("V2")["cases_changed"] == []
    assert repo.get_grievance(gid) == before
    # The citizen says no: it is open again, and now the new rules count.
    client.post(f"/api/grievances/{gid}/dispute", headers=citizen_headers, json={"action": "dispute", "reason": "Still there"})
    assert repo.get_grievance(gid)["department_id"] == "D021"


def test_the_decision_of_an_officer_about_the_department_stays(client, repo, officer_headers, use, pothole):
    gid = pothole["grievance_id"]
    client.patch(f"/api/grievances/{gid}/assign", headers=officer_headers,
                 json={"department_id": "D020", "assigned_officer": "Coordination desk", "reason": "Two offices are needed"})
    use("V2")
    case = repo.get_grievance(gid)
    assert (case["department_id"], case["sla_days"]) == ("D020", 4)
    use("V3")
    assert repo.get_grievance(gid)["department_id"] == "D020"


def test_a_type_that_becomes_protected_hides_the_open_case_too(client, repo, citizen_headers, officer_headers, use):
    gid = submit(client, citizen_headers, "The school roof is leaking", "C020", geo_lat=19.16, geo_lng=77.31).json()["grievance_id"]
    use("V2")
    assert not repo.get_grievance(gid)["sensitive"]
    use("V3")
    case = repo.get_grievance(gid)
    assert case["sensitive"] and case["identity_hiding"] and not case["auto_resolution_allowed"]
    assert (case["status"], case["location_precision"]) == ("In Review", "TALUKA_CENTROID")
    assert open_orders(repo, gid) == [(case["department_id"], "HELD_FOR_OFFICER")]
    use("V1")  # A softer policy never uncovers a person.
    assert repo.get_grievance(gid)["sensitive"] and repo.get_grievance(gid)["identity_hiding"]


def test_work_that_the_ai_started_waits_for_an_officer_when_a_rule_asks_for_it(client, repo, citizen_headers, officer_headers, use):
    gid = submit(client, citizen_headers, "Large pothole on main road", "C001", broad_location_taluka="Hadgaon").json()["grievance_id"]
    client.patch(f"/api/grievances/{gid}/status", headers=officer_headers, json={"status": "In Progress"})
    repo.update_grievance(gid, {"policy_gate_reason": "AUTO_WORKFLOW_APPROVED (C001): made up for this test"})
    use("V2")
    case = repo.get_grievance(gid)
    assert case["status"] == "In Review" and case["policy_gate_reason"].startswith("POLICY_UPDATE_REVIEW")
    assert open_orders(repo, gid) == [("D001", "HELD_FOR_OFFICER")]
    client.patch(f"/api/grievances/{gid}/status", headers=officer_headers, json={"status": "In Progress"})
    use("V3")  # An officer has decided in the meantime.
    assert repo.get_grievance(gid)["status"] == "In Progress"
    assert [row for row in open_orders(repo, gid) if row[1] == "SIMULATED_SENT"] == [(repo.get_grievance(gid)["department_id"], "SIMULATED_SENT")]


def test_an_officer_started_the_work_and_no_update_stops_it(client, repo, citizen_headers, officer_headers, use):
    gid = submit(client, citizen_headers, "The school roof is leaking", "C020").json()["grievance_id"]
    client.patch(f"/api/grievances/{gid}/status", headers=officer_headers, json={"status": "In Review"})
    repo.update_grievance(gid, {"policy_gate_reason": "LOW_CONFIDENCE_HOLD: made up for this test"})
    client.patch(f"/api/grievances/{gid}/status", headers=officer_headers, json={"status": "In Progress"})
    use("V3")
    assert repo.get_grievance(gid)["status"] == "In Progress"


def test_an_overdue_case_is_looked_at_and_goes_up_one_level(client, repo, officer_headers, use, pothole):
    gid = pothole["grievance_id"]
    client.post("/api/extensions/clock", headers=officer_headers, json={"advance_hours": 24 * 4 + 1})
    assert client.get(f"/api/extensions/escalation/{gid}/timeline", headers=officer_headers).json()["level"] == 0
    use("V2")  # Four days instead of five: late since an hour.
    run_checks(repo, repo.settings)
    story = client.get(f"/api/extensions/escalation/{gid}/timeline", headers=officer_headers).json()
    assert story["level"] == 1


def test_a_stop_in_the_middle_is_finished_by_the_next_check(client, repo, settings, citizen_headers, monkeypatch):
    cases = [submit(client, citizen_headers, f"Large pothole number {n} on the road", "C001").json()["grievance_id"] for n in range(3)]
    monkeypatch.setattr(policy, "_SECONDS", -1)  # The server ends right after the new rules are saved.
    done = policy.activate(repo, settings, "V2", files_of("V2"), who="test")
    assert (done["cases_checked"], done["cases_waiting"]) == (0, 3)
    run_checks(repo, settings)
    assert {repo.get_grievance(gid)["department_id"] for gid in cases} == {"D021"}
    assert all(len(open_orders(repo, gid)) == 1 for gid in cases)
    before = [orders(repo, gid) for gid in cases]
    run_checks(repo, settings)
    assert before == [orders(repo, gid) for gid in cases]


def test_a_type_that_was_taken_back_takes_no_new_case_but_the_old_one_goes_on(client, repo, citizen_headers, use):
    use("V2")
    gid = submit(client, citizen_headers, "The railing of the bridge is broken", "C031").json()["grievance_id"]
    use("V1")
    assert "C031" not in {row["category_id"] for row in client.get("/api/categories").json()}
    assert repo.get_grievance(gid)["department_id"] == "D021" and repo.get_category("C031")["withdrawn"]
    assert use("V2")["result"] == "activated"
    assert "C031" in {row["category_id"] for row in client.get("/api/categories").json()}


def test_another_type_brings_its_own_questions(client, repo, officer_headers, use, pothole):
    use("V2")
    gid = pothole["grievance_id"]
    client.patch(f"/api/grievances/{gid}/category", headers=officer_headers, json={"category_id": "C003", "reason": "It is a leak"})
    shown = seen(client, officer_headers, gid)
    assert (shown["department_id"], shown["sla_days"], list(shown["missing"])) == ("D022", 2, ["recurring"])


# ------------------------------------------------------------------ answers
def test_answers_that_come_with_the_complaint_are_checked_and_never_stop_it(client, repo, citizen_headers, officer_headers, use):
    use("V4")
    good = {"landmark": "City library", "access_blocked": True, "days_seen": 12}
    case = submit(client, citizen_headers, "Large pothole on main road", "C001", details=good).json()
    assert seen(client, officer_headers, case["grievance_id"])["missing"] == {}
    bad = {"landmark": "  ", "access_blocked": "maybe", "days_seen": 0, "unheard_of": {"a": [1]}}
    case = submit(client, citizen_headers, "Large pothole on main road", "C001", details=bad).json()
    assert list(seen(client, officer_headers, case["grievance_id"])["missing"]) == ["landmark", "access_blocked", "days_seen"]


def test_a_narrower_range_asks_again_only_for_what_no_longer_fits(client, citizen_headers, officer_headers, use):
    use("V2")
    gid = submit(client, citizen_headers, "Wire is hanging near the houses", "C010").json()["grievance_id"]
    said = client.post(f"{BASE}/mine/{gid}", headers=citizen_headers, json={"answers": {"affected_sites": 300}}).json()
    assert said["missing"] == []
    use("V4")
    assert list(seen(client, officer_headers, gid)["missing"]) == ["affected_sites", "days_seen"]


def test_wrong_answers_are_named_and_unknown_is_not_asked_again(client, repo, citizen_headers, officer_headers, use, pothole):
    gid = pothole["grievance_id"]
    use("V4")

    def say(**answers):
        answer = client.post(f"{BASE}/mine/{gid}", headers=citizen_headers, json={"answers": answers})
        assert answer.status_code == 200, answer.text
        return answer.json()

    said = say(days_seen="soon", access_blocked=True, colour="red")
    assert said["refused"] == {"days_seen": "Give a whole number from 1 to 365.", "colour": "This is not asked for this case."}
    assert [field["field_id"] for field in said["missing"]] == ["landmark", "days_seen"]
    assert say(landmark=None)["next"]["field_id"] == "days_seen"
    assert say(days_seen=3)["next"] is None
    assert list(seen(client, officer_headers, gid)["missing"]) == ["landmark"]  # The officer still sees that it is open.


def test_nobody_else_reads_or_answers(client, citizen_headers, officer_headers, use, pothole):
    use("V2")
    client.post("/api/auth/citizen/otp/start", json={"phone": "+919800000009"})
    other = client.post("/api/auth/citizen/otp/verify", json={"phone": "+919800000009", "code": "123456", "name": "Demo Person"}).json()
    for headers in ({"Authorization": f"Bearer {other['access_token']}"}, officer_headers):
        assert client.get(f"{BASE}/mine/{pothole['grievance_id']}", headers=headers).status_code == 404
    assert client.get(f"{BASE}/cases/{pothole['grievance_id']}", headers=citizen_headers).status_code == 403


def test_the_place_of_a_protected_case_stays_private(client, repo, citizen_headers, officer_headers, login, use):
    """C017 asks for the time, so another protected type that asks for the landmark is taken."""
    use("V3")
    now = policy_link.active(repo)
    kind = next(key for key, row in now["categories"].items() if row["identity_hiding"] and "landmark" in row["required_fields"])
    gid = submit(client, citizen_headers, "A made up report for this protected type", kind).json()["grievance_id"]
    secret = "Behind the blue temple"
    client.post(f"{BASE}/mine/{gid}", headers=citizen_headers, json={"answers": {"landmark": secret}})
    assert seen(client, officer_headers, gid)["answers"] == {"landmark": "Told. It is kept private."}
    public = json.dumps([repo.get_grievance(gid)["case_notes"], repo.list_audit_logs(gid), repo.list_notifications(gid)], default=str)
    assert secret not in public
    assert seen(client, officer_headers, gid, reveal=True)["answers"] == {"landmark": secret}
    assert "PROTECTED_ANSWERS_READ" in {row["action"] for row in repo.list_audit_logs(gid)}


def test_a_missing_answer_brings_reminders_and_never_closes(client, repo, officer_headers, use, pothole):
    use("V2")
    client.post("/api/extensions/clock", headers=officer_headers, json={"advance_hours": 25})
    state = client.get(f"/api/extensions/silence/{pothole['grievance_id']}", headers=officer_headers).json()
    assert [(row["after_hours"], state["question"]) for row in state["reminders"]] == [(24, "missing_detail")]
    assert repo.get_grievance(pothole["grievance_id"])["status"] == "In Review"


# ------------------------------------------------------------------ in the chat of the citizen, without a new app
def talk(client, headers, n, language="en", **body):
    answer = client.post("/api/chat", headers=headers, json={"message_id": f"message-{n:04}", "language": language, **body})
    assert answer.status_code == 200, answer.text
    return answer.json()["messages"][-1]


def test_the_chat_asks_the_new_questions_by_itself(client, repo, citizen_headers, officer_headers, use, pothole):
    gid = pothole["grievance_id"]
    client.get("/api/chat", headers=citizen_headers, params={"language": "en"})
    use("V4")
    news = client.get("/api/chat", headers=citizen_headers, params={"language": "en"}).json()["messages"][-1]
    assert "nearest public landmark" in news["text"] and news["case"]["grievance_id"] == gid
    said = talk(client, citizen_headers, 1, text="City library")
    assert "Is access blocked?" in said["text"] and [b["label"] for b in said["buttons"][:2]] == ["Yes", "No"]
    said = talk(client, citizen_headers, 2, button=said["buttons"][1]["id"])
    assert "How many days" in said["text"]
    said = talk(client, citizen_headers, 3, text="a long time")
    assert "a number from 1 to 365" in said["text"] and "How many days" in said["text"]
    talk(client, citizen_headers, 4, text="12 days")
    assert seen(client, officer_headers, gid)["answers"] == {"landmark": "City library", "access_blocked": False, "days_seen": 12}
    asked = repo.get_grievance(gid)["case_notes"]["asked"]
    assert [row["answer"] for row in asked] == ["City library", "No", "12"]


@pytest.mark.parametrize("language, yes, question", [("mr", "हो", "बंद झाली"), ("hi", "हाँ", "बंद हो गया")])
def test_the_chat_asks_in_the_language_of_the_person(client, repo, citizen_headers, officer_headers, use, pothole, language, yes, question):
    client.get("/api/chat", headers=citizen_headers, params={"language": language})
    use("V3")
    client.get("/api/chat", headers=citizen_headers, params={"language": language})
    said = talk(client, citizen_headers, 1, language=language, text="City library")
    assert question in said["text"]
    talk(client, citizen_headers, 2, language=language, text=yes)
    assert seen(client, officer_headers, pothole["grievance_id"])["answers"]["access_blocked"] is True


# ------------------------------------------------------------------ extensions 4 and 7
def test_the_proof_and_the_hours_come_from_the_policy(client, repo, citizen_headers, officer_headers, login, use, pothole):
    from tests.test_photo_proof import jpeg, street, upload

    gid = pothole["grievance_id"]
    use("V4")
    desk = login("department_officer", department_id="D021")
    body = {"status": "Resolved", "resolution_text": "Hole filled with asphalt"}
    refused = client.patch(f"/api/grievances/{gid}/status", headers=desk, json=body)
    assert refused.status_code == 409 and "photo before and after" in refused.json()["detail"]
    first = client.post(f"/api/grievances/{gid}/before-photo", headers=desk, json={"attachment_id": upload(client, desk, jpeg(street(1)))})
    assert first.status_code == 200, first.text
    photo = upload(client, desk, jpeg(street(3)))
    assert client.patch(f"/api/grievances/{gid}/status", headers=desk, json={**body, "after_attachment_id": photo}).status_code == 200
    client.post(f"/api/grievances/{gid}/dispute", headers=citizen_headers, json={"action": "dispute", "reason": "Still there"})
    state = client.get(f"/api/extensions/escalation/{gid}/timeline", headers=officer_headers).json()
    up = next(item for item in state["items"] if item["kind"] == "escalation")
    hours = clock.datetime.fromisoformat(up["due_at"]) - clock.datetime.fromisoformat(up["at"])
    assert hours == timedelta(hours=12)
    # The photo from before the dispute is no proof for the second repair.
    client.patch(f"/api/grievances/{gid}/status", headers=desk, json={"status": "In Progress"})
    assert client.patch(f"/api/grievances/{gid}/status", headers=desk, json=body).status_code == 409


def test_a_type_with_an_officer_note_needs_no_photo(client, repo, citizen_headers, login, use):
    use("V3")
    now = policy_link.active(repo)
    kind = next(key for key, row in now["categories"].items() if row["evidence_mode"] == "officer_note" and not row["sensitive"]
                and not row["identity_hiding"])
    case = submit(client, citizen_headers, "A made up report for this type", kind).json()
    desk = login("department_officer", department_id=repo.get_grievance(case["grievance_id"])["department_id"])
    answer = client.patch(f"/api/grievances/{case['grievance_id']}/status", headers=desk,
                          json={"status": "Resolved", "resolution_text": "The request was checked and settled"})
    assert answer.status_code == 200, answer.text


# ------------------------------------------------------------------ the 8,000 examples of each version, a sample of them
@lru_cache
def rows_of(name):
    with open(name, encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def by_the_readme(folder, row, fields):
    """What README.txt says, written a second time and straight from the files, to compare with the real code."""
    kind = next(r for r in rows_of(folder / PACK[1]) if r["category_id"] == row["category_id"])
    local = [r for r in rows_of(folder / PACK[2]) if (r["category_id"], r["taluka"]) == (row["category_id"], row["taluka"])]
    use = local[0] if local else {"department_id": kind["responsible_department_id"], "sla_days": kind["sla_days"], "require_review": "False"}
    answers, wrong = json.loads(row["answers_json"]), []
    for name in kind["required_fields"].split("|"):
        value, field = answers.get(name), fields[name]
        if field["type"] == "text":
            fits = isinstance(value, str) and value.strip() != ""
        elif field["type"] == "integer":
            low, high = field["constraint"].split("..")
            fits = isinstance(value, int) and not isinstance(value, bool) and int(low) <= value <= int(high)
        elif field["type"] == "boolean":
            fits = value is True or value is False
        else:
            fits = value in field["constraint"].split("|") if isinstance(value, str) else False
        if not fits:
            wrong.append(name)
    protected = "True" in (kind["sensitive"], kind["identity_hiding"])
    return {
        "department": use["department_id"], "due": (date.fromisoformat(row["submitted_on"]) + timedelta(days=int(use["sla_days"]))).isoformat(),
        "review": protected or kind["auto_resolution_allowed"] == "False" or use["require_review"] == "True", "protected": protected,
        "missing": wrong, "evidence": kind.get("evidence_mode"), "hours": kind.get("escalation_hours") or "24|12",
    }


@pytest.mark.parametrize("version", ["V2", "V3", "V4"])
def test_the_examples_of_the_organisers(repo, version):
    from scripts.policy_batch import outcome

    folder = policy_rules_folder() / version
    snapshot, faults = policy_rules.read(version, files_of(version), policy_link.original(repo))
    assert not faults
    fields = {r["field_id"]: r for r in rows_of(folder / PACK[3])}
    examples = rows_of(HERE / f"policy_cases_{version}.csv")
    assert {row["state"] for row in examples} == {"NEW", "OPEN"}
    assert len(examples) == 400
    for row in examples:
        assert outcome(snapshot, row) == by_the_readme(folder, row, fields), row["test_id"]


def test_the_history_of_800_cases_stays(client, repo, use):
    before = repo.list_historical_grievances(limit=1000)
    for version in ("V2", "V3", "V4"):
        use(version)
    assert repo.list_historical_grievances(limit=1000) == before and len(before) == 800


def test_every_new_type_and_department_has_a_marathi_and_hindi_name(repo, use):
    from app.services.local_names import department_name, service_name

    use("V4")
    for language in ("mr", "hi"):
        assert all(service_name(row, language) != row["subcategory"] for row in repo.get_categories())
        assert all(department_name(row, language) != row["department_name"] for row in repo.get_departments())


def test_words_of_people_become_answers():
    from app.extensions.policy.words import value_of

    whole, choice = {"type": "integer", "constraint": "1..100"}, {"type": "enum", "constraint": "morning|night"}
    assert [value_of(whole, said) for said in ("१२ दिवस", "about 5", "3 or 4", "2.5", "-1")] == [12, 5, "3 or 4", "2.5", -1]
    assert [value_of(choice, said) for said in ("रात्री", "Morning", "noon")] == ["night", "morning", "noon"]
    yes = {"type": "boolean", "constraint": ""}
    assert [value_of(yes, said) for said in ("हो", "नाही", "No, it is open", "maybe")] == [True, False, False, "maybe"]


def test_a_new_seed_does_not_bring_the_old_rules_back(repo, settings, use):
    if not settings.has_postgres:
        pytest.skip("Only the database is seeded")
    from scripts.seed_supabase import policy_is_live

    import psycopg

    with psycopg.connect(settings.database_url) as conn:
        assert not policy_is_live(conn)
        use("V2")
    with psycopg.connect(settings.database_url) as conn:
        assert policy_is_live(conn)


# ------------------------------------------------------------------ the preview
def look(client, headers, version, want=200, **more):
    answer = client.post(f"{BASE}/preview", headers=headers, json={"version": version, **more})
    assert answer.status_code == want, answer.text
    return answer.json()


def everything(repo, gid):
    return json.dumps([
        repo.get_grievance(gid), repo.list_work_orders(gid), repo.list_audit_logs(gid), repo.list_notifications(gid),
        {kind: store.find(repo, kind) for kind in (policy.LOG, policy.CASE, policy.PLAN, policy_link.ACTIVE, policy_link.SNAPSHOT)},
        repo.get_categories(),
    ], default=str, sort_keys=True)


def test_the_preview_tells_what_the_update_then_does(client, repo, officer_headers, use, pothole, monkeypatch):
    gid, filed = pothole["grievance_id"], repo.get_grievance(pothole["grievance_id"])["created_at"]
    client.patch(f"/api/grievances/{gid}/status", headers=officer_headers, json={"status": "In Progress"})
    client.post("/api/extensions/clock", headers=officer_headers, json={"advance_hours": 108})  # 4 days and 12 hours.
    before, told = everything(repo, gid), []
    monkeypatch.setattr(policy.get_event_bus(), "publish", lambda *a, **k: told.append(a))
    seen_now = [look(client, officer_headers, "V2") for _ in range(3)][-1]
    assert everything(repo, gid) == before and told == []  # Looking three times saved nothing and told nobody.

    assert (seen_now["active"], seen_now["version"], seen_now["checked"], seen_now["affected"]) == ("V1", "V2", 1, 1)
    assert seen_now["counts"] == {
        "moves": 1, "shorter": 1, "longer": 0, "newly_overdue": 1, "new_questions": 1, "review": 0, "protected": 0,
        "kept_by_officer": 0, "withdrawn": 0}
    row, = seen_now["rows"]
    assert (row["department"], row["sla_days"], [q["field_id"] for q in row["asks"]]) == (["D001", "D021"], [5, 4], ["landmark"])
    assert "pothole" not in json.dumps(seen_now)  # No word of the citizen.

    done = use("V2", plan=seen_now["plan"])
    assert done["reconciled"] == {"version": "V2", "planned": 1, "applied": 1, "pending": 0, "changed_since": 0}
    case = repo.get_grievance(gid)
    assert (case["grievance_id"], case["created_at"], case["due_at"].isoformat()) == (gid, filed, row["due_at"][1])
    assert open_orders(repo, gid) == [("D021", "SIMULATED_SENT")]
    again = use("V2", plan=seen_now["plan"])  # Pressed twice.
    assert again["result"] == "repeated" and open_orders(repo, gid) == [("D021", "SIMULATED_SENT")]
    assert look(client, officer_headers, "V2")["same"] and look(client, officer_headers, "V2")["affected"] == 0


@pytest.mark.parametrize("version", ["V2", "V3", "V4"])
def test_preview_and_update_agree_for_every_type(client, repo, citizen_headers, officer_headers, use, version):
    kinds = [c["category_id"] for c in repo.get_categories()][:12]
    for kind, taluka in ((k, t) for k in kinds for t in ("Nanded", "Bhokar")):
        assert submit(client, citizen_headers, f"Problem {kind} {taluka}", kind, broad_location_taluka=taluka).status_code == 201
    plan = look(client, officer_headers, version)
    done = use(version, plan=plan["plan"])
    changed = {row["grievance_id"]: row for row in plan["rows"] if row["changes"]}
    assert set(done["cases_changed"]) == set(changed) and done["reconciled"]["applied"] == len(changed)
    for gid, row in changed.items():
        case = repo.get_grievance(gid)
        assert (case["department_id"], case["due_at"].isoformat()) == (row["department"][1], row["due_at"][1])
        assert (case["status"] == "In Review") or "review" not in row["changes"]


def test_an_old_preview_changes_nothing(client, repo, citizen_headers, officer_headers, use, pothole):
    plan = look(client, officer_headers, "V2")["plan"]
    submit(client, citizen_headers, "Another pothole", "C001")
    refused = use("V2", want=409, plan=plan)
    assert refused["active"] == "V1" and "Preview again" in refused["detail"]
    assert repo.get_grievance(pothole["grievance_id"])["department_id"] == "D001"
    use("V2", want=409, plan=look(client, officer_headers, "V3")["plan"])  # The plan of another version.
    use("V2", plan=look(client, officer_headers, "V2")["plan"])


def test_what_the_check_does_later_is_reconciled_too(client, repo, settings, citizen_headers, officer_headers, monkeypatch):
    for n in range(3):
        submit(client, citizen_headers, f"Large pothole number {n}", "C001")
    plan = look(client, officer_headers, "V2")["plan"]
    with monkeypatch.context() as patch:
        patch.setattr(policy, "_SECONDS", -1)
        done = client.post(f"{BASE}/activate", headers=officer_headers, json={"version": "V2", "plan": plan}).json()
    assert (done["reconciled"]["applied"], done["reconciled"]["pending"]) == (0, 3)
    run_checks(repo, settings)
    assert client.get(f"{BASE}/reconcile", headers=officer_headers).json()["reconciled"]["applied"] == 3


def test_the_preview_refuses_what_the_update_refuses(client, repo, login, citizen_headers, officer_headers, pothole):
    version, names = next(iter(policy.bad_masters(repo.settings).items()))
    bad = look(client, officer_headers, version, want=422, bad_master=names[0])
    assert bad["faults"] and bad["active"] == "V1" and policy.log_of(repo) == []
    look(client, officer_headers, "V99", want=404)
    look(client, citizen_headers, "V2", want=403)
    look(client, login("department_officer", department_id="D001"), "V2", want=403)
    form = {name: (f"{name}.csv", files_of("V4")[file]) for name, file in zip(("departments", "categories", "local_rules", "fields"), PACK)}
    own = client.post(f"{BASE}/preview/upload", headers=officer_headers, data={"version": "V7"}, files=form).json()
    assert (own["version"], own["counts"]["moves"]) == ("V7", 1)


def test_the_preview_leaves_finished_cases_and_the_choice_of_an_officer_alone(client, repo, officer_headers, pothole):
    gid = pothole["grievance_id"]
    repo.update_grievance(gid, {"department_id": "D005"})
    seen_now = look(client, officer_headers, "V2")
    assert (seen_now["counts"]["moves"], seen_now["counts"]["kept_by_officer"]) == (0, 1)
    repo.update_grievance(gid, {"status": "Closed"})
    assert look(client, officer_headers, "V2")["checked"] == 0
