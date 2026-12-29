"""Tests for Extension 5: silent citizens, 24h/72h in-app reminders, privacy, and draft resume."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from app.extensions import clock, escalation, silence, store
from app.extensions.sweep import run_checks
from tests.test_known_gaps import submit


def move(client, headers, hours: float):
    res = client.post("/api/extensions/clock", headers=headers, json={"advance_hours": hours})
    assert res.status_code == 200, res.text
    return res.json()


def resolve_case(client, officer_headers, gid: str, note: str = "Pipe replaced"):
    res = client.patch(
        f"/api/grievances/{gid}/status",
        headers=officer_headers,
        json={"status": "Resolved", "resolution_text": note},
    )
    assert res.status_code == 200, res.text
    return res.json()


def test_30_days_of_silence_sends_two_reminders_and_leaves_case_open(client, citizen_headers, officer_headers, repo):
    gid = submit(client, citizen_headers, "Large pothole on main road", "C001").json()["grievance_id"]
    resolve_case(client, officer_headers, gid, "Road patched")

    info = silence.waiting_for(repo, gid)
    assert info is not None and info["question"] == "fixed" and info["reminders_sent"] == 0

    # Before 24h: no reminder yet.
    original_since = info["since"]
    move(client, officer_headers, 23)
    assert silence.reminders_for(repo, gid) == []

    # At 24h: first in-app reminder.
    move(client, officer_headers, 2)
    rem1 = silence.reminders_for(repo, gid)
    assert len(rem1) == 1 and rem1[0]["number"] == 1 and rem1[0]["channel"] == "in_app"
    assert store.get(repo, silence.REMINDER, f"{gid}|fixed|1") is not None

    # At 72h: second in-app reminder, then stop.
    move(client, officer_headers, 48)
    rem2 = silence.reminders_for(repo, gid)
    assert [r["number"] for r in rem2] == [1, 2]
    assert silence.waiting_for(repo, gid)["stopped"] is True

    # 30 days later: still only 2 reminders, original since kept, NEVER closed, NEVER treated as fixed.
    move(client, officer_headers, 24 * 30)
    assert len(silence.reminders_for(repo, gid)) == 2
    assert silence.waiting_for(repo, gid)["since"] == original_since
    case = repo.get_grievance(gid)
    assert case["status"] == "Resolved", "silence must never close a case"

    listed = client.get("/api/extensions/silence", headers=officer_headers).json()
    row = next(r for r in listed["items"] if r["grievance_id"] == gid)
    assert row["reminders_sent"] == 2 and row["stopped"] is True and row["auto_closed"] is False
    assert listed["summary"]["auto_closed_count"] == 0


def test_duplicate_and_parallel_sweeps_send_one_reminder(client, citizen_headers, officer_headers, repo, settings):
    gid = submit(client, citizen_headers, "Water leak near market", "C003").json()["grievance_id"]
    resolve_case(client, officer_headers, gid, "Joint tightened")
    move(client, officer_headers, 25)

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(lambda _: run_checks(repo, settings), range(12)))

    reminders = silence.reminders_for(repo, gid)
    assert len(reminders) == 1 and reminders[0]["number"] == 1
    notifs = [n for n in repo.list_notifications(grievance_id=gid) if n["dedupe_key"] == f"silence:{gid}|fixed|1"]
    assert len(notifs) == 1


def test_protected_case_gets_no_words_and_goes_to_a_person_at_24h(client, citizen_headers, officer_headers, repo):
    secret_phrase = "harassment near confidential clinic"
    gid = submit(client, citizen_headers, f"Women safety {secret_phrase}", "C017").json()["grievance_id"]
    resolve_case(client, officer_headers, gid, "Handled privately")

    move(client, officer_headers, 25)
    reminders = silence.reminders_for(repo, gid)
    assert len(reminders) == 1
    text = reminders[0]["text"]
    assert secret_phrase not in text and gid not in text and "safety" not in text.lower()
    assert reminders[0]["channel"] == "in_app"

    state = escalation.state_of(repo, repo.get_grievance(gid))
    assert state["needs_person"] is not None

    notifs = [n for n in repo.list_notifications(grievance_id=gid) if n["dedupe_key"] == f"silence:{gid}|fixed|1"]
    assert len(notifs) == 1 and notifs[0]["status"] == "WITHHELD_SAFETY_LOCK"

    row = client.get(f"/api/extensions/silence/{gid}", headers=officer_headers).json()
    assert row["protected"] is True and row["escalated_for_person"] is True and row["prompt"] == ""


def test_citizen_answer_ends_reminders(client, citizen_headers, officer_headers, repo):
    gid = submit(client, citizen_headers, "Streetlight broken near park", "C001").json()["grievance_id"]
    resolve_case(client, officer_headers, gid, "Bulb replaced")
    move(client, officer_headers, 25)
    assert len(silence.reminders_for(repo, gid)) == 1

    dispute = client.post(
        f"/api/grievances/{gid}/dispute",
        headers=citizen_headers,
        json={"action": "dispute", "reason": "Still dark"},
    )
    assert dispute.status_code == 200
    assert silence.waiting_for(repo, gid) is None

    move(client, officer_headers, 96)
    assert len(silence.reminders_for(repo, gid)) == 1


def test_reminder_language_matches_chosen_language(client, citizen_headers, officer_headers, repo):
    gid = submit(client, citizen_headers, "Large pothole on road", "C001").json()["grievance_id"]
    # Simulate Marathi complaint via ask endpoint.
    res = client.post(
        f"/api/extensions/silence/{gid}/ask",
        headers=officer_headers,
        json={"prompt": "Near which landmark?", "language": "mr", "urgent": False},
    )
    assert res.status_code == 200
    move(client, officer_headers, 25)
    rems = silence.reminders_for(repo, gid)
    assert len(rems) == 1 and rems[0]["language"] == "mr" and "अ‍ॅपमध्ये" in rems[0]["text"]

    # Answering missing_detail stops reminders and never closes the case.
    ans = client.post(f"/api/extensions/silence/{gid}/answered", headers=officer_headers)
    assert ans.status_code == 200 and ans.json()["answered"] is True and ans.json()["auto_closed"] is False
    move(client, officer_headers, 72)
    assert len(silence.reminders_for(repo, gid)) == 1
    assert repo.get_grievance(gid)["status"] != "Closed"


def test_unfinished_report_reopens_at_same_question_for_owner_only(client, citizen_headers, officer_headers, repo):
    # First citizen saves an unfinished report.
    saved = client.post(
        "/api/extensions/silence/drafts",
        headers=citizen_headers,
        json={
            "draft_id": "draft_001",
            "language": "hi",
            "resume_step": "location",
            "prompt": "यह समस्या किस इलाके में है?",
            "answers": {"problem": "नालियों में पानी भरा है"},
        },
    )
    assert saved.status_code == 200

    # Same citizen reopens at exact same question.
    reopened = client.get("/api/extensions/silence/drafts/draft_001", headers=citizen_headers)
    assert reopened.status_code == 200
    assert reopened.json()["resume_step"] == "location"
    assert reopened.json()["answers"]["problem"] == "नालियों में पानी भरा है"

    # Unfinished drafts never leak into officer silent list.
    listed = client.get("/api/extensions/silence", headers=officer_headers).json()
    assert all(item["grievance_id"] is not None for item in listed["items"])

    # Another anonymous citizen cannot read it.
    other_token = client.post("/api/auth/citizen/anonymous").json()["access_token"]
    other = client.get("/api/extensions/silence/drafts/draft_001", headers={"Authorization": f"Bearer {other_token}"})
    assert other.status_code == 404

    # Reminder fires at 24h in Hindi, then completing stops it.
    move(client, officer_headers, 25)
    rems = silence.reminders_for(repo, "draft:draft_001")
    assert len(rems) == 1 and rems[0]["language"] == "hi" and "शिकायत" in rems[0]["text"]

    done = client.post("/api/extensions/silence/drafts/draft_001/complete", headers=citizen_headers)
    assert done.status_code == 200 and done.json()["completed"] is True
    move(client, officer_headers, 72)
    assert len(silence.reminders_for(repo, "draft:draft_001")) == 1


# ------------------------------------------------------------------ found in the review before the merge
def draft(client, headers, draft_id="draft_100", **extra):
    return client.post("/api/extensions/silence/drafts", headers=headers, json={
        "draft_id": draft_id, "language": "mr", "resume_step": "place", "prompt": "Where?", "answers": {"problem": "Leak"}, **extra})


def test_a_draft_belongs_to_one_person_and_ends_with_the_report(client, citizen_headers, officer_headers, repo):
    assert draft(client, citizen_headers).status_code == 200
    token = client.post("/api/auth/citizen/anonymous").json()["access_token"]
    other = {"Authorization": f"Bearer {token}"}
    assert draft(client, other, answers={"problem": "mine now"}).status_code == 404
    assert client.get("/api/extensions/silence/drafts/draft_100", headers=citizen_headers).json()["answers"] == {"problem": "Leak"}
    assert draft(client, citizen_headers, "draft_big", answers={"problem": "x" * 30_000}).status_code == 422
    assert client.post("/api/extensions/silence/drafts/draft_100/complete", headers=citizen_headers).status_code == 200
    assert "Leak" not in str(store.get(repo, silence.DRAFT, "draft_100")), "the private text goes when the report is sent"
    assert draft(client, citizen_headers).status_code == 409, "a late save does not open it again"
    move(client, officer_headers, 25)
    assert silence.reminders_for(repo, "draft:draft_100") == []


def test_a_person_hears_about_an_urgent_unfinished_report_without_its_words(client, citizen_headers, officer_headers, login):
    draft(client, citizen_headers, urgent=True, answers={"problem": "Live wire on the ground"})
    move(client, officer_headers, 25)
    answer = client.get("/api/extensions/silence", headers=officer_headers)
    assert answer.json()["summary"]["urgent_unfinished_count"] == 1 and "wire" not in answer.text
    desk = login("department_officer", department_id="D001")
    assert client.get("/api/extensions/silence", headers=desk).json()["summary"]["urgent_unfinished_count"] == 0


def test_a_closed_case_gets_no_reminder_for_any_question(client, citizen_headers, officer_headers, repo):
    gid = submit(client, citizen_headers, "Large pothole on road", "C001").json()["grievance_id"]
    client.post(f"/api/extensions/silence/{gid}/ask", headers=officer_headers, json={"prompt": "Which side?", "language": "en"})
    resolve_case(client, officer_headers, gid)
    assert client.post(f"/api/grievances/{gid}/dispute", headers=citizen_headers, json={"action": "confirm"}).status_code == 200
    assert repo.get_grievance(gid)["status"] == "Closed"
    move(client, officer_headers, 80)
    assert silence.reminders_for(repo, gid) == [] and silence.waiting_for(repo, gid) is None


def test_a_second_repair_is_asked_about_again(client, citizen_headers, officer_headers, repo):
    gid = submit(client, citizen_headers, "Large pothole on road", "C001").json()["grievance_id"]
    for turn in (1, 2):
        resolve_case(client, officer_headers, gid, f"Patched {turn}")
        move(client, officer_headers, 25)
        assert len(silence.reminders_for(repo, gid)) == turn
        client.post(f"/api/grievances/{gid}/dispute", headers=citizen_headers, json={"action": "dispute", "reason": f"Still there {turn}"})
    assert len({row["key"] for row in store.find(repo, silence.REMINDER, grievance_id=gid)}) == 2


def test_an_answer_at_the_moment_of_the_reminder_is_not_lost(client, citizen_headers, officer_headers, repo, settings):
    gid = submit(client, citizen_headers, "Large pothole on road", "C001").json()["grievance_id"]
    resolve_case(client, officer_headers, gid)
    old = store.find(repo, silence.WAIT, grievance_id=gid)[0]  # What a slow check has read already.
    silence.mark_answered(repo, gid)
    assert silence._send_due_reminder(repo, settings, old, 1, 24, clock.now(repo)) is False
    assert silence.waiting_for(repo, gid) is None and silence.reminders_for(repo, gid) == []


def test_only_a_desk_that_may_solve_the_case_asks(client, citizen_headers, login, repo):
    gid = submit(client, citizen_headers, "Large pothole on road", "C001").json()["grievance_id"]
    tahsildar = login("tahsildar", taluka="Nanded")
    assert client.get(f"/api/extensions/silence/{gid}", headers=tahsildar).status_code == 200
    for path in ("ask", "answered"):
        assert client.post(f"/api/extensions/silence/{gid}/{path}", headers=tahsildar, json={"prompt": "Where?"}).status_code == 403


def test_the_citizen_sees_the_question_and_the_reminder_in_the_app(client, citizen_headers, officer_headers):
    gid = submit(client, citizen_headers, "Large pothole on road", "C001").json()["grievance_id"]
    client.post(f"/api/extensions/silence/{gid}/ask", headers=officer_headers, json={"prompt": "Which side of the road?", "language": "en"})
    move(client, officer_headers, 25)
    mine = client.get("/api/extensions/silence/mine", headers=citizen_headers).json()
    assert [(row["grievance_id"], row["prompt"], len(row["reminders"])) for row in mine] == [(gid, "Which side of the road?", 1)]
    token = client.post("/api/auth/citizen/anonymous").json()["access_token"]
    assert client.get("/api/extensions/silence/mine", headers={"Authorization": f"Bearer {token}"}).json() == []
