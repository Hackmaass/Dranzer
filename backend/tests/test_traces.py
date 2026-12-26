"""A trace shows Intake, RAG, Policy, Decision and Action, and never what the citizen said."""

from __future__ import annotations

from contextlib import contextmanager
import json

import pytest

from app.services import observability
from tests.test_known_gaps import submit


class FakeLangfuse:
    """Records exactly what would leave the server."""

    sent: list[dict] = []
    public = False

    def __init__(self, **_):
        pass

    @contextmanager
    def start_as_current_observation(self, **kwargs):
        entry = dict(kwargs)
        FakeLangfuse.sent.append(entry)

        class Span:
            def update(self, **more):
                entry.update(more)

        yield Span()

    def set_current_trace_as_public(self):
        FakeLangfuse.public = True

    def get_current_trace_id(self):
        return "trace-1"

    def get_trace_url(self, trace_id):
        return f"https://trace.invalid/{trace_id}"

    def flush(self):
        pass


@pytest.fixture()
def traces(settings, monkeypatch):
    settings.langfuse_public_key = settings.langfuse_secret_key = "fake"
    FakeLangfuse.sent, FakeLangfuse.public = [], False
    monkeypatch.setattr(observability, "Langfuse", FakeLangfuse)
    return FakeLangfuse


def step(traces, name):
    return next(s for s in traces.sent if s["name"] == name)


def test_five_steps_explain_the_decision(client, citizen_headers, traces):
    ticket = submit(client, citizen_headers, "Irregular water supply, 300 people affected in the school", "C004").json()
    names = [s["name"] for s in traces.sent if s["name"] != "nivaran_grievance_pipeline"]
    assert names == ["1 Intake", "2 RAG", "3 Policy", "4 Decision", "5 Action"]
    assert step(traces, "1 Intake")["output"]["department_id"] == "D002"
    assert len(step(traces, "2 RAG")["output"]["retrieved_case_ids"]) == 5
    assert step(traces, "3 Policy")["output"]["policy_rule"] == "LOW_CONFIDENCE_HOLD"
    decision = step(traces, "4 Decision")["output"]
    assert decision["status"] == "In Review" and decision["human_review_required"] is True
    assert decision["priority"] == "HIGH" and decision["priority_points"]["people_affected"] == 2
    assert decision["rules_version"]
    assert step(traces, "5 Action")["output"]["work_order_status"] == "HELD_FOR_OFFICER"
    assert traces.public and ticket["langfuse_trace_url"]


@pytest.mark.parametrize(
    "text,category,private_words",
    [
        ("Pothole near Ramesh Kulkarni house, call 9876543210", "C001", ["ramesh", "kulkarni", "9876543210", "pothole near"]),
        ("माझा नवरा मला मारहाण करतो", "C017", ["नवरा", "मारहाण", "c017", "d017", "women", "beat", "spouse"]),
        ("मेरे पति मुझे पीटते हैं", "C001", ["पति", "पीट", "c017", "d017", "women", "beat", "spouse"]),
        ("The engineer asked for a bribe to fix the road", "C001", ["bribe", "engineer", "corrupt"]),
    ],
)
def test_no_private_word_leaves_the_server(client, citizen_headers, traces, text, category, private_words):
    submit(client, citizen_headers, text, category, broad_location_locality="Secret Lane 7", citizen_name="Asha Patil")
    everything = json.dumps(traces.sent, ensure_ascii=False, default=str).lower()
    for word in [*private_words, "secret lane", "asha", "anon-", "+91"]:
        assert word not in everything, word
    assert len(traces.sent) == 6


def test_a_private_case_has_no_public_trace(client, citizen_headers, traces):
    ticket = submit(client, citizen_headers, "A man follows my daughter", "C017").json()
    assert traces.public is False and ticket["langfuse_trace_url"] is None


def test_unknown_fields_are_withheld_by_default(settings, traces):
    with observability.TraceSession(settings, grievance_id="G1") as tracer:
        with tracer.span(name="1 Intake", input_data={"new_field": "my name is Asha", "status": "In Review"}) as out:
            out["note"] = "she lives at Vazirabad"
    span = step(traces, "1 Intake")
    assert span["input"] == {"new_field": "[WITHHELD]", "status": "In Review"}
    assert span["output"] == {"note": "[WITHHELD]"}


def test_a_failed_step_is_visible_without_its_message(settings, traces):
    with pytest.raises(ValueError):
        with observability.TraceSession(settings, grievance_id="G1") as tracer:
            with tracer.span(name="3 Policy"):
                raise ValueError("citizen Asha said something")
    span = step(traces, "3 Policy")
    assert span["level"] == "ERROR" and span["status_message"] == "ValueError"
    assert "Asha" not in json.dumps(traces.sent, default=str)
