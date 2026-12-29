"""An old photo is no proof of a new repair. The check uses no AI."""

from __future__ import annotations

import base64
import io
import json
import random
import time

from PIL import Image, ImageDraw, ImageEnhance, ImageOps
import pytest

from app.agents import case_officer
from app.services import webhook_service
from app.services.media_service import fingerprint_of, same_picture
from tests.fake_ai import use_fake_gemini
from tests.test_case_officer import agent, alerts, steps  # noqa: F401
from tests.test_delivery import SECRET, _routine
from tests.test_everyone_confirms import person, report_it


def street(seed: int, *, repaired: bool = False) -> Image.Image:
    """A made-up street with many details. ``repaired``: the same view, but the hole is gone."""
    dice = random.Random(seed)
    image = Image.new("RGB", (640, 480))
    for y in range(480):
        ImageDraw.Draw(image).line((0, y, 640, y), fill=(60 + y // 4, 70 + y // 4, 90 + y // 5))
    draw = ImageDraw.Draw(image)
    for _ in range(40):
        x, y, tone = dice.randrange(600), dice.randrange(440), dice.randrange(20, 235)
        draw.rectangle((x, y, x + dice.randrange(30, 160), y + dice.randrange(30, 120)), fill=(tone, tone, tone))
    draw.ellipse((220, 180, 420, 330), fill=(125, 125, 125) if repaired else (8, 8, 8))
    return image


def jpeg(image: Image.Image, quality: int = 85) -> bytes:
    out = io.BytesIO()
    image.save(out, "JPEG", quality=quality)
    return out.getvalue()


BEFORE, AFTER = jpeg(street(1)), jpeg(street(1, repaired=True))


# ------------------------------------------------------------------ the comparison
@pytest.mark.parametrize(
    "copy",
    [
        BEFORE,
        jpeg(street(1), 35),
        jpeg(street(1).resize((320, 240))),
        jpeg(ImageOps.mirror(street(1))),
        jpeg(ImageEnhance.Brightness(street(1)).enhance(0.8)),
    ],
    ids=["same file", "saved again", "smaller", "mirrored", "darker"],
)
def test_a_copy_is_the_same_picture(copy):
    assert same_picture(fingerprint_of(copy), fingerprint_of(BEFORE))


def test_the_same_view_after_a_real_repair_is_a_new_picture():
    assert not same_picture(fingerprint_of(AFTER), fingerprint_of(BEFORE))


def test_other_places_and_empty_pictures_never_match():
    prints = [fingerprint_of(jpeg(street(seed))) for seed in range(2, 22)]
    assert not [1 for a in range(20) for b in range(a) if same_picture(prints[a], prints[b])]
    grey = fingerprint_of(jpeg(Image.new("RGB", (300, 200), (90, 90, 90))))
    assert not same_picture(grey, grey)  # A wall or a dark photo proves nothing, and accuses nobody.
    assert not same_picture("", "") and not same_picture("broken", prints[0])


# ------------------------------------------------------------------ a person sends it
def upload(client, headers, photo):
    answer = client.post("/api/media/upload", headers=headers, files={"file": ("p.jpg", photo, "image/jpeg")})
    assert answer.status_code == 200, answer.text
    return answer.json()["attachment_id"]


def resolves(client, headers, gid, photo):
    return client.patch(f"/api/grievances/{gid}/status", headers=headers, json={
        "status": "Resolved", "resolution_text": "Pothole filled", "after_attachment_id": upload(client, headers, photo),
    })


def lines(repo, gid, action="PHOTO_USED_BEFORE"):
    return [row for row in repo.list_audit_logs(gid) if row["action"] == action]


@pytest.fixture()
def gid(client, citizen_headers):
    return report_it(client, citizen_headers, attachment_id=upload(client, citizen_headers, BEFORE))


def test_the_photo_from_before_is_refused_and_the_supervisor_hears_it(client, officer_headers, repo, gid):
    answer = resolves(client, officer_headers, gid, jpeg(street(1), 50))
    assert answer.status_code == 409 and "before the repair" in answer.json()["detail"]
    case = repo.get_grievance(gid)
    assert case["status"] == "In Review" and not case.get("after_image_url")
    assert lines(repo, gid)[0]["actor"] == "AI_SYSTEM" and alerts(repo, gid)
    # Nobody is stuck: a new photo of the same view is fine.
    assert resolves(client, officer_headers, gid, AFTER).status_code == 200


def test_a_repair_photo_counts_once_and_other_peoples_cases_are_not_named(client, officer_headers, citizen_headers, repo, gid):
    assert resolves(client, officer_headers, gid, AFTER).status_code == 200
    other = report_it(client, citizen_headers, "Garbage dumped in the open plot", "C007", broad_location_locality="Itwara")
    answer = resolves(client, officer_headers, other, AFTER)
    assert answer.status_code == 409 and gid in answer.json()["detail"]
    repo.update_grievance(gid, {"sensitive": True})
    assert gid not in resolves(client, officer_headers, other, AFTER).json()["detail"]


def test_after_a_dispute_the_old_repair_photo_is_not_enough(client, officer_headers, citizen_headers, gid):
    resolves(client, officer_headers, gid, AFTER)
    client.post(f"/api/grievances/{gid}/dispute", headers=citizen_headers, json={"action": "dispute", "reason": "Still broken"})
    assert "earlier repair" in resolves(client, officer_headers, gid, AFTER).json()["detail"]


def test_one_repair_of_two_linked_reports_may_use_one_photo(client, officer_headers, repo, gid):
    other = report_it(client, person(client, "+919811111119"))
    assert repo.get_grievance(other)["duplicate_group_id"]
    assert resolves(client, officer_headers, gid, AFTER).status_code == 200
    assert resolves(client, officer_headers, other, AFTER).status_code == 200


def test_a_photo_from_before_this_check_existed_is_still_compared(client, officer_headers, repo, gid):
    photo = repo.get_grievance_media_attachment(gid, "before")
    if repo._pool is None:
        repo._media_attachments[str(photo["attachment_id"])]["fingerprint"] = None
    else:
        with repo._connection() as conn:
            conn.execute("UPDATE media_attachments SET fingerprint = NULL")
    assert resolves(client, officer_headers, gid, BEFORE).status_code == 409


def test_the_field_worker_is_asked_for_a_new_photo(client, citizen_headers, officer_headers, repo, login, gid):
    worker, headers = login("field_worker", department_id="D001", want="both")
    client.patch(f"/api/grievances/{gid}/field-worker", headers=officer_headers, json={"officer_id": worker["officer_id"]})

    def done(photo):
        return client.post(f"/api/field/cases/{gid}/done", headers=headers, json={"note": "Filled", "after_attachment_id": upload(client, headers, photo)})

    assert done(BEFORE).status_code == 409 and lines(repo, gid)
    assert done(AFTER).status_code == 200


# ------------------------------------------------------------------ the computer of a department sends it
def department(client, repo, gid, words="Pothole filled with asphalt.", photo=None):
    order = next(o for o in repo.list_work_orders(gid) if o["dispatch_status"] != "HELD_FOR_OFFICER")
    body = json.dumps({"summary": words, **({"photo": photo if isinstance(photo, str) else base64.b64encode(photo).decode()} if photo else {})}).encode()
    now = str(int(time.time()))
    answer = client.post(
        f"/api/webhooks/work-orders/{order['work_order_id']}/complete", content=body,
        headers={"X-Nivaran-Timestamp": now, "X-Nivaran-Signature": webhook_service.sign_webhook(body, now, SECRET)},
    )
    case_officer.finish()
    return answer


@pytest.fixture()
def started(client, officer_headers, settings, monkeypatch, gid):
    monkeypatch.setattr(settings, "work_order_webhook_secret", SECRET)
    client.patch(f"/api/grievances/{gid}/status", headers=officer_headers, json={"status": "In Progress"})
    return gid


def test_a_department_can_send_a_photo_and_the_citizen_sees_it(client, citizen_headers, repo, started):
    assert department(client, repo, started, photo=AFTER).json()["status"] == "Resolved"
    seen = client.get(f"/api/grievances/{started}", headers=citizen_headers).json()
    assert seen["after_image_url"]
    assert client.get(seen["after_image_url"], headers=citizen_headers).status_code == 200


def test_without_the_agent_an_old_photo_leaves_the_case_open_and_alerts(client, repo, started):
    answer = department(client, repo, started, photo=BEFORE)
    assert answer.status_code == 200 and answer.json()["status"] == "In Progress"
    assert lines(repo, started) and alerts(repo, started) and not repo.get_grievance(started).get("after_image_url")


def test_the_agent_sends_an_old_photo_back_and_then_calls_a_person(agent, client, repo, started):  # noqa: F811
    department(client, repo, started, photo=BEFORE)
    assert steps(repo, started) == ["ask_for_proof"]
    says = lines(repo, started, "AGENT_ASK_FOR_PROOF")[0]["decision_summary"]
    assert "photo is not new" in says and "before the repair" in says
    department(client, repo, started, photo=BEFORE)
    assert steps(repo, started) == ["ask_for_proof", "brief_human"] and alerts(repo, started)
    assert repo.get_grievance(started)["status"] == "In Progress"


@pytest.mark.parametrize("sees,expected,status", [
    ("not_fixed", ["check_photos", "ask_for_proof"], "In Progress"), ("fixed", ["check_photos", "pass_to_citizen"], "Resolved"),
    ("?", ["check_photos", "pass_to_citizen"], "Resolved"),
])
def test_the_agent_looks_at_a_new_photo_before_the_citizen_is_told(  # noqa: F811
    agent, client, repo, settings, monkeypatch, started, sees, expected, status
):
    case_officer.finish()
    use_fake_gemini(monkeypatch, settings, answer=lambda call: json.dumps({"repair": sees}) if "REPAIR CHECK" in str(call["contents"])
                    else json.dumps({"tool": "pass_to_citizen", "reason": "Looks good."}))
    department(client, repo, started, photo=AFTER)
    assert [step for step in steps(repo, started) if step != "step_refused"] == expected
    assert repo.get_grievance(started)["status"] == status


@pytest.mark.parametrize("photo", ["not a photo", base64.b64encode(b"%PDF-1.4 hello").decode()])
def test_something_else_than_a_photo_is_refused_and_can_be_sent_again(client, repo, started, photo):
    assert department(client, repo, started, photo=photo).status_code in (400, 422)
    assert department(client, repo, started, photo=AFTER).json()["status"] == "Resolved"


def test_a_repeated_message_saves_no_second_photo(client, repo, started):
    department(client, repo, started, photo=AFTER)
    assert department(client, repo, started, photo=AFTER).json()["repeated"]
    assert not lines(repo, started)


def test_without_an_ai_the_agent_does_not_say_that_it_compared(agent, client, repo, started):  # noqa: F811
    department(client, repo, started, photo=AFTER)
    says = lines(repo, started, "AGENT_CHECK_PHOTOS")[0]["decision_summary"]
    assert "I compared" not in says and "no AI" in says
