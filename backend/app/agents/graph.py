"""Compiled LangGraph 5-node state machine for Nivaran grievance triage."""

from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from app.agents.nodes.action_explain import make_action_explain_node
from app.agents.nodes.intake import make_intake_node
from app.agents.nodes.policy_gate import make_policy_gate_node
from app.agents.nodes.rag_duplicate import make_rag_duplicate_node
from app.agents.nodes.sla_watchdog import make_sla_watchdog_node
from app.agents.state import GrievanceAgentState
from app.config import Settings
from app.db import DatabaseRepository
from app.services.embedding_service import EmbeddingService
from app.services.gemini_service import GeminiService
from app.services.observability import TraceSession
from app.services.draft_review import review_route


def run_grievance_pipeline(
    *,
    repo: DatabaseRepository,
    settings: Settings,
    gemini: GeminiService,
    embedder: EmbeddingService,
    initial_state: GrievanceAgentState,
) -> GrievanceAgentState:
    """Compile and execute the 5-node LangGraph workflow inside a Langfuse trace."""
    grievance_id = initial_state["grievance_id"]
    # Admin seed and internal callers must also pass the safety check.
    if "private_review" not in initial_state:
        review = review_route(
            repo, repo.get_categories(), raw=initial_state["raw_complaint_text"],
            english=initial_state["english_complaint_text"], hint=initial_state["category_id"],
            taluka=initial_state.get("broad_location_taluka"), anonymous=bool(initial_state.get("anonymous")),
        )
        initial_state.update(private_review=review.hidden, immediate_danger=review.urgent,
                             routing_hold=review.hold, confidence_score=review.score,
                             category_id=(review.category or {}).get("category_id", ""))
    trace_settings = settings
    if initial_state.get("private_review") or initial_state.get("anonymous"):
        trace_settings = settings.model_copy(update={"langfuse_public_key": "", "langfuse_secret_key": ""})
    with TraceSession(trace_settings, grievance_id=grievance_id) as tracer:
        graph = StateGraph(GrievanceAgentState)
        graph.add_node("intake", make_intake_node(repo, tracer))
        graph.add_node("rag_duplicate", make_rag_duplicate_node(repo, settings, embedder, tracer))
        graph.add_node("policy_gate", make_policy_gate_node(settings, tracer))
        graph.add_node("sla_watchdog", make_sla_watchdog_node(repo, tracer))
        graph.add_node("action_explain", make_action_explain_node(repo, settings, gemini, tracer))

        graph.add_edge(START, "intake")
        graph.add_edge("intake", "rag_duplicate")
        graph.add_edge("rag_duplicate", "policy_gate")
        graph.add_edge("policy_gate", "sla_watchdog")
        graph.add_edge("sla_watchdog", "action_explain")
        graph.add_edge("action_explain", END)

        compiled = graph.compile()
        result: dict[str, Any] = compiled.invoke(initial_state)
        return result  # type: ignore[return-value]
