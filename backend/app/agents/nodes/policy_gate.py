"""LangGraph Node 3: Deterministic Policy Gate (reads Category Master dynamically)."""

from __future__ import annotations

from typing import Any

from app.agents.state import GrievanceAgentState
from app.config import Settings
from app.services.geo_service import resolve_location_with_privacy
from app.services.observability import TraceSession


def evaluate_policy_gate(
    *,
    category_row: dict[str, Any],
    confidence_score: float,
    confidence_threshold: float,
    duplicate_cluster_size: int,
    citizen_anonymous: bool,
    private_review: bool = False,
    immediate_danger: bool = False,
    routing_hold: str | None = None,
    approved_answer: str | None = None,
) -> dict[str, Any]:
    """Deterministic policy enforcement — never delegates safety gates to an LLM."""
    sensitive = bool(category_row["sensitive"])
    cat_identity_hiding = bool(category_row["identity_hiding"])
    auto_allowed = bool(category_row["auto_resolution_allowed"])
    hidden = bool(sensitive or cat_identity_hiding or citizen_anonymous or private_review or immediate_danger)
    priority = str(category_row["default_priority"])
    if immediate_danger:
        priority = "CRITICAL"
    elif sensitive and priority not in {"HIGH", "CRITICAL"}:
        priority = "HIGH"

    if hidden or not auto_allowed or priority == "CRITICAL" or routing_hold:
        return {
            "sensitive": sensitive,
            "identity_hiding": hidden,
            "auto_resolution_allowed": False,
            "human_review_required": True,
            "ai_auto_closed": False,
            "status": "In Review",
            "priority": priority,
            "resolution_actor": "NOT_RESOLVED",
            "resolution_text": None,
            "policy_gate_reason": f"MANDATORY_HUMAN_REVIEW ({category_row['category_id']}): "
                                  f"{routing_hold or 'protected or restricted by policy'}",
        }

    if not confidence_threshold <= confidence_score <= 1.0:
        return {
            "sensitive": False,
            "identity_hiding": hidden,
            "auto_resolution_allowed": False,
            "human_review_required": True,
            "ai_auto_closed": False,
            "status": "In Review",
            "priority": priority,
            "resolution_actor": "NOT_RESOLVED",
            "resolution_text": None,
            "policy_gate_reason": (
                f"LOW_CONFIDENCE_HOLD: Model confidence {confidence_score:.2f} is below "
                f"threshold {confidence_threshold:.2f}; routed for human verification."
            ),
        }

    if duplicate_cluster_size > 1:
        return {
            "sensitive": False,
            "identity_hiding": hidden,
            "auto_resolution_allowed": False,
            "human_review_required": True,
            "ai_auto_closed": False,
            "status": "In Review",
            "priority": priority,
            "resolution_actor": "NOT_RESOLVED",
            "resolution_text": None,
            "policy_gate_reason": (
                f"DUPLICATE_CLUSTER_ALERT: Linked to {duplicate_cluster_size - 1} active "
                "similar report(s); all individual IDs preserved for human confirmation."
            ),
        }

    answered = bool(approved_answer)
    return {
        "sensitive": False, "identity_hiding": False,
        "auto_resolution_allowed": answered,
        "human_review_required": False,
        "ai_auto_closed": answered,
        "status": "Auto-Resolved" if answered else "Submitted",
        "priority": priority,
        "resolution_actor": "AI_SYSTEM" if answered else "NOT_RESOLVED",
        "resolution_text": approved_answer,
        "policy_gate_reason": ("DIRECTORY_ANSWER_ACKNOWLEDGED" if answered else
                               "WORK_ASSIGNED_OPEN: Department action still required."),
    }


def make_policy_gate_node(settings: Settings, tracer: TraceSession):
    """Build LangGraph Node 3 enforcing Category Master safety flags and privacy coarsening."""

    def policy_gate_node(state: GrievanceAgentState) -> dict[str, Any]:
        cat = state["category_row"]
        with tracer.span(
            name="node_3_deterministic_policy_gate",
            as_type="guardrail",
            input_data={
                "grievance_id": state["grievance_id"],
                "category_id": cat["category_id"],
                "category_sensitive": cat["sensitive"],
                "category_identity_hiding": cat["identity_hiding"],
                "auto_resolution_allowed": cat["auto_resolution_allowed"],
                "confidence_score": state.get("confidence_score", 0.0),
                "duplicate_cluster_size": state.get("duplicate_cluster_size", 1),
            },
        ) as span_out:
            decision = evaluate_policy_gate(
                category_row=cat,
                confidence_score=float(state.get("confidence_score", 0.0)),
                confidence_threshold=settings.auto_resolve_confidence_threshold,
                duplicate_cluster_size=int(state.get("duplicate_cluster_size", 1)),
                citizen_anonymous=bool(state.get("anonymous", False)),
                private_review=bool(state.get("private_review")),
                immediate_danger=bool(state.get("immediate_danger")),
                routing_hold=state.get("routing_hold"),
                approved_answer=state.get("approved_answer"),
            )

            geo = resolve_location_with_privacy(
                taluka=state.get("broad_location_taluka"),
                locality=state.get("broad_location_locality"),
                geo_lat=state.get("geo_lat"),
                geo_lng=state.get("geo_lng"),
                hide_identity=decision["identity_hiding"],
            )

            out = {
                **decision,
                "assigned_officer": cat["default_assignee"],
                "broad_location_taluka": geo.taluka,
                "broad_location_locality": geo.locality,
                "geo_lat": geo.geo_lat,
                "geo_lng": geo.geo_lng,
                "location_precision": geo.location_precision,
            }
            span_out.update(
                {
                    "human_review_required": out["human_review_required"],
                    "ai_auto_closed": out["ai_auto_closed"],
                    "status": out["status"],
                    "location_precision": out["location_precision"],
                    "policy_gate_reason": out["policy_gate_reason"],
                }
            )
            return out

    return policy_gate_node
