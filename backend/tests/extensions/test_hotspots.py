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


# ------------------------------------------------------------------ the office changes, the broken thing stays
def pothole(now, days, number, **extra):
    return leak(now-timedelta(days=days), number, category_id="C001", department_id="D001",
                raw_complaint_text="Pothole beside Itwara Market", **extra)


def test_a_new_office_does_not_erase_the_history(repo):
    now = clock.now(repo)
    first, second = pothole(now, 90, 1), pothole(now, 30, 2)
    same, = hotspots.analyse([first, second], now)
    moved, = hotspots.analyse([second | {"department_id": "D021"}, first, first], now)
    for finding in (same, moved):
        assert (finding["incident_count"], finding["report_count"]) == (2, 2)
        assert [event[0]["id"] for event in finding["incidents"]] == ["L1", "L2"]
    assert (same["departments"], moved["departments"], same["key"]) == (["D001"], ["D001", "D021"], moved["key"])


def test_other_places_things_and_closures_stay_apart(repo):
    now = clock.now(repo)
    first = pothole(now, 90, 1)
    for change in (dict(broad_location_taluka="Bhokar"), dict(category_id="C002"), dict(sensitive=True)):
        assert not hotspots.analyse([first, pothole(now, 30, 2) | change], now), change
    assert not hotspots.analyse([first | {"ai_auto_closed": True}, pothole(now, 30, 2)], now)
    light = dict(raw_complaint_text="Light off, pole no. 12"), dict(raw_complaint_text="Light off, pole 47")
    assert not hotspots.analyse([first | light[0], pothole(now, 30, 2) | light[1]], now)
    assert hotspots.analyse([first | light[0], pothole(now, 30, 2) | light[0]], now)
    several = [pothole(now, 90-n, 10+n) | {"department_id": office} for n, office in enumerate(("D001", "D021", "D001"))]
    finding, = hotspots.analyse([*several, pothole(now, 30, 2)], now)
    assert (finding["incident_count"], finding["report_count"]) == (2, 4)


# ------------------------------------------------------------------ did the repair last?
def repair(now, age, number, place, **extra):
    """A complaint whose repair the citizen confirmed ``age`` days ago."""
    return pothole(now, age+7, number) | dict(status="Closed", broad_location_locality=place, raw_complaint_text="Deep pothole") | extra


def test_the_share_of_repairs_that_came_back(repo):
    now = clock.now(repo)
    rows = [repair(now, 100, 1, "Itwara"), repair(now, 45, 2, "Vazirabad"), repair(now, 10, 3, "Taroda"),
            pothole(now, 80, 4) | dict(status="In Progress", resolved_at=None, broad_location_locality="Itwara", raw_complaint_text="Deep pothole", department_id="D021")]
    live = {row["grievance_id"] for row in rows}
    found = hotspots.lasting(rows[::-1] + rows, now, live)
    assert [(w["came_back"], w["repairs"], w["too_early"]) for w in found["confirmed"]["windows"]] == [(1, 2, 1), (1, 1, 2), (1, 1, 2)]
    assert found["confirmed"]["repairs"][0]["next_reports"][0]["id"] == "L4"
    exactly = [rows[0], rows[3] | {"created_at": (now-timedelta(days=70)).isoformat()}]
    assert hotspots.lasting(exactly, now, live)["confirmed"]["windows"][0]["came_back"] == 1  # Day 30 counts.
    officer_only = [row | {"status": "Resolved"} for row in rows[:1]]
    assert hotspots.lasting(officer_only, now, live)["confirmed"]["windows"][0]["repairs"] == 0
    assert hotspots.lasting(rows, now, set())["practice"]["windows"][0]["repairs"] == 2
    old = [repair(now, 380, 1, "Itwara"), repair(now, 340, 2, "Itwara")]
    assert hotspots.lasting(old, now, live)["confirmed"]["windows"][1] == dict(days=60, came_back=1, repairs=2, too_early=0)
    assert hotspots.lasting([rows[0] | {"sensitive": True}], now, live)["private_left_out"] == 1


