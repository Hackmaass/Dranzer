"""LangGraph Node 1: Intake normalization, category/department lookup, and PII scrubbing."""

from __future__ import annotations

from typing import Any

from app.agents.state import GrievanceAgentState
from app.db import DatabaseRepository
from app.extensions import policy_link
from app.security import scrub_pii
from app.services import ai_log
from app.services.observability import TraceSession


def make_intake_node(repo: DatabaseRepository, tracer: TraceSession):
    """Build Node 1 validating confirmed intake payload and scrubbing PII."""

    def intake_node(state: GrievanceAgentState) -> dict[str, Any]:
        with tracer.span(
            name="1 Intake",
            as_type="chain",
            input_data={
                "grievance_id": state["grievance_id"],
                "category_id": state["category_id"],
                "language": state.get("original_language", "en"),
                "taluka": state.get("broad_location_taluka"),
            },
        ) as span_out:
            raw_clean = scrub_pii(state["raw_complaint_text"])
            eng_clean = scrub_pii(state["english_complaint_text"])

            category_row = repo.get_category(state["category_id"])
            if not category_row:
                raise ValueError(f"Unknown category_id: {state['category_id']}")
            category_row = policy_link.for_place(repo, category_row, state.get("broad_location_taluka"))

            dept_row = repo.get_department(category_row["responsible_department_id"])
            if not dept_row:
                raise ValueError(f"No department in the directory for {category_row['category_id']}")

            summary = state.get("ai_summary") or (
                f"{category_row['subcategory']} reported in "
                f"{state['broad_location_locality']}, "
                f"{state['broad_location_taluka']}."
            )

            steps = state.get("ai_steps") or []
            if not any(step["action"] == "TYPE_SUGGESTED" for step in steps):
                sure = float(state.get("confidence_score", 0.0))
                by = state.get("sorted_by") or ai_log.RULES
                steps = [*steps, ai_log.type_suggested(category_row, model=by, sure=sure, joke=False)]

            out = {
                "ai_steps": steps,
                "raw_complaint_text": raw_clean,
                "english_complaint_text": eng_clean,
                "category_id": category_row["category_id"],
                "category_row": category_row,
                "department_row": dept_row,
                "ai_summary": scrub_pii(summary),
            }
            span_out.update(
                {
                    "category_id": category_row["category_id"],
                    "department_id": dept_row["department_id"],
                    "service": category_row["subcategory"],
                    "sorted_by": state.get("sorted_by"),
                    "confidence_score": state.get("confidence_score"),
                    "says": ai_log.talk(steps, to="Memory Agent, do we know this problem?"),
                }
            )
            return out

    return intake_node
