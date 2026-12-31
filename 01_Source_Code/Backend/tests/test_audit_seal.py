"""The log shows it when somebody changes a line later, whichever field it is. Lines from before this check stay valid."""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.services.audit_service import compute_entry_hash, record_audit_event, verify_audit_chain
from tests.test_delivery import _routine

WORDS = {
    "actor": "AI_SYSTEM", "agent_or_user_name": "Intake Agent", "action": "TYPE_SUGGESTED",
    "policy_rule_applied": "AI_SUGGESTION", "decision_summary": "I think this is a pothole.",
}


def _add(repo, gid, **more):
    return record_audit_event(repo, grievance_id=gid, **WORDS, model_name="a-model", confidence_score=0.55, **more)


@pytest.mark.parametrize(
    "field,forge",
    [
        ("confidence_score", lambda _old: 0.99),
        ("confidence_score", lambda _old: None),
        ("model_name", lambda _old: "a-better-model"),
        ("created_at", lambda old: old - timedelta(days=3)),
        ("decision_summary", lambda _old: "I think this is a drain."),
    ],
)
def test_a_changed_field_breaks_the_chain(client, citizen_headers, settings, repo, field, forge) -> None:
    _add(repo, _routine(client, citizen_headers, settings)["grievance_id"])
    rows = [dict(row) for row in repo.audit_chain()]
    assert verify_audit_chain(rows)
    rows[-1][field] = forge(rows[-1][field])
    assert not verify_audit_chain(rows)


def test_a_whole_number_as_confidence_stays_valid(client, citizen_headers, settings, repo) -> None:
    gid = _routine(client, citizen_headers, settings)["grievance_id"]
    record_audit_event(repo, grievance_id=gid, **WORDS, confidence_score=1)
    assert verify_audit_chain(repo.audit_chain())


def test_lines_from_before_stay_valid_and_new_ones_follow_them(client, citizen_headers, settings, repo) -> None:
    gid = _routine(client, citizen_headers, settings)["grievance_id"]
    old = {**WORDS, "grievance_id": gid, "metadata": {"n": 1}, "prev_hash": repo.get_latest_audit_hash()}
    old["entry_hash"] = compute_entry_hash(**old)
    repo.append_audit_log([{**old, "model_name": "a-model", "confidence_score": 0.5}])
    _add(repo, gid)
    rows = [dict(row) for row in repo.audit_chain()]
    assert verify_audit_chain(rows)
    # Writing a new line as an old one, to change what the old way did not cover, is seen too.
    rows[-1].update(entry_hash=rows[-1]["entry_hash"].removeprefix("v2:"), confidence_score=0.99)
    assert not verify_audit_chain(rows)
