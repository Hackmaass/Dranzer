"""A trace shows Intake, RAG, Policy, Decision and Action, and never what the citizen said."""

from __future__ import annotations

from contextlib import contextmanager
import json
import time
import uuid

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
import pytest

from app.config import Settings
from app.services import observability
from tests.test_known_gaps import submit


def _own_key() -> str:
    """The real library keeps one connection per key for the whole process, so each test needs another key."""
    return f"pk-lf-{uuid.uuid4()}"


class FakeLangfuse:
    """Records exactly what would leave the server."""

    sent: list[dict] = []
    made: list[dict] = []
    public = False

    def __init__(self, **settings):
        FakeLangfuse.made.append(settings)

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
    FakeLangfuse.sent, FakeLangfuse.made, FakeLangfuse.public = [], [], False
    monkeypatch.setattr(observability, "Langfuse", FakeLangfuse)
    observability.forget_connection()
    yield FakeLangfuse
    observability.forget_connection()


def step(traces, name):
    return next(s for s in traces.sent if s["name"] == name)


def test_five_steps_explain_the_decision(client, citizen_headers, traces):
    ticket = submit(client, citizen_headers, "Irregular water supply, 300 people affected in the school", "C004").json()
    names = [s["name"] for s in traces.sent if s["name"] != "takrarsathi_grievance_pipeline"]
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


def test_the_connection_is_made_once(client, citizen_headers, traces):
    for _ in range(2):
        assert submit(client, citizen_headers, "Irregular water supply", "C004").json()["langfuse_trace_url"]
    assert len(traces.made) == 1


def test_a_slow_langfuse_holds_nobody_up(client, citizen_headers, traces, monkeypatch):
    monkeypatch.setattr(observability, "_LINK_SECONDS", 0.2)
    monkeypatch.setattr(traces, "get_trace_url", lambda self, trace_id: time.sleep(3))
    began = time.monotonic()
    case = submit(client, citizen_headers, "Irregular water supply", "C004").json()
    assert time.monotonic() - began < 2 and case["langfuse_trace_url"] is None
    assert len(traces.sent) == 6, "the steps are still recorded"


@pytest.mark.parametrize("name", ["LANGFUSE_BASE_URL", "LANGFUSE_HOST"])
def test_the_address_is_built_in_and_can_be_changed_under_both_names(monkeypatch, name):
    for known in ("LANGFUSE_BASE_URL", "LANGFUSE_HOST"):
        monkeypatch.delenv(known, raising=False)
    assert Settings(_env_file=None).langfuse_address == "https://cloud.langfuse.com"
    monkeypatch.setenv(name, "https://us.cloud.langfuse.com/")
    assert Settings(_env_file=None).langfuse_address == "https://us.cloud.langfuse.com"


def test_the_real_library_sends_a_public_trace_without_personal_data(client, citizen_headers, settings, monkeypatch):
    """The real Langfuse library, with a stand-in only for the network."""
    out, other = InMemorySpanExporter(), TracerProvider()
    real = observability.Langfuse

    def local(**options):
        made = real(**options, span_exporter=out, tracer_provider=other)
        made._project_id = "made-up-project"
        return made

    settings.langfuse_public_key, settings.langfuse_secret_key = _own_key(), "sk-lf-made-up"
    settings.langfuse_base_url = "https://langfuse.invalid"
    monkeypatch.setattr(observability, "Langfuse", local)
    observability.forget_connection()
    case = submit(
        client, citizen_headers, "Pothole near Ramesh Kulkarni house, call 9876543210", "C001",
        broad_location_locality="Secret Lane 7", citizen_name="Asha Patil",
    ).json()
    with other.get_tracer("some.other.library").start_as_current_span("chat", attributes={"gen_ai.prompt": "Ramesh"}):
        pass  # A library that writes down whole prompts. Nothing of it may reach a public trace.
    other.force_flush()
    observability.forget_connection()
    spans = out.get_finished_spans()
    everything = " ".join(span.to_json() for span in spans).lower()
    assert len(spans) == 6 and all(span.attributes["langfuse.trace.public"] is True for span in spans[-1:])
    assert case["langfuse_trace_url"] == f"https://langfuse.invalid/project/made-up-project/traces/{spans[0].context.trace_id:032x}"
    for word in ("ramesh", "kulkarni", "9876543210", "pothole near", "secret lane", "asha", "anon-", "sk-lf", "+91"):
        assert word not in everything, word


def _real_library(settings, monkeypatch) -> tuple[InMemorySpanExporter, TracerProvider]:
    out, provider = InMemorySpanExporter(), TracerProvider()
    real = observability.Langfuse

    def local(**options):
        made = real(**options, span_exporter=out, tracer_provider=provider)
        made._project_id = "made-up-project"
        return made

    settings.langfuse_public_key, settings.langfuse_secret_key = _own_key(), "sk-lf-made-up"
    settings.langfuse_base_url = "https://langfuse.invalid"
    monkeypatch.setattr(observability, "Langfuse", local)
    observability.forget_connection()
    return out, provider


@pytest.mark.parametrize("private", [False, True])
def test_every_step_says_that_the_trace_is_public(settings, monkeypatch, private):
    """The steps travel in several parcels. In one copy that Langfuse keeps, a later parcel without the mark
    made the trace private again: a stranger saw the names of the steps, but not what they did."""
    out, provider = _real_library(settings, monkeypatch)
    # The web server makes a step of its own around every request. It is not sent, so ours must not hang below it.
    with provider.get_tracer("fastapi").start_as_current_span("POST /api/chat") as request:
        with observability.TraceSession(settings, grievance_id="G1", private=private) as tracer:
            with tracer.span(name="1 Intake", input_data={"status": "In Review"}) as step_out:
                step_out["status"] = "In Progress"
        with provider.get_tracer("fastapi").start_as_current_span("afterwards") as after:
            assert after.parent.span_id == request.get_span_context().span_id, "the request goes on as before"
    observability.forget_connection()
    intake, pipeline = out.get_finished_spans()
    assert (intake.name, pipeline.name) == ("1 Intake", "takrarsathi_grievance_pipeline")
    assert pipeline.parent is None and intake.parent.span_id == pipeline.context.span_id
    assert [span.attributes.get("langfuse.trace.public") for span in (intake, pipeline)] == [None if private else True] * 2
