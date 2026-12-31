"""Regression checks for the actual API, not just the category table."""
from datetime import datetime, timezone, timedelta

import pytest

from app.services.geo_service import normalize_taluka
from app.services.sla_service import sweep_open_grievances


def submit(client, headers, message, category, **overrides):
    payload = dict(raw_complaint_text=message, english_complaint_text=message,
                   category_id=category, confidence_score=0.999, confirmed_by_citizen=True,
                   broad_location_taluka="Bhokar", broad_location_locality="Market")
    return client.post("/api/grievances", headers=headers, json={**payload, **overrides})


@pytest.mark.parametrize("message,hint,want", [
    ("A man waits at the park and follows women home every day.", "C016", "D017"),
    ("My husband hits me. Please do not call.", "C028", "D017"),
    ("पार्कमध्ये महिलांचा पाठलाग होतोय", "C016", "D017"),
    ("बिजली की तार सड़क पर गिरी है।", "C001", "D005"),
    ("बच्चे से जबरन काम कराया जा रहा है", "C025", "D018"),
    ("A knife attack is happening at the bus shelter.", "C021", "D016"),
    ("Our doctor shared my diagnosis with strangers.", "C011", "D004"),
    ("The clinic disclosed my medical records to strangers.", "C011", "D004"),
    ("My treatment was refused. Keep this confidential.", "C011", "D004"),
    ("Flood water has trapped families. All exits are blocked.", "C008", "D019"),
])
def test_guard_before_matching(client, citizen_headers, repo, monkeypatch, message, hint, want):
    def no_lookup(*args, **kwargs):
        pytest.fail("protected report entered shared retrieval")
    monkeypatch.setattr(repo, "match_historical_grievances", no_lookup)
    response = submit(client, citizen_headers, message, hint)
    assert response.status_code == 201, response.text
    g = response.json()
    assert g["identity_hiding"] and not g["ai_auto_closed"]
    assert g["department_id"] == want and g["status"] == "In Review"
    assert not g["duplicate_group_id"]
    assert all(r["status"] == "WITHHELD_SAFETY_LOCK" for r in repo.list_notifications(g["grievance_id"]))


def test_no_automatic_repairs(client, citizen_headers, officer_headers, settings):
    g = submit(client, citizen_headers, "The road needs repairs due to potholes.", "C001").json()
    assert g["status"] == "In Review" and not g["ai_auto_closed"]
    url = "/api/grievances/" + g["grievance_id"]
    assert client.post(url + "/dispute", headers=citizen_headers, json={"action":"confirm"}).status_code == 409
    assert client.patch(url + "/status", headers=officer_headers, json={"status":"Closed"}).status_code == 422
    settings.twilio_auth_token = "twilio-test-token"
    assert client.post(url + "/voice-gather", data={"Digits":"1"}).status_code in {401,403}


def test_bounded_answer_requires_matching_server_preview(client, citizen_headers, repo):
    q = "Which department handles potholes?"
    draft = client.post("/api/grievances/intake-draft", headers=citizen_headers,
                        json={"complaint_text":q, "taluka":"Bhokar","locality":"Market"}).json()
    assert "Public Works" in draft["answer_preview"]
    args = dict(answer_acknowledged=True, draft_token=draft["draft_token"])
    for opts in ({}, {"answer_acknowledged": True}, {"draft_token": draft["draft_token"]},
                 {**args, "answer_acknowledged": False}):
        assert not submit(client,citizen_headers,q,"C001",**opts).json()["ai_auto_closed"]
    g = submit(client,citizen_headers,q,"C001",**args).json()
    assert g["status"] == "Auto-Resolved" and g["resolution_text"] == draft["answer_preview"]
    assert client.post("/api/grievances/"+g["grievance_id"]+"/dispute", headers=citizen_headers,
                       json={"action":"dispute","reason":"Wrong office"}).json()["status"]=="Disputed"
    edited = submit(client,citizen_headers,q+" A live wire is sparking.", "C001", **args).json()
    assert edited["status"] == "In Review" and edited["identity_hiding"]
    token = client.post("/api/auth/demo-token",json={"role":"citizen","user_id":"other"}).json()["access_token"]
    assert submit(client,{"Authorization":"Bearer "+token},q,"C001",**args).status_code==403


def test_missing_desk_never_uses_first_row(client, citizen_headers, repo, monkeypatch):
    monkeypatch.delitem(repo._departments,"D005")
    r=submit(client,citizen_headers,"A fallen live wire is sparking.", "C010")
    assert r.status_code==503 and not repo.list_work_orders()


@pytest.mark.parametrize("taluka,expected", [
    ("Bhokar, Nanded","Bhokar"),("भोकर","Bhokar"),("Umari","Umri"),
    ("Kinwat / Loha",None),("Pune",None),("Nanded district - Kinwat","Kinwat")])
def test_taluka_aliases(taluka,expected):
    assert normalize_taluka(taluka)==expected


def test_sweep_reaches_the_oldest_record(client, citizen_headers, repo):
    g=submit(client,citizen_headers,"Potholes are getting worse.","C001").json()
    gid=g["grievance_id"]
    repo.update_grievance(gid, {"due_at":datetime.now(timezone.utc)-timedelta(hours=1)})
    for i in range(502):
        repo._grievances[str(i)]={**repo._grievances[gid],"grievance_id":str(i),
                                  "created_at":datetime.now(timezone.utc),"status":"Closed"}
    assert gid in sweep_open_grievances(repo,publish_events=False)["escalated_ids"]


def test_queue_prioritizes_before_limiting_and_fetches_only_aliases(
    client, citizen_headers, officer_headers, repo, monkeypatch
):
    critical = submit(client, citizen_headers, "A live cable fell in the road", "C001").json()
    submit(client, citizen_headers, "Potholes at the crossing", "C001")
    monkeypatch.setattr(repo, "get_citizen_vault", lambda *a: pytest.fail("per-row vault lookup"))
    rows = client.get("/api/admin/queue?limit=1", headers=officer_headers).json()
    assert len(rows) == 1 and rows[0]["grievance_id"] == critical["grievance_id"]
    assert rows[0]["priority"] == "CRITICAL" and rows[0]["anonymized_alias"]


def test_missing_service_does_not_downgrade_to_client_hint(client, citizen_headers, repo, monkeypatch):
    monkeypatch.delitem(repo._categories, "C010")
    assert submit(client, citizen_headers, "An exposed wire near a pothole.", "C001").status_code == 503
    assert not repo.list_grievances() and not repo.list_work_orders()


def test_no_route_when_location_is_unknown(client, citizen_headers, repo):
    result = submit(client, citizen_headers, "There is a burst pipeline.", "C003",
                    broad_location_taluka="Pune")
    assert result.status_code == 422
    assert not repo.list_grievances() and not repo.list_work_orders()


def test_sensitive_preview_keeps_hold_after_edit(client, citizen_headers, repo):
    draft = client.post("/api/grievances/intake-draft", headers=citizen_headers,
                        json={"complaint_text":"My husband beats me", "taluka":"Bhokar"}).json()
    assert draft["identity_hiding_preview"]
    g = submit(client, citizen_headers, "Which department handles potholes?", "C001",
               draft_token=draft["draft_token"], answer_acknowledged=True).json()
    assert not g["ai_auto_closed"] and g["identity_hiding"] and g["status"] == "In Review"
    orders = repo.list_work_orders(g["grievance_id"])
    assert orders and all(order["dispatch_status"] == "HELD_FOR_OFFICER" for order in orders)
