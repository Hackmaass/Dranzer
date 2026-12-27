"""Each role sees and does only its own work. The server decides this, not the screen."""

from __future__ import annotations

import itertools

import pytest

from app.routers import admin
from app.security import AuthenticatedUser
from app.services.district import DISTRICT
from app.services.event_bus import get_event_bus
from app.services.roles import ROLES, Scope
from tests.test_break_access import BRIBE
from tests.test_known_gaps import submit
from tests.test_media_security import _make_jpeg

HERE, THERE = DISTRICT.talukas[0].name, DISTRICT.talukas[1].name


@pytest.fixture()
def cases(client, citizen_headers, repo) -> dict[str, str]:
    """One case for every rule."""
    made = {
        "road": submit(client, citizen_headers, "Large pothole on the main road", "C001", broad_location_taluka=HERE),
        "water": submit(client, citizen_headers, "Water pipe is leaking near the market", "C003", broad_location_taluka=HERE),
        "far_water": submit(client, citizen_headers, "Water pipe is leaking near the temple", "C003", broad_location_taluka=THERE),
        "police": submit(client, citizen_headers, "Men with knives are threatening shop owners", "C026", broad_location_taluka=HERE),
        "bribe": submit(client, citizen_headers, BRIBE, "C001", broad_location_taluka=HERE),
        "held_road": submit(client, citizen_headers, "The road near the school is broken", "C001", broad_location_taluka=HERE),
    }
    ids = {name: answer.json()["grievance_id"] for name, answer in made.items()}
    # An ordinary type with dangerous words in it: private, although the type is not.
    repo.update_grievance(ids["held_road"], {"policy_gate_reason": "SAFETY_SCREEN_HOLD: check the words first."})
    case = repo.get_grievance(ids["police"])
    assert case["sensitive"] and case["department_id"] == "D016"
    assert "INTEGRITY_HOLD" in repo.get_grievance(ids["bribe"])["policy_gate_reason"]
    return ids


EVERYTHING = {"road", "water", "far_water", "police", "bribe", "held_road"}
SEES = [
    ("district_head", {}, EVERYTHING),
    ("grievance_officer", {}, EVERYTHING),
    ("tahsildar", {"taluka": HERE}, {"road", "water"}),
    ("tahsildar", {"taluka": THERE}, {"far_water"}),
    ("department_officer", {"department_id": "D002"}, {"water", "far_water"}),
    ("department_officer", {"department_id": "D001"}, {"road", "held_road"}),
    ("department_officer", {"department_id": "D016"}, {"police"}),
]
LISTS = (
    "/api/admin/queue",
    "/api/admin/sla-alerts",
    "/api/admin/work-orders",
    "/api/admin/notifications",
    "/api/admin/outreach-status",
    "/api/audit-logs",
    "/api/admin/duplicates",
    "/api/admin/hotspots",
    "/api/admin/analytics",
)


# ------------------------------------------------------------------ what each role sees
@pytest.mark.parametrize("role,limits,sees", SEES)
def test_a_role_finds_only_its_own_cases_in_every_list(client, login, cases, role, limits, sees):
    headers = login(role, **limits)
    hidden = {cases[name] for name in EVERYTHING - sees}
    for path in LISTS:
        answer = client.get(path, headers=headers)
        assert answer.status_code == 200, (path, answer.text[:200])
        assert not [gid for gid in hidden if gid in answer.text], path
    queue = client.get("/api/admin/queue", headers=headers).json()
    assert {c["grievance_id"] for c in queue} == {cases[name] for name in sees}
    assert sum(h["live_count"] for h in client.get("/api/admin/hotspots", headers=headers).json()) == len(sees)
    assert client.get("/api/admin/analytics", headers=headers).json()["summary"]["live_total"] == len(sees)
    asked = client.post("/api/admin/assistant", headers=headers, json={"question": "show sensitive and urgent cases"})
    assert asked.status_code == 200 and not [gid for gid in hidden if gid in asked.text]


