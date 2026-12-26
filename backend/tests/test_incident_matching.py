"""Reports of one problem are grouped across wording and language. Private or separate ones never are."""

from __future__ import annotations

import pytest

from app.services.incident_service import compare_places
from tests.test_known_gaps import submit

BHOKAR = {"broad_location_taluka": "Bhokar", "broad_location_locality": "Bhokar bus stand"}


def case(client, headers, text, category="C003", **extra):
    res = submit(client, headers, text, category, **{**BHOKAR, **extra})
    assert res.status_code == 201, res.text
    return res.json()


def group_of(repo, ticket) -> str | None:
    group = repo.get_grievance(ticket["grievance_id"])["duplicate_group_id"]
    return str(group) if group else None


@pytest.mark.parametrize(
    "text,locality",
    [
        ("भोकर बसस्थानकासमोर पाईप फुटला आहे.", "भोकर बसस्थानक"),
        ("भोकर बस स्टैंड के सामने पाइप फूट गया है", "बस स्टैंड"),
        ("Burst water main near the bus depot, road is flooded with water", "opposite bus stand"),
    ],
)
def test_same_leak_in_other_words_and_languages_is_one_group(client, citizen_headers, repo, text, locality):
    first = case(client, citizen_headers, "A water pipeline is leaking outside Bhokar bus stand.")
    second = case(client, citizen_headers, text, broad_location_locality=locality)
    assert first["grievance_id"] != second["grievance_id"], "both people keep their own case"
    assert second["duplicate_group_id"] and group_of(repo, first) == second["duplicate_group_id"]
    assert second["status"] == "In Review", "an officer confirms the group"


@pytest.mark.parametrize(
    "text,category,locality",
    [
        ("A water pipeline is leaking outside Bhokar hospital.", "C003", "Bhokar hospital"),
        ("The streetlight is not working outside Bhokar bus stand.", "C009", "Bhokar bus stand"),
        ("भोकर शाळेसमोर पाईप फुटला आहे.", "C003", "भोकर शाळा"),
    ],
)
def test_nearby_but_separate_problems_stay_separate(client, citizen_headers, repo, text, category, locality):
    first = case(client, citizen_headers, "A water pipeline is leaking outside Bhokar bus stand.")
    other = case(client, citizen_headers, text, category, broad_location_locality=locality)
    assert other["duplicate_group_id"] is None and group_of(repo, first) is None


@pytest.mark.parametrize(
    "a,b,expected",
    [
        ("Vazirabad", "वजिराबाद", "same"),
        ("CIDCO", "सिडको मध्ये", "same"),
        ("Shivaji Nagar", "शिवाजी नगर", "same"),
        ("Vazirabad", "Shivaji Nagar", "different"),
        ("CIDCO sector 3", "CIDCO sector 5", "different"),
        ("CIDCO ward 3", "सिडको वार्ड ३", "same"),
        ("CIDCO school", "CIDCO hospital", "different"),
        ("main road", "near the road", "unknown"),
    ],
)
def test_places_are_compared_across_scripts(a, b, expected):
    def at(locality):
        return {"broad_location_taluka": "Nanded", "broad_location_locality": locality, "raw_complaint_text": ""}

    assert compare_places(at(a), at(b)).value == expected
    assert compare_places(at(b), at(a)).value == expected


def test_exact_locations_decide_when_both_are_known():
    def at(lat):
        return {"broad_location_taluka": "Nanded", "broad_location_locality": "main road", "raw_complaint_text": "",
                "geo_lat": lat, "geo_lng": 77.30, "location_precision": "EXACT_CIVIC"}

    assert compare_places(at(19.1500), at(19.1510)).value == "same"
    assert compare_places(at(19.1500), at(19.1900)).value == "different"
    hidden = {**at(19.1500), "location_precision": "TALUKA_CENTROID"}
    assert compare_places(hidden, at(19.1500)).value == "unknown"


def test_private_and_corruption_cases_are_never_matched_or_grouped(client, citizen_headers, repo):
    texts = [
        ("A man follows my daughter outside Bhokar bus stand", "C017"),
        ("The engineer asked for a bribe to repair the leaking water pipeline outside Bhokar bus stand", "C003"),
    ]
    private = [case(client, citizen_headers, text, cat) for text, cat in texts for _ in range(2)]
    routine = case(client, citizen_headers, "A water pipeline is leaking outside Bhokar bus stand.")
    for ticket in [*private, routine]:
        assert group_of(repo, ticket) is None
    found = repo.match_live_grievances(None, taluka="Bhokar", category_id="C003", query_text=texts[1][0], top_k=100)
    assert {p["grievance_id"] for p in private}.isdisjoint(m["grievance_id"] for m in found)


def test_private_history_is_never_evidence(client, citizen_headers, officer_headers, repo):
    private = [h for h in repo.list_historical_grievances(limit=800) if h["sensitive"] or h["identity_hiding"]]
    assert private
    private_ids = {h["grievance_id"] for h in private}
    for row in private[:40]:
        found = repo.match_historical_grievances(None, query_text=row["complaint_text"], top_k=20)
        assert private_ids.isdisjoint(m["grievance_id"] for m in found)


def test_private_words_are_not_embedded(client, citizen_headers, monkeypatch):
    from app.services.embedding_service import EmbeddingService

    monkeypatch.setattr(EmbeddingService, "embed_complaint", lambda *a, **k: pytest.fail("private text was embedded"))
    ticket = case(client, citizen_headers, "A man follows my daughter outside Bhokar bus stand", "C017")
    assert ticket["retrieved_case_ids"] == []


def test_officer_takes_one_case_out_of_a_group(client, citizen_headers, officer_headers, repo):
    first = case(client, citizen_headers, "A water pipeline is leaking outside Bhokar bus stand.")
    second = case(client, citizen_headers, "Water pipeline leaking outside Bhokar bus stand since morning")
    third = case(client, citizen_headers, "भोकर बसस्थानकासमोर पाईप फुटला आहे.")
    group = third["duplicate_group_id"]
    path = f"/api/admin/duplicates/{group}/cases/{second['grievance_id']}"
    assert client.delete(path, headers=citizen_headers).status_code == 403
    assert client.delete(path, headers=officer_headers, params={"reason": "A different pipe"}).status_code == 200
    assert group_of(repo, second) is None
    assert group_of(repo, first) == group_of(repo, third) == group
    log = repo.list_audit_logs(grievance_id=second["grievance_id"])[-1]
    assert log["action"] == "REMOVED_FROM_GROUP" and "different pipe" in log["decision_summary"]


def test_a_confirmed_group_gets_one_work_order(client, citizen_headers, officer_headers):
    first = case(client, citizen_headers, "A water pipeline is leaking outside Bhokar bus stand.")
    second = case(client, citizen_headers, "भोकर बसस्थानकासमोर पाईप फुटला आहे.")
    group = second["duplicate_group_id"]
    client.patch(f"/api/admin/duplicates/{group}", headers=officer_headers, json={"status": "CONFIRMED"})

    def send(ticket):
        return client.post(
            "/api/work-orders", headers=officer_headers, json={"grievance_id": ticket["grievance_id"]}
        )

    assert send(first).status_code in {200, 201}
    refused = send(second)
    assert refused.status_code == 409 and first["grievance_id"] in refused.json()["detail"]
