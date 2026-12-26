import pytest
from fastapi.testclient import TestClient
from app.config import Settings
from tests.test_known_gaps import submit
from app.services import notification_service
def say(*a): print("\n  >>",*a)
@pytest.fixture()
def raw(client): return TestClient(client.app, raise_server_exceptions=False)
def test_token_after_rotation(raw,settings,citizen_headers):
    settings.department_officer_passcodes="D001:old-passcode-123456"
    t=raw.post("/api/auth/officer-login",json={"passcode":"old-passcode-123456"}).json()["access_token"]
    settings.department_officer_passcodes=""; settings.demo_officer_passcode="new"*8
    say("token after passcode removed",raw.get("/api/admin/queue",headers={"Authorization":"Bearer "+t}).status_code)
def test_pending_message(raw,repo,settings,citizen_headers,officer_headers):
    g=submit(raw,citizen_headers,"Large pothole on main road","C001").json()["grievance_id"]
    row=repo.create_notification(grievance_id=g,channel="WHATSAPP_DEMO",recipient_masked="x",message_body="b",status="PENDING",dedupe_key="k")
    settings.notification_mode="live"; settings.whatsapp_access_token=settings.whatsapp_phone_number_id="f"
    say("retry pending after crash",raw.post(f"/api/admin/notifications/{row['id']}/retry",headers=officer_headers).status_code)
def test_trace_after_correction(raw,repo,citizen_headers,officer_headers):
    g=submit(raw,citizen_headers,"Large pothole on main road","C001").json()["grievance_id"]
    repo.update_grievance(g,{"langfuse_trace_url":"https://cloud.langfuse.com/public/x"})
    r=raw.patch(f"/api/grievances/{g}/category",headers=officer_headers,json={"category_id":"C017","reason":"harassment"}).json(); say(r["sensitive"],r["langfuse_trace_url"], r["geo_lat"])
def test_anon_locality(raw,repo,officer_headers):
    h={"Authorization":"Bearer "+raw.post("/api/auth/citizen/anonymous").json()["access_token"]}
    g=submit(raw,h,"A man is stalking me","C017",broad_location_locality="House 12, near Sunita Jadhav 9876543210").json(); say(g["identity_hiding"],g["broad_location_locality"])
    say(repo.list_work_orders(g["grievance_id"])[0]["webhook_payload"]["broad_location_locality"])
def test_existence(raw,citizen_headers):
    g=submit(raw,citizen_headers,"Large pothole on main road","C001").json()["grievance_id"]
    h={"Authorization":"Bearer "+raw.post("/api/auth/citizen/anonymous").json()["access_token"]}
    say([raw.get(f"/api/grievances/{x}",headers=h).status_code for x in (g,"GRV-2026-9999")])
def test_big(raw,citizen_headers):
    r=submit(raw,citizen_headers,"pothole "*200000,"C001"); say("1.6MB text",r.status_code,len(r.content)//1024)
