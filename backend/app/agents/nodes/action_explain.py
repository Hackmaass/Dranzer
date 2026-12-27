"""LangGraph Node 5: officer explanation, work-order dispatch and the AI_SYSTEM audit log."""

from __future__ import annotations

from typing import Any

from app.agents.nodes.policy_gate import policy_rule
from app.agents.state import GrievanceAgentState
from app.config import Settings
from app.db import DatabaseRepository
from app.services.audit_service import record_audit_event
from app.services.embedding_service import EmbeddingService
from app.services.gemini_service import GeminiService
from app.services.notification_service import dispatch_citizen_notification
from app.services.observability import TraceSession
from app.services.webhook_service import dispatch_department_work_order


def explain(gemini: GeminiService, state: GrievanceAgentState, *, by_ai: bool = True) -> str:
    """What the officer reads. Without the AI: the same facts in a fixed form."""
    text = gemini.generate_admin_explanation(
        english_text=state["english_complaint_text"],
        category=state["category_row"],
        department=state["department_row"],
        taluka=state["broad_location_taluka"],
        locality=state["broad_location_locality"],
        retrieved_cases=state.get("retrieved_cases", []),
        policy_gate_reason=state["policy_gate_reason"],
        sla_risk_score=float(state["sla_risk_score"]),
        private=not by_ai or bool(state["sensitive"] or state.get("safety_hold_reason")),
    )
    return f"{text}\nSLA Watchdog: {state['sla_rationale']}"


def write_explanation(repo: DatabaseRepository, settings: Settings, state: GrievanceAgentState) -> None:
    """The AI's text for a case that is saved already. If it fails, the fixed text stays."""
    kind = state["category_row"]
    if kind["sensitive"] or kind["identity_hiding"] or state.get("safety_hold_reason") or not settings.has_gemini:
        return
    gid = state["grievance_id"]
    if not state.get("embedding"):  # They did not come in time. With them, later cases find this one.
        numbers = EmbeddingService(settings).embed_complaint(english_text=state["english_complaint_text"])
        if numbers:
            repo.update_grievance(gid, {"embedding": numbers})
    fixed, text = state["ai_explanation"], explain(GeminiService(settings), state)
    if text == fixed:
        return
    with repo.transaction():
        # Not over a text that an officer or another run changed in the meantime.
        if repo.update_grievance(gid, {"ai_explanation": text}, only_if={"ai_explanation": fixed}):
            record_audit_event(
                repo,
                grievance_id=gid,
                actor="AI_SYSTEM",
                agent_or_user_name="Nivaran-Explainer",
                model_name=settings.gemini_model,
                confidence_score=float(state.get("confidence_score", 0.0)),
                action="EXPLANATION_WRITTEN",
                policy_rule_applied=policy_rule(state["policy_gate_reason"]),
                decision_summary="Wrote a short text for the officer from the complaint and similar past cases. A suggestion, not a fact.",
                metadata={"retrieved_cases": [c["grievance_id"] for c in state.get("retrieved_case_ids", [])]},
            )


