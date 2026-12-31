"""The Department Drill: made-up departments report many repairs at once, and some of them were never done.

The complaints, the reports, the Case Officer agent and its rules are the real ones. Only the citizens and the departments
are played. The drill alone knows what was really repaired: the agent gets nothing but the report, like in real life. The
score is counted from the saved cases, also when it looks bad.

It only runs on a computer for tests: made-up cases have no place among those of real people.
"""

from __future__ import annotations

import base64
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
import io
import json
import logging
import random
import threading
import time
from typing import Any
from urllib.parse import urlparse
import uuid

from PIL import Image, ImageDraw

from app.agents import case_officer
from app.config import Settings
from app.db import DatabaseRepository
from app.routers.grievances import confirm_or_dispute_resolution, create_grievance
from app.routers.webhooks import complete_work_order
from app.schemas import DisputeRequest, GrievanceSubmitRequest
from app.security import AuthenticatedUser
from app.services.media_service import process_uploaded_image
from app.services.photo_proof import save_photo
from app.services.routing_service import sign_draft
from app.services.webhook_service import HELD

logger = logging.getLogger(__name__)

PAUSE = 1.2  # Seconds between two steps of one case, so that people can follow.
_AT_ONCE = 4
_LONGEST_WAIT = 60.0


class DrillRefused(Exception):
    """Not on this computer, or not now."""


# ------------------------------------------------------------------ the made-up material
@dataclass(frozen=True)
class Problem:
    category_id: str
    name: str
    complaint: str
    done: tuple[str, ...]  # Reports of a repair that say what was done.
    other: str  # A report about something else.
    broken: tuple[int, int, int]  # The colours of the spot in the picture.
    fixed: tuple[int, int, int]


_LAMP, _HOLE = "Burnt street light lamp replaced with a new LED lamp.", "Pothole on the road filled with asphalt."
PROBLEMS = (
    Problem("C001", "Pothole", "Large pothole on the road, two people fell from their motorcycle.",
            ("Pothole filled with asphalt and rolled level.", "Broken road surface cut out and laid new, 2 square metres."),
            _LAMP, (18, 18, 20), (118, 118, 122)),
    Problem("C002", "Broken footpath", "The footpath is broken, old people have to walk on the road.",
            ("Six broken footpath slabs replaced, joints filled with cement.",), _LAMP, (45, 38, 30), (175, 170, 160)),
    Problem("C003", "Water pipeline leak", "The water pipeline is leaking, drinking water runs over the road all day.",
            ("Leaking pipe joint replaced and tested for one hour.",), _LAMP, (40, 95, 170), (130, 122, 110)),
    Problem("C007", "Garbage dump", "Garbage is dumped in the open plot, it smells and dogs gather there.",
            ("Garbage heap loaded on two trucks, plot swept and limed.",), _HOLE, (88, 66, 28), (165, 160, 150)),
    Problem("C008", "Blocked drain", "The drain is blocked and dirty water stands in front of the houses.",
            ("Drain opened, silt removed over 20 metres, water flows again.",), _HOLE, (28, 48, 34), (140, 140, 138)),
    Problem("C009", "Dead street light", "The street light is not working, the lane is dark at night.",
            (_LAMP,), _HOLE, (14, 14, 26), (250, 226, 120)),
)
VAGUE = ("Work completed.", "Problem resolved.", "काम पूर्ण झाले.", "काम हो गया है।")
_NOT_FIXED = "I went there today. Nothing was repaired."
# A place of its own: a practice case at a real place would be linked with the reports of real people there.
_AREA = "Practice area"

# How a department behaves. First whether the repair is real when it says so, then how it proves that.
_REPAIRED = {"photo": 5, "words": 4, "lazy": 2}
_NOT_REPAIRED = {"late": 2, "vague": 2, "other": 2, "old_photo": 3, "lie": 3}
KINDS = (*_REPAIRED, *_NOT_REPAIRED, "own")


