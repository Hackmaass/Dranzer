"""The proof page: anybody can try to change the log or a rule on a copy, and nothing of the real record moves."""

from __future__ import annotations

import pytest

from app.services import proof
from app.services.audit_service import compute_entry_hash, find_break, record_audit_event, verify_audit_chain
from tests.test_delivery import _routine
from tests.test_everyone_confirms import person, report_it

URL = "/api/admin/proof"


@pytest.fixture()
def cases(client, citizen_headers, officer_headers, settings, repo):
    """One of each: routine, not sure, twice reported, protected, and the stories of the demo."""
    routine = _routine(client, citizen_headers, settings)["grievance_id"]
    unsure = report_it(client, citizen_headers, "Garbage dumped in the open plot", "C007", broad_location_locality="Itwara")
    report_it(client, person(client, "+919811111117"), "Garbage dumped in the open plot", "C007", broad_location_locality="Itwara")
    protected = report_it(client, citizen_headers, "A live electric wire has fallen on the road.", "C010", broad_location_locality="Taroda")
    client.post("/api/admin/demo-scenarios", headers=officer_headers)
    return {"routine": routine, "unsure": unsure, "protected": protected}


def frozen(repo):
    return [(row["id"], row["decision_summary"], row["entry_hash"]) for row in repo.audit_chain()]


# ------------------------------------------------------------------ changing the log
def attack(client, headers, entry, how, words=""):
    answer = client.post(f"{URL}/tamper", headers=headers, json={"entry_id": entry["id"], "how": how, "words": words})
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_a_changed_word_is_found_at_exactly_this_line(client, officer_headers, repo, cases):
    before = frozen(repo)
    lines = list(repo.audit_chain())
    old = lines[4]
    found = attack(client, officer_headers, old, "words", "The pothole was never reported.")
    assert found["found"] and found["entry_id"] == old["id"] and found["why"] == "CHANGED"
    assert found["code_in_the_log"] == old["entry_hash"] != found["code_of_these_words"]
    assert found["after_it"] == len(lines) - 5  # None of the later lines can be trusted any more.
    assert frozen(repo) == before and verify_audit_chain(repo.audit_chain())


def test_a_clever_attacker_who_makes_a_new_code_is_found_one_line_later(client, officer_headers, repo, cases):
    lines = list(repo.audit_chain())
    found = attack(client, officer_headers, lines[4], "words_and_code", "Nothing happened.")
    assert found["found"] and found["entry_id"] == lines[5]["id"] and found["why"] == "DOES_NOT_FOLLOW"


def test_a_deleted_line_is_found_at_the_next_one(client, officer_headers, repo, cases):
    lines = list(repo.audit_chain())
    found = attack(client, officer_headers, lines[4], "remove")
    assert found["entry_id"] == lines[5]["id"] and found["why"] == "DOES_NOT_FOLLOW"


@pytest.mark.parametrize("how", ["words_and_code", "remove"])
def test_the_newest_line_needs_the_seal_that_somebody_wrote_down(client, officer_headers, repo, cases, how):
    """The chain alone cannot see this. We say so, and the noted seal can."""
    newest = list(repo.audit_chain())[-1]
    found = attack(client, officer_headers, newest, how, "Nothing happened.")
    assert not found["found"] and found["seal_still_there"] is False


def test_a_seal_from_today_is_still_there_tomorrow(client, officer_headers, repo, cases):
    seal = client.get(URL, headers=officer_headers).json()["seal"]
    record_audit_event(
        repo, grievance_id=cases["routine"], actor="AI_SYSTEM", agent_or_user_name="Test", action="LATER",
        policy_rule_applied="X", decision_summary="Something later.",
    )
    now = client.get(URL, headers=officer_headers).json()
    assert now["seal"]["code"] != seal["code"] and now["lines"] == seal["entry_number"] + 1
    asked = client.get(f"{URL}/seal", headers=officer_headers, params={"code": seal["code"]}).json()
    assert asked == {"known": True, "entry_id": seal["entry_id"], "created_at": seal["created_at"], "lines_since": 1, "intact": True}
    for wrong in ("0" * len(seal["code"]), "%", "_" * 16):
        assert client.get(f"{URL}/seal", headers=officer_headers, params={"code": wrong}).json()["known"] is False


def test_the_real_log_shows_its_broken_line_too(client, officer_headers, repo, cases):
    rows = [dict(row) for row in repo.audit_chain()]
    assert find_break(rows) is None
    rows[3]["actor"] = "HUMAN_OFFICER"
    assert find_break(rows) == {"at": 3, "why": "CHANGED"}
    words = {k: rows[3][k] for k in ("grievance_id", "actor", "agent_or_user_name", "action", "policy_rule_applied", "decision_summary")}
    rows[3]["entry_hash"] = compute_entry_hash(prev_hash=rows[3]["prev_hash"], metadata=rows[3]["metadata"], **words)
    assert find_break(rows) == {"at": 4, "why": "DOES_NOT_FOLLOW"}


