"""Keeps ``scripts/extension_show.py`` ready: the seven extensions on an empty server in memory, step by step.

A program of its own, so nothing here can reach the real cases, the database, a key or a phone line: it gets none of the
settings of this server, and an empty folder that is deleted afterwards. Loading it takes some seconds, so it waits for the
next order, and stops when nobody needs it for a while. Every order gets a new, empty server.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
from collections.abc import Iterator
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
RUN_SECONDS = 180.0  # All seven take about half a minute. After this time the program is stopped.
IDLE_SECONDS = 600.0
WAIT_SECONDS = 25.0  # So long a second person waits for the first.
# Before each step, so that a person can follow which one is being checked. All seven together go faster.
PAUSE_ONE, PAUSE_ALL = 0.9, 0.45
# Only what a program needs to start. Everything else of this server stays here.
_NEEDED = ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "LANG", "LD_LIBRARY_PATH")


# What each extension is going to check. The page shows it in grey before the run; the answers come only from the run.
PLAN: dict[int, list[str]] = {
    1: [
        "A citizen reports a pothole, and the work starts",
        "Before update V2 counts, the program says what it would change",
        "The next day the district sends update V2. Nothing is restarted",
        "The citizen is asked only for what is missing",
        "A new complaint follows the new rules immediately",
        "Four faulty updates are refused, with the row and the reason",
        "V3, V3 again, then V4: still one work order",
    ],
    2: [
        "The complaint is kept and goes to the same office as without these words",
        "The order is blocked, and the reason is in the security log",
        "The same order, hidden in ten ways",
        "50 known attacks and 40 honest complaints",
        "The person has no more rights than before",
        "The same words inside an old case that the AI looks up",
        "Name and number stay protected",
    ],
    3: [
        "One complaint becomes three linked tasks",
        "Which task decides when everything is finished",
        "The road has to wait. The light does not",
        "The pipe is repaired, and now the road may start",
        "Two offices send the light back and forth: A to B to A",
        "The complaint cannot be reported as fixed yet",
        "The senior officer decides, all three finish, and only now it can be reported as fixed",
    ],
    4: [
        "Pair 1: a repair that looks right",
        "Pair 2: somebody sends a cut copy of the old photo as proof",
        "The old photo again: turned, mirrored, darker, or in a frame",
        "The same good photo, but taken at another place",
        "The same good photo without time and place",
        "On a whole complaint: the officer uses the cut copy to finish it",
    ],
    5: [
        "The citizen stops in the middle and comes back later",
        "The connection breaks while sending, and the phone sends again",
        "The office says fixed. The citizen never answers, for 33 days",
        "An urgent complaint without a reply goes to a person",
    ],
    6: [
        "Five reports in one week: one leak, many people",
        "Three leaks months apart, each one repaired before the next",
        "Each repair holds for a shorter time",
        "What the program says about it",
        "The same rules on the organisers' past cases",
        "An officer decides, not the AI",
    ],
    7: [
        "The office reports a pothole as repaired",
        "The citizen says: not fixed. The same complaint opens again",
        "The clock moves 19 hours. The supervisor is reminded before it is too late",
        "The clock moves 6 more hours. The supervisor misses the deadline",
        "The senior officer misses it too, and nobody stands above",
        "The whole story under one number",
    ],
}


class Busy(RuntimeError):
    """Somebody else's run is going on."""


class _Helper:
    def __init__(self) -> None:
        self.folder = tempfile.TemporaryDirectory(prefix="extension-show-", ignore_cleanup_errors=True)
        self.program = subprocess.Popen(
            [sys.executable, str(BACKEND / "scripts" / "extension_show.py"), "--wait"], cwd=self.folder.name,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
            env={name: os.environ[name] for name in _NEEDED if name in os.environ} | {"PYTHONUTF8": "1"},
        )
        self.timer: threading.Timer | None = None

    def stop_after(self, seconds: float) -> None:
        if self.timer:
            self.timer.cancel()
        self.timer = threading.Timer(seconds, self.stop)
        self.timer.daemon = True
        self.timer.start()

    def stop(self) -> None:
        if self.timer:
            self.timer.cancel()
        self.program.kill()
        self.program.wait()
        self.folder.cleanup()


_turn = threading.Lock()  # One run at a time.
_making = threading.Lock()
_helper: _Helper | None = None


def warm() -> None:
    """The page was opened: have the program ready before somebody presses the button."""
    global _helper
    with _making:
        if _helper is None or _helper.program.poll() is not None:
            _helper = _Helper()
            _helper.stop_after(IDLE_SECONDS)


def stop() -> None:
    global _helper
    with _making:
        if _helper:
            _helper.stop()
        _helper = None


def start(number: int, words: str) -> Iterator[str]:
    """Lines of JSON, each one as soon as its step is done. ``number`` 0: all seven."""
    if not _turn.acquire(timeout=WAIT_SECONDS):
        raise Busy
    try:
        warm()
        helper = _helper
        assert helper and helper.program.stdin
        helper.stop_after(RUN_SECONDS)  # Also when nobody reads the lines: then the place is free again.
        helper.program.stdin.write(json.dumps({"extension": number, "words": words, "pause": PAUSE_ONE if number else PAUSE_ALL}) + "\n")
        helper.program.stdin.flush()
    except BaseException:
        stop()
        _turn.release()
        raise
    lines = _lines(helper)
    next(lines)  # Now its "finally" runs in every case.
    return lines


def _lines(helper: _Helper) -> Iterator[str]:
    done = False
    try:
        yield ""
        assert helper.program.stdout
        for line in helper.program.stdout:
            if line.strip() == "{}":
                done = True
                break
            yield line
    finally:
        if done:
            helper.stop_after(IDLE_SECONDS)
        else:  # The page was left in the middle, or the program fell over. The next run gets a new one.
            stop()
        _turn.release()