# ------------------------------------------------------------------ an inspection is work with an owner
def test_an_inspection_lives_through_a_third_report_and_is_checked(client, officer_headers, login, repo, monkeypatch):
    now, url = clock.now(repo), "/api/extensions/hotspots/"
    rows = [pothole(now, 90, 1), pothole(now, 30, 2) | {"department_id": "D021"}]
    monkeypatch.setattr(repo, "list_grievances", lambda **kwargs: rows)
    monkeypatch.setattr(repo, "list_historical_grievances", lambda **kwargs: [])
    worker, mine = login("field_worker", department_id="D001", want="both")
    _, theirs = login("field_worker", department_id="D001", want="both")
    find = lambda: client.get(url, headers=officer_headers).json()["findings"][0]  # noqa: E731
    key = find()["key"]
    accept = dict(decision="accept", reason="Open the road and look at the pipe", officer_id=str(worker["officer_id"]), days=5)
    numbers = {client.post(f"{url}{key}/decision", headers=officer_headers, json=accept).json()["inspection"]["number"] for _ in range(2)}
    assert len(numbers) == 1 and len(store.find(repo, "inspection_work")) == 1
    number, = numbers

    rows.append(pothole(now, 3, 3) | dict(status="In Progress", resolved_at=None))  # It breaks a third time.
    third = find()
    assert third["key"] != key and third["incident_count"] == 3 and third["inspection"]["number"] == number
    client.post(f"{url}{third['key']}/decision", headers=officer_headers, json=accept)
    assert len(store.find(repo, "inspection_work")) == 1

    work, = client.get(f"{url}my-inspections?language=en", headers=mine).json()
    assert work["state"] == "assigned" and not work["late"] and "L1" not in str(work) and "beside" not in str(work)
    assert client.get(f"{url}my-inspections", headers=theirs).json() == []
    step = lambda headers, what, body=None: client.post(f"{url}{what}", headers=headers, json=body or {})  # noqa: E731
    assert step(theirs, f"my-inspections/{number}/start").status_code == 404
    assert step(officer_headers, f"inspections/{number}/check", dict(result="verified", note="Too early")).status_code == 409
    assert step(mine, f"my-inspections/{number}/start").json()["state"] == "started"
    assert step(mine, f"inspections/{number}/check", dict(result="verified", note="My own work")).status_code == 403
    assert step(mine, f"my-inspections/{number}/done", dict(note="Pipe joint leaks")).json()["state"] == "submitted"
    assert step(officer_headers, f"inspections/{number}/check", dict(result="returned", note="Which joint?")).status_code == 200
    assert client.get(f"{url}my-inspections", headers=mine).json()[0]["returned"] == "Which joint?"
    step(mine, f"my-inspections/{number}/done", dict(note="The joint at the corner, replaced"))
    assert step(officer_headers, f"inspections/{number}/check", dict(result="verified", note="Seen on site")).json()["state"] == "verified"
    saved, = client.get(f"{url}inspections", headers=officer_headers).json()
    assert [s["state"] for s in saved["history"]] == ["assigned", "started", "submitted", "returned", "submitted", "verified"]
    assert client.get(f"{url}inspections", headers=mine).status_code == 403


def test_nobody_is_sent_out_for_made_up_cases_or_after_a_refusal(client, officer_headers, login, repo, monkeypatch):
    now, url = clock.now(repo), "/api/extensions/hotspots/"
    rows = [pothole(now, 90, 1), pothole(now, 30, 2)]
    monkeypatch.setattr(repo, "list_historical_grievances", lambda **kwargs: rows)
    worker = login("field_worker", department_id="D001", want="officer")
    key = client.get(url, headers=officer_headers).json()["findings"][0]["key"]
    body = dict(decision="accept", reason="Look at it", officer_id=str(worker["officer_id"]))
    assert client.post(f"{url}{key}/decision", headers=officer_headers, json=body).status_code == 409
    assert store.find(repo, "inspection") == [] and store.find(repo, "inspection_work") == []  # All or nothing.
    refuse = dict(decision="refuse", reason="Another road")
    assert client.post(f"{url}{key}/decision", headers=officer_headers, json=refuse).status_code == 200
    assert client.post(f"{url}{key}/decision", headers=officer_headers, json=body).status_code == 409
