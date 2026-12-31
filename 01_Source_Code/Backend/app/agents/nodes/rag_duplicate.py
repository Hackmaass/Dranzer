"""LangGraph Node 2: Cross-modal RAG case memory & non-destructive duplicate clustering."""

from __future__ import annotations

from typing import Any

from app.agents.state import GrievanceAgentState
from app.config import Settings
from app.db import DatabaseRepository
from app.extensions.security import clean_old_cases
from app.services import ai_log
from app.services.embedding_service import EmbeddingService
from app.services.incident_service import same_incident
from app.services.observability import TraceSession

_CASE_KEYS = (
    "category_id", "raw_complaint_text", "english_complaint_text", "broad_location_taluka",
    "broad_location_locality", "geo_lat", "geo_lng",
)


def make_rag_duplicate_node(
    repo: DatabaseRepository,
    settings: Settings,
    embedder: EmbeddingService,
    tracer: TraceSession,
):
    """Build Node 2 querying historical RAG precedents and grouping live duplicates."""

    def rag_duplicate_node(state: GrievanceAgentState) -> dict[str, Any]:
        with tracer.span(
            name="2 RAG",
            as_type="retriever",
            input_data={
                "grievance_id": state["grievance_id"],
                "taluka": state["broad_location_taluka"],
                "category_id": state["category_id"],
            },
        ) as span_out:
            # A private case is never compared with, or linked to, other people's cases,
            # and its words are not sent to the embedding model.
            cat = state["category_row"]
            private = bool(cat["sensitive"] or cat["identity_hiding"] or state.get("safety_hold_reason"))
            embedding = None
            hist_matches: list[dict[str, Any]] = []
            if not private:
                embedding = state.get("embedding")
                if embedding is None:
                    embedding = embedder.embed_complaint(
                        english_text=state["english_complaint_text"],
                        audio_base64=state.get("audio_base64"),
                        audio_mime_type=state.get("audio_mime_type"),
                        task_type="RETRIEVAL_QUERY",
                    )
                embedding = embedding or None  # Without them the search goes by words and place.
                hist_matches = repo.match_historical_grievances(
                    embedding,
                    query_text=state["english_complaint_text"],
                    top_k=5,
                )
            retrieved_refs = [
                {
                    "grievance_id": m["grievance_id"],
                    "category_id": m["category_id"],
                    "taluka": m["broad_location_taluka"],
                    "status": m["status"],
                    "resolution_actor": m["resolution_actor"],
                    "similarity": round(float(m.get("similarity", 0.0)), 4),
                }
                for m in hist_matches
            ]

            live_matches = (
                []
                if private or state.get("official_answer")  # A question is not an incident.
                else repo.match_live_grievances(
                    embedding,
                    taluka=state["broad_location_taluka"],
                    window_days=settings.duplicate_time_window_days,
                    query_text=state["english_complaint_text"],
                    category_id=state["category_id"],
                )
            )

            this_case = {
                **{key: state.get(key) for key in _CASE_KEYS},
                "department_id": state["department_row"]["department_id"],
                "location_precision": "TALUKA_CENTROID" if state.get("anonymous") else "EXACT_CIVIC",
            }
            strong_dups = [
                m
                for m in live_matches
                if m["grievance_id"] != state["grievance_id"]
                and same_incident(this_case, m, threshold=settings.duplicate_similarity_threshold)
            ]

            duplicate_group_id: str | None = None
            candidate_ids = [m["grievance_id"] for m in strong_dups]
            cluster_size = 1 + len(strong_dups)

            if strong_dups:
                # A group an officer marked as separate problems is not reused.
                dismissed = {
                    str(g["group_id"]) for g in repo.list_duplicate_groups() if g["status"] == "DISMISSED"
                }
                existing_group = next(
                    (
                        m["duplicate_group_id"]
                        for m in strong_dups
                        if m.get("duplicate_group_id") and str(m["duplicate_group_id"]) not in dismissed
                    ),
                    None,
                )
                if existing_group:
                    duplicate_group_id = str(existing_group)
                else:
                    duplicate_group_id = repo.create_duplicate_group(
                        title=(
                            f"Cluster: {state['category_row']['subcategory']} "
                            f"({state['broad_location_locality']}, {state['broad_location_taluka']})"
                        ),
                        category_id=state["category_id"],
                        taluka=state["broad_location_taluka"],
                        locality=state["broad_location_locality"],
                    )
                    # Link prior matched tickets to the suggested group without modifying their own IDs
                    for prior in strong_dups:
                        repo.update_grievance(
                            prior["grievance_id"],
                            {"duplicate_group_id": duplicate_group_id},
                        )

            model = settings.gemini_embedding_model if embedding and settings.has_gemini else "word and place comparison"
            found = [ai_log.similar_cases(retrieved_refs, model=model, private=private)]
            if strong_dups:
                found.append(ai_log.duplicate_suggested(strong_dups, model=model))

            out = {
                "ai_steps": [*(state.get("ai_steps") or []), *found],
                "embedding": embedding,
                "retrieved_cases": clean_old_cases(repo, state["grievance_id"], hist_matches),
                "retrieved_case_ids": retrieved_refs,
                "duplicate_group_id": duplicate_group_id,
                "duplicate_cluster_size": cluster_size,
                "duplicate_candidate_ids": candidate_ids,
            }
            span_out.update(
                {
                    "retrieved_case_ids": [r["grievance_id"] for r in retrieved_refs],
                    "duplicate_group_id": duplicate_group_id,
                    "duplicate_cluster_size": cluster_size,
                    "duplicate_candidate_ids": candidate_ids,
                    "says": ai_log.talk(found, to="Policy Agent, please decide."),
                }
            )
            return out

    return rag_duplicate_node
