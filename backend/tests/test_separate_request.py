"""A public problem told after a protected report: its own empty draft, and nothing that points back to the report."""

from __future__ import annotations

import json

import pytest

from app.security import decode_access_token, to_auth_uuid
from app.services import geo_service
from tests.test_chat import Talk, buttons, photo

BOTH = "The streetlight is broken and someone follows me home every night, zebrasecret"
LIGHT = "The streetlight near the bus stand in Bhokar is not working for four days"


@pytest.fixture()
def talk(client, citizen_headers, tmp_path, monkeypatch) -> Talk:
    monkeypatch.chdir(tmp_path)
    return Talk(client, citizen_headers, "en")


def protected(talk: Talk, text: str = BOTH) -> dict:
    """The whole protected report. Help comes with the first answer."""
    first = talk.say(text)
    assert first["help"] and "112" in str(first["help"])
    for _ in range(4):
        if first.get("draft"):
            break
        first = talk.tap("taluka:Nanded") if any(b.startswith("taluka:") for b in buttons(first)) else talk.tap("elsewhere")
    assert first["draft"]["private"]
    return talk.tap("yes")


def finish(talk: Talk, reply: dict) -> dict:
    for _ in range(4):
        if reply.get("draft"):
            return reply
        reply = talk.tap("taluka:Bhokar") if any(b.startswith("taluka:") for b in buttons(reply)) else talk.tap("unknown")
    raise AssertionError(reply)


def test_the_light_goes_alone_and_nothing_points_back(client, talk, officer_headers, login, repo, settings, caplog):
    filed = protected(talk)
    assert buttons(filed) == ["separate"] and len(talk.cases()) == 1  # Offered, not done.
    secret = talk.cases()[0]
    assert secret["sensitive"]

    asked = talk.tap("separate")
    assert not asked.get("draft") and not asked.get("needs") and len(talk.cases()) == 1
    card = finish(talk, talk.say(LIGHT))["draft"]
    assert card["name_hidden"] and not card["private"] and "zebra" not in str(card) and "bus stand" in card["place"]
    caplog.clear()
    talk.tap("yes")
    light, = [c for c in talk.cases() if c["grievance_id"] != secret["grievance_id"]]
    assert not light["sensitive"] and light["category_id"] == "C009"
    row = repo.get_grievance(light["grievance_id"])
    assert row["raw_complaint_text"] == card["sent"], "The card did not show every word that is sent"
    centre = geo_service.TALUKA_CENTROIDS["Bhokar"]  # Only the middle of the taluka, never where the phone is.
    assert (row["geo_lat"], row["geo_lng"]) == tuple(centre) and not row.get("duplicate_group_id")

    desk = login("department_officer", department_id=row["department_id"])
    marks = ("zebrasecret", "follows me", secret["grievance_id"], "Asha")
    seen = [client.get(url, headers=desk) for url in (
        "/api/admin/queue", f"/api/admin/grievances/{light['grievance_id']}/full", "/api/audit-logs", "/api/admin/duplicates",
        "/api/admin/notifications", "/api/admin/work-orders", "/api/admin/analytics", "/api/admin/performance", "/api/admin/sla-alerts",
        "/api/admin/supervisor-alerts", "/api/admin/outreach-status", "/api/admin/hotspots", "/api/extensions/hotspots/", "/api/extensions/tasks", "/api/extensions/escalation", "/api/extensions/silence", f"/api/extensions/messages/department/{light['grievance_id']}")]
    assert light["grievance_id"] in seen[0].text and seen[1].status_code == 200
    assert {answer.status_code for answer in seen} <= {200, 403}, [(a.url.path, a.status_code) for a in seen]
    for answer in seen:
        assert not [m for m in marks if m in answer.text], answer.url
    assert client.get(f"/api/admin/grievances/{secret['grievance_id']}/full", headers=desk).status_code in (403, 404)
    owner = to_auth_uuid(decode_access_token(talk.headers["Authorization"].split()[1], settings).user_id)
    assert owner not in "".join(answer.text for answer in seen), "The same owner id would join the two"
    assert "zebrasecret" not in caplog.text
    orders = json.dumps([o for o in repo.list_notifications() if o["grievance_id"] == light["grievance_id"]], default=str)
    assert not [m for m in marks if m in orders]