@pytest.mark.parametrize("role,limits,sees", SEES)
def test_a_role_opens_and_changes_only_its_own_cases(client, login, cases, repo, role, limits, sees):
    headers = login(role, **limits)
    for name, gid in cases.items():
        opened = client.get(f"/api/admin/grievances/{gid}/full", headers=headers)
        assert opened.status_code == (200 if name in sees else 403), (role, name)
        if name in sees:
            continue
        before = repo.get_grievance(gid)
        for method, path, body in (
            ("GET", f"/api/grievances/{gid}", None),
            ("GET", f"/api/grievances/{gid}/media/before", None),
            ("GET", f"/api/admin/grievances/{gid}/voice-preview", None),
            ("PATCH", f"/api/grievances/{gid}/status", {"status": "In Progress"}),
            ("PATCH", f"/api/grievances/{gid}/assign", {"assigned_officer": "Me", "department_id": "D002"}),
            ("PATCH", f"/api/grievances/{gid}/category", {"category_id": "C003", "reason": "mine now"}),
            ("PATCH", f"/api/grievances/{gid}/field-worker", {"officer_id": None}),
            ("POST", f"/api/grievances/{gid}/notify", {"channels": ["sms"]}),
            ("POST", "/api/work-orders", {"grievance_id": gid}),
            ("POST", "/api/admin/assistant", {"question": "What is this?", "active_grievance_id": gid}),
        ):
            answer = client.request(method, path, headers=headers, json=body)
            assert answer.status_code == 403, (role, name, path, answer.status_code, answer.text[:200])
        assert repo.get_grievance(gid) == before


def test_a_filter_in_the_address_never_opens_more(client, login, cases):
    headers = login("tahsildar", taluka=HERE)
    for query in ("department_id=D016", "sensitive=true", "department_id=D002&status=In Review"):
        text = client.get(f"/api/admin/queue?{query}", headers=headers).text
        assert not [name for name in EVERYTHING - {"road", "water"} if cases[name] in text], query
    ids = {c["grievance_id"] for c in client.get("/api/admin/queue?department_id=D002", headers=headers).json()}
    assert ids == {cases["water"]}, "The filter still works inside the taluka."


def test_the_old_records_follow_the_same_limits(client, login):
    path = "/api/grievances/history?limit=800"
    in_taluka = client.get(path, headers=login("tahsildar", taluka=HERE)).json()
    assert in_taluka and {h["broad_location_taluka"] for h in in_taluka} == {HERE}
    assert not any(h["sensitive"] for h in in_taluka)
    in_department = client.get(path, headers=login("department_officer", department_id="D002")).json()
    assert in_department and {h["department_id"] for h in in_department} == {"D002"}


def test_a_tahsildar_compares_the_departments_of_the_taluka(client, login, cases):
    numbers = client.get("/api/admin/analytics", headers=login("tahsildar", taluka=HERE)).json()
    live = {d["department_id"]: d["live_total"] for d in numbers["departments"] if d["live_total"]}
    assert live == {"D001": 1, "D002": 1}
    assert [t["taluka"] for t in numbers["talukas"]] == [HERE]


def test_python_and_the_database_apply_the_same_rule(repo, cases, login):
    """One rule, written twice. Every combination of department, taluka, private, held and given must agree."""
    worker = login("field_worker", department_id="D001", want="officer")["officer_id"]
    ids = itertools.cycle(cases.values())
    scopes = [
        Scope(),
        Scope(department_id="D001"),
        Scope(department_id="D002"),
        Scope(taluka=HERE),
        Scope(taluka=THERE),
        Scope(officer_id=worker),
        Scope(department_id="D001", taluka=HERE),
    ]
    reasons = ("LOW_CONFIDENCE_HOLD: x", "SAFETY_SCREEN_HOLD: x", "X INTEGRITY_HOLD: x", "INTEGRITY_RELEASED (C001): x")
    for sensitive, reason, given in itertools.product((False, True), reasons, (None, worker)):
        gid = next(ids)
        repo.update_grievance(gid, {"sensitive": sensitive, "policy_gate_reason": reason, "assigned_officer_id": given})
        everyone = repo.list_grievances(limit=None)
        for scope in scopes:
            by_python = {c["grievance_id"] for c in everyone if scope.allows(c)}
            assert {c["grievance_id"] for c in repo.list_grievances(scope=scope, limit=None)} == by_python, (scope, reason)
            assert {w["grievance_id"] for w in repo.list_work_orders(scope=scope)} <= by_python, scope
            assert {n["grievance_id"] for n in repo.list_notifications(scope=scope)} == by_python, scope
            assert {a["grievance_id"] for a in repo.list_audit_logs(scope=scope, limit=500)} == by_python, scope


