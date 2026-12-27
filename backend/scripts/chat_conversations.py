"""Hold made-up conversations with the real chat helper and print them, with the time of every reply.

    .venv/Scripts/python scripts/chat_conversations.py [part of a name] [--old | --compare]

``--old`` uses only the stored questions. ``--compare`` holds every conversation both ways, and a model that does not know
which is which says which written complaint helps an officer more.

Uses your SARVAM_API_KEY (about Rs 1 for all of them) and, when it is set, GEMINI_API_KEY. The store is in memory,
nothing is sent, and no real database is touched.
"""

from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import random
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

from app.config import get_settings  # noqa: E402
from app.security import decode_access_token, to_auth_uuid  # noqa: E402
from app.services import chat_question  # noqa: E402
from app.services.chat_rules import whole_message  # noqa: E402
from app.services.gemini_service import GeminiService  # noqa: E402
from scripts.measure_sorting import build  # noqa: E402

HERE = {"button": "here", "lat": 19.15, "lng": 77.31}
LANGUAGE = {"mr": "Marathi", "hi": "Hindi", "en": "English"}
EVERY = 4.0  # Seconds from one conversation to the next. Sarvam's limits are per minute.
MORE = 5  # The most answers that the test citizen adds to the written ones.
FACTS = ("what", "detail", "place", "landmark", "since")  # Questions that a "yes" does not answer.
choose = chat_question.choose


def ask_gemini(prompt: str) -> str:
    return next((text for _ in range(3) if (text := GeminiService(get_settings()).write(prompt))), "")


def test_citizen(row: dict, words: list[str], question: str, picks: list[str]) -> dict:
    """What an ordinary person answers when the helper asks something we did not foresee."""
    answer = ask_gemini(f"""You play a citizen, often old, in the test of a complaint chat. Language: {LANGUAGE[row['language']]}.
You said: {' / '.join(words)}
What you know: {row.get('knows') or 'nothing more'}
The helper asks: {question}
Buttons: {' | '.join(picks) or '-'}
If one button is true for you, copy it exactly. If not, answer in your own words with one short spoken sentence. Say that you do not know if you do not know it. Write only the answer.""")
    return {"button": f"pick:{answer}"} if answer in picks else {"text": answer or "?"}


def talk(client, repo, row: dict) -> dict:
    token = client.post("/api/auth/citizen/anonymous").json()["access_token"]
    head = {"Authorization": f"Bearer {token}"}
    owner = to_auth_uuid(decode_access_token(token, repo.settings).user_id)
    moves = [HERE if m == "HERE" else {"button": m[1:-1]} if m[0] == "[" else {"text": m} for m in row["moves"]]
    lines, times, asked, own, more, kept = [], [], [], {}, 0, row.get("answer")
    while True:
        saved = repo.get_chat(owner)
        state = saved[1] if saved else {"step": "hello", "draft": None}
        draft, step = state["draft"], state["step"]
        next_move = moves[0] if moves else None
        fits = next_move and not (step in FACTS and whole_message(next_move.get("text", "")) == "yes")
        own_question = bool(draft and step == "detail" and not own)
        if own_question:
            own = {"words": list(draft["words"]), "question": draft["question"], "picks": draft["picks"]}
        if draft and step in FACTS and more < MORE and row["files"] and (own_question or not fits):
            # The helper wants to know something that the written lines do not answer.
            more += 1
            body = {"text": kept} if kept else test_citizen(row, draft["words"], state["question"], draft["picks"] if step == "detail" else [])
            kept = None
        elif next_move:
            body = moves.pop(0)
        elif draft and step == "confirm" and more < MORE and row["files"]:
            more += 1
            body = {"button": "yes"}
        else:
            break
        number = len(times) + 1
        begin = time.time()
        res = client.post("/api/chat", headers=head, json={"message_id": f"message-{number:03}", "language": row["language"], **body})
        times.append(time.time() - begin)
        if res.status_code != 200:
            lines.append(f"  !! {res.status_code} {res.text[:200]}")
            break
        reply = res.json()["messages"][-1]
        lines += [f"  > {body.get('text') or '[' + body['button'] + ']'}", f"  < {reply['text']}   ({times[-1]:.1f} s)"]
        if reply["draft"]:
            lines.append("    CARD " + json.dumps(reply["draft"], ensure_ascii=False))
        if reply["buttons"]:
            lines.append("    " + " | ".join(b["id"] for b in reply["buttons"][:5]))
        if reply["help"]:
            lines.append("    HELP " + " ".join(line["number"] for line in reply["help"]))
        draft = repo.get_chat(owner)[1]["draft"]
        asked = draft["asked"] if draft else asked
    cases = client.get("/api/grievances/my", headers=head).json()
    return {"lines": lines, "times": times, "case": repo.get_grievance(cases[0]["grievance_id"]) if cases else None, "asked": asked, "own": own}


