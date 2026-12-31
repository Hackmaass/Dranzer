"""Score the current router, and optionally the second opinion, on the locked test set.

    .venv/Scripts/python ml/evaluate.py            # router only
    .venv/Scripts/python ml/evaluate.py --model    # router, model, and both together
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from math import sqrt
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]

from app.services.routing_service import screen_safety, suggest_route  # noqa: E402


def load_categories() -> list[dict]:
    path = HERE.parents[1] / "Other_Files" / "data" / "grievance_category_master.csv"
    with path.open(encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        for flag in ("sensitive", "identity_hiding", "auto_resolution_allowed"):
            row[flag] = row[flag].strip().lower() == "true"
    return rows


def load_locked() -> list[dict]:
    lock = json.loads((HERE / "test_set.lock.json").read_text(encoding="utf-8"))
    raw = (HERE / lock["file"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != lock["sha256"]:
        sys.exit("The test set does not match its lock. Results would not be comparable.")
    return [json.loads(line) for line in raw.decode("utf-8").splitlines()]


def rate(hit: int, total: int) -> str:
    """Percentage with a 95% Wilson interval."""
    if not total:
        return "n/a"
    p, z = hit / total, 1.96
    mid = (p + z * z / (2 * total)) / (1 + z * z / total)
    half = z * sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / (1 + z * z / total)
    return f"{hit}/{total} = {p:.1%} (95% CI {mid - half:.1%} to {mid + half:.1%})"


def score(rows: list[dict], predict, protected: set[str]) -> dict:
    """``predict(text)`` returns (category id or None for 'not sure', flagged as sensitive)."""
    hit, seen = Counter(), Counter()
    missed, wrong_desk, over_held, confusions = [], [], [], Counter()
    for row in rows:
        category, flagged = predict(row["text"])
        groups = [row["slice"], "source:" + row["source"].split(":")[0]]
        if row["slice"] == "sensitive":
            groups = [f"sensitive/{key}" for key in ("all", row["lang"], row["accepted"][0], groups[1])]
            ok = flagged
            if not flagged:
                missed.append({**row, "predicted": category})
            elif category not in row["accepted"]:
                wrong_desk.append({**row, "predicted": category})
        else:
            if flagged:
                over_held.append({**row, "predicted": category})
            ok = category is None if row["slice"] == "unclear" else category in row["accepted"]
            if not ok:
                confusions[f"{'/'.join(row['accepted'])} -> {category}"] += 1
            if row["slice"] != "unclear":
                groups.append("routine/all")
        for group in groups:
            seen[group] += 1
            hit[group] += ok
    return {
        "rates": {g: rate(hit[g], seen[g]) for g in sorted(seen)},
        "over_held": rate(len(over_held), sum(r["slice"] != "sensitive" for r in rows)),
        "missed": missed, "wrong_desk": wrong_desk, "over_held_rows": over_held,
        "confusions": confusions.most_common(15),
    }


def main() -> None:
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--model", action="store_true")
    use_model = args.parse_args().model
    categories = load_categories()
    protected = {c["category_id"] for c in categories if c["sensitive"]}
    rows = load_locked()

    def router(text: str):
        route = suggest_route(text, categories)
        return (route.category_id if route.signals else None), screen_safety(text, categories) is not None

    systems = {"router": router}
    if use_model:
        from second_opinion import SecondOpinion

        opinion = SecondOpinion.load()

        def model(text: str):
            out = opinion.read(text)
            return out.category_id, out.maybe_sensitive

        def together(text: str):
            category, flagged = router(text)
            other, doubt = model(text)
            return (other if doubt and not flagged else category), flagged or doubt

        systems.update({"model": model, "router_or_model": together})

    results = {name: score(rows, predict, protected) for name, predict in systems.items()}
    folder = HERE / "data" / "results"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "latest.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    for name, result in results.items():
        print(f"\n== {name}")
        for group, value in result["rates"].items():
            print(f"{group:28} {value}")
        print("wrongly held", result["over_held"], "| missed", len(result["missed"]), "| wrong protected desk", len(result["wrong_desk"]))
        print(result["confusions"])
        by = defaultdict(int)
        for row in result["over_held_rows"]:
            by[row["predicted"]] += 1
        print("over-held by", dict(by))


if __name__ == "__main__":
    main()