# ------------------------------------------------------------------ a role without its limits sees nothing
@pytest.mark.parametrize(
    "role,limits",
    [("tahsildar", {}), ("department_officer", {}), ("tahsildar", {"department_id": "D001"}), ("no_such_role", {}), (None, {})],
)
def test_an_officer_without_a_complete_role_cannot_exist(role, limits):
    with pytest.raises(ValueError):
        AuthenticatedUser(user_id="o", role="officer", display_name="O", officer_role=role, **limits)


def test_every_role_has_a_title_and_only_the_head_makes_logins():
    assert list(ROLES) == ["district_head", "grievance_officer", "tahsildar", "department_officer", "field_worker"]
    assert all(role.title for role in ROLES.values())
    assert [name for name, role in ROLES.items() if "accounts" in role.may] == ["district_head"]
    assert ROLES["field_worker"].may == frozenset()


# ------------------------------------------------------------------ what each role may do
@pytest.mark.parametrize(
    "role,limits,may",
    [
        ("district_head", {}, {"start", "resolve", "move", "sort", "order", "contact"}),
        ("grievance_officer", {}, {"start", "resolve", "move", "sort", "order", "contact"}),
        ("tahsildar", {"taluka": HERE}, {"start", "order", "contact"}),
        ("department_officer", {"department_id": "D001"}, {"start", "resolve", "move", "sort", "order", "contact"}),
    ],
)
def test_a_role_does_only_what_belongs_to_it(client, login, citizen_headers, role, limits, may):
    headers = login(role, **limits)
    actions = {
        "start": ("PATCH", "/api/grievances/{gid}/status", {"status": "In Progress"}),
        "resolve": ("PATCH", "/api/grievances/{gid}/status", {"status": "Resolved", "resolution_text": "Filled the hole"}),
        "move": ("PATCH", "/api/grievances/{gid}/assign", {"assigned_officer": "Engineer", "reason": "Knows the road"}),
        "sort": ("PATCH", "/api/grievances/{gid}/category", {"category_id": "C002", "reason": "It is a drain"}),
        "order": ("POST", "/api/work-orders", {"grievance_id": "{gid}"}),
        "contact": ("POST", "/api/grievances/{gid}/notify", {"channels": ["sms"]}),
    }
    for name, (method, path, body) in actions.items():
        gid = submit(client, citizen_headers, "Large pothole on the main road", "C001", broad_location_taluka=HERE).json()["grievance_id"]
        body = {key: value.format(gid=gid) if isinstance(value, str) else value for key, value in body.items()}
        answer = client.request(method, path.format(gid=gid), headers=headers, json=body)
        if name in may:
            assert answer.status_code in {200, 201, 409}, (role, name, answer.text)
        else:
            assert answer.status_code == 403, (role, name, answer.status_code)


def test_only_supervisors_check_groups_alerts_and_stories(client, login, cases, repo):
    group = repo.create_duplicate_group(title="t", category_id="C001", taluka=HERE, locality="x")
    repo.update_grievance(cases["road"], {"duplicate_group_id": group})
    tahsildar = login("tahsildar", taluka=HERE)
    assert client.patch(f"/api/admin/duplicates/{group}", headers=tahsildar, json={"status": "CONFIRMED"}).status_code == 403
    assert client.delete(f"/api/admin/duplicates/{group}/cases/{cases['road']}", headers=tahsildar).status_code == 403
    for headers in (tahsildar, login("department_officer", department_id="D001")):
        assert client.get("/api/admin/supervisor-alerts", headers=headers).status_code == 403
        assert client.post("/api/admin/demo-scenarios", headers=headers).status_code == 403
    assert client.get("/api/admin/supervisor-alerts", headers=login("grievance_officer")).status_code == 200