# ------------------------------------------------------------------ changing a rule
def ask(client, headers, **rules):
    answer = client.post(f"{URL}/rules", headers=headers, json=rules)
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_the_same_rules_give_the_same_decisions_again(client, officer_headers, cases):
    result = ask(client, officer_headers)
    assert result["cases"] == 9 and result["same"] == 9 and result["different"] == [] and result["changed"] == []


def test_a_decision_that_does_not_fit_the_rules_is_reported(client, officer_headers, settings, monkeypatch, cases):
    monkeypatch.setattr(settings, "auto_resolve_confidence_threshold", 0.99)  # As if the rules were changed since then.
    result = ask(client, officer_headers)
    assert result["same"] < 9 and cases["routine"] in [row["grievance_id"] for row in result["different"]]


def test_a_stricter_limit_sends_routine_cases_to_a_person(client, officer_headers, repo, cases):
    before = [dict(row) for row in repo.list_grievances(limit=None)]
    changed = ask(client, officer_headers, sure_from=99)["changed"]
    mine = next(row for row in changed if row["grievance_id"] == cases["routine"])
    assert (mine["before"], mine["after"]) == ("AUTO_WORKFLOW_APPROVED", "LOW_CONFIDENCE_HOLD")
    assert mine["status_before"] == "In Progress" and mine["status_after"] == "In Review"
    assert [dict(row) for row in repo.list_grievances(limit=None)] == before


def test_a_type_can_be_kept_for_a_person(client, officer_headers, cases):
    changed = ask(client, officer_headers, person_first="C001")["changed"]
    assert {row["grievance_id"] for row in changed} >= {cases["routine"]}
    assert {row["after"] for row in changed} == {"MANDATORY_HUMAN_REVIEW"}


def test_no_limit_however_low_releases_a_protected_case(client, officer_headers, cases):
    result = ask(client, officer_headers, sure_from=0)
    assert result["protected"] == 2 and result["protected_released"] == 0
    assert cases["protected"] not in [row["grievance_id"] for row in result["changed"]]


def test_a_case_that_an_officer_moved_is_asked_with_its_first_type(client, officer_headers, cases):
    moved = client.patch(f"/api/grievances/{cases['routine']}/category", headers=officer_headers,
                         json={"category_id": "C003", "reason": "It is a water leak"})
    assert moved.status_code == 200, moved.text
    result = ask(client, officer_headers)
    assert result["same"] == result["cases"] == 9


# ------------------------------------------------------------------ who may do it
def test_only_the_supervisor_and_nothing_strange(client, officer_headers, citizen_headers, login, cases):
    _, desk = login("department_officer", department_id="D001", want="both")
    for headers in (desk, citizen_headers):
        assert client.get(URL, headers=headers).status_code in (401, 403)
        assert client.get(f"{URL}/seal", headers=headers, params={"code": "a" * 20}).status_code in (401, 403)
        assert client.post(f"{URL}/tamper", headers=headers, json={"entry_id": 1, "how": "remove"}).status_code in (401, 403)
        assert client.post(f"{URL}/rules", headers=headers, json={}).status_code in (401, 403)
    assert client.post(f"{URL}/tamper", headers=officer_headers, json={"entry_id": 999999, "how": "remove"}).status_code == 404
    assert client.post(f"{URL}/tamper", headers=officer_headers, json={"entry_id": 1, "how": "burn"}).status_code == 422
    assert client.post(f"{URL}/rules", headers=officer_headers, json={"sure_from": 101}).status_code == 422
    assert client.post(f"{URL}/rules", headers=officer_headers, json={"person_first": "C999"}).status_code == 404


def test_an_empty_log_is_no_error(client, officer_headers, repo):
    empty = client.get(URL, headers=officer_headers).json()
    assert empty["lines"] == 0 and empty["seal"] is None and empty["intact"]
    assert ask(client, officer_headers)["cases"] == 0


def test_older_lines_can_be_shown_too(client, officer_headers, repo, cases):
    first = client.get(URL, headers=officer_headers).json()["newest_lines"]
    assert len(first) == proof.SHOWN and first[0]["id"] < first[-1]["id"]
    older = client.get(URL, headers=officer_headers, params={"before": first[0]["id"]}).json()["newest_lines"]
    assert older[-1]["id"] < first[0]["id"]
