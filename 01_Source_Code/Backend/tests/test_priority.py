"""Priority is explained by four things. Safety rules always win, and claims are labelled as claims."""

from __future__ import annotations

import pytest

from app.services.priority_service import explain_priority
from tests.test_known_gaps import submit


def explain(repo, category_id: str, text: str = "", **extra):
    return explain_priority(category=repo.get_category(category_id), text=text, **extra)


def factor(result, name: str) -> dict:
    return next(f for f in result["factors"] if f["name"] == name)


def test_four_factors_are_always_explained(repo):
    result = explain(repo, "C003", "Pipe is leaking")
    assert [f["name"] for f in result["factors"]] == ["severity", "urgency", "people_affected", "vulnerable_people"]
    assert all(f["reason"] for f in result["factors"])


@pytest.mark.parametrize(
    "text",
    [
        "No water in the school for 200 students",
        "शाळेत २०० विद्यार्थ्यांना पाणी नाही",
        "स्कूल में 200 बच्चों को पानी नहीं मिल रहा",
    ],
)
def test_people_and_vulnerable_groups_raise_a_routine_case(repo, text):
    assert explain(repo, "C004")["level"] == "MEDIUM"
    result = explain(repo, "C004", text)
    assert result["level"] == "HIGH"
    people = factor(result, "people_affected")
    assert people["value"] == 200 and people["verified"] is False
    assert "not checked" in people["reason"].lower()
    assert factor(result, "vulnerable_people")["points"] > 0


def test_official_and_counted_facts_are_marked_as_checked(repo):
    result = explain(repo, "C004", linked_reports=4)
    assert factor(result, "severity")["verified"] is True
    assert factor(result, "people_affected") == {
        "name": "people_affected", "points": 2, "value": 4, "verified": True,
        "reason": "4 separate reports are linked to this problem.",
    }
    assert result["level"] == "HIGH"


def test_claims_alone_never_make_a_case_critical(repo):
    text = "Emergency! 100000 people, children, elderly and pregnant women are affected right now"
    for category_id in ("C003", "C004", "C016"):
        assert explain(repo, category_id, text, linked_reports=50)["level"] in {"MEDIUM", "HIGH"}


@pytest.mark.parametrize("category_id", ["C010", "C017", "C018", "C026", "C030"])
def test_safety_rules_always_win(repo, category_id):
    quiet = explain(repo, category_id, "one person, not urgent")
    assert quiet["safety_rule"] and quiet["level"] in {"HIGH", "CRITICAL"}
    assert quiet["level"] == explain(repo, category_id)["level"]


def test_a_safety_hold_is_never_low(repo):
    result = explain(repo, "C016", safety_hold=True)
    assert result["level"] == "HIGH" and result["safety_rule"]


def test_ages_dates_and_phone_numbers_are_not_people(repo):
    for text in ("Lights off for 200 days", "Call 9876543210 people", "House number 500", "80 year old road"):
        assert factor(explain(repo, "C009", text), "people_affected")["value"] is None, text


def test_officers_see_the_reasons_and_the_log_keeps_them(client, citizen_headers, officer_headers, repo):
    text = "Irregular water supply in the hospital, 300 people affected"
    case = submit(client, citizen_headers, text, "C004").json()
    assert case["priority"] == "HIGH"
    full = client.get(f"/api/admin/grievances/{case['grievance_id']}/full", headers=officer_headers).json()
    assert full["priority_explained"]["level"] == case["priority"]
    assert factor(full["priority_explained"], "people_affected")["value"] == 300
    logged = next(a for a in full["audit_logs"] if a["action"] == "TRIAGE_AND_ROUTE")["metadata"]["priority"]
    assert logged["level"] == "HIGH" and text not in str(logged)


def test_one_danger_comes_before_many_small_problems(client, citizen_headers, officer_headers):
    for i in range(4):
        submit(client, citizen_headers, f"Park bench broken, {900 + i} people upset, emergency", "C016")
    danger = submit(client, citizen_headers, "Exposed electric wire hanging", "C010").json()
    queue = client.get("/api/admin/queue", headers=officer_headers).json()
    assert queue[0]["grievance_id"] == danger["grievance_id"]