def test_the_log_names_the_person_and_not_only_the_office(client, login, cases, repo):
    headers = login("department_officer", department_id="D001", full_name="Vaishali Road Officer")
    client.patch(f"/api/grievances/{cases['road']}/status", headers=headers, json={"status": "In Progress"})
    entry = repo.list_audit_logs(grievance_id=cases["road"])[-1]
    assert entry["actor"] == "HUMAN_OFFICER"
    assert entry["agent_or_user_name"] == "Vaishali Road Officer (Department officer)"


# ------------------------------------------------------------------ the field worker
def _routes(client) -> list[tuple[str, str]]:
    return [(method.upper(), path) for path, methods in client.app.openapi()["paths"].items() for method in methods]


def test_no_office_route_is_open_for_a_field_worker_or_a_citizen(client, login, citizen_headers):
    """Taken from the server itself, so a route that somebody adds later is checked as well."""
    worker = login("field_worker", department_id="D001")
    office = [
        (method, path)
        for method, path in _routes(client)
        if path.startswith(("/api/admin", "/api/audit-logs", "/api/work-orders", "/api/grievances/history"))
    ]
    assert len(office) >= 25
    for method, path in office:
        address = path.replace("{grievance_id}", "x").replace("{", "").replace("}", "")
        assert client.request(method, address, headers=worker, json={}).status_code == 403, (method, path)
        assert client.request(method, address, headers=citizen_headers, json={}).status_code == 403, (method, path)
        assert client.request(method, address, json={}).status_code == 401, (method, path)


@pytest.fixture()
def worker(login):
    return login("field_worker", department_id="D001", full_name="Ganesh Field", want="both")


def _give(client, headers, gid: str, officer_id: str | None, instruction: str = "Fill the hole today"):
    return client.patch(
        f"/api/grievances/{gid}/field-worker", headers=headers, json={"officer_id": officer_id, "instruction": instruction}
    )


def test_a_field_worker_sees_only_the_cases_given_to_them(client, login, cases, worker):
    officer, headers = worker
    other = login("field_worker", department_id="D001")
    roads = login("department_officer", department_id="D001")
    assert client.get("/api/field/cases", headers=headers).json() == []
    given = _give(client, roads, cases["road"], officer["officer_id"])
    assert given.status_code == 200, given.text
    assert given.json()["status"] == "In Progress", "Giving the work is the officer's decision to start."
    mine = client.get("/api/field/cases", headers=headers).json()
    assert [c["grievance_id"] for c in mine] == [cases["road"]]
    assert mine[0]["instruction"] == "Fill the hole today" and mine[0]["state"] == "given"
    assert client.get("/api/field/cases", headers=other).json() == []
    for path in ("start", "done"):
        answer = client.post(f"/api/field/cases/{cases['road']}/{path}", headers=other, json={"note": "Not mine"})
        assert answer.status_code == 403
        assert client.post(f"/api/field/cases/{cases['water']}/{path}", headers=headers, json={"note": "Not mine"}).status_code == 403


def test_a_field_worker_reads_the_work_in_marathi(client, login, cases, worker):
    officer, headers = worker
    _give(client, login("department_officer", department_id="D001"), cases["road"], officer["officer_id"])
    mine = client.get("/api/field/cases?language=mr", headers=headers).json()[0]
    assert any("\u0900" <= letter <= "\u097f" for letter in mine["service"]) and mine["place"]
    english = client.get("/api/field/cases?language=en", headers=headers).json()[0]
    assert english["service"].isascii()