def test_no_photo_or_place_of_the_report_goes_along(client, talk, repo):
    talk.send(attachment_id=photo(client, talk.headers))
    protected(talk)
    talk.tap("separate")
    card = finish(talk, talk.say("The streetlight is not working"))["draft"]
    assert not card["photo"] and card["taluka_id"] == "Bhokar"


def test_declining_it_changes_nothing_and_a_second_tap_files_nothing(talk):
    protected(talk)
    before = talk.cases()
    assert talk.say("no thanks") and talk.cases() == before
    protected_again = talk.tap("separate")  # An old button: still only an empty draft.
    assert not protected_again.get("draft") and talk.cases() == before


def test_the_same_yes_twice_files_one_request(client, talk):
    protected(talk)
    talk.tap("separate")
    finish(talk, talk.say(LIGHT))
    body = {"message_id": "same-yes-0001", "language": "en", "button": "yes"}
    for _ in range(2):
        assert client.post("/api/chat", headers=talk.headers, json=body).status_code == 200
    assert len(talk.cases()) == 2


@pytest.mark.parametrize("when", ["first", "later"])
def test_a_threat_in_the_separate_request_is_protected_again(talk, when):
    protected(talk)
    talk.tap("separate")
    if when == "later":
        finish(talk, talk.say(LIGHT))
    answer = talk.say("A man follows me and threatens me there")
    assert "112" in str(answer["help"])
    for _ in range(4):
        if answer.get("draft"):
            break
        answer = talk.tap("taluka:Bhokar")
    assert answer["draft"]["private"] and "sent" not in {k for k, v in answer["draft"].items() if v}
    talk.tap("yes")
    assert all(c["sensitive"] for c in talk.cases()) and len(talk.cases()) == 2


def test_the_other_order_and_a_spoken_report_get_the_offer(talk, monkeypatch):
    talk.say("The streetlight near the bus stand in Bhokar is not working")
    answer = talk.say("And someone follows me home there")
    while not answer.get("draft"):
        answer = talk.tap("taluka:Bhokar") if any(b.startswith("taluka:") for b in buttons(answer)) else talk.tap("unknown")
    assert answer["draft"]["private"]
    assert buttons(talk.tap("yes")) == ["separate"]


def test_no_offer_when_switched_off_or_without_a_report(talk, settings):
    assert "separate" not in buttons(finish(talk, talk.say(LIGHT)))
    assert "separate" not in buttons(talk.tap("yes"))
    settings.separate_request_enabled = False
    assert buttons(protected(talk)) == []
    before = len(talk.cases())
    talk.tap("separate")
    assert talk.helper.get("draft") is None and len(talk.cases()) == before


def test_other_channels_never_offer_it(client, talk, settings, repo):
    """A message shows up on a locked phone."""
    from app.schemas import ChatRequest
    from app.services import chat_service

    user = decode_access_token(talk.headers["Authorization"].split()[1], settings)
    n = iter(range(100, 200))

    def ask(**said):
        turn = chat_service.answer(ChatRequest(message_id=f"channel-{next(n)}", language="en", **said), user, settings, repo, in_app=False)
        return [m for m in turn["messages"] if m["from"] == "helper"][-1]

    reply = ask(text=BOTH)
    while not reply.get("draft"):
        reply = ask(button="taluka:Nanded")
    assert not ask(button="yes").get("buttons")
    ask(button="separate")
    assert not repo.get_chat(to_auth_uuid(user.user_id))[1]["draft"]
