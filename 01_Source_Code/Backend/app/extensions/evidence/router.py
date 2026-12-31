"""Officer-only review. Never send real photos or private capture details through this API."""
from base64 import b64encode
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException
from PIL import Image, ImageDraw
from pydantic import BaseModel, Field
from typing import Literal

from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.extensions import evidence, join
from app.extensions.escalation import hides_words
from app.security import AuthenticatedUser, require_officer, scrub_pii
from app.services.access import officer_case, require_may

router = APIRouter(tags=["extensions"])


class Decision(BaseModel):
    pair: str = Field(pattern=r"^[0-9a-f]{64}$")
    decision: Literal["accept", "reject", "request_more"]
    reason: str = Field(min_length=3, max_length=500)


def _png(image):
    buf = BytesIO()
    image.save(buf, "PNG")
    return buf.getvalue()


@router.get("/demo")
def demo(officer: AuthenticatedUser = Depends(require_officer), cfg: Settings = Depends(get_settings)):
    require_may(officer, "resolve")
    if not cfg.is_development_env():
        raise HTTPException(404)
    road = Image.new("RGB", (400, 300), "#94c8f4")
    draw = ImageDraw.Draw(road)
    draw.rectangle((0, 85, 400, 300), "#579954")
    draw.polygon([(160, 85), (240, 85), (400, 300), (0, 300)], "#646470")
    for y in range(98, 300, 35):
        draw.rectangle((196, y, 204, y+19), "white")
    broken = road.copy()
    ImageDraw.Draw(broken).ellipse((80, 196, 182, 253), "#201811", outline="#956949", width=5)
    result = []
    for image in (road, broken.crop((50, 38, 350, 263))):
        before, after = _png(broken), _png(image)
        case = dict(created_at="2026-02-01T10:00:00Z", geo_lat=19, geo_lng=77, location_precision="EXACT_CIVIC")
        data = evidence.assess(case, before, after, "2026-02-02T10:00:00Z", (19, 77), seen=False)
        if not data["suspicious"]:
            data["matched"].append("The dark patch on the left of the road is no longer visible.")
        result.append(dict(data, pair=evidence.pair_id(before, after),
                           before=b64encode(before).decode(), after=b64encode(after).decode()))
    return result


def _current(repo, case):
    def read(kind):
        row = repo.get_grievance_media_attachment(case["grievance_id"], kind)
        if row:
            return repo.read_attachment_bytes(row["storage_backend"], row["object_key"])
    before, after = read("before"), read("after")
    if not after:
        return dict(pair=None, verdict="more_evidence", matched=[], suspicious=[],
                    uncertain=["Please supply both photos."], decision=None)
    return evidence.review(repo, case, before or b'', after)


@router.get("/{gid}")
def current(gid: str, repo: DatabaseRepository = Depends(get_repo),
            officer: AuthenticatedUser = Depends(require_officer)):
    return _current(repo, officer_case(repo, gid, officer))


@router.post("/{gid}/decision")
def decide(gid: str, body: Decision, repo: DatabaseRepository = Depends(get_repo),
           officer: AuthenticatedUser = Depends(require_officer)):
    require_may(officer, "resolve")
    case = officer_case(repo, gid, officer)
    if len(body.reason.strip()) < 3:
        raise HTTPException(422, "Give a reason.")
    if _current(repo, case)["pair"] != body.pair:
        raise HTTPException(409, "Review the current photos first.")
    if body.decision == "accept" and join.doubtful(repo, gid):
        require_may(officer, "supervise")  # A desk does not clear its own doubtful photo.
    reason = "Protected case." if hides_words(case) else scrub_pii(body.reason)
    result = evidence.decide(repo, gid, body.pair, officer.user_id, body.decision, reason)
    if result["decision"]["decision"] != body.decision:
        raise HTTPException(409, "An officer has already decided.")
    return result
