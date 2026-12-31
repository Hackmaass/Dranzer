"""Extension 4 on real uploads: what holds a case, what only asks for more, and what happens to the private details."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import io
import json

from PIL import Image
import pytest

from app.extensions import join, store
from app.services.media_service import capture_details
from tests.test_known_gaps import submit
from tests.test_photo_proof import jpeg, street, upload

SPOT = (19.1530, 77.3050)


def with_details(image: Image.Image, *, taken: datetime | None = None, zone: str | None = "+00:00", spot=None) -> bytes:
    exif = Image.Exif()
    if taken:
        ifd = exif.get_ifd(0x8769)
        ifd[36867] = taken.strftime("%Y:%m:%d %H:%M:%S")
        if zone:
            ifd[36881] = zone
    if spot:
        gps = exif.get_ifd(34853)
        for tag, value, (plus, minus) in ((1, spot[0], "NS"), (3, spot[1], "EW")):
            gps[tag] = plus if value >= 0 else minus
            value = abs(value)
            gps[tag + 1] = (int(value), int(value * 60 % 60), round(value * 3600 % 60, 4))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=90, exif=exif)
    return out.getvalue()


@pytest.fixture()
def desk(login):
    return login("department_officer", department_id="D001")


@pytest.fixture()
def gid(client, citizen_headers, officer_headers):
    before = upload(client, citizen_headers, jpeg(street(1)))
    case = submit(
        client, citizen_headers, "Large pothole on main road", "C001", attachment_id=before,
        geo_lat=SPOT[0], geo_lng=SPOT[1], location_precision="EXACT_CIVIC",
    ).json()
    client.patch(f"/api/grievances/{case['grievance_id']}/status", headers=officer_headers, json={"status": "In Progress"})
    return case["grievance_id"]


def resolve(client, headers, gid, photo=None):
    body = {"status": "Resolved", "resolution_text": "Hole filled with asphalt"}
    if photo:
        body["after_attachment_id"] = upload(client, headers, photo)
    return client.patch(f"/api/grievances/{gid}/status", headers=headers, json=body)


def seen_by_officer(client, headers, gid):
    answer = client.get(f"/api/extensions/evidence/{gid}", headers=headers)
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_time_and_place_are_read_and_never_guessed():
    taken = datetime(2026, 12, 30, 9, 30, tzinfo=timezone.utc)
    at, place = capture_details(with_details(street(1), taken=taken, spot=SPOT))
    assert at == taken and place == pytest.approx(SPOT, abs=1e-4)
    # A phone here without a time zone means Indian time.
    assert capture_details(with_details(street(1), taken=taken, zone=None))[0] == taken - timedelta(hours=5, minutes=30)
    assert capture_details(jpeg(street(1))) == (None, None) and capture_details(b"no photo") == (None, None)
    assert capture_details(with_details(street(1), spot=(0.0, 0.0)))[1] is None, "0, 0 is an empty value, not a place"


def test_a_photo_from_the_place_and_after_the_complaint_is_plausible(client, desk, repo, gid):
    photo = with_details(street(1, repaired=True), taken=datetime.now(timezone.utc) + timedelta(minutes=2), spot=SPOT)
    assert resolve(client, desk, gid, photo).json()["status"] == "Resolved"
    review = seen_by_officer(client, desk, gid)
    assert review["verdict"] == "plausible" and len(review["matched"]) == 3


@pytest.mark.parametrize("details, words", [
    ({"spot": (19.30, 77.60)}, "300 metres"),
    ({"taken": datetime(2025, 1, 5, tzinfo=timezone.utc)}, "predates"),
])
def test_another_place_or_an_old_photo_holds_the_case(client, desk, officer_headers, repo, gid, details, words):
    assert resolve(client, desk, gid, with_details(street(1, repaired=True), **details)).json()["status"] == "In Review"
    assert words in " ".join(seen_by_officer(client, desk, gid)["suspicious"])
    assert resolve(client, desk, gid).status_code == 409


def test_a_photo_without_details_asks_for_more_but_does_not_hold(client, desk, repo, gid):
    assert resolve(client, desk, gid, jpeg(street(1, repaired=True))).json()["status"] == "Resolved"
    review = seen_by_officer(client, desk, gid)
    assert review["verdict"] == "more_evidence" and not review["suspicious"]
    assert any("time" in line for line in review["uncertain"]) and any("location" in line for line in review["uncertain"])
    assert "PHOTO_DETAILS_MISSING" in {row["action"] for row in repo.list_audit_logs(gid)}


def test_a_dark_photo_solves_nothing_but_an_officer_can_check_on_the_spot(client, desk, repo, gid):
    from app.services.case_lifecycle import pass_claim

    assert resolve(client, desk, gid, jpeg(Image.new("RGB", (400, 300), (8, 8, 8)))).json()["status"] == "In Review"
    assert join.must_wait(repo, gid) and pass_claim(repo, repo.get_grievance(gid), "Repaired") is None, "no machine passes it on"
    assert seen_by_officer(client, desk, gid)["suspicious"] == [], "dark is no sign of cheating"
    assert resolve(client, desk, gid).json()["status"] == "Resolved"


def test_the_private_details_are_used_once_and_never_shown(client, desk, repo, gid):
    photo = with_details(street(1, repaired=True), taken=datetime.now(timezone.utc) + timedelta(minutes=2), spot=SPOT)
    attachment = upload(client, desk, photo)
    assert store.get(repo, join.DETAILS, attachment)["data"]
    answer = client.patch(f"/api/grievances/{gid}/status", headers=desk, json={
        "status": "Resolved", "resolution_text": "Hole filled", "after_attachment_id": attachment})
    assert answer.json()["status"] == "Resolved"
    assert store.get(repo, join.DETAILS, attachment)["data"] == {}
    kept = json.dumps([row["data"] for kind in (join.REVIEW, "evidence", join.DETAILS) for row in store.find(repo, kind)])
    assert "19.15" not in kept and "77.30" not in kept


def test_nothing_is_kept_from_a_photo_of_a_citizen(client, citizen_headers, repo):
    upload(client, citizen_headers, with_details(street(4), taken=datetime.now(timezone.utc), spot=SPOT))
    assert store.find(repo, join.DETAILS) == []


def test_only_a_supervisor_accepts_a_doubtful_photo(client, desk, officer_headers, gid):
    assert resolve(client, desk, gid, with_details(street(1, repaired=True), spot=(19.30, 77.60))).json()["status"] == "In Review"
    pair = seen_by_officer(client, desk, gid)["pair"]
    say = {"pair": pair, "decision": "accept", "reason": "I called the team and looked at the place"}
    path = f"/api/extensions/evidence/{gid}/decision"
    assert client.post(path, headers=desk, json=say).status_code == 403
    assert resolve(client, desk, gid).status_code == 409
    assert client.post(path, headers=officer_headers, json=say).status_code == 200
    assert resolve(client, desk, gid).json()["status"] == "Resolved"


def test_a_rejected_photo_holds_the_case_until_there_is_a_new_one(client, desk, officer_headers, repo, gid):
    photo = upload(client, desk, jpeg(street(1, repaired=True)))
    client.patch(f"/api/grievances/{gid}/status", headers=desk, json={"status": "In Review", "after_attachment_id": photo})
    pair = seen_by_officer(client, desk, gid)["pair"]
    said = client.post(f"/api/extensions/evidence/{gid}/decision", headers=officer_headers, json={
        "pair": pair, "decision": "request_more", "reason": "Please show the whole road"})
    assert said.status_code == 200
    assert resolve(client, desk, gid).status_code == 409
    assert resolve(client, desk, gid, jpeg(street(7))).json()["status"] == "Resolved"
