"""Extension 3: linked tasks of several departments under one case, and an end to hand-off loops."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json

import pytest

from app.extensions import store, tasks
from app.services.case_lifecycle import pass_claim
from tests.test_delivery import SECRET
from tests.test_known_gaps import submit

BURST = "A burst pipe damaged the road and the streetlight near the market"
WATER, ROADS, POWER = "D002", "D001", "D005"


@pytest.fixture()
def gid(client, citizen_headers):
    return submit(client, citizen_headers, BURST, "C003").json()["grievance_id"]


@pytest.fixture()
def desks(login):
    return {name: login("department_officer", department_id=name) for name in (WATER, ROADS, POWER)}


def url(gid, *more):
    return "/".join(["/api/extensions/tasks", gid, *more])


def post(client, headers, path, want=200, **body):
    answer = client.post(path, headers=headers, json=body)
    assert answer.status_code == want, answer.text
    return answer.json()


def states(client, headers, gid):
    return {task["task_id"]: task["status"] for task in client.get(url(gid), headers=headers).json()["tasks"]}


def own(name, department=WATER, waits=(), **more):
    return {"task_id": name, "title": f"Task {name}", "department_id": department, "waits_for": list(waits), **more}


@pytest.fixture()
def plan(client, officer_headers, gid):
    return post(client, officer_headers, url(gid), template="burst_pipe")


# ------------------------------------------------------------------ the demo check
def test_the_road_waits_for_the_pipe_and_the_light_does_not(client, officer_headers, desks, gid, plan):
    assert states(client, officer_headers, gid) == {"pipe": "ready", "road": "waiting", "light": "ready"}
    refused = post(client, desks[ROADS], url(gid, "road", "start"), 409)
    assert "pipe" in refused["detail"]
    post(client, desks[ROADS], url(gid, "road", "done"), 409, note="We filled it anyway")
    for desk, task in ((WATER, "pipe"), (POWER, "light")):
        assert post(client, desks[desk], url(gid, task, "start"))["status"] == "working"
    assert states(client, officer_headers, gid) == {"pipe": "working", "road": "waiting", "light": "working"}
    post(client, desks[WATER], url(gid, "pipe", "done"), note="New pipe section welded in")
    assert states(client, officer_headers, gid)["road"] == "ready"
    assert post(client, desks[ROADS], url(gid, "road", "start"))["status"] == "working"


def test_a_loop_without_progress_stops_and_the_senior_officer_is_named(client, officer_headers, desks, gid, plan):
    post(client, desks[POWER], url(gid, "light", "transfer"), department_id=ROADS, reason="The pole is on the road")
    stopped = post(client, desks[ROADS], url(gid, "light", "transfer"), department_id=POWER, reason="A lamp is electric")
    assert stopped["status"] == "stopped"
    assert (stopped["stopped"]["responsible"], stopped["stopped"]["responsible_title"]) == ("district_head", "Senior officer")
    assert [(m["from"]["department_id"], m["to"]["department_id"]) for m in stopped["transfers"]] == [(POWER, ROADS), (ROADS, POWER)]
    for path, body in (("transfer", {"department_id": ROADS, "reason": "Again"}), ("start", {}), ("done", {"note": "Done now"})):
        post(client, desks[POWER], url(gid, "light", path), 409, **body)
    story = client.get(f"/api/extensions/escalation/{gid}/timeline", headers=officer_headers).json()
    assert (story["level"], story["owner"]["role"]) == (2, "district_head")
    assert [item["trigger"] for item in story["items"] if item["kind"] == "escalation"] == ["loop"]
    # Only the senior officer ends it.
    post(client, desks[POWER], url(gid, "light", "decide"), 403, department_id=POWER, reason="We decide")
    decided = post(client, officer_headers, url(gid, "light", "decide"), department_id=POWER, reason="A lamp is electric")
    assert decided["status"] == "ready" and len(decided["transfers"]) == 2


def test_real_news_between_two_transfers_is_no_loop(client, desks, gid, plan):
    post(client, desks[POWER], url(gid, "light", "transfer"), department_id=ROADS, reason="The pole is on the road")
    post(client, desks[ROADS], url(gid, "light", "progress"), note="Dug out the pole; the cable is cut")
    back = post(client, desks[ROADS], url(gid, "light", "transfer"), department_id=POWER, reason="The cable is yours")
    assert back["status"] == "ready"
    # The same words again are not news, and neither is pressing start.
    post(client, desks[POWER], url(gid, "light", "progress"), note="dug out the pole, the cable is CUT!")
    post(client, desks[POWER], url(gid, "light", "start"))
    again = post(client, desks[POWER], url(gid, "light", "transfer"), department_id=ROADS, reason="No, yours")
    assert again["status"] == "stopped"


def test_a_longer_circle_is_a_loop_too(client, desks, gid, plan):
    for desk, to in ((POWER, ROADS), (ROADS, WATER)):
        assert post(client, desks[desk], url(gid, "light", "transfer"), department_id=to, reason="Not ours")["status"] == "ready"
    assert post(client, desks[WATER], url(gid, "light", "transfer"), department_id=POWER, reason="Not ours")["status"] == "stopped"


# ------------------------------------------------------------------ the case stays open
def resolve(client, headers, gid):
    return client.patch(
        f"/api/grievances/{gid}/status", headers=headers, json={"status": "Resolved", "resolution_text": "All repaired"}
    )


def test_the_case_cannot_be_resolved_before_every_required_task(client, officer_headers, desks, repo, gid, plan):
    answer = resolve(client, officer_headers, gid)
    assert answer.status_code == 409 and "3 required tasks" in answer.json()["detail"]
    assert pass_claim(repo, repo.get_grievance(gid), "All repaired") is None
    for desk, task in ((WATER, "pipe"), (ROADS, "road")):
        post(client, desks[desk], url(gid, task, "done"), note=f"Repaired the {task}")
        assert resolve(client, officer_headers, gid).status_code == 409
    post(client, officer_headers, url(gid, "light", "decide"), reason="The light works again")
    assert resolve(client, officer_headers, gid).status_code == 200


@pytest.mark.parametrize("agent", [False, True])
def test_a_webhook_does_not_resolve_it_either(client, officer_headers, repo, settings, monkeypatch, gid, plan, agent):
    from app.agents import case_officer
    from app.services.webhook_service import sign_webhook

    monkeypatch.setattr(settings, "work_order_webhook_secret", SECRET)
    monkeypatch.setattr(settings, "case_officer", agent)
    repo.update_grievance(gid, {"status": "In Progress"})
    order = repo.create_work_order(
        grievance_id=gid, department_id=WATER, mock_webhook_id="M", webhook_payload={}, created_by="AI_SYSTEM",
        dispatch_status="SIMULATED_SENT",
    )
    body = json.dumps({"summary": "Pipe section replaced near the market"}).encode()
    stamp = str(int(datetime.now(timezone.utc).timestamp()))
    answer = client.post(
        f"/api/webhooks/work-orders/{order['work_order_id']}/complete", content=body,
        headers={"X-Nivaran-Timestamp": stamp, "X-Nivaran-Signature": sign_webhook(body, stamp, SECRET)},
    )
    assert answer.status_code == 200, answer.text
    case_officer.finish()
    assert repo.get_grievance(gid)["status"] == "In Progress"
    report = next(row for row in repo.list_audit_logs(gid) if row["action"] == "DEPARTMENT_REPORTED_COMPLETE")
    assert report["policy_rule_applied"] == "OFFICER_CHECK_REQUIRED"


def test_a_field_worker_does_not_resolve_it_either(client, officer_headers, login, repo, gid, plan):
    worker, headers = login("field_worker", department_id=WATER, want="both")
    given = client.patch(f"/api/grievances/{gid}/field-worker", headers=officer_headers, json={"officer_id": worker["officer_id"], "instruction": "Repair it"})
    assert given.status_code == 200, given.text
    assert client.post(f"/api/field/cases/{gid}/done", headers=headers, json={"note": "Pipe repaired"}).status_code == 200
    assert repo.get_grievance(gid)["status"] == "In Progress" and resolve(client, officer_headers, gid).status_code == 409


def test_a_finished_case_takes_no_tasks(client, officer_headers, gid):
    assert resolve(client, officer_headers, gid).status_code == 200
    post(client, officer_headers, url(gid), 409, template="burst_pipe")


# ------------------------------------------------------------------ plans
@pytest.mark.parametrize("wrong, says", [
    ([own("a", waits=["b"]), own("b", waits=["a"])], "circle"),
    ([own("a", waits=["a"])], "circle"),
    ([own("a"), own("b", waits=["a", "d"]), own("c", waits=["b"]), own("d", waits=["c"])], "circle"),
    ([own("a", waits=["nobody"])], "does not exist"),
    ([own("a"), own("a")], "same name"),
    ([own("a", department="D999")], "department"),
])
def test_wrong_plans_are_refused_and_nothing_is_saved(client, officer_headers, repo, gid, wrong, says):
    assert says in post(client, officer_headers, url(gid), 422, tasks=wrong)["detail"]
    assert tasks.tasks_of(repo, gid) == []


def test_a_plan_is_proposed_and_binds_nobody_before_an_officer_confirms(client, citizen_headers, officer_headers, repo, gid):
    view = client.get(url(gid), headers=officer_headers).json()
    assert view["state"] == "proposed" and [t["task_id"] for t in view["proposal"]] == ["pipe", "road", "light"]
    assert view["tasks"] == [] and view["can_be_resolved"] is True
    view = post(client, officer_headers, url(gid), accept_proposal=True)
    assert view["state"] == "confirmed" and len(view["tasks"]) == 3
    post(client, officer_headers, url(gid), 409, accept_proposal=True)
    post(client, officer_headers, url(gid), 422, template="burst_pipe")
    more = post(client, officer_headers, url(gid), tasks=[own("clean", "D003", ["road"])])
    assert [t["status"] for t in more["tasks"]] == ["ready", "waiting", "ready", "waiting"]
    simple = submit(client, citizen_headers, "Large pothole on main road", "C001").json()["grievance_id"]
    assert client.get(url(simple), headers=officer_headers).json()["state"] == "none"


@pytest.mark.parametrize("text, kinds", [
    ("जलवाहिनी फुटली आणि रस्ता खराब झाला", ["pipe", "road"]),
    ("पाइप फटने से सड़क टूट गई और स्ट्रीट लाइट बंद है", ["pipe", "road", "light"]),
    ("The lamp post fell on the road", ["road", "light"]),
    ("Water pipe leaking", []),
])
def test_the_fixed_words_find_the_departments(text, kinds):
    assert [task["task_id"] for task in tasks.propose(text)] == kinds


def test_every_template_is_a_correct_plan(client, citizen_headers, officer_headers):
    for name in tasks.TEMPLATES:
        gid = submit(client, citizen_headers, f"Problem for {name} at the school", "C003").json()["grievance_id"]
        view = post(client, officer_headers, url(gid), template=name)
        due = {task["task_id"]: datetime.fromisoformat(task["due_at"]) for task in view["tasks"]}
        for task in view["tasks"]:
            assert all(due[task["task_id"]] >= due[before] + timedelta(days=1) for before in task["waits_for"])


# ------------------------------------------------------------------ who sees and does what
def test_a_department_sees_its_task_and_what_it_waits_for_only(client, desks, login, gid, plan):
    seen = client.get(url(gid), headers=desks[ROADS]).json()
    assert [t["task_id"] for t in seen["tasks"]] == ["road"] and [t["task_id"] for t in seen["waits_for"]] == ["pipe"]
    assert set(seen["waits_for"][0]) == {"task_id", "status", "due_at", "required", "department_id", "department", "late", "title"}
    assert BURST not in json.dumps(seen)
    assert client.get(url(gid), headers=login("department_officer", department_id="D011")).status_code == 403
    assert [row["task_id"] for row in client.get("/api/extensions/tasks", headers=desks[ROADS]).json()] == ["road"]
    assert client.get("/api/extensions/tasks", headers=login("department_officer", department_id="D011")).json() == []


def test_nobody_changes_the_task_of_another_desk(client, citizen_headers, desks, login, gid, plan):
    post(client, desks[WATER], url(gid, "light", "start"), 403)
    post(client, desks[ROADS], url(gid, "light", "transfer"), 404, department_id=ROADS, reason="Give it to us")
    post(client, desks[ROADS], url(gid), 403, template="road")
    post(client, citizen_headers, url(gid, "pipe", "start"), 403)
    post(client, login("field_worker", department_id=WATER), url(gid, "pipe", "start"), 403)
    post(client, login("tahsildar", taluka="Nanded"), url(gid, "pipe", "start"), 403)


def test_a_protected_case_tells_another_desk_almost_nothing(client, citizen_headers, officer_headers, desks, repo, gid):
    repo.update_grievance(gid, {"sensitive": True, "identity_hiding": True})
    post(client, desks[WATER], url(gid), 403, template="burst_pipe")
    post(client, officer_headers, url(gid), tasks=[own("a", WATER, title="Visit the house of the family"), own("b", ROADS, ["a"])])
    post(client, desks[WATER], url(gid, "a", "transfer"), 403, department_id=ROADS, reason="Not ours")
    post(client, desks[WATER], url(gid, "a", "progress"), note="Spoke with the mother")
    text = client.get(url(gid), headers=desks[ROADS]).text + client.get("/api/extensions/tasks", headers=officer_headers).text
    for secret in ("family", "mother", "Vazirabad", "market"):
        assert secret not in text
    assert json.loads(client.get(url(gid), headers=desks[ROADS]).text)["place"] is None


# ------------------------------------------------------------------ twice, together, photos
def test_pressing_twice_and_together_counts_once(client, officer_headers, desks, repo, gid, plan):
    with ThreadPoolExecutor(6) as pool:
        codes = list(pool.map(lambda _: client.post(
            url(gid, "pipe", "done"), headers=desks[WATER], json={"note": "New pipe section"}).status_code, range(6)))
    assert set(codes) == {200}
    assert sum(row["action"] == "TASK_DONE" for row in repo.list_audit_logs(gid)) == 1
    with ThreadPoolExecutor(6) as pool:
        moves = list(pool.map(lambda _: client.post(
            url(gid, "light", "transfer"), headers=officer_headers, json={"department_id": ROADS, "reason": "Theirs"}).json(), range(6)))
    assert all(len(move["transfers"]) == 1 and move["status"] == "ready" for move in moves)


def test_a_new_photo_is_news_and_an_old_one_is_refused(client, desks, repo, gid, plan):
    from tests.test_photo_proof import jpeg, street

    def upload(client, headers, data):
        answer = client.post("/api/media/upload", headers=headers, files={"file": ("p.jpg", data, "image/jpeg")})
        assert answer.status_code in (200, 201), answer.text
        return answer.json()["attachment_id"]

    photo = upload(client, desks[POWER], jpeg(street(7)))
    shown = post(client, desks[POWER], url(gid, "light", "progress"), attachment_id=photo)
    assert shown["progress"][0]["photo"] is True and repo.get_grievance(gid)["after_image_url"]
    again = upload(client, desks[POWER], jpeg(street(7)))
    post(client, desks[POWER], url(gid, "light", "progress"), 409, attachment_id=again)


def test_the_plan_is_one_record_and_logged(client, officer_headers, repo, gid, plan):
    assert len(store.find(repo, tasks.PLAN, grievance_id=gid)) == 1
    line = next(row for row in repo.list_audit_logs(gid) if row["action"] == "TASKS_CONFIRMED")
    assert line["actor"] == "HUMAN_OFFICER" and "Water Supply Department" in line["decision_summary"]
