import json, os, socket, threading, time
from concurrent.futures import ThreadPoolExecutor
import httpx, psycopg, pytest, uvicorn
from fastapi.testclient import TestClient
from app.config import Settings
from app.db import DatabaseRepository
from app.services.ai_client import reset_providers
from app.services.audit_service import record_audit_event
from app.services.sla_service import sweep_open_grievances
from tests.test_known_gaps import submit
def say(*a): print("\n  >>",*a)
@pytest.fixture()
def raw(client): return TestClient(client.app, raise_server_exceptions=False)

def test_scale(raw,citizen_headers,officer_headers,repo,settings):
    g=submit(raw,citizen_headers,"Large pothole on main road","C001").json()
    say("chain at start",raw.get("/api/audit-logs",headers=officer_headers).json()["chain_valid"])
    t=time.time(); talukas=["Nanded","Bhokar","Kinwat","Hadgaon"]; cats=["C001","C003","C006","C009"]
    if repo.mode=="postgres":
        with ThreadPoolExecutor(8) as p: codes=list(p.map(lambda i: submit(raw,citizen_headers,f"Large pothole number {i} on main road",cats[i%4],broad_location_taluka=talukas[i//4%4],broad_location_locality=f"Ward {i}").status_code,range(1200)))
        say("1200 submits",{c:codes.count(c) for c in set(codes)},round(time.time()-t,1),"s")
        for path in ("/api/admin/queue?limit=500","/api/admin/analytics","/api/admin/hotspots","/api/admin/sla-alerts","/api/admin/duplicates","/api/audit-logs","/api/grievances/my","/api/admin/grievances/%s/full"%g["grievance_id"]):
            t=time.time(); r=raw.get(path,headers=officer_headers if "/my" not in path else citizen_headers); say(path,r.status_code,round(time.time()-t,2),"s",len(r.content)//1024,"KB")
        t=time.time(); say("sweep",sweep_open_grievances(repo)["checked_count"],round(time.time()-t,1))
        say("chain",raw.get("/api/audit-logs",headers=officer_headers).json()["chain_valid"])
        say("assistant",raw.post("/api/admin/assistant",headers=officer_headers,json={"question":"give me a summary"}).json()["answer"])
        ids=set()
        for o in range(0,1300,500): ids|={x["grievance_id"] for x in raw.get(f"/api/admin/queue?limit=500&offset={o}",headers=officer_headers).json()}
        say("paged",len(ids))

def test_dead_connections(raw,repo,officer_headers,settings,postgres_url):
    if not postgres_url: pytest.skip()
    with ThreadPoolExecutor(8) as p: list(p.map(lambda i: raw.get("/api/admin/analytics",headers=officer_headers).status_code,range(24)))
    with psycopg.connect(postgres_url,autocommit=True) as c: say("killed",len(c.execute("select pg_terminate_backend(pid) from pg_stat_activity where datname=current_database() and pid<>pg_backend_pid()").fetchall()))
    time.sleep(1)
    say("after db restart",[raw.get("/api/categories").status_code for _ in range(12)])

def test_db_down(settings):
    from app import config, db
    from app.main import create_app
    s=settings.model_copy(update={"database_url":"postgresql://postgres@127.0.0.1:1/none"})
    r=DatabaseRepository(s); app=create_app(s); app.dependency_overrides[config.get_settings]=lambda:s; app.dependency_overrides[db.get_repo]=lambda:r
    c=TestClient(app,raise_server_exceptions=False); t=time.time(); x=c.get("/api/health"); say("health with db down",x.status_code,round(time.time()-t,1),"s"); r.close()

def hanging():
    s=socket.create_server(("127.0.0.1",0)); held=[]
    threading.Thread(target=lambda:[held.append(s.accept()) for _ in range(500)],daemon=True).start(); return s
def test_gemini_hangs(raw,citizen_headers,settings,monkeypatch):
    s=hanging(); monkeypatch.setenv("GOOGLE_GEMINI_BASE_URL",f"http://127.0.0.1:{s.getsockname()[1]}"); reset_providers()
    settings.gemini_api_key="fake"; settings.gemini_timeout_seconds=1.0
    for i in range(5):
        t=time.time(); r=submit(raw,citizen_headers,"Large pothole on main road","C001"); say("submit, gemini hangs, limit 1s",r.status_code,round(time.time()-t,1),"s",r.json().get("status"))
    reset_providers()

def test_freeze(client,citizen_headers):
    srv=uvicorn.Server(uvicorn.Config(client.app,port=0,log_level="error",lifespan="off")); th=threading.Thread(target=srv.run,daemon=True); th.start()
    while not srv.started: time.sleep(.05)
    base=f"http://127.0.0.1:{srv.servers[0].sockets[0].getsockname()[1]}"
    anon={"Authorization":"Bearer "+httpx.post(base+"/api/auth/citizen/anonymous").json()["access_token"]}
    t=time.time(); httpx.get(base+"/api/district"); say("normal",round(time.time()-t,3))
    res={}
    def bad(): t=time.time(); r=httpx.post(base+"/api/grievances/intake-draft",headers=anon,json={"complaint_text":"a."*30000},timeout=300); res["bad"]=(r.status_code,round(time.time()-t,1))
    b=threading.Thread(target=bad); b.start(); time.sleep(.3); slow=[]
    while b.is_alive():
        t=time.time(); httpx.get(base+"/api/district",timeout=300); slow.append(round(time.time()-t,2)); time.sleep(.1)
    say("60 KB draft",res,"others waited max",max(slow),"n",len(slow)); srv.should_exit=True; th.join(5)
