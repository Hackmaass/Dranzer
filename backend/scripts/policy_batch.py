"""Check the examples of the organisers (policy_cases.csv) against the policy rules. Nothing is saved and no model is called.

    cd backend && uv run python scripts/policy_batch.py <folder with V2, V3 and V4> [rows for each version]

Without a folder it uses the sample of 400 rows for each version that the tests use.
"""

from __future__ import annotations

from collections import Counter
import csv
from datetime import date
import json
from pathlib import Path
import sys
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings  # noqa: E402
from app.extensions import policy_rules  # noqa: E402

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "extensions" / "data"


def outcome(snapshot: dict[str, Any], row: dict[str, str]) -> dict[str, Any]:
    """What the rules say about one example, new or open: both count from the day of submission."""
    rules = policy_rules.effective(snapshot, row["category_id"], row["taluka"])
    return {
        "department": rules["department_id"],
        "due": policy_rules.due(date.fromisoformat(row["submitted_on"]), rules["sla_days"]).isoformat(),
        "review": rules["review"], "protected": rules["protected"],
        "missing": list(policy_rules.still_needed(snapshot, row["category_id"], json.loads(row["answers_json"]))),
        "evidence": rules["evidence_mode"], "hours": "|".join(map(str, rules["escalation_hours"])),
    }


def main() -> int:
    settings = get_settings()
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    most = int(sys.argv[2]) if len(sys.argv) > 2 else None
    today = "2026-12-29"  # The demo date of the pack.
    for version in ("V2", "V3", "V4"):
        source = settings.data_dir / "policy_updates" / version
        files = {name: (source / name).read_bytes() for name in policy_rules.FILES}
        snapshot, faults = policy_rules.read(version, files, policy_rules.original(settings.data_dir))
        if not snapshot:
            print(f"{version}: refused. {faults[0]}")
            return 1
        path = folder / version / "policy_cases.csv" if folder else SAMPLE / f"policy_cases_{version}.csv"
        count: Counter[str] = Counter()
        with path.open(encoding="utf-8-sig", newline="") as file:
            for number, row in enumerate(csv.DictReader(file)):
                if most and number >= most:
                    break
                found = outcome(snapshot, row)
                count.update(["examples", row["state"]])
                count.update(name for name, true in (
                    ("review", found["review"]), ("protected", found["protected"]), ("follow-up", found["missing"]),
                    ("overdue", found["due"] < today), ("local rule", f"{row['category_id']}|{row['taluka']}" in snapshot["rules"]),
                ) if true)
        print(f"{version}: " + ", ".join(f"{count[name]} {name}" for name in (
            "examples", "NEW", "OPEN", "local rule", "review", "protected", "follow-up", "overdue")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
