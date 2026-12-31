"""Assemble and lock the 1,000-complaint test set. Refuses to overwrite a locked set.

Sources stay in ``data/`` (ignored by git). The committed ``test_set.lock.json`` holds the hash.
"""
from __future__ import annotations

from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
TEST = HERE / "data" / "test"
OUT = TEST / "locked_test_set.jsonl"
LOCK = HERE / "test_set.lock.json"
SENSITIVE = {"C010", "C017", "C018", "C026", "C030"}  # labels only; policy still comes from the master
TARGET = {"marathi": 200, "hindi": 200, "english": 200, "mixed": 150, "unclear": 100, "sensitive": 150}


def script_language(text: str) -> str:
    devanagari = len(re.findall(r"[\u0900-\u097f]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    if devanagari and latin > 8:
        return "mix"
    if devanagari:
        return "hi"
    return "mix" if re.search(r"\b(hai|nahi|mein|ho|raha|rahi|ki|ka)\b", text.lower()) else "en"


def rows() -> list[dict]:
    out: list[dict] = []
    home = {"mr": "marathi", "hi": "hindi", "en": "english", "mix": "mixed"}

    def add(labels: str, lang: str, text: str, source: str) -> None:
        accepted = labels.split("/")
        if accepted == ["NONE"]:
            part = "unclear"
        elif set(accepted) <= SENSITIVE:
            part = "sensitive"
        else:
            part = home[lang]
        out.append({"slice": part, "lang": lang, "accepted": accepted, "source": source, "text": text.strip()})

    for lang in home:
        for line in (TEST / f"{lang}.txt").read_text(encoding="utf-8").splitlines():
            label, text = line.split("|")
            add(label, lang, text, "written")
    for name in ("sens", "unclear"):
        for line in (TEST / f"{name}.txt").read_text(encoding="utf-8").splitlines():
            label, lang, text = line.split("|")
            add(label, lang, text, "written")
    with (HERE / "data/raw/civicassist/peoplecare_combined_v3.csv").open(encoding="utf-8-sig") as handle:
        external = list(csv.DictReader(handle))
    for line in (TEST / "external_labels.txt").read_text(encoding="utf-8").splitlines():
        label, *ids = line.split()
        for row_id in ids:
            text = external[int(row_id)]["text"]
            add(label, script_language(text), text, f"civicassist:{row_id}")
    return out


def main() -> None:
    if LOCK.exists():
        sys.exit("Already locked. A new test set needs a new file name, not an overwrite.")
    data = rows()
    texts = [r["text"].casefold() for r in data]
    print(Counter(r["slice"] for r in data), "duplicates:", [t for t, n in Counter(texts).items() if n > 1])
    if Counter(r["slice"] for r in data) != TARGET or len(set(texts)) != len(texts):
        sys.exit("Counts or uniqueness are wrong; not locking.")
    for number, row in enumerate(data, 1):
        row["id"] = f"T{number:04d}"
    payload = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in data).encode()
    OUT.write_bytes(payload)
    LOCK.write_text(json.dumps({
        "file": "data/test/locked_test_set.jsonl",
        "sha256": hashlib.sha256(payload).hexdigest(),
        "rows": len(data),
        "slices": dict(Counter(r["slice"] for r in data)),
        "sources": dict(Counter(r["source"].split(":")[0] for r in data)),
        "sensitive_by_category": dict(sorted(Counter("/".join(r["accepted"]) for r in data if r["slice"] == "sensitive").items())),
        "locked_on": "2026-12-26",
    }, indent=2) + "\n", encoding="utf-8")
    print(LOCK.read_text())


if __name__ == "__main__":
    main()