def hold(rows: list[dict], old: bool) -> list[dict]:
    chat_question.choose = (lambda *_a, **_k: None) if old else choose
    client, repo = build()
    begin = time.time()

    def run(job: tuple[int, dict]) -> dict:
        time.sleep(max(0.0, begin + job[0] * EVERY - time.time()))
        return talk(client, repo, job[1])

    with ThreadPoolExecutor(5) as pool:
        return list(pool.map(run, enumerate(rows)))


def is_right(row: dict, done: dict) -> bool:
    case = done["case"]
    if row["files"] is None:
        return case is None
    return bool(case) and (case["category_id"] in row["files"] or "any" in row["files"])


def report(rows: list[dict], results: list[dict]) -> None:
    good, every, sizes, lost = 0, [], Counter(), []
    for row, done in zip(rows, results):
        case, right = done["case"], is_right(row, done)
        good += right
        every += done["times"]
        sizes[len(done["asked"])] += 1
        if case and not case["sensitive"] and "place" in case["case_notes"].get("missing", []):
            lost.append(row["name"])
        print(f"\n{'ok ' if right else 'BAD'} {row['name']} ({row['language']}) filed: {case and [case['category_id'], case['status']]}"
              f"  asked: {', '.join(done['asked']) or '-'}")
        print("\n".join(done["lines"]))
    every.sort()
    print(f"\n{good} of {len(rows)} ended as expected. Questions per complaint: {dict(sorted(sizes.items()))}. "
          f"Without a place: {lost or 'none'}.\nReply time: middle {every[len(every) // 2]:.1f} s, "
          f"95 % {every[int(len(every) * 0.95)]:.1f} s, longest {every[-1]:.1f} s")


def written(case: dict) -> str:
    asked = "".join(f"\nAsked: {a['question']} Answer: {a['answer']}" for a in case["case_notes"].get("asked", []))
    return f"Complaint: {case['raw_complaint_text']}\nPlace: {case['broad_location_locality']}, {case['broad_location_taluka']}{asked}"


def compare(rows: list[dict], new: list[dict], old: list[dict]) -> None:
    wins, checks = Counter(), Counter()

    def judge(job: tuple[dict, dict, dict]) -> list[str]:
        row, fresh, before = job
        lines = []
        if fresh["own"]:
            own = fresh["own"]
            lines.append(ask_gemini(f"""A citizen of an Indian district said: {' / '.join(own['words'])}
A helper then asked: {own['question']} (answers to tap: {' | '.join(own['picks']) or '-'})
Judge the question strictly. Write exactly one line: TOLD: yes or no (did the citizen's words already answer it?) | USEFUL: yes or no (would the answer change whom an officer sends, what they bring, or how urgent it is?) | EASY: yes or no (can an old villager answer it at once?) | why, at most 12 words"""))
        if fresh["case"] and before["case"] and fresh["own"]:
            swap = random.random() < 0.5
            a, b = (before, fresh) if swap else (fresh, before)
            verdict = ask_gemini(f"""You are an experienced district officer in India. Two clerks wrote down the same complaint. Which one helps you more to send the right people with the right things?
A:
{written(a['case'])}
B:
{written(b['case'])}
Write exactly one line: A, B or SAME | why, at most 12 words""")
            word = verdict.strip().split("|")[0].strip(" *:").upper()
            wins["same" if word not in ("A", "B") else "new" if (word == "B") == swap else "old"] += 1
            lines.append(f"better: {'same' if word not in ('A', 'B') else 'new' if (word == 'B') == swap else 'old'} | {verdict.strip()}")
        return lines

    with ThreadPoolExecutor(8) as pool:
        judged = list(pool.map(judge, zip(rows, new, old)))
    print("\n\n==== the questions the AI chose ====")
    for row, done, lines in zip(rows, new, judged):
        if done["own"]:
            own = done["own"]
            print(f"\n{row['name']}: {' / '.join(own['words'])}\n   -> {own['question']}  {own['picks']}")
            print("\n".join(f"   {line}" for line in lines))
            for name in ("TOLD", "USEFUL", "EASY"):
                checks[name.lower()] += f"{name}: yes" in lines[0]
    print(f"\nThe AI asked {sum(bool(d['own']) for d in new)} times: {dict(checks)}. The better written complaint: {dict(wins)}.")


def main() -> None:
    flags = {a for a in sys.argv[1:] if a.startswith("--")}
    wanted = next((a for a in sys.argv[1:] if not a.startswith("--")), "")
    rows = json.loads((Path(__file__).parents[1] / "evals" / "conversations.json").read_text(encoding="utf-8"))["rows"]
    rows = [r for r in rows if wanted in r["name"]]
    results = hold(rows, "--old" in flags)
    report(rows, results)
    if "--compare" in flags:
        print("\n\n================ only the stored questions ================")
        before = hold(rows, True)
        report(rows, before)
        compare(rows, results, before)


if __name__ == "__main__":
    main()