def test_a_field_worker_gets_no_contact_details_and_no_ai_text(client, login, cases, worker):
    officer, headers = worker
    _give(client, login("department_officer", department_id="D001"), cases["road"], officer["officer_id"])
    text = client.get("/api/field/cases", headers=headers).text
    for word in ("9876543210", "3210", "Asha", "phone", "ai_explanation", "policy_gate_reason", "vault", "langfuse"):
        assert word not in text, word
    assert client.get(f"/api/grievances/{cases['road']}", headers=headers).status_code == 403


def test_a_private_case_shows_the_field_worker_only_type_place_and_order(client, login, citizen_headers, repo):
    """The officer decides what the worker must know, and writes it as the order."""
    words = "A live wire is hanging near the school gate and sparks fall on children"
    gid = submit(client, citizen_headers, words, "C010", broad_location_taluka=HERE).json()["grievance_id"]
    case = repo.get_grievance(gid)
    assert case["sensitive"]
    officer, headers = login("field_worker", department_id=case["department_id"], want="both")
    office = login("department_officer", department_id=case["department_id"])
    assert _give(client, office, gid, officer["officer_id"], "Switch the line off first").status_code == 200
    answer = client.get("/api/field/cases?language=en", headers=headers)
    mine = answer.json()[0]
    assert mine["private"] is True and mine["instruction"] == "Switch the line off first" and mine["service"]
    assert "sparks" not in answer.text and "children" not in answer.text and not mine["photo"]
    assert client.get(f"/api/grievances/{gid}/media/before", headers=headers).status_code == 403


def test_work_done_does_not_close_the_case_the_officer_checks_it(client, login, citizen_headers, cases, worker, repo):
    officer, headers = worker
    roads, gid = login("department_officer", department_id="D001"), cases["road"]
    _give(client, roads, gid, officer["officer_id"])
    path = f"/api/field/cases/{gid}"
    assert client.post(f"{path}/done", headers=headers, json={"note": ""}).status_code == 422, "What was done?"
    assert client.post(f"{path}/start", headers=headers).json()["state"] == "started"
    photo = client.post("/api/media/upload", headers=headers, files={"file": ("a.jpg", _make_jpeg(), "image/jpeg")}).json()
    done = client.post(
        f"{path}/done", headers=headers, json={"note": "Filled and rolled. Call 9876543210", "after_attachment_id": photo["attachment_id"]}
    )
    assert done.status_code == 200, done.text
    assert done.json()["state"] == "done"

    case = repo.get_grievance(gid)
    assert case["status"] == "In Progress" and case["resolution_actor"] == "NOT_RESOLVED" and not case["resolved_at"]
    assert case["after_image_url"] and "9876543210" not in str(case["field_work"])
    seen = next(c for c in client.get("/api/admin/queue", headers=roads).json() if c["grievance_id"] == gid)
    assert seen["field"]["state"] == "done" and seen["field"]["name"] == "Ganesh Field" and seen["field"]["note"].startswith("Filled")
    mine = client.get("/api/grievances/my", headers=citizen_headers).json()
    assert next(c for c in mine if c["grievance_id"] == gid)["status"] == "In Progress", "Nobody asks the citizen yet."

    solved = client.patch(f"/api/grievances/{gid}/status", headers=roads, json={"status": "Resolved", "resolution_text": "Checked on the spot"})
    assert solved.status_code == 200
    assert client.get("/api/field/cases", headers=headers).json() == [], "Finished work leaves the list."
    actions = [entry["action"] for entry in repo.list_audit_logs(grievance_id=gid)]
    assert [a for a in actions if a.startswith("FIELD_")] == ["FIELD_GIVEN", "FIELD_STARTED", "FIELD_DONE"]


def test_who_may_get_work(client, login, cases, repo):
    roads = login("department_officer", department_id="D001")
    water_worker = login("field_worker", department_id="D002", want="officer")
    clerk = login("department_officer", department_id="D001", want="officer")
    stopped = login("field_worker", department_id="D001", want="officer")
    repo.update_officer(stopped["officer_id"], {"active": False})
    for officer in (water_worker, clerk, stopped):
        assert _give(client, roads, cases["road"], officer["officer_id"]).status_code == 422
    assert _give(client, roads, cases["road"], "not-an-id").status_code == 422
    assert not repo.get_grievance(cases["road"]).get("assigned_officer_id")
    names = client.get("/api/admin/field-workers?department_id=D001", headers=roads).json()
    assert stopped["officer_id"] not in [n["officer_id"] for n in names]
    assert client.get("/api/admin/field-workers?department_id=D002", headers=roads).json() == [], "Only the own staff."


