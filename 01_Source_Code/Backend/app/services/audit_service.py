"""Tamper-evident SHA-256 hash-chained audit logging service."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timezone
import hashlib
import json
from typing import Any

from app.db import DatabaseRepository

# In front of the code of every line that also covers the model, how sure it was, and the time. Older lines have none.
_FULL = "v2:"


def _later_fields(row: dict[str, Any]) -> dict[str, Any]:
    """The three fields that the first version left out, written so that the database gives the same text back."""
    sure = row["confidence_score"]
    return {
        "model_name": row["model_name"],
        "confidence_score": None if sure is None else float(sure),
        "created_at": row["created_at"].astimezone(timezone.utc).isoformat(),
    }


def compute_entry_hash(
    *,
    prev_hash: str,
    grievance_id: str,
    actor: str,
    agent_or_user_name: str,
    action: str,
    policy_rule_applied: str,
    decision_summary: str,
    metadata: dict[str, Any] | None = None,
    later_fields: dict[str, Any] | None = None,
) -> str:
    """Compute a canonical SHA-256 digest linking each audit entry to the prior entry."""
    canonical = json.dumps(
        {
            "prev_hash": prev_hash,
            "grievance_id": grievance_id,
            "actor": actor,
            "agent_or_user_name": agent_or_user_name,
            "action": action,
            "policy_rule_applied": policy_rule_applied,
            "decision_summary": decision_summary,
            "metadata": metadata or {},
            **(later_fields or {}),
        },
        sort_keys=True,
        default=str,
    )
    return (_FULL if later_fields else "") + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def record_audit_events(repo: DatabaseRepository, grievance_id: str, entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Append hash-chained lines about one case, all together. For the fields see ``record_audit_event``."""
    # Read-last-hash and append must be one step, or two writers fork the chain. A transaction keeps this lock
    # until it is saved.
    # ponytail: process lock is enough for the enforced single worker; use a PostgreSQL advisory lock with more.
    with repo.write_lock:
        prev_hash = repo.get_latest_audit_hash()
        rows = []
        for entry in entries:
            row = {"model_name": None, "confidence_score": None, **entry, "metadata": entry.get("metadata") or {}}
            row.update(grievance_id=grievance_id, prev_hash=prev_hash, created_at=datetime.now(timezone.utc))
            later = _later_fields(row)
            row["entry_hash"] = prev_hash = compute_entry_hash(
                **{key: row[key] for key in row if key not in later}, later_fields=later
            )
            rows.append(row)
        saved = repo.append_audit_log(rows)
    from app.extensions.security import heard_in_log

    heard_in_log(repo, grievance_id, entries)
    return saved


def record_audit_event(
    repo: DatabaseRepository,
    *,
    grievance_id: str,
    actor: str,
    agent_or_user_name: str,
    action: str,
    policy_rule_applied: str,
    decision_summary: str,
    model_name: str | None = None,
    confidence_score: float | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Append a hash-chained audit event under AI_SYSTEM, HUMAN_OFFICER, or CITIZEN."""
    entry = {
        "actor": actor, "agent_or_user_name": agent_or_user_name, "model_name": model_name,
        "confidence_score": confidence_score, "action": action, "policy_rule_applied": policy_rule_applied,
        "decision_summary": decision_summary, "metadata": metadata,
    }
    return record_audit_events(repo, grievance_id, [entry])[0]


def code_for(row: dict[str, Any]) -> str:
    """The code that belongs to what this line says now."""
    return compute_entry_hash(
        prev_hash=row["prev_hash"],
        grievance_id=row["grievance_id"],
        actor=row["actor"],
        agent_or_user_name=row["agent_or_user_name"],
        action=row["action"],
        policy_rule_applied=row["policy_rule_applied"],
        decision_summary=row["decision_summary"],
        metadata=row.get("metadata") or {},
        later_fields=_later_fields(row) if str(row.get("entry_hash")).startswith(_FULL) else None,
    )


def find_break(entries_asc: Iterable[dict[str, Any]]) -> dict[str, Any] | None:
    """The first line that does not fit, and why. None when the whole chain is as it was written."""
    expected_prev = "GENESIS"
    for at, row in enumerate(entries_asc):
        if row.get("prev_hash") != expected_prev:
            return {"at": at, "why": "DOES_NOT_FOLLOW"}  # The line before it was changed or taken out.
        if row.get("entry_hash") != code_for(row):
            return {"at": at, "why": "CHANGED"}
        expected_prev = row["entry_hash"]
    return None


def verify_audit_chain(entries_asc: Iterable[dict[str, Any]]) -> bool:
    """Verify hash-chain continuity across chronological audit entries."""
    return find_break(entries_asc) is None
