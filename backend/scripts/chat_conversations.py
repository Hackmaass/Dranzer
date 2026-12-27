"""Hold made-up conversations with the real chat helper and print them, with the time of every reply.

    .venv/Scripts/python scripts/chat_conversations.py [part of a name]

Uses your SARVAM_API_KEY (under Rs 1 for all of them) and, when it is set, GEMINI_API_KEY. The store is in memory,
nothing is sent, and no real database is touched.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

from scripts.measure_sorting import build  # noqa: E402

HERE = {"button": "here", "lat": 19.15, "lng": 77.31}


def talk(client, language: str, moves: list) -> tuple[list[str], list[dict], list[float]]:
    token = client.post("/api/auth/citizen/anonymous").json()["access_token"]
    head = {"Authorization": f"Bearer {token}"}
    lines, times = [], []
    for number, move in enumerate(moves):
        body = {"text": move} if isinstance(move, str) else move
        begin = time.time()
        res = client.post("/api/chat", headers=head, json={"message_id": f"message-{number:03}", "language": language, **body})
        times.append(time.time() - begin)
        if res.status_code != 200:
            lines.append(f"  !! {res.status_code} {res.text[:200]}")
            break
        reply = res.json()["messages"][-1]
        lines.append(f"  > {move if isinstance(move, str) else '[' + move['button'] + ']'}")
        lines.append(f"  < {reply['text']}   ({times[-1]:.1f} s)")
        if reply["draft"]:
            lines.append("    CARD " + json.dumps(reply["draft"], ensure_ascii=False))
        if reply["buttons"]:
            lines.append("    " + " | ".join(b["id"] for b in reply["buttons"][:5]))
        if reply["needs"]:
            lines.append(f"    needs {reply['needs']}")
    return lines, client.get("/api/grievances/my", headers=head).json(), times


def main() -> None:
    wanted = sys.argv[1] if len(sys.argv) > 1 else ""
    rows = json.loads((Path(__file__).parents[1] / "evals" / "conversations.json").read_text(encoding="utf-8"))["rows"]
    rows = [r for r in rows if wanted in r["name"]]
    client, _ = build()
    begin = time.time()

    def run(job: tuple[int, dict]) -> tuple:
        number, row = job
        time.sleep(max(0.0, begin + number * 2.5 - time.time()))  # Sarvam's limits are per minute.
        return talk(client, row["language"], [HERE if m == "HERE" else {"button": m[1:-1]} if m[0] == "[" else m for m in row["moves"]])

    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(run, enumerate(rows)))
    bad, every = 0, []
    for row, (lines, cases, times) in zip(rows, results):
        every += times
        got = [cases[0]["category_id"], cases[0]["status"]] if cases else None
        right = got is None if row["files"] is None else bool(got) and (got[0] in row["files"] or "any" in row["files"])
        bad += not right
        print(f"\n{'ok ' if right else 'BAD'} {row['name']} ({row['language']}) filed: {got}")
        print("\n".join(lines))
    every.sort()
    print(f"\n{len(rows) - bad} of {len(rows)} ended as expected. Reply time: middle {every[len(every) // 2]:.1f} s, "
          f"95 % {every[int(len(every) * 0.95)]:.1f} s, longest {every[-1]:.1f} s")


if __name__ == "__main__":
    main()
