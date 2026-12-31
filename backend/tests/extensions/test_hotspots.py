from datetime import timedelta

from app.extensions import clock, hotspots, store


def leak(day, i, **extra):
    return dict(grievance_id=f"L{i}", created_at=day.isoformat(), resolved_at=(day+timedelta(days=7)).isoformat(),
                status="Resolved", category_id="C003", department_id="D002",
                raw_complaint_text="Pipe leak beside the market", broad_location_locality="Itwara Market",
                broad_location_taluka="Nanded") | extra


def test_repeat_reports_repairs_privacy_and_causes(repo):
    now = clock.now(repo)
    start = now - timedelta(days=200)
    reports = [leak(start+timedelta(days=i), i) for i in range(5)]
    assert hotspots.analyse(reports, now) == []
    later = [leak(start+timedelta(days=i), i) for i in (70, 140)]
    hidden = [leak(start+timedelta(days=180), 300+i, **{field: True})
              for i, field in enumerate(("identity_hiding", "sensitive"))]
    road = leak(start+timedelta(days=145), 250, category_id="C001", department_id="D001",
                raw_complaint_text="Pothole near the market")
    rows = reports + later + hidden + [road, later[-1], leak(start-timedelta(days=400), 400)]
    finding, = hotspots.analyse(rows[::-1], now)
    assert finding["incident_count"] == 3 and finding["report_count"] == 7
    assert "may" in finding["cause"] and finding["against"] and finding["strength"] == "strong"
    assert finding["related"][0]["id"] == "L250"
    assert "L300" not in str(finding) and "L301" not in str(finding)
    assert finding == hotspots.analyse(rows, now)[0]


def test_no_repair_no_repeat(repo):
    now = clock.now(repo)
    reports = [leak(now-timedelta(days=i), i, status="In Progress", resolved_at=None) for i in (90, 30)]
    assert not hotspots.analyse(reports, now)


def test_map_only_reports_and_later_repair(repo):
    from app.services.geo_service import PLACE_ON_MAP
    now = clock.now(repo)
    coords = dict(broad_location_locality=PLACE_ON_MAP, geo_lat=19.15,
                  geo_lng=77.3, location_precision="EXACT_CIVIC")
    rows = [leak(now-timedelta(days=i), i, **coords) for i in (180, 70)]
    rows.append(leak(now-timedelta(days=10), 10, **(coords | {"geo_lat": 20})))
    finding, = hotspots.analyse(rows, now)
    assert finding["incident_count"] == 2
    assert "19.15" not in str(finding)


def test_late_report_with_repair_is_not_lost(repo):
    now = clock.now(repo)
    rows = [leak(now-timedelta(days=i), i) for i in (180, 110, 30)]
    rows[0].update(status="In Progress", resolved_at=None)
    finding, = hotspots.analyse(rows, now)
    assert finding["incident_count"] == 2
    assert finding["incidents"][0][0]["id"] == "L110"


def test_officer_proposal(client, officer_headers, citizen_headers, repo, monkeypatch):
    now = clock.now(repo)
    rows = [leak(now-timedelta(days=i), i) for i in (160, 80, 20)]
    url = "/api/extensions/hotspots/"
    assert client.get(url, headers=citizen_headers).status_code == 403
    assert len(repo.list_historical_grievances(limit=800)) == 800
    assert client.get(url, headers=officer_headers).status_code == 200
    monkeypatch.setattr(repo, "list_grievances", lambda **kwargs: rows)
    monkeypatch.setattr(repo, "list_historical_grievances", lambda **kwargs: [])
    repo.forget("old_cases")
    finding, = client.get(url, headers=officer_headers).json()["findings"]
    body = dict(decision="accept", reason="Inspect the pipe")
    for _ in range(2):
        answer = client.post(url+finding["key"]+"/decision", headers=officer_headers, json=body)
        assert answer.status_code == 200
    assert len(store.find(repo, "inspection")) == 1
    assert client.post(url+finding["key"]+"/decision", headers=officer_headers,
                       json=dict(body, decision="refuse")).status_code == 409

def test_history_and_live_share_one_finding(repo):
    now = clock.now(repo)
    history = leak(now-timedelta(days=110), 10)
    history["submission_date"] = history.pop("created_at")[:10]
    history["resolution_date"] = history.pop("resolved_at")[:10]
    history["complaint_text"] = history.pop("raw_complaint_text")
    live = leak(now-timedelta(days=20), 20)
    finding, = hotspots.analyse([history, live], now)
    assert [event[0]["id"] for event in finding["incidents"]] == ["L10", "L20"]
    assert not hotspots.analyse([history | {"sensitive": True}, live], now)
    assert not hotspots.analyse([history, live], now+timedelta(days=300))



def test_the_demo_shows_both_patterns_and_saves_nothing(client, officer_headers, settings, repo, monkeypatch):
    shown = client.get("/api/extensions/hotspots/demo", headers=officer_headers).json()
    assert len(shown["one_leak"]["reports"]) == 5 and shown["one_leak"]["findings"] == []
    finding, = shown["returning"]["findings"]
    assert finding["incident_count"] == 3 and [e[0]["id"] for e in finding["incidents"]] == ["DEMO-11", "DEMO-12", "DEMO-13"]
    assert repo.list_grievances(limit=None) == []
    monkeypatch.setattr(settings, "app_env", "production")
    assert client.get("/api/extensions/hotspots/demo", headers=officer_headers).status_code == 404
