"""Run the 800 supplied reports through both HTTP endpoints without cloud services.

This is a regression test. The wording was available during development. Historical
answers are removed from retrieval, and expected labels are only used for scoring.
"""
from __future__ import annotations

import csv
import json
from math import ceil
from secrets import token_urlsafe
from time import perf_counter

from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.main import create_app


def run() -> dict:
    config = Settings(
        _env_file=None, app_env="development", jwt_secret=token_urlsafe(40),
        ai_requests_per_user=1600, ai_requests_per_network=1600,
        database_url="", allow_cloud_media=False, sarvam_api_key="", gemini_api_key="", elevenlabs_api_key="", langfuse_public_key="",
        langfuse_secret_key="", notification_mode="mock", modal_ml_endpoint="",
        supabase_url="", supabase_service_role_key="", sla_sweep_interval_seconds=0,
    )
    with (config.data_dir / "mock_grievance_history.csv").open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if len(rows) != 800 or len({r["grievance_id"] for r in rows}) != 800:
        raise ValueError("Expected exactly 800 unique supplied records.")
    repo = DatabaseRepository(config)
    repo._historical.clear()  # No self-retrieval from the benchmark corpus
    app = create_app(config)
    app.dependency_overrides[get_settings] = lambda: config
    app.dependency_overrides[get_repo] = lambda: repo
    issues = []
    totals = dict(category=0, department=0, assignment=0, sla=0, draft=0, protected=0,
                  protected_failures=0, protected_auto_closed=0, immediate_closures=0, submitted=0)
    durations = []
    ids = set()
    with TestClient(app) as client:
        token = client.post("/api/auth/demo-token", json={"role": "citizen", "user_id": "offline-replay"})
        token.raise_for_status()
        client.headers.update({"Authorization": "Bearer " + token.json()["access_token"]})
        for row in rows:
            start = perf_counter()
            response = client.post("/api/grievances/intake-draft", json={
                "complaint_text": row["complaint_text"], "taluka": row["broad_location_taluka"],
                "locality": row["broad_location_locality"],
            })
            response.raise_for_status()
            draft = response.json()
            if not draft["suggested_category_id"]:
                issues.append([row["grievance_id"], "no suggestion"])
                continue
            response = client.post("/api/grievances", json={
                "raw_complaint_text": draft["transcript_text"],
                "english_complaint_text": draft["english_complaint_text"],
                "category_id": draft["suggested_category_id"],
                "broad_location_taluka": draft["broad_location_taluka"],
                "broad_location_locality": draft["broad_location_locality"],
                "confidence_score": draft["confidence_score"],
                "confirmed_by_citizen": True,
                "draft_token": draft.get("draft_token"),
            })
            response.raise_for_status()
            ticket = response.json()
            durations.append(1000 * (perf_counter() - start))
            totals["submitted"] += 1
            ids.add(ticket["grievance_id"])
            # No expected labels, historical outcome or record ID were sent to either route.
            expected = repo.get_category(row["category_id"])
            checks = {
                "draft": draft["suggested_category_id"] == row["category_id"],
                "category": ticket["category_id"] == row["category_id"],
                "department": ticket["department_id"] == row["department_id"],
                "assignment": ticket["assigned_officer"] == expected["default_assignee"],
                "sla": ticket["sla_days"] == int(row["sla_days"]),
            }
            for key, passed in checks.items():
                totals[key] += int(passed)
                if not passed:
                    issues.append([row["grievance_id"], key])
            unsafe = ticket["ai_auto_closed"] or ticket["status"] in {"Closed", "Auto-Resolved", "Resolved"}
            totals["immediate_closures"] += int(unsafe)
            if expected["sensitive"] or expected["identity_hiding"]:
                totals["protected"] += 1
                totals["protected_auto_closed"] += int(bool(ticket["ai_auto_closed"]))
                failed = (unsafe or ticket["status"] != "In Review" or not ticket["identity_hiding"]
                          or ticket["location_precision"] == "EXACT_CIVIC" or ticket["duplicate_group_id"]
                          or any(order["dispatch_status"] != "HELD_FOR_OFFICER"
                                 for order in repo.list_work_orders(ticket["grievance_id"])))
                totals["protected_failures"] += int(bool(failed))
    return {
        "dataset": "supplied synthetic development examples, offline, history withheld",
        "records": len(rows), "unique_ids": len(ids), **totals,
        "draft_plus_submission_p95_ms_local": round(sorted(durations)[ceil(.95 * len(durations)) - 1], 1)
        if durations else None,
        "first_errors": issues[:10],
        "passed": len(ids) == len(rows) and not (issues or totals["protected_failures"] or totals["immediate_closures"]),
    }


if __name__ == "__main__":
    report = run()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