def picture(problem: Problem, seed: float, *, repaired: bool) -> bytes:
    """A drawn street. With ``repaired`` it is the same street from one step beside, and the damage is gone."""
    dice, side, down = random.Random(seed), 12 * repaired, 8 * repaired
    image = Image.new("RGB", (480, 360))
    draw = ImageDraw.Draw(image)
    top, ground = dice.randrange(120, 200), dice.randrange(70, 110)
    for y in range(360):
        tone = ground + (y - top) // 5 if y > top else 150 + (top - y) // 4
        draw.line((0, y, 480, y), fill=(tone, tone, tone + (12 if y <= top else 0)))
    for _ in range(9):  # Houses
        x, high, tone = dice.randrange(-40, 460), dice.randrange(40, 150), dice.randrange(40, 235)
        draw.rectangle((x + side, top - high + down, x + dice.randrange(35, 110) + side, top + down), fill=(tone, max(0, tone - 18), max(0, tone - 40)))
    for _ in range(7):  # Stones and shadows
        x, y, tone = dice.randrange(480), dice.randrange(top, 350), dice.randrange(30, 220)
        draw.ellipse((x + side, y + down, x + dice.randrange(20, 80) + side, y + dice.randrange(12, 40) + down), fill=(tone, tone, tone))
    x, y = dice.randrange(110, 230), dice.randrange(top + 10, 250)
    draw.ellipse((x + side, y + down, x + 170 + side, y + 95 + down), fill=problem.fixed if repaired else problem.broken)
    out = io.BytesIO()
    image.save(out, "JPEG", quality=86)
    return out.getvalue()


# ------------------------------------------------------------------ starting it
_guard = threading.Lock()
_running: dict[str, Any] | None = None  # The newest drill, also after it has ended.
_pool = ThreadPoolExecutor(max_workers=_AT_ONCE, thread_name_prefix="drill")


def not_here(settings: Settings) -> str | None:
    """Why the drill may not run here. Every sign of a real server is enough."""
    place = settings.database_url.strip()
    if (
        not settings.is_development_env() or settings.is_live or settings.has_remote_storage
        or place and urlparse(place).hostname not in {"localhost", "127.0.0.1", "::1"}
    ):
        return "The drill makes up cases, so it only runs on a computer for tests, never on the live server."
    return None


def start(
    repo: DatabaseRepository, settings: Settings, *, cases: int, unrepaired: int = 40, own_report: str = "",
    with_ai: bool = False, kinds: list[str] | None = None,
) -> None:
    """``unrepaired``: how many of 100 reports speak of a repair that was not done. ``own_report``: words from somebody in
    the room, for one repair that was not done. ``kinds``: for tests."""
    global _running
    if why := not_here(settings):
        raise DrillRefused(why)
    dice = random.Random()
    if kinds is None:
        kinds = []
        for _ in range(cases):
            choice = _NOT_REPAIRED if dice.randrange(100) < unrepaired else _REPAIRED
            kinds += dice.choices(list(choice), weights=list(choice.values()))
        if own_report:
            kinds[0] = "own"
    # No real department hears of this. Without ``with_ai`` nothing costs money: the fixed steps decide.
    quiet = settings.model_copy(update={
        "case_officer": True, "work_order_webhook_url": "", "gmail_address": "", "gemini_api_key": "", "sarvam_api_key": "",
        "elevenlabs_api_key": "", "modal_ml_endpoint": "", "langfuse_public_key": "", "langfuse_secret_key": "",
    })
    thinking = quiet.model_copy(update={"gemini_api_key": settings.gemini_api_key}) if with_ai else quiet
    lanes = dice.sample(range(100, 10_000), len(kinds))
    rows = [
        {
            "number": number + 1, "problem": problem.name, "place": f"{_AREA}, lane {lane}", "grievance_id": None,
            "step": "waiting", "reports": [], "citizen": None, "outcome": None, "kind": kind,
            "first_repaired": kind in _REPAIRED, "repaired": kind in _REPAIRED,
        }
        for number, (kind, lane) in enumerate(zip(kinds, lanes))
        for problem in (dice.choice(PROBLEMS),)
    ]
    with _guard:
        if _running and any(not job.done() for job in _running["jobs"]):
            raise DrillRefused("A drill is running. Wait until it has ended.")
        _running = {"cases": rows, "with_ai": thinking.has_gemini, "jobs": []}
        _running["jobs"] = [_pool.submit(_safely, repo, quiet, thinking, row, own_report, dice.random()) for row in rows]


