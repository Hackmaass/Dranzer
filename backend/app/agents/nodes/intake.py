"""LangGraph Node 1: Intake normalization, category/department lookup, and PII scrubbing."""

from __future__ import annotations

from typing import Any

from app.agents.state import GrievanceAgentState
from app.db import DatabaseRepository
from app.security import scrub_pii
from app.services.observability import TraceSession
from app.services.routing import RoutingUnavailable, validate_department


def make_intake_node(repo: DatabaseRepository, tracer: TraceSession):
    """Build Node 1 validating confirmed intake payload and scrubbing PII."""

    def intake_node(state: GrievanceAgentState) -> dict[str, Any]:
        with tracer.span(
            name="node_1_intake_and_normalization",
            as_type="chain",
            input_data={
                "grievance_id": state["grievance_id"],
                "category_id": state["category_id"],
                "language": state.get("original_language", "en"),

            },
        ) as span_out:
            raw_clean = scrub_pii(state["raw_complaint_text"])
            eng_clean = scrub_pii(state["english_complaint_text"])

            category_row = repo.get_category(state["category_id"])
            if not category_row:
                raise RoutingUnavailable("Missing category")

            dept_row = repo.get_department(category_row["responsible_department_id"])
            validate_department(category_row, dept_row)

            if state.get("private_review"):
                summary = f"{category_row['subcategory']} — restricted officer review"
            else:
                summary = state.get("ai_summary") or (
                    f"{category_row['subcategory']} reported in "
                    f"{state.get('broad_location_locality', 'Unconfirmed')}, "
                    f"{state.get('broad_location_taluka', 'Unconfirmed')}."
                )

            out = {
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

                }
            )
            return out

    return intake_node
