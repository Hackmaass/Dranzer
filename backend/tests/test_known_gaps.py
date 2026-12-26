"""Gaps confirmed on 26 December 2026. Each test failed before its fix."""

from __future__ import annotations

from contextlib import contextmanager

import pytest

from app.agents import graph
from app.services.sla_service import sweep_open_grievances


def submit(client, headers, text: str, category_id: str, **extra):
    body = {
        "raw_complaint_text": text,
        "english_complaint_text": text,
        "category_id": category_id,
        "broad_location_taluka": "Nanded",
        "broad_location_locality": "Vazirabad",
        "confirmed_by_citizen": True,
        **extra,
    }
    return client.post(
        "/api/grievances", headers=headers, json={k: v for k, v in body.items() if v is not None}
    )


def officer_sets(client, headers, grievance_id: str, status: str):
    return client.patch(
        f"/api/grievances/{grievance_id}/status", headers=headers, json={"status": status}
    )


def test_only_the_citizen_closes(client, citizen_headers, officer_headers):
    case = submit(client, citizen_headers, "Large pothole on main road", "C001").json()
    assert officer_sets(client, officer_headers, case["grievance_id"], "Closed").status_code >= 400


def test_resolved_needs_a_note(client, citizen_headers, officer_headers):
    case = submit(client, citizen_headers, "Water pipe leaking near market", "C003").json()
    assert officer_sets(client, officer_headers, case["grievance_id"], "Resolved").status_code >= 400


def test_confirmation_is_never_assumed(client, citizen_headers):
    res = submit(client, citizen_headers, "Streetlight is broken", "C009", confirmed_by_citizen=None)
    assert res.status_code >= 400


def test_missing_place_is_not_invented(client, citizen_headers):
    res = submit(
        client,
        citizen_headers,
        "Streetlight is broken",
        "C009",
        broad_location_taluka=None,
        broad_location_locality=None,
    )
    assert res.status_code >= 400 or res.json()["broad_location_taluka"] != "Nanded"


def test_unknown_place_is_not_changed(client, citizen_headers):
    res = submit(
        client, citizen_headers, "Garbage not collected", "C006", broad_location_taluka="Pune"
    )
    assert res.status_code >= 400 or res.json()["broad_location_taluka"] != "Nanded"


def test_missing_department_is_not_replaced(client, repo, citizen_headers, monkeypatch):
    real = repo.get_category
    monkeypatch.setattr(
        repo, "get_category", lambda cid: {**real(cid), "responsible_department_id": "D999"}
    )
    res = submit(client, citizen_headers, "Garbage not collected", "C006")
    assert res.status_code >= 400 or res.json()["department_id"] != "D001"


@pytest.mark.memory_only
def test_safety_survives_new_category_ids(client, repo, citizen_headers):
    renamed = {f"X{cid}": {**row, "category_id": f"X{cid}"} for cid, row in repo._categories.items()}
    repo._categories = renamed
    draft = client.post(
        "/api/grievances/intake-draft",
        headers=citizen_headers,
        json={"complaint_text": "A man is stalking me", "taluka": "Nanded", "locality": "Vazirabad"},
    ).json()
    assert renamed[draft["suggested_category_id"]]["sensitive"]


def test_private_cases_are_not_clustered(client, citizen_headers):
    text = "A man is stalking me near the bus stand"
    submit(client, citizen_headers, text, "C017")
    second = submit(client, citizen_headers, f"{text} every day", "C017").json()
    assert second["duplicate_group_id"] is None


@pytest.mark.memory_only
def test_deadline_check_reads_every_open_case(client, repo, citizen_headers):
    case = submit(client, citizen_headers, "Large pothole on main road", "C001").json()
    stored = repo._grievances[case["grievance_id"]]
    for n in range(600):
        repo._grievances[f"T-{n}"] = {**stored, "grievance_id": f"T-{n}"}
    assert sweep_open_grievances(repo, publish_events=False)["checked_count"] == 601


def test_private_words_stay_out_of_the_trace(client, citizen_headers, monkeypatch):
    seen: list[str] = []
    real = graph.TraceSession.span

    @contextmanager
    def spy(self, *, name, as_type="chain", input_data=None):
        with real(self, name=name, as_type=as_type, input_data=input_data) as out:
            yield out
        seen.append(repr((input_data, out)))

    monkeypatch.setattr(graph.TraceSession, "span", spy)
    submit(client, citizen_headers, "My husband beats me at house 12", "C017")
    assert seen, "the pipeline no longer uses TraceSession.span; update this test"
    assert not any("husband" in entry for entry in seen)
