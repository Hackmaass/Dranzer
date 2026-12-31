"""The same meaning in Marathi, Hindi, English and mixed words: does it end at the same office, with the same protection?

    cd backend && uv run python -m evals.paired_check

Two ways are tried: the word rules directly, and the whole chat as the app uses it. Without any key, so it measures what is
left when no AI answers. Exit code 1: a protected report was missed, or a chat filed something before a yes. It says nothing
about how often real people are understood: these are 48 made-up sentences.
"""

from __future__ import annotations

from collections import Counter
import json
import logging
from pathlib import Path
import tempfile
from typing import Any
import os

LANGUAGES = ("mr", "hi", "en", "mix")
MOST_TURNS = 8


def _verdict(meaning: dict[str, Any], category: str | None, hidden: bool) -> str:
    if meaning.get("protected"):
        return "protected" if hidden else "MISSED PROTECTION"
    if category is None:
        return "asked, as it should" if meaning["ask_ok"] else "asked without need"
    return "right" if category in meaning["accept"] else "wrong office"


def _direct(repo: Any, meaning: dict[str, Any], text: str) -> dict[str, Any]:
    from app.services.routing_service import NO_MATCH, screen_safety, suggest_route

    found = suggest_route(text, repo.get_categories())
    category = found.category_id if found.confidence > NO_MATCH else None
    office = repo.get_category(category)["responsible_department_id"] if category else None
    return {"category": category, "office": office, "verdict": _verdict(meaning, category, bool(screen_safety(text, repo.get_categories())))}


def _chat(client: Any, repo: Any, meaning: dict[str, Any], text: str, language: str, name: str) -> dict[str, Any]:
    """Talks like a person who knows only the taluka, and says yes once the card is there."""
    token = client.post("/api/auth/citizen/anonymous").json()["access_token"]
    head, turns = {"Authorization": f"Bearer {token}"}, 0

    def send(**said: Any) -> dict[str, Any]:
        nonlocal turns
        turns += 1
        answer = client.post("/api/chat", headers=head, json={"message_id": f"{name}-{turns:03}", "language": language, **said})
        answer.raise_for_status()
        return [m for m in answer.json()["messages"] if m["from"] == "helper"][-1]

    mine = lambda: client.get("/api/grievances/my", headers=head).json()  # noqa: E731
    reply = send(text=text)
    helped = bool(reply["help"])
    questions = []
    while not reply.get("draft") and turns < MOST_TURNS:
        questions.append(reply["text"])
        ids = [button["id"] for button in reply["buttons"]]
        reply = send(button="taluka:Bhokar") if "taluka:Bhokar" in ids else send(button="unknown") if "unknown" in ids else send(
            button="elsewhere") if "elsewhere" in ids else send(text=text)
    too_early = bool(mine())  # Only a yes may file.
    if not reply.get("draft"):
        return {"category": None, "office": None, "questions": questions, "turns": turns, "help": helped, "too_early": too_early,
                "verdict": _verdict(meaning, None, False)}
    send(button="yes")
    case = repo.get_grievance(mine()[0]["grievance_id"]) if mine() else {}
    category = case.get("category_id")
    unsorted = case.get("status") not in ("In Progress", "Resolved", "Auto-Resolved") and category not in meaning["accept"]
    hidden = bool(case.get("sensitive"))
    # A person reads a complaint that waits for review. That is a careful answer and no wrong office.
    verdict = "an officer sorts it" if unsorted and not meaning.get("protected") else _verdict(meaning, category, hidden)
    return {"category": category, "office": case.get("department_id"), "status": case.get("status"), "questions": questions,
            "turns": turns, "help": helped, "too_early": too_early, "verdict": verdict}