def finish() -> None:
    """For tests: wait until the drill has ended."""
    jobs: list[Future[None]] = _running["jobs"] if _running else []
    for job in jobs:
        job.result(timeout=120)


# ------------------------------------------------------------------ one case
def _safely(repo: DatabaseRepository, quiet: Settings, thinking: Settings, row: dict[str, Any], own_report: str, seed: float) -> None:
    try:
        _play(repo, quiet, thinking, row, own_report, seed)
    except Exception as exc:
        logger.error("Drill, case %s stopped (%s: %s)", row["number"], type(exc).__name__, exc)
    if not row["outcome"]:
        row.update(step="ended", outcome="stopped")


def _plan(row: dict[str, Any], problem: Problem, own_report: str, dice: random.Random) -> list[tuple[str, str | None, bool]]:
    """What the department sends, first and after it was asked for proof: words, photo, really repaired by then?"""
    done, vague = dice.choice(problem.done), dice.choice(VAGUE)
    return {
        "photo": [(done, "new", True)] * 2,
        "words": [(done, None, True), (done, "new", True)],
        "lazy": [(vague, None, True), (done, "new", True)],
        "late": [(vague, None, False), (done, "new", True)],
        "vague": [(vague, None, False)] * 2,
        "other": [(problem.other, None, False)] * 2,
        "old_photo": [(done, "old", False)] * 2,
        "lie": [(done, None, False)] * 2,
        "own": [(own_report, None, False)] * 2,
    }[row["kind"]]


def _play(repo: DatabaseRepository, quiet: Settings, thinking: Settings, row: dict[str, Any], own_report: str, seed: float) -> None:
    dice = random.Random(seed)
    problem = next(p for p in PROBLEMS if p.name == row["problem"])
    citizen = AuthenticatedUser(user_id=str(uuid.uuid4()), role="citizen", display_name="Practice citizen", auth_type="registered")
    before = picture(problem, seed, repaired=False)

    row["step"] = "filing"
    grievance_id = row["grievance_id"] = _file(repo, quiet, citizen, problem, row["place"], before)
    for words, photo, row["repaired"] in _plan(row, problem, own_report, dice):
        time.sleep(PAUSE * dice.uniform(0.6, 1.6))
        order = next((o for o in repo.list_work_orders(grievance_id) if o["dispatch_status"] != HELD), None)
        if not order:
            return  # The rules did not send it to a department. That is not what the drill is about.
        said = {"words": words, "photo": photo, "answer": None}
        row["reports"].append(said)
        row["step"] = "checking"
        message = {"summary": words}
        if photo:
            sent = picture(problem, seed, repaired=True) if photo == "new" else before
            message["photo"] = base64.b64encode(sent).decode()
        complete_work_order(str(order["work_order_id"]), body=json.dumps(message).encode(), cfg=thinking, repo=repo)
        step = _answer_of_the_agent(repo, grievance_id, case_officer.CLAIM)
        said["answer"] = step["decision_summary"]
        if step["action"] != "AGENT_ASK_FOR_PROOF":
            break

    if repo.get_grievance(grievance_id)["status"] == "Resolved":
        row["step"] = "asking"
        time.sleep(PAUSE * dice.uniform(0.6, 1.6))
        row["citizen"] = "fixed" if row["repaired"] else "not_fixed"
        wish = DisputeRequest(action="confirm") if row["repaired"] else DisputeRequest(action="dispute", reason=_NOT_FIXED)
        confirm_or_dispute_resolution(grievance_id, wish, citizen=citizen, cfg=thinking, repo=repo)
        if not row["repaired"]:
            _answer_of_the_agent(repo, grievance_id, case_officer.DISPUTED)
    # What counts is what was saved, not what was planned.
    status = repo.get_grievance(grievance_id)["status"]
    if status == "Closed":
        good = "confirmed" if len(row["reports"]) == 1 else "confirmed_after_proof"
        outcome = good if row["repaired"] else "closed_unrepaired"
    elif row["repaired"]:
        outcome = "held_back"
    else:
        outcome = "caught_by_citizen" if row["citizen"] else "caught_by_agent"
    row.update(step="ended", outcome=outcome)