def make_action_explain_node(
    repo: DatabaseRepository,
    settings: Settings,
    gemini: GeminiService,
    tracer: TraceSession,
):
    """Build Node 5 persisting ticket, executing tools, and logging AI_SYSTEM audit trail."""

    def action_explain_node(state: GrievanceAgentState) -> dict[str, Any]:
        cat = state["category_row"]
        dept = state["department_row"]
        with tracer.span(
            name="5 Action",
            as_type="tool",
            input_data={
                "grievance_id": state["grievance_id"],
                "department_id": dept["department_id"],
                "status": state["status"],
                "sla_alert_status": state["sla_alert_status"],
            },
        ) as span_out:
            full_explanation = explain(gemini, state, by_ai=not state.get("explain_later"))

            # The case, its work order, the message and the audit entry are saved together. Sending comes after.
            with repo.transaction():
                persisted = repo.create_grievance(
                    {
                        "grievance_id": state["grievance_id"],
                        "vault_id": state.get("vault_id"),
                        "duplicate_group_id": state.get("duplicate_group_id"),
                        "original_language": state.get("original_language", "en"),
                        "raw_complaint_text": state["raw_complaint_text"],
                        "english_complaint_text": state["english_complaint_text"],
                        "image_url": state.get("image_url"),
                        "ai_image_assessment": state.get("ai_image_assessment"),
                        "category_id": cat["category_id"],
                        "department_id": dept["department_id"],
                        "assigned_officer": state["assigned_officer"],
                        "broad_location_taluka": state["broad_location_taluka"],
                        "broad_location_locality": state["broad_location_locality"],
                        "geo_lat": state.get("geo_lat"),
                        "geo_lng": state.get("geo_lng"),
                        "location_precision": state["location_precision"],
                        "priority": state["priority"],
                        "status": state["status"],
                        "sensitive": bool(state["sensitive"]),
                        "identity_hiding": bool(state["identity_hiding"]),
                        "auto_resolution_allowed": bool(state["auto_resolution_allowed"]),
                        "ai_summary": state["ai_summary"],
                        "ai_explanation": full_explanation,
                        "sentiment": state.get("sentiment", "Concerned"),
                        "confidence_score": float(state.get("confidence_score", 0.85)),
                        "policy_gate_reason": state["policy_gate_reason"],
                        "retrieved_case_ids": state.get("retrieved_case_ids", []),
                        "sla_days": int(state["sla_days"]),
                        "due_at": state["due_at"],
                        "sla_risk_score": float(state["sla_risk_score"]),
                        "sla_alert_status": state["sla_alert_status"],
                        "langfuse_trace_id": tracer.trace_id,
                        "langfuse_trace_url": tracer.trace_url,
                        "resolution_actor": state["resolution_actor"],
                        "resolution_text": state.get("resolution_text"),
                        "ai_auto_closed": bool(state["ai_auto_closed"]),
                        "embedding": state.get("embedding"),
                        "case_notes": state.get("case_notes") or {},
                    },
                    vault_payload=state.get("vault_payload"),
                    attachment_id=state.get("attachment_id"),
                    submission_key=state.get("submission_key"),
                )
                persisted["anonymized_alias"] = state.get("anonymized_alias")

                # A question that was answered needs no field work.
                work_order = None if state.get("resolution_text") else dispatch_department_work_order(
                    repo,
                    grievance_id=state["grievance_id"],
                    department=dept,
                    category_id=cat["category_id"],
                    priority=state["priority"],
                    taluka=state["broad_location_taluka"],
                    locality=state["broad_location_locality"],
                    policy_gate_reason=state["policy_gate_reason"],
                    sla_alert_status=state["sla_alert_status"],
                    created_by="AI_SYSTEM",
                    hold_for_officer=bool(state["human_review_required"]),
                    settings=settings,
                )
                work_order_id = str(work_order["work_order_id"]) if work_order else None

                dispatch_citizen_notification(
                    repo,
                    settings,
                    grievance_id=state["grievance_id"],
                    status=state["status"],
                    identity_hiding=bool(state["identity_hiding"]),
                    department_name=dept["department_name"],
                    phone=None if state.get("anonymous") else state.get("citizen_phone"),
                    email=None if state.get("anonymous") else state.get("citizen_email"),
                )

                record_audit_event(
                    repo,
                    grievance_id=state["grievance_id"],
                    actor="AI_SYSTEM",
                    agent_or_user_name="Nivaran-PolicyGate-Router",
                    model_name=state.get("sorted_by") or settings.gemini_model,
                    confidence_score=float(state.get("confidence_score", 0.85)),
                    action="TRIAGE_AND_ROUTE",
                    policy_rule_applied=state["policy_gate_reason"],
                    decision_summary=(
                        f"Assigned to {dept['department_name']} ({dept['department_id']}); "
                        f"status={state['status']}; ai_auto_closed={state['ai_auto_closed']}."
                    ),
                    metadata={
                        "work_order_id": work_order_id,
                        "mock_webhook_id": dept["mock_webhook_id"],
                        "retrieved_cases": [c["grievance_id"] for c in state.get("retrieved_case_ids", [])],
                        "duplicate_group_id": state.get("duplicate_group_id"),
                        "priority": state.get("priority_explained"),
                    },
                )

                if state["sla_alert_status"] in {"AT_RISK", "BREACHED", "ESCALATED"}:
                    record_audit_event(
                        repo,
                        grievance_id=state["grievance_id"],
                        actor="AI_SYSTEM",
                        agent_or_user_name="Nivaran-SLA-Watchdog",
                        model_name="deterministic-sla-v1",
                        confidence_score=float(state["sla_risk_score"]),
                        action=f"SLA_{state['sla_alert_status']}_ALERT",
                        policy_rule_applied=f"SLA_DAYS={state['sla_days']}",
                        decision_summary=state["sla_rationale"],
                    )

            final_summary = {
                "grievance_id": state["grievance_id"],
                "status": state["status"],
                "department_id": dept["department_id"],
                "policy_rule": policy_rule(state["policy_gate_reason"]),
                "sla_alert_status": state["sla_alert_status"],
                "work_order_id": work_order_id,
                "work_order_status": work_order["dispatch_status"] if work_order else "NOT_NEEDED",
            }
            span_out.update(final_summary)
            tracer.finalize_output(final_summary)

            return {
                "ai_explanation": full_explanation,
                "work_order_id": work_order_id,
                "langfuse_trace_id": tracer.trace_id,
                "langfuse_trace_url": tracer.trace_url,
                "persisted_grievance": persisted,
            }

    return action_explain_node