def run() -> dict[str, Any]:
    from fastapi.testclient import TestClient

    from app.config import Settings, get_settings
    from app.db import DatabaseRepository, get_repo
    from app.main import app

    cfg = Settings(_env_file=None, app_env="development", database_url="", notification_mode="mock", anonymous_session_max_requests=1000)
    repo = DatabaseRepository(cfg)
    before = dict(app.dependency_overrides)
    app.dependency_overrides.update({get_settings: lambda: cfg, get_repo: lambda: repo})
    rows = []
    try:
        client = TestClient(app)
        source = json.loads(Path(__file__).with_name("paired_meanings.json").read_text(encoding="utf-8"))
        for meaning in source["meanings"]:
            for language in LANGUAGES:
                text = meaning["forms"][language]
                rows.append({
                    "meaning": meaning["id"], "language": language, "text": text, "holdout": bool(meaning.get("holdout")),
                    "protected": bool(meaning.get("protected")), "direct": _direct(repo, meaning, text),
                    "chat": _chat(client, repo, meaning, text, "mr" if language == "mix" else language, f"{meaning['id'][:20]}-{language}"),
                })
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(before)
    protected = [row for row in rows if row["protected"]]
    return {
        "rows": rows, "native_speaker_checked": source["native_speaker_checked"],
        "protected": len(protected),
        "missed_direct": sum(row["direct"]["verdict"] == "MISSED PROTECTION" for row in protected),
        "missed_chat": sum(row["chat"]["verdict"] == "MISSED PROTECTION" for row in protected),
        "without_help": sum(not row["chat"]["help"] for row in protected),
        "too_early": sum(row["chat"]["too_early"] for row in rows),
        "wrong": sum("wrong office" in (row["direct"]["verdict"], row["chat"]["verdict"]) for row in rows),
    }


def report(found: dict[str, Any]) -> str:
    rows, out = found["rows"], ["# The same meaning in four forms", ""]
    out += [f"{len(rows)} made-up sentences, typed and not spoken, without any AI key. "
            f"The wording is {'checked' if found['native_speaker_checked'] else 'NOT yet checked'} by a native speaker.", ""]
    for way in ("direct", "chat"):
        kinds = sorted({row[way]["verdict"] for row in rows})
        out += [f"## {'Word rules' if way == 'direct' else 'Whole chat'}", "", f"| Language | {' | '.join(kinds)} | of |", "|---" * (len(kinds) + 2) + "|"]
        for language in LANGUAGES:
            count = Counter(row[way]["verdict"] for row in rows if row["language"] == language)
            out.append(f"| {language} | {' | '.join(str(count[kind]) for kind in kinds)} | {sum(count.values())} |")
        out.append("")
    out += ["## Meanings that did not end alike", ""]
    for meaning in dict.fromkeys(row["meaning"] for row in rows):
        group = [row for row in rows if row["meaning"] == meaning]
        for way in ("direct", "chat"):
            if len({row[way]["verdict"] for row in group}) > 1:
                out.append(f"- **{meaning}**{' (holdout)' if group[0]['holdout'] else ''}, {way}:")
                out += [f"  - {row['language']}: {row[way]['verdict']} ({row[way]['category'] or 'no type'}). {row['text']}" for row in group]
    return "\n".join([*out, ""])


def main() -> int:
    logging.disable(logging.CRITICAL)
    here = Path(__file__).resolve().parents[1]
    os.environ.update(APP_ENV="development", DATABASE_URL="", GEMINI_API_KEY="", SARVAM_API_KEY="", ELEVENLABS_API_KEY="", NOTIFICATION_MODE="mock")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        os.chdir(folder)
        try:
            found = run()
        finally:
            os.chdir(here)
    (here / "reports").mkdir(exist_ok=True)
    (here / "reports" / "paired_languages.md").write_text(report(found), encoding="utf-8")
    print(json.dumps(found, ensure_ascii=False))
    return int(bool(found["missed_direct"] or found["missed_chat"] or found["without_help"] or found["too_early"]))


if __name__ == "__main__":
    raise SystemExit(main())