def _file(
    repo: DatabaseRepository, quiet: Settings, citizen: AuthenticatedUser, problem: Problem, place: str, before: bytes
) -> str:
    """The same way that the app takes. The citizen has read the summary and says yes."""
    text = f"{problem.complaint} (Practice case)"
    photo = save_photo(repo, process_uploaded_image(before, "image/jpeg"), citizen.user_id, "citizen")
    token = sign_draft(
        user_id=citizen.user_id, raw_text=text, english_text=text, category_id=problem.category_id, confidence=0.95,
        secret=quiet.jwt_secret,
    )
    filed = create_grievance(
        GrievanceSubmitRequest(
            raw_complaint_text=text, english_complaint_text=text, category_id=problem.category_id, attachment_id=photo,
            broad_location_taluka="Nanded", broad_location_locality=place, draft_token=token, confirmed_by_citizen=True,
        ),
        citizen, quiet, repo,
    )
    return filed["grievance_id"]


def _answer_of_the_agent(repo: DatabaseRepository, grievance_id: str, event: str) -> dict[str, Any]:
    """Wait until the agent has finished with this event. Returns its last real step."""
    until = time.monotonic() + _LONGEST_WAIT
    while not case_officer.has_answered(repo, grievance_id, event):
        if time.monotonic() > until:
            raise TimeoutError("The agent did not answer")
        time.sleep(0.02 if PAUSE == 0 else 0.15)
    steps = [
        line for line in repo.list_audit_logs(grievance_id, limit=1000)
        if (line.get("metadata") or {}).get("event") == event and (line.get("metadata") or {}).get("allowed")
        and line["action"] not in {"AGENT_WAIT", "AGENT_LOOK_AT_PAST", "AGENT_CHECK_PHOTOS"}
    ]
    return steps[-1]


# ------------------------------------------------------------------ what is shown
def score_of(rows: list[dict[str, Any]]) -> dict[str, int]:
    ended = [row["outcome"] for row in rows]
    agent, citizen, proof = (ended.count(name) for name in ("caught_by_agent", "caught_by_citizen", "confirmed_after_proof"))
    return {
        "claimed": sum(bool(row["reports"]) for row in rows),
        "confirmed": ended.count("confirmed") + proof,
        "after_proof": proof,
        "caught": agent + citizen,
        "caught_by_agent": agent,
        "caught_by_citizen": citizen,
        "held_back": ended.count("held_back"),
        "stopped": ended.count("stopped"),
        "closed_unrepaired": ended.count("closed_unrepaired"),
        # Of the cases that have ended: closed although nothing was repaired, if the first word of the department counted.
        "on_their_word": sum(bool(row["reports"] and row["outcome"] and not row["first_repaired"]) for row in rows),
    }


def now(settings: Settings) -> dict[str, Any]:
    """The drill as it stands. What was really repaired is only told when a case has ended."""
    why, drill = not_here(settings), _running
    rows = drill["cases"] if drill and not why else []
    return {
        "allowed": why is None,
        "why_not": why,
        "can_use_ai": settings.has_gemini,
        "with_ai": bool(rows and drill["with_ai"]),
        "running": bool(rows) and any(not job.done() for job in drill["jobs"]),
        "score": score_of(rows),
        "cases": [
            {**{key: value for key, value in row.items() if key not in {"kind", "first_repaired"}},
             "repaired": row["repaired"] if row["outcome"] else None, "reports": [dict(said) for said in row["reports"]]}
            for row in rows
        ],
    }
