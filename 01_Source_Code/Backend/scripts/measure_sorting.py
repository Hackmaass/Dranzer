"""Send made-up complaints through the real sorter and count what happens to them.

    .venv/Scripts/python scripts/measure_sorting.py [how many ordinary ones, default 100]

Uses your SARVAM_API_KEY (about Rs 1 for 100) and, when it is set, GEMINI_API_KEY. Everything else is
switched off: the store is in memory, nothing is sent, and no real database is touched.
"""

from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

from fastapi.testclient import TestClient  # noqa: E402

from app import config, db  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db import DatabaseRepository  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.geo_service import TALUKA_CENTROIDS  # noqa: E402

PER_MINUTE = 100  # Sarvam allows 120 decisions a minute; one complaint needs about three.


def build() -> tuple[TestClient, DatabaseRepository]:
    many = 10**6
    settings = get_settings().model_copy(update={
        "app_env": "development", "database_url": "", "supabase_url": "", "supabase_service_role_key": "",
        "notification_mode": "mock", "langfuse_public_key": "", "langfuse_secret_key": "", "work_order_webhook_url": "",
        "ai_requests_per_user": many, "ai_requests_per_network": many, "anonymous_session_max_requests": many,
    })
    if settings.has_postgres or settings.has_remote_storage or not settings.has_sarvam:
        raise SystemExit("Needs SARVAM_API_KEY, and must not use a real database.")
    repo = DatabaseRepository(settings)
    app = create_app(settings_override=settings)
    app.dependency_overrides[config.get_settings] = lambda: settings
    app.dependency_overrides[db.get_repo] = lambda: repo
    return TestClient(app), repo


def file_it(client: TestClient, number: int, text: str) -> dict:
    # Each one in another place. Otherwise the same problem in four languages is linked as one group.
    place = {"taluka": list(TALUKA_CENTROIDS)[number % len(TALUKA_CENTROIDS)], "locality": f"Ward {number}"}
    token = client.post("/api/auth/citizen/anonymous").json()["access_token"]
    head = {"Authorization": f"Bearer {token}"}
    begin = time.time()
    draft = client.post("/api/grievances/intake-draft", headers=head, json={
        "complaint_text": text, **place}).json()
    waited = time.time() - begin
    case = client.post("/api/grievances", headers=head, json={
        "raw_complaint_text": draft["transcript_text"], "english_complaint_text": draft["english_complaint_text"],
        "category_id": draft["suggested_category_id"], "broad_location_taluka": place["taluka"],
        "broad_location_locality": place["locality"], "draft_token": draft["draft_token"], "confirmed_by_citizen": True})
    return {**case.json(), "sure": draft["confidence_score"], "seconds": waited} if case.status_code == 201 else {"error": case.text}


def main() -> None:
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    rows = json.loads((Path(__file__).parents[1] / "evals" / "everyday_sentences.json").read_text(encoding="utf-8"))["rows"]
    ordinary = [r for r in rows if r[0] == "ordinary"]
    rows = ordinary[:: max(1, len(ordinary) // limit)][:limit] + [r for r in rows if r[0] != "ordinary"]
    client, repo = build()
    begin = time.time()

    def run(job: tuple[int, list[str]]) -> dict:
        number, row = job
        time.sleep(max(0.0, begin + number * 180 / PER_MINUTE - time.time()))
        return file_it(client, number, row[3])

    with ThreadPoolExecutor(8) as pool:
        done = list(pool.map(run, enumerate(rows)))

    total, good = Counter(), Counter()
    direct = 0
    for (kind, types, _, text), case in zip(rows, done):
        total[kind] += 1
        if "error" in case:
            print("ERROR", text, case["error"][:120])
            continue
        waits = case["status"] == "In Review"
        right = (
            case["category_id"] in types.split() if kind == "ordinary"
            else case["sensitive"] or "URGENT" in case["policy_gate_reason"] if kind == "danger"
            else case["status"] != "In Progress"
        )
        good[kind] += bool(right)
        direct += kind == "ordinary" and right and not waits
        if not right or (kind == "ordinary" and waits):
            print(f"{'ok   ' if right else 'WRONG'} {kind:9} want {types:5} got {case['category_id']} {case['status']} "
                  f"sure {case['sure']:.2f} {case['policy_gate_reason'].split(':')[0]} | {text[:80]}")
    seconds = sorted(case["seconds"] for case in done if "seconds" in case)
    print("\n".join(f"{kind:9} right {good[kind]:3} of {total[kind]}" for kind in total))
    print(f"ordinary ones sent straight to the department: {direct} of {total['ordinary']}")
    print(f"draft ready after {seconds[len(seconds) // 2]:.1f} s (middle), {seconds[int(len(seconds) * 0.95)]:.1f} s (95%)")
    print(f"{len(rows)} complaints in {time.time() - begin:.0f} s")


if __name__ == "__main__":
    main()
