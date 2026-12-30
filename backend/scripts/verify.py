"""One command that checks what we show to the judges, on this computer only: no key, no internet, no live data.

    cd backend && uv run python scripts/verify.py [folder with V2, V3 and V4 of the organisers]

It prints a table and writes ``verification.md`` and ``verification.json`` into the folder ``reports`` (not in git). The exit
code is 0 only when every required check passed. The old reports are removed first, so a broken run never leaves a good one.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys
import time
from typing import Any

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
REPORTS = BACKEND / "reports"
VERSIONS, ROWS = ("V2", "V3", "V4"), 400


def compare(version: str, folder: Path, examples: list[dict[str, str]], outcome: Any) -> list[dict[str, Any]]:
    """Every example against a second calculation straight from the files. Only the test number and the names that differ."""
    from app.config import get_settings
    from app.extensions import policy_rules
    from tests.extensions.test_policy import by_the_readme, rows_of

    files = {name: (folder / name).read_bytes() for name in policy_rules.FILES}
    snapshot, faults = policy_rules.read(version, files, policy_rules.original(get_settings().data_dir))
    if not snapshot:
        raise ValueError(f"{version} was refused: {faults[0]['reason']}")
    fields = {row["field_id"]: row for row in rows_of(folder / policy_rules.FIELDS)}
    wrong = []
    for row in examples:
        ours, reference = outcome(snapshot, row), by_the_readme(folder, row, fields)
        if ours != reference:
            wrong.append({"test_id": row["test_id"], "fields": sorted(name for name in reference if ours.get(name) != reference[name])})
    return wrong


def policy(external: Path | None) -> dict[str, Any]:
    from app.config import get_settings
    from scripts.policy_batch import SAMPLE, outcome
    from tests.extensions.test_policy import rows_of

    done, wrong = {}, []
    for version in VERSIONS:
        folder = get_settings().data_dir / "policy_updates" / version
        path = external / version / "policy_cases.csv" if external else SAMPLE / f"policy_cases_{version}.csv"
        examples = rows_of(path)
        numbers = [row["test_id"] for row in examples]
        if not examples or len(set(numbers)) != len(numbers) or (not external and len(examples) != ROWS):
            raise ValueError(f"{path.name}: {len(examples)} rows, {len(set(numbers))} different test numbers.")
        wrong += [{"version": version, **row} for row in compare(version, folder, examples, outcome)]
        done[version] = len(examples)
        if version == "V2":  # A comparison that never finds a fault proves nothing.
            broken = lambda snapshot, row: {**outcome(snapshot, row), "department": "D000"}  # noqa: E731
            if len(compare(version, folder, examples[:5], broken)) != 5:
                raise ValueError("The comparison did not see a wrong department.")
    total = sum(done.values())
    return {"passed": not wrong, "says": f"{total - len(wrong)} of {total} {'supplied' if external else 'bundled'} examples agree", "rows": done, "differences": wrong[:50]}


def run(*command: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-X", "utf8", *command], cwd=BACKEND, capture_output=True, text=True, encoding="utf-8", timeout=600)


def demos() -> dict[str, Any]:
    done = run("scripts/extension_demo.py")
    return {"passed": done.returncode == 0, "says": (done.stdout.strip().splitlines() or ["No answer"])[-1], "lines": done.stdout.strip().splitlines()}


def language() -> dict[str, Any]:
    done = run("-m", "evals.field_check")
    found = json.loads(done.stdout)
    total, unclear = found["total"], [row["row"] for row in found["misses"] if row["got"] is None]
    wrong = [row["row"] for row in found["misses"] if row["got"] is not None]
    return {
        "passed": done.returncode == 0 and not wrong,
        "says": f"{total['category']} of {total['total']} right, {len(unclear)} asked back, {len(wrong)} wrong, {total['safety_miss']} of {total['protected']} protected ones missed",
        "asked_back": unclear, "wrong": wrong, "languages": found["languages"],
    }


def paired() -> dict[str, Any]:
    done = run("-m", "evals.paired_check")
    found = json.loads(done.stdout.strip().splitlines()[-1])
    same = {row["meaning"] for row in found["rows"]}
    differ = sorted(m for m in same if len({row["chat"]["verdict"] for row in found["rows"] if row["meaning"] == m}) > 1)
    return {
        "passed": done.returncode == 0,
        "says": f"{len(same)} meanings in 4 forms through the whole chat: {found['missed_chat']} of {found['protected']} protected ones missed, "
                f"{found['too_early']} filed before a yes, {len(differ)} meanings did not end alike. Wording not checked by a native speaker",
        "differ": differ,
    }


def regressions() -> dict[str, Any]:
    done = run("-m", "pytest", "-q", "--tb=line", "-p", "no:cacheprovider", "tests/extensions/test_hotspots.py", "tests/test_one_clock.py",
               "tests/extensions/test_policy.py", "tests/test_separate_request.py", "-k", "separate or preview or office or clock or late or deadline or inspection or share or sent_out or reconciled or apart")
    last = next((line for line in reversed(done.stdout.splitlines()) if re.search(r"\d+ (passed|failed|error)", line)), "No answer")
    return {"passed": done.returncode == 0, "says": last.strip("= ")}


def main() -> int:
    for name in ("verification.md", "verification.json"):
        (REPORTS / name).unlink(missing_ok=True)
    REPORTS.mkdir(exist_ok=True)
    external = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None
    checks = {
        "Policy examples": lambda: policy(external), "Seven extensions": demos,
        "Language probe": language, "Same meaning, four forms": paired, "Preview, repeat repairs, one clock, inspections, separate request": regressions,
    }

    def one(check: Any) -> dict[str, Any]:
        began = time.monotonic()
        try:
            result = check()
        except Exception as exc:  # A check that cannot run has failed. The others still tell their result.
            result = {"passed": False, "says": f"{type(exc).__name__}: {exc}"}
        return {**result, "seconds": round(time.monotonic() - began, 1)}

    with ThreadPoolExecutor() as pool:
        results = dict(zip(checks, pool.map(one, checks.values())))
    git = subprocess.run(["git", "describe", "--always", "--dirty"], cwd=BACKEND, capture_output=True, text=True)
    passed = all(result["passed"] for result in results.values())
    report = {
        "passed": passed, "at": datetime.now(timezone.utc).isoformat(), "revision": git.stdout.strip() or "unknown", "checks": results,
        "scope": "Made-up data in memory. The AI, SMS, WhatsApp, calls and email are simulated. The live system is not touched.",
    }
    lines = [
        f"# Verification: {'passed' if passed else 'FAILED'}", "", f"Revision {report['revision']}, {report['at'][:16]} UTC. {report['scope']}", "",
        "| Check | Result | What was found | Seconds |", "|---|---|---|---|",
        *(f"| {name} | {'passed' if r['passed'] else 'FAILED'} | {r['says']} | {r['seconds']} |" for name, r in results.items()), "",
    ]
    (REPORTS / "verification.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    (REPORTS / "verification.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
