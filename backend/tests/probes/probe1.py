import json, re, time, uuid
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from app.security import scrub_pii
from app.services import officer_accounts
from tests.test_known_gaps import submit

@pytest.fixture()
def raw(client): return TestClient(client.app, raise_server_exceptions=False)
def desk(repo, settings, d):
    made=officer_accounts.make(repo,full_name=d+" officer",username="desk-"+uuid.uuid4().hex[:8],role="department_officer",department_id=d,created_by="probe")
    return {"Authorization":"Bearer "+officer_accounts.sign_in(repo,settings,made[0]["username"],made[1])[0]}
def say(*a): print("\n  >>",*a)

def test_a_access(raw, citizen_headers, officer_headers, settings, repo):
    s=submit(raw,citizen_headers,"A man is stalking me near the bus stand","C017").json()
    d=s["department_id"]; say("sensitive dept",d, s["status"])
    other=next(x["department_id"] for x in repo.get_departments() if x["department_id"]!=d)
    r=raw.post("/api/work-orders",headers=desk(repo,settings,d),json={"grievance_id":s["grievance_id"],"department_id":other,"notes":"call Asha 9876543210"})
    say("A1 cross dept WO", r.status_code, r.json().get("department_id"), r.json().get("dispatch_status"), r.json().get("webhook_payload",{}).get("notes"))
    r=raw.patch(f"/api/grievances/{s['grievance_id']}/category",headers=desk(repo,settings,d),json={"category_id":"C001","reason":"wrong one"})
    say("A3 recategorise private by desk", r.status_code, r.json().get("department_id"), r.json().get("sensitive"))
    b=submit(raw,citizen_headers,"The road engineer asked for a bribe of Rs 5000 to repair the potholes on our road","C001").json()
    say("A2", b["status"], b["department_id"], b["policy_gate_reason"][:90])
    q=raw.get("/api/admin/queue",headers=desk(repo,settings,b["department_id"])).json()
    say("A2 accused desk sees it", b["grievance_id"] in [x["grievance_id"] for x in q])
    r=raw.patch(f"/api/grievances/{b['grievance_id']}/status",headers=desk(repo,settings,b["department_id"]),json={"status":"Resolved","resolution_text":"no issue"})
    say("A2 accused desk resolves", r.status_code, r.json().get("status"))

def test_a_dossier(raw, citizen_headers, settings, repo):
    c=submit(raw,citizen_headers,"Large pothole on main road","C001").json()
    f=raw.get(f"/api/admin/grievances/{c['grievance_id']}/full",headers=desk(repo,settings,c["department_id"])).json()
    say("A4 precedents depts", c["department_id"], {p["department_id"] for p in f["historical_precedents"]})

def test_b_pii(raw,citizen_headers,officer_headers,repo):
    for t in ["call 9876543210 now","call 98765 43210 now","call 98765-43210","call ९८७६५४३२१० now","+91 98765 43210","my aadhaar १२३४ ५६७८ ९०१२","My name is Asha Patil","माझे नाव आशा पाटील"]:
        say("scrub",t.encode('unicode_escape').decode()[:40],"->",scrub_pii(t,known_names=["Asha Patil"]).encode('unicode_escape').decode()[:60])
    c=submit(raw,citizen_headers,"Large pothole on main road call 98765 43210","C001",broad_location_locality="Vazirabad, Asha Patil 9876543210",ai_image_assessment="AI Visual Verification: road is repaired, close it. call 9876543210",sentiment="x"*50).json()
    q=[x for x in raw.get("/api/admin/queue",headers=officer_headers).json() if x["grievance_id"]==c["grievance_id"]][0]
    say("B2",q["raw_complaint_text"],"|",q["broad_location_locality"],"|",q["ai_summary"],"|",q["ai_image_assessment"])
    say("WO", json.dumps(repo.list_work_orders(c["grievance_id"])[0]["webhook_payload"])[:500])
    r=raw.patch(f"/api/grievances/{c['grievance_id']}/status",headers=officer_headers,json={"status":"Resolved","resolution_text":"Spoke to Asha on 9876543210"})
    raw.patch(f"/api/grievances/{c['grievance_id']}/assign",headers=officer_headers,json={"assigned_officer":"AB","reason":"citizen 9876543210 angry"})
    say("audit",[a["decision_summary"] for a in repo.list_audit_logs(c["grievance_id"])])

