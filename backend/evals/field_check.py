"""Authored wording probe. It became a regression set after a privacy miss was fixed."""
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

from app.config import Settings
from app.db import DatabaseRepository
from app.services.draft_review import review_route


def run():
    repo = DatabaseRepository(Settings(_env_file=None, app_env="development", database_url=""))
    by_lang = defaultdict(Counter)
    misses = []
    with Path(__file__).with_name("field_phrasing.csv").open(encoding="utf-8") as f:
        for pos, row in enumerate(csv.DictReader(f), 1):
            result = review_route(repo, repo.get_categories(), raw=row["text"], english=row["text"],
                                  hint="", taluka="Bhokar", anonymous=False)
            wanted = repo.get_category(row["category"])
            predicted = (result.category or {}).get("category_id")
            expected_desk = wanted["responsible_department_id"]
            desk = (result.department or {}).get("department_id")
            counts = by_lang[row["lang"]]
            counts["total"] += 1
            counts["category"] += int(wanted["category_id"] == predicted)
            counts["department"] += int(desk == expected_desk)
            counts["clarify"] += int(not predicted)
            if wanted["sensitive"] or wanted["identity_hiding"]:
                counts["protected"] += 1
                counts["safety_miss"] += int(not result.hidden or bool(result.answer))
            if predicted != wanted["category_id"]:
                misses.append({"row": pos, "expected": row["category"], "got": predicted})
    totals = sum(by_lang.values(), Counter())
    totals.setdefault("safety_miss", 0)
    return {"languages": by_lang, "total": totals, "misses": misses}


if __name__ == "__main__":
    result = run()
    print(json.dumps(result, indent=2))
    raise SystemExit(int(bool(result["total"]["safety_miss"])))
