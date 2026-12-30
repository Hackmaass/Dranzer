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
RUN_SECONDS = 90.0  # All seven take about ten. After this time the program is stopped.
IDLE_SECONDS = 600.0
WAIT_SECONDS = 25.0  # So long a second person waits for the first.
# Only what a program needs to start. Everything else of this server stays here.
_NEEDED = ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "LANG", "LD_LIBRARY_PATH")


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
        helper.program.stdin.write(json.dumps({"extension": number, "words": words}) + "\n")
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