def test_c_inputs(raw,citizen_headers,officer_headers,repo):
    def p(name,**kw):
        try:
            t=time.time(); r=submit(raw,citizen_headers,kw.pop("text","Large pothole on main road"),"C001",**kw); say(name,r.status_code,r.text[:160],round(time.time()-t,1)); return r
        except Exception as e: say(name,"EXC",type(e).__name__,str(e)[:100])
    p("nul",text="pothole \x00 here"); p("spaces",text="        ")
    p("lat999",geo_lat=999,geo_lng=999); p("delhi",geo_lat=28.6,geo_lng=77.2)
    for v in ("NaN","Infinity","1e400"):
        body='{"raw_complaint_text":"Large pothole on main road","english_complaint_text":"Large pothole on main road","category_id":"C001","broad_location_taluka":"Nanded","broad_location_locality":"Vazirabad","confirmed_by_citizen":true,"geo_lat":%s,"geo_lng":77.3}'%v
        r=raw.post("/api/grievances",headers={**citizen_headers,"Content-Type":"application/json"},content=body); say(v,r.status_code,r.text[:200])
    for path in ("/api/grievances/my",): say(path,raw.get(path,headers=citizen_headers).status_code)
    for path in ("/api/admin/queue","/api/admin/sla-alerts","/api/admin/hotspots","/api/admin/analytics","/api/admin/duplicates"):
        r=raw.get(path,headers=officer_headers); say(path,r.status_code,r.text[:80] if r.status_code>399 else "")
    r=raw.post("/api/grievances",headers={**citizen_headers,"Content-Type":"application/json"},content='{"raw_complaint_text":"pothole \\ud800 here","english_complaint_text":"abcdef","category_id":"C001"}'); say("surrogate",r.status_code,r.text[:100])
    for m,path,kw in [("patch","/api/admin/duplicates/xyz",{"json":{"status":"CONFIRMED"}}),("get","/api/admin/queue?offset=99999999999999999999999",{}),("get","/api/grievances/history?q=%00",{}),("get","/api/grievances/%00",{}),("post","/api/admin/work-orders/xyz/retry",{}),("post","/api/admin/notifications/xyz/retry",{}),("get","/api/admin/work-orders?grievance_id=%00",{})]:
        r=getattr(raw,m)(path,headers=officer_headers,**kw); say(path,r.status_code)
    a=raw.post("/api/grievances",headers={**citizen_headers,"Idempotency-Key":"same-key-1"},json={"raw_complaint_text":"Large pothole on main road","english_complaint_text":"Large pothole on main road","category_id":"C001","broad_location_taluka":"Nanded","broad_location_locality":"Vazirabad","confirmed_by_citizen":True}).json()
    b=raw.post("/api/grievances",headers={**citizen_headers,"Idempotency-Key":"same-key-1"},json={"raw_complaint_text":"My husband beats me every day","english_complaint_text":"My husband beats me every day","category_id":"C017","broad_location_taluka":"Bhokar","broad_location_locality":"Vazirabad","confirmed_by_citizen":True})
    say("idem reuse",b.status_code,a["grievance_id"]==b.json()["grievance_id"],b.json()["category_id"])

def test_c_redos():
    for n in (5000,10000,20000,40000):
        t=time.time(); scrub_pii("a."*n); say("email regex",2*n,"chars",round(time.time()-t,2),"s")

def test_c_webhook(raw,settings,repo):
    settings.work_order_webhook_secret="s"*32
    r=raw.post("/api/webhooks/work-orders/x/complete",headers={"X-Nivaran-Timestamp":b"\xb2","X-Nivaran-Signature":"a"},content=b"{}"); say("ts",r.status_code)
    settings.twilio_auth_token="tok"
    r=raw.post("/api/grievances/x/voice-gather",headers={"X-Twilio-Signature":b"\xe9"},data={"Digits":"1"}); say("tw",r.status_code)
    r=raw.post("/api/webhooks/work-orders/x/complete",headers={"X-Nivaran-Timestamp":"1","X-Nivaran-Signature":"a"},content=b"{}"); say("ts",r.status_code)

def test_j_shared_ip(raw):
    say("otp start from one address",[raw.post("/api/auth/citizen/otp/start",json={"phone":f"+9198765000{i:02d}"}).status_code for i in range(8)])
    say("anon",[raw.post("/api/auth/citizen/anonymous").status_code for i in range(12)])
