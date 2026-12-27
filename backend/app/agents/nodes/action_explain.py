"""LangGraph Node 5: officer explanation, work-order dispatch and the AI_SYSTEM audit log."""

from __future__ import annotations

from typing import Any

from app.agents.nodes.policy_gate import RULES_VERSION, policy_rule
from app.agents.state import GrievanceAgentState
from app.config import Settings
from app.db import DatabaseRepository
from app.services import ai_log, case_brief
from app.services.ai_client import start
from app.services.audit_service import record_audit_events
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
    """The AI's texts for a case that is saved already. If it fails, the fixed texts stay."""
    kind = state["category_row"]
    if kind["sensitive"] or kind["identity_hiding"] or state.get("safety_hold_reason") or not settings.has_gemini:
        return
    gid = state["grievance_id"]
    if not state.get("embedding"):  # They did not come in time. With them, later cases find this one.
        numbers = EmbeddingService(settings).embed_complaint(english_text=state["english_complaint_text"])
        if numbers:
            repo.update_grievance(gid, {"embedding": numbers})
    gemini = GeminiService(settings)
    asking = start(
        lambda: gemini.brief_case(
            english_text=state["english_complaint_text"],
            department=state["department_row"],
            taluka=state["broad_location_taluka"],
            locality=state["broad_location_locality"],
            retrieved_cases=state.get("retrieved_cases", []),
        )
    )
    fixed, text = state["ai_explanation"], explain(gemini, state)
    lines = case_brief.read_lines(asking.result())
    changes: dict[str, Any] = {} if text == fixed else {"ai_explanation": text}
    if lines:
        notes = state["case_notes"]
        brief = case_brief.with_ai(notes["brief"], lines, settings.gemini_model)
        changes.update(ai_summary=brief["what"], case_notes={**notes, "brief": brief})
    if not changes:
        return
    with repo.transaction():
        # Not over a text that an officer or another run changed in the meantime.
        if repo.update_grievance(gid, changes, only_if={"ai_explanation": fixed}):
            record_audit_events(repo, gid, [ai_log.explanation_written(
                settings.gemini_model, float(state.get("confidence_score", 0.0)), policy_rule(state["policy_gate_reason"]),
                [c["grievance_id"] for c in state.get("retrieved_case_ids", [])],
            )])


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
            fixed_text = explain(gemini, state, by_ai=False)
            full_explanation = fixed_text if state.get("explain_later") else explain(gemini, state)
            case_notes = {**(state.get("case_notes") or {}), "brief": case_brief.by_rules(state, cat)}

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
                        "case_notes": case_notes,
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

                messages = dispatch_citizen_notification(
                    repo,
                    settings,
                    grievance_id=state["grievance_id"],
                    status=state["status"],
                    identity_hiding=bool(state["identity_hiding"]),
                    department_name=dept["department_name"],
                    phone=None if state.get("anonymous") else state.get("citizen_phone"),
                    email=None if state.get("anonymous") else state.get("citizen_email"),
                )

                rule = policy_rule(state["policy_gate_reason"])
                decision = ai_log.line(
                    ai_log.POLICY,
                    "TRIAGE_AND_ROUTE",
                    ai_log.decided(rule, dept, state["priority"]),
                    model=f"{ai_log.RULES} {RULES_VERSION}",
                    sure=float(state.get("confidence_score", 0.85)),
                    rule=state["policy_gate_reason"],
                    department_id=dept["department_id"],
                    status=state["status"],
                    ai_auto_closed=bool(state["ai_auto_closed"]),
                    work_order_id=work_order_id,
                    mock_webhook_id=dept["mock_webhook_id"],
                    retrieved_cases=[c["grievance_id"] for c in state.get("retrieved_case_ids", [])],
                    duplicate_group_id=state.get("duplicate_group_id"),
                    priority=state.get("priority_explained"),
                )
                *before, deadline = state["ai_steps"]
                done = [*([ai_log.work_order(work_order, dept)] if work_order else []), ai_log.citizen_told(messages)]
                written = [] if full_explanation == fixed_text else [ai_log.explanation_written(
                    settings.gemini_model, float(state.get("confidence_score", 0.0)), rule,
                    [c["grievance_id"] for c in state.get("retrieved_case_ids", [])],
                )]
                record_audit_events(repo, state["grievance_id"], [*before, decision, deadline, *done, *written])

            final_summary = {
                "grievance_id": state["grievance_id"],
                "status": state["status"],
                "department_id": dept["department_id"],
                "policy_rule": policy_rule(state["policy_gate_reason"]),
                "sla_alert_status": state["sla_alert_status"],
                "work_order_id": work_order_id,
                "work_order_status": work_order["dispatch_status"] if work_order else "NOT_NEEDED",
                "says": " ".join(step["decision_summary"] for step in done),
            }
            span_out.update(final_summary)
            tracer.finalize_output(final_summary)

            return {
                "ai_explanation": full_explanation,
                "case_notes": case_notes,
                "work_order_id": work_order_id,
                "langfuse_trace_id": tracer.trace_id,
                "langfuse_trace_url": tracer.trace_url,
                "persisted_grievance": persisted,
            }

    return action_explain_node
