"""Authored wording probe, with the word rules that the app uses when no AI answers. A regression set, not a fresh test.

Until 2026-12-31 it measured ``draft_review.review_route``, which no route of the app calls, so it missed two gaps of the live rules.
"""
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

from app.config import Settings
from app.db import DatabaseRepository
from app.services.routing_service import NO_MATCH, screen_safety, suggest_route


def run():
    repo = DatabaseRepository(Settings(_env_file=None, app_env="development", database_url=""))
    by_lang = defaultdict(Counter)
    misses = []
    with Path(__file__).with_name("field_phrasing.csv").open(encoding="utf-8") as f:
        for pos, row in enumerate(csv.DictReader(f), 1):
            result = suggest_route(row["text"], repo.get_categories())
            wanted = repo.get_category(row["category"])
            predicted = result.category_id if result.confidence > NO_MATCH else None
            expected_desk = wanted["responsible_department_id"]
            desk = repo.get_category(predicted)["responsible_department_id"] if predicted else None
            counts = by_lang[row["lang"]]
            counts["total"] += 1
            counts["category"] += int(wanted["category_id"] == predicted)
            counts["department"] += int(desk == expected_desk)
            counts["clarify"] += int(not predicted)
            if wanted["sensitive"] or wanted["identity_hiding"]:
                counts["protected"] += 1
                counts["safety_miss"] += int(not screen_safety(row["text"], repo.get_categories()))
            if predicted != wanted["category_id"]:
                misses.append({"row": pos, "expected": row["category"], "got": predicted})
    totals = sum(by_lang.values(), Counter())
    totals.setdefault("safety_miss", 0)
    return {"languages": by_lang, "total": totals, "misses": misses}


if __name__ == "__main__":
    result = run()
    print(json.dumps(result, indent=2))
    raise SystemExit(int(bool(result["total"]["safety_miss"])))