def test_a_tahsildar_gives_work_to_the_department_of_the_case(client, login, cases, worker):
    officer, headers = worker
    tahsildar = login("tahsildar", taluka=HERE)
    names = client.get("/api/admin/field-workers?department_id=D001", headers=tahsildar).json()
    assert [n["officer_id"] for n in names] == [officer["officer_id"]]
    assert _give(client, tahsildar, cases["road"], officer["officer_id"]).status_code == 200
    assert client.get("/api/field/cases", headers=headers).json()


def test_a_bribery_case_is_never_given_to_the_accused_department(client, login, cases, worker, officer_headers):
    assert _give(client, officer_headers, cases["bribe"], worker[0]["officer_id"]).status_code == 409


def test_a_moved_or_reopened_case_leaves_the_field_worker(client, login, citizen_headers, cases, worker, repo):
    officer, headers = worker
    roads = login("department_officer", department_id="D001")
    _give(client, roads, cases["road"], officer["officer_id"])
    moved = client.patch(
        f"/api/grievances/{cases['road']}/assign",
        headers=roads,
        json={"assigned_officer": "Water engineer", "department_id": "D002", "reason": "A burst pipe"},
    )
    assert moved.status_code == 200
    assert client.get("/api/field/cases", headers=headers).json() == []

    again = submit(client, citizen_headers, "Large pothole near the bridge", "C001", broad_location_taluka=HERE).json()["grievance_id"]
    _give(client, roads, again, officer["officer_id"])
    client.patch(f"/api/grievances/{again}/status", headers=roads, json={"status": "Resolved", "resolution_text": "Filled"})
    client.post(f"/api/grievances/{again}/dispute", headers=citizen_headers, json={"action": "dispute", "reason": "Broken again"})
    case = repo.get_grievance(again)
    assert case["status"] == "Disputed" and not case["assigned_officer_id"] and not case["field_work"]


def test_work_can_be_taken_back(client, login, cases, worker):
    officer, headers = worker
    roads = login("department_officer", department_id="D001")
    _give(client, roads, cases["road"], officer["officer_id"])
    assert _give(client, roads, cases["road"], None).status_code == 200
    assert client.get("/api/field/cases", headers=headers).json() == []


# ------------------------------------------------------------------ live updates
def _officer(role: str, **limits) -> AuthenticatedUser:
    return AuthenticatedUser(user_id="6f0c7f0e-0000-4000-8000-000000000001", role="officer", display_name="o", officer_role=role, **limits)


@pytest.mark.parametrize("role,limits,sees", SEES)
def test_live_updates_follow_the_same_limits(cases, repo, role, limits, sees):
    officer = _officer(role, **limits)
    for name, gid in cases.items():
        event = get_event_bus().publish_grievance_event("grievance_updated", repo.get_grievance(gid), "changed")
        assert admin.event_visible(officer, event) is (name in sees), (role, name)


def test_an_update_about_no_case_is_only_for_supervisors():
    event = get_event_bus().publish("supervisor_alert", {"message": "x"})
    assert admin.event_visible(_officer("district_head"), event) and admin.event_visible(_officer("grievance_officer"), event)
    assert not admin.event_visible(_officer("tahsildar", taluka=HERE), event)
    assert not admin.event_visible(_officer("department_officer", department_id="D001"), event)


def test_a_live_update_carries_nothing_that_only_the_filter_needs(cases, repo):
    event = get_event_bus().publish_grievance_event("grievance_updated", repo.get_grievance(cases["bribe"]), "changed")
    shown = admin.event_for_screen(event)
    assert set(shown) == {"id", "type", "timestamp", "data"} and "policy_gate_reason" not in str(shown)
