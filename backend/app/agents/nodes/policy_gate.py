"""LangGraph Node 3: Deterministic Policy Gate (reads Category Master dynamically)."""

from __future__ import annotations

import re
from typing import Any

from app.agents.state import GrievanceAgentState
from app.config import Settings
from app.services import ai_log
from app.services.geo_service import resolve_location_with_privacy
from app.services.observability import TraceSession
from app.services.priority_service import explain_priority


RULES_VERSION = "2026-12-27"  # Change this whenever a rule here or in priority_service changes.


def policy_rule(reason: str) -> str:
    """The name of the rule alone; the sentence after it can hint at what the citizen said."""
    return re.split(r"[\s(:]", reason, maxsplit=1)[0]


def evaluate_policy_gate(
    *,
    category_row: dict[str, Any],
    confidence_score: float,
    confidence_threshold: float,
    duplicate_cluster_size: int,
    citizen_anonymous: bool,
    safety_hold_reason: str | None = None,
    official_answer: str | None = None,
    complaint_text: str = "",
    urgent: bool = False,
) -> dict[str, Any]:
    """Deterministic policy enforcement — never delegates safety gates to an LLM."""
    sensitive = bool(category_row["sensitive"])
    cat_identity_hiding = bool(category_row["identity_hiding"])
    auto_allowed = bool(category_row["auto_resolution_allowed"])
    effective_identity_hiding = cat_identity_hiding or citizen_anonymous

    explained = explain_priority(
        category=category_row,
        text=complaint_text,
        linked_reports=duplicate_cluster_size,
        safety_hold=bool(safety_hold_reason),
        urgent=urgent,
    )
    priority = explained["level"]

    if sensitive or cat_identity_hiding or not auto_allowed or safety_hold_reason:
        return {
            "sensitive": sensitive,
            "identity_hiding": effective_identity_hiding,
            "auto_resolution_allowed": auto_allowed,
            "human_review_required": True,
            "ai_auto_closed": False,
            "status": "In Review",
            "priority": priority,
            "priority_explained": explained,
            "resolution_actor": "NOT_RESOLVED",
            "resolution_text": None,
            "policy_gate_reason": (
                f"MANDATORY_HUMAN_REVIEW ({category_row['category_id']}): "
                + " ".join(
                    part
                    for part in (
                        "Sensitive or identity-hiding category; auto-resolution strictly disabled."
                        if sensitive or cat_identity_hiding or not auto_allowed
                        else None,
                        safety_hold_reason,
                    )
                    if part
                )
            ),
        }

    if urgent:
        return {
            "sensitive": False,
            "identity_hiding": effective_identity_hiding,
            "auto_resolution_allowed": auto_allowed,
            "human_review_required": True,
            "ai_auto_closed": False,
            "status": "In Review",
            "priority": priority,
            "priority_explained": explained,
            "resolution_actor": "NOT_RESOLVED",
            "resolution_text": None,
            "policy_gate_reason": (
                f"URGENT_REVIEW ({category_row['category_id']}): Somebody may need help right now; "
                "an officer must look at this first."
            ),
        }

    if official_answer:
        # A question, not a repair. The words came from official records, so model confidence is not used.
        return {
            "sensitive": False,
            "identity_hiding": effective_identity_hiding,
            "auto_resolution_allowed": True,
            "human_review_required": False,
            "ai_auto_closed": True,
            "status": "Auto-Resolved",
            "priority": "LOW",
            "resolution_actor": "AI_SYSTEM",
            "resolution_text": official_answer,
            "policy_gate_reason": (
                f"INFORMATION_ANSWERED ({category_row['category_id']}): Simple question answered from the "
                "department directory; the citizen can accept or dispute it."
            ),
        }

    if confidence_score < confidence_threshold:
        return {
            "sensitive": False,
            "identity_hiding": effective_identity_hiding,
            "auto_resolution_allowed": auto_allowed,
            "human_review_required": True,
            "ai_auto_closed": False,
            "status": "In Review",
            "priority": priority,
            "priority_explained": explained,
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
            "identity_hiding": effective_identity_hiding,
            "auto_resolution_allowed": auto_allowed,
            "human_review_required": True,
            "ai_auto_closed": False,
            "status": "In Review",
            "priority": priority,
            "priority_explained": explained,
            "resolution_actor": "NOT_RESOLVED",
            "resolution_text": None,
            "policy_gate_reason": (
                f"DUPLICATE_CLUSTER_ALERT: Linked to {duplicate_cluster_size - 1} active "
                "similar report(s); all individual IDs preserved for human confirmation."
            ),
        }

    return {
        "sensitive": False,
        "identity_hiding": effective_identity_hiding,
        "auto_resolution_allowed": True,
        "human_review_required": False,
        # The AI routed and dispatched the work; the problem itself is not fixed yet.
        "ai_auto_closed": False,
        "status": "In Progress",
        "priority": priority,
        "priority_explained": explained,
        "resolution_actor": "NOT_RESOLVED",
        "resolution_text": None,
        "policy_gate_reason": (
            f"AUTO_WORKFLOW_APPROVED ({category_row['category_id']}): Non-sensitive category, "
            f"confidence {confidence_score:.2f} >= {confidence_threshold:.2f}, no duplicate conflict."
        ),
    }


def make_policy_gate_node(settings: Settings, tracer: TraceSession):
    """Build LangGraph Node 3 enforcing Category Master safety flags and privacy coarsening."""

    def policy_gate_node(state: GrievanceAgentState) -> dict[str, Any]:
        cat = state["category_row"]
        with tracer.span(
            name="3 Policy",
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
                safety_hold_reason=state.get("safety_hold_reason"),
                official_answer=state.get("official_answer"),
                complaint_text=f"{state['raw_complaint_text']}\n{state['english_complaint_text']}",
                urgent=bool(state.get("urgent")),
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
                    "policy_rule": policy_rule(out["policy_gate_reason"]),
                    "rules_version": RULES_VERSION,
                    "says": ai_log.decided(
                        policy_rule(out["policy_gate_reason"]), state["department_row"], out["priority"]
                    ),
                }
            )
            return out

    return policy_gate_node
