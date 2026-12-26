"""Command Centre conversational query service grounded in live DB & official datasets."""

from __future__ import annotations

from collections import Counter
import json
import re
from typing import Any

from google.genai import types

from app.config import Settings
from app.db import DatabaseRepository
from app.security import scrub_pii
from app.services.district import DISTRICT
from app.services.ai_client import GeminiClient

_VALID_TABS = {
    "overview",
    "assistant",
    "outreach",
    "queue",
    "teams",
    "duplicates",
    "sla",
    "map",
    "history",
    "audit",
    "guide",
}


_FINISHED = {"Closed", "Resolved", "Auto-Resolved"}
_WORST_FIRST = ("BREACHED", "ESCALATED", "AT_RISK")


def _urgent(live: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The cases an officer must look at, the most pressing first. Decided here, never by the model."""
    waiting = [
        g
        for g in live
        if g["status"] in {"In Review", "Disputed", "Escalated", "Submitted"}
        or (g["sla_alert_status"] in _WORST_FIRST and g["status"] not in _FINISHED)
    ]
    levels = ("CRITICAL", "HIGH", "MEDIUM", "LOW")
    return sorted(
        waiting,
        key=lambda g: (
            _WORST_FIRST.index(g["sla_alert_status"]) if g["sla_alert_status"] in _WORST_FIRST else 3,
            g["status"] not in {"Disputed", "Escalated"},
            levels.index(g["priority"]) if g["priority"] in levels else 4,
        ),
    )


def _register_facts(live: list[dict[str, Any]], urgent: list[dict[str, Any]]) -> str:
    """Counted from the records and shown with every AI answer, so a wrong answer cannot hide a case."""
    if not urgent:
        return f"From the register: {len(live)} cases, none waiting for an officer."
    ids = ", ".join(g["grievance_id"] for g in urgent[:5])
    return f"From the register: {len(live)} cases, {len(urgent)} waiting for an officer. Most urgent: {ids}."


def _deterministic_answer(
    *,
    question: str,
    live: list[dict[str, Any]],
    categories: list[dict[str, Any]],
    departments: list[dict[str, Any]],
    duplicates: list[dict[str, Any]],
    sla_stats: dict[str, dict[str, Any]],
    analytics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    q = question.lower()
    cat_map = {c["category_id"]: c for c in categories}
    dept_map = {d["department_id"]: d for d in departments}

    urgent = _urgent(live)
    sensitive = [g for g in live if g.get("sensitive") or g.get("identity_hiding")]
    disputed = [g for g in live if g["status"] == "Disputed"]

    if any(w in q for w in ("area", "taluka", "focus", "attention", "hotspot", "most queries", "where")):
        top_talukas = (analytics or {}).get("talukas", [])[:4]
        top_depts = (analytics or {}).get("departments", [])[:3]
        area_str = "; ".join(
            f"{t['taluka']} ({t['combined_queries']} total: {t['live_total']} active, top issue {t['top_issue']})"
            for t in top_talukas
        )
        dept_str = "; ".join(
            f"{d['department_name']} ({d['focus_reason']})"
            for d in top_depts
        )
        return {
            "answer": (
                f"Highest-load talukas: {area_str or 'No taluka data'}. "
                f"Departments needing immediate attention: {dept_str or 'All steady'}."
            ),
            "referenced_grievance_ids": [g["grievance_id"] for g in urgent[:4]],
            "suggested_tab": "overview",
            "mode": "deterministic",
        }

    if any(w in q for w in ("auto", "autoclosed", "auto-closed", "auto closed", "closed by agent", "agent closed")):
        brief = (analytics or {}).get("auto_closed_brief", {})
        live_auto = brief.get("live_cases", [])
        if live_auto:
            lines = "; ".join(
                f"{c['grievance_id']} ({c['subcategory']} in {c['taluka']} — {c['policy_gate_reason']})"
                for c in live_auto[:5]
            )
            msg = (
                f"{len(live_auto)} active case(s) were automatically routed/auto-closed by AI_SYSTEM: {lines}. "
                f"Across the 800-record dataset, {brief.get('historical_count', 93)} routine non-sensitive cases were auto-resolved. "
                + str(brief.get("guardrails_summary", ""))
            )
        else:
            msg = (
                f"0 active cases are currently auto-closed in the live queue, and {brief.get('historical_count', 93)} routine "
                f"cases were auto-closed across the 800 historical records. "
                + str(brief.get("guardrails_summary", ""))
            )
        return {
            "answer": msg,
            "referenced_grievance_ids": [c["grievance_id"] for c in live_auto[:5]],
            "suggested_tab": "overview",
            "mode": "deterministic",
        }

    if any(w in q for w in ("team", "who", "officer", "assign", "allocate", "department", "workload")):
        counts = Counter(g["department_id"] for g in live if g["status"] not in {"Closed", "Resolved", "Auto-Resolved"})
        top_depts = [
            f"{dept_map[did]['department_name']} ({did}: {cnt} open)"
            for did, cnt in counts.most_common(5)
            if did in dept_map
        ]
        summary = (
            f"All {len(departments)} district departments are mapped in Officers & Teams. "
            + (
                f"Active open workloads: {', '.join(top_depts)}."
                if top_depts
                else "No departments currently have pending open backlog."
            )
        )
        return {
            "answer": summary,
            "referenced_grievance_ids": [g["grievance_id"] for g in urgent[:4]],
            "suggested_tab": "teams",
            "mode": "deterministic",
        }

    if any(w in q for w in ("delay", "sla", "breach", "deadline", "late", "history", "800")):
        ranked = sorted(
            sla_stats.items(),
            key=lambda item: item[1].get("breach_rate", 0.0),
            reverse=True,
        )[:4]
        parts = [
            f"{cat_map[cid]['subcategory']} ({cid}: {int(st['breach_rate'] * 100)}% late across {st['resolved_cases']} resolved)"
            for cid, st in ranked
            if cid in cat_map
        ]
        at_risk = [g for g in live if g["sla_alert_status"] != "NONE"]
        return {
            "answer": (
                f"Across the 800 seeded historical records, the highest delay rates appear in: {'; '.join(parts)}. "
                f"Currently {len(at_risk)} live ticket(s) carry active SLA alerts."
            ),
            "referenced_grievance_ids": [g["grievance_id"] for g in at_risk[:4]],
            "suggested_tab": "sla",
            "mode": "deterministic",
        }

    if any(w in q for w in ("sensitive", "privacy", "identity", "hidden", "women", "child", "mask")):
        return {
            "answer": (
                f"{len(sensitive)} live case(s) have sensitivity or identity protection active. "
                "Personal details stay inside the RLS-locked citizen_vault, EXIF GPS is removed from photos, "
                "map pins coarsen to taluka centers, and auto-closure is disabled by Category Master rules."
            ),
            "referenced_grievance_ids": [g["grievance_id"] for g in sensitive[:5]],
            "suggested_tab": "queue",
            "mode": "deterministic",
        }

    if any(w in q for w in ("duplicate", "cluster", "merge", "repeat")):
        return {
            "answer": (
                f"There are {len(duplicates)} duplicate cluster(s). Each citizen keeps their own unique ticket ID "
                "and receives independent status updates."
            ),
            "referenced_grievance_ids": [
                t["grievance_id"] for d in duplicates[:2] for t in d.get("tickets", [])[:2]
            ],
            "suggested_tab": "duplicates",
            "mode": "deterministic",
        }

    return {
        "answer": (
            f"Live register summary: {len(live)} total tickets ({len(urgent)} needing officer decision, "
            f"{len(sensitive)} identity-protected sensitive cases, {len(disputed)} citizen disputes, and "
            f"{len(duplicates)} duplicate incident clusters) across {len(departments)} departments."
        ),
        "referenced_grievance_ids": [g["grievance_id"] for g in urgent[:4]],
        "suggested_tab": "overview",
        "mode": "deterministic",
    }


def answer_command_query(
    repo: DatabaseRepository,
    settings: Settings,
    *,
    question: str,
    active_grievance_id: str | None = None,
    department_id: str | None = None,
    history: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Answer an officer's natural-language question using live DB & official datasets."""
    clean_q = scrub_pii(question.strip())
    live = repo.list_grievances(department_id=department_id, limit=None)
    categories = repo.get_categories()
    departments = repo.get_departments()
    duplicates = repo.list_duplicate_groups(department_id)
    sla_stats = repo.get_historical_sla_stats()
    analytics = repo.get_command_analytics(department_id)

    if not settings.has_gemini:
        return _deterministic_answer(
            question=clean_q,
            live=live,
            categories=categories,
            departments=departments,
            duplicates=duplicates,
            sla_stats=sla_stats,
            analytics=analytics,
        )

    cat_map = {c["category_id"]: c for c in categories}
    dept_map = {d["department_id"]: d for d in departments}

    urgent = _urgent(live)
    urgent_ids = {g["grievance_id"] for g in urgent}
    shown = [*urgent, *(g for g in live if g["grievance_id"] not in urgent_ids)][:60]
    if active_grievance_id and active_grievance_id not in {g["grievance_id"] for g in shown}:
        shown += [g for g in live if g["grievance_id"] == active_grievance_id]

    # Nothing here is written by a citizen: no summary, place name, dispute reason or group title.
    # A complaint could otherwise tell the assistant what to say.
    compact_live = [
        {
            "grievance_id": g["grievance_id"],
            "alias": g.get("anonymized_alias") or "ANON",
            "category": f"{g['category_id']} ({cat_map.get(g['category_id'], {}).get('subcategory', '')})",
            "department": f"{g['department_id']} ({dept_map.get(g['department_id'], {}).get('department_name', '')})",
            "assigned_officer": g["assigned_officer"],
            "taluka": g["broad_location_taluka"],
            "location_precision": g["location_precision"],
            "priority": g["priority"],
            "status": g["status"],
            "sensitive": g["sensitive"],
            "identity_hiding": g["identity_hiding"],
            "sla_days": g["sla_days"],
            "sla_alert_status": g["sla_alert_status"],
            "sla_risk": g["sla_risk_score"],
            "times_disputed": g.get("dispute_count") or 0,
            "policy_gate_reason": g["policy_gate_reason"],
        }
        for g in shown
    ]

    active_detail: dict[str, Any] | None = None
    if active_grievance_id:
        target = repo.get_grievance(active_grievance_id)
        if target:
            refs = [
                r["grievance_id"] if isinstance(r, dict) else str(r)
                for r in (target.get("retrieved_case_ids") or [])
            ]
            active_detail = {
                "ticket": next((x for x in compact_live if x["grievance_id"] == active_grievance_id), None),
                "historical_precedents": repo.get_historical_grievances_by_ids(refs),
                "work_orders": [
                    {"department_id": w["department_id"], "status": w["dispatch_status"], "created_at": w["created_at"]}
                    for w in repo.list_work_orders(grievance_id=active_grievance_id)
                ],
                "notifications_count": len(repo.list_notifications(grievance_id=active_grievance_id)),
                "audit_logs": [
                    {
                        "actor": a["actor"],
                        "who": None if a["actor"] == "CITIZEN" else a["agent_or_user_name"],
                        "action": a["action"],
                        # What a citizen or officer wrote may quote the citizen.
                        "summary": a["decision_summary"] if a["actor"] == "AI_SYSTEM" else None,
                    }
                    for a in repo.list_audit_logs(grievance_id=active_grievance_id, limit=15)
                ],
            }

    # Include matching historical rows if user mentions specific words or talukas
    words = [w for w in re.findall(r"[a-zA-Z]{4,}", clean_q) if w.lower() not in {"what", "which", "show", "about", "cases", "ticket", "grievance", "happened", "status", "department"}][:3]
    hist_hits = repo.list_historical_grievances(q=words[0], limit=8, department_id=department_id) if words else []

    top_sla = sorted(
        (
            {
                "category_id": cid,
                "subcategory": cat_map.get(cid, {}).get("subcategory", cid),
                **st,
            }
            for cid, st in sla_stats.items()
        ),
        key=lambda x: x["breach_rate"],
        reverse=True,
    )[:10]

    auto_brief = analytics.get("auto_closed_brief") or {}
    context_blob = {
        "counts": {
            "live_total": len(live),
            "duplicate_clusters": len(duplicates),
            "waiting_for_an_officer": len(urgent),
            "by_status": Counter(g["status"] for g in live),
            "historical_corpus_size": 800,
        },
        "live_grievances_most_urgent_first": compact_live,
        "active_focused_ticket": active_detail,
        "duplicate_clusters": [
            {
                "group_id": d["group_id"],
                "status": d["status"],
                "taluka": d["broad_location_taluka"],
                "ticket_ids": [t["grievance_id"] for t in d.get("tickets", [])],
            }
            for d in duplicates[:10]
        ],
        "categories_master": [
            {
                "category_id": c["category_id"],
                "subcategory": c["subcategory"],
                "dept_id": c["responsible_department_id"],
                "dept_name": c["responsible_department"],
                "default_assignee": c["default_assignee"],
                "sla_days": c["sla_days"],
                "sensitive": c["sensitive"],
                "identity_hiding": c["identity_hiding"],
                "auto_ok": c["auto_resolution_allowed"],
            }
            for c in categories
        ],
        "departments": [
            {
                "department_id": d["department_id"],
                "department_name": d["department_name"],
                "service_scope": d["service_scope"],
                "mock_webhook_id": d["mock_webhook_id"],
            }
            for d in departments
        ],
        "top_historical_delay_categories": top_sla,
        "department_focus_ranking": analytics.get("departments", [])[:8],
        "taluka_area_focus_ranking": [
            {key: value for key, value in t.items() if key != "top_localities"} for t in analytics.get("talukas", [])[:8]
        ],
        "focus_highlights": analytics.get("focus_highlights"),
        "auto_closed_brief": {
            **auto_brief,
            "live_cases": [
                {key: c[key] for key in ("grievance_id", "category_id", "taluka", "status", "policy_gate_reason")}
                for c in auto_brief.get("live_cases", [])[:20]
            ],
        },
        "keyword_matched_historical_cases": [
            {
                "grievance_id": h["grievance_id"],
                "category": h["subcategory"],
                "taluka": h["broad_location_taluka"],
                "status": h["status"],
                "resolution_text": h.get("resolution_text"),
                "citizen_feedback": h.get("citizen_feedback"),
            }
            for h in hist_hits
        ],
    }

    clean_history = [
        {"role": t.get("role", "user"), "content": scrub_pii(str(t.get("content", "")))[:600]}
        for t in (history or [])[-8:]
        if t.get("content")
    ]

    prompt = f"""
You are the Operations Briefing Assistant inside the Nivaran District Grievance Command Centre ({DISTRICT.english_name} district).
Answer the supervising officer's question clearly and directly using ONLY the verified database/dataset facts below.

Style rules (IMPORTANT):
- Write in plain, natural, human administrative prose — concise, direct, zero exclamation marks, zero robotic phrases like "Certainly!" or "As an AI...".
- Mention specific ticket IDs (GRV-...), category names + codes, department names + officer roles, and talukas where relevant.
- Never invent records or expose personal complainant names/phone numbers.
- If a rule explains why something stayed in review (e.g. sensitive C017, confidence < 0.85, duplicate cluster), state it clearly.

Return strict JSON:
{{
  "answer": "clear plain-text answer (2-5 sentences or tight bullet points)",
  "referenced_grievance_ids": ["list of exact GRV-... IDs mentioned or directly relevant, max 6"],
  "suggested_tab": "one of overview|assistant|outreach|queue|teams|duplicates|sla|map|history|audit|guide or null"
}}

Recent Conversation Turns:
{json.dumps(clean_history, ensure_ascii=False)}

Officer Question: {clean_q}

Live & Dataset Context:
{json.dumps(context_blob, default=str)}
"""

    try:
        client = GeminiClient(settings)
        resp = client.models.generate_content(
            model=settings.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.15,
            ),
        )
        parsed = json.loads(resp.text)
        live_ids = {g["grievance_id"] for g in live}
        named = parsed.get("referenced_grievance_ids")
        refs = [gid for gid in named if isinstance(gid, str) and gid in live_ids] if isinstance(named, list) else []
        refs = (refs or [g["grievance_id"] for g in urgent])[:6]
        tab = parsed.get("suggested_tab")
        if not isinstance(tab, str) or tab not in _VALID_TABS:
            tab = None
        words = parsed.get("answer")
        words = scrub_pii(words).strip() if isinstance(words, str) else ""
        return {
            "answer": "\n\n".join(part for part in (words, _register_facts(live, urgent)) if part),
            "referenced_grievance_ids": refs,
            "suggested_tab": tab,
            "mode": "gemini",
        }
    except Exception:
        return _deterministic_answer(
            question=clean_q,
            live=live,
            categories=categories,
            departments=departments,
            duplicates=duplicates,
            sla_stats=sla_stats,
            analytics=analytics,
        )
