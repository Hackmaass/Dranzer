"""How long does an officer wait for a new complaint? Measured with the real distance to the database.

    TEST_POSTGRES_URL=postgresql://postgres@127.0.0.1:55432/postgres TEST_POSTGRES_DISPOSABLE=1 \
        python -m scripts.speed_check --delay 105 --out speed.json

It makes its own empty database on this computer, puts a line of ``--delay`` milliseconds (there and back) in front of it
and files made-up complaints. Never point it at the live database: it refuses any other computer.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import threading
from time import perf_counter
from urllib.parse import urlparse
import uuid

COMPLAINTS = (
    ("Large pothole on the main road near the school", "C001"),
    ("Water pipe leaking near the market since Monday", "C003"),
    ("Garbage has not been collected in our lane for a week", "C002"),
    ("Street light near the bus stand is not working", "C001"),
)


class SlowLine:
    """A door to the database behind which every answer takes ``delay`` ms longer. It counts the round trips."""

    def __init__(self, port: int, delay: float) -> None:
        self.target, self.delay, self.trips, self.port = port, delay / 2000, 0, 0
        ready = threading.Event()
        threading.Thread(target=lambda: asyncio.run(self._serve(ready)), daemon=True).start()
        ready.wait(10)

    async def _serve(self, ready: threading.Event) -> None:
        server = await asyncio.start_server(self._open, "127.0.0.1", 0)
        self.port = server.sockets[0].getsockname()[1]
        ready.set()
        await server.serve_forever()

    async def _open(self, reader, writer) -> None:
        there, back = await asyncio.open_connection("127.0.0.1", self.target)
        await asyncio.gather(self._carry(reader, back, True), self._carry(there, writer, False))

    async def _carry(self, reader, writer, asks: bool) -> None:
        loop, line = asyncio.get_running_loop(), asyncio.Queue()

        async def deliver() -> None:
            while (item := await line.get()) is not None:
                await asyncio.sleep(max(0.0, item[0] - loop.time()))
                writer.write(item[1])
            writer.close()

        sending = asyncio.create_task(deliver())
        try:
            while data := await reader.read(262144):
                self.trips += asks
                line.put_nowait((loop.time() + self.delay, data))
        except OSError:
            pass
        line.put_nowait(None)
        await asyncio.gather(sending, return_exceptions=True)


def _new_database(base: str) -> str:
    import psycopg

    from app.config import get_settings
    from scripts.run_migrations import apply_migrations
    from scripts.seed_supabase import seed_categories, seed_departments, seed_historical_grievances

    name = f"takrarsathi_speed_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(base, autocommit=True) as admin:
        admin.execute(f"CREATE DATABASE {name}")
    url = urlparse(base)._replace(path=f"/{name}").geturl()
    apply_migrations(url)
    with psycopg.connect(url) as conn:
        for seed in (seed_departments, seed_categories, seed_historical_grievances):
            seed(conn, get_settings().data_dir)
    return url


def measure(delay: float) -> dict:
    base = os.getenv("TEST_POSTGRES_URL", "")
    if os.getenv("TEST_POSTGRES_DISPOSABLE") != "1" or urlparse(base).hostname not in {"localhost", "127.0.0.1"}:
        raise SystemExit("Set TEST_POSTGRES_URL to a throwaway PostgreSQL on this computer, and TEST_POSTGRES_DISPOSABLE=1.")
    from app.config import Settings

    Settings.model_config["env_file"] = None
    import psycopg
    from fastapi.testclient import TestClient

    from app import config, db
    from app.agents import case_officer
    from app.extensions.sweep import run_checks
    from app.main import create_app
    from app.services.event_bus import get_event_bus

    url = _new_database(base)
    line = SlowLine(urlparse(url).port or 5432, delay)
    cfg = Settings(
        app_env="development", jwt_secret="speed-check-secret-of-this-computer-only", demo_officer_passcode="speed-check-passcode",
        citizen_identity_pepper="speed-check-pepper-of-this-computer-only", citizen_otp_provider="mock", dev_citizen_mock_otp="123456",
        database_url=urlparse(url)._replace(netloc=f"postgres@127.0.0.1:{line.port}").geturl(),
        gemini_api_key="", sarvam_api_key="", elevenlabs_api_key="", langfuse_public_key="", langfuse_secret_key="",
        notification_mode="mock", redis_rest_url="", redis_rest_token="", allow_cloud_media=False,
        supabase_url="", supabase_service_role_key="", sla_sweep_interval_seconds=0,
    )
    repo = db.DatabaseRepository(cfg)
    app = create_app(cfg)
    app.dependency_overrides[config.get_settings] = lambda: cfg
    app.dependency_overrides[db.get_repo] = lambda: repo
    client, told = TestClient(app), {}
    bus = get_event_bus()
    publish = bus.publish

    def listening(kind, data=None, **more):
        told.setdefault((data or {}).get("grievance_id"), perf_counter())
        return publish(kind, data, **more)

    bus.publish = listening
    client.post("/api/auth/citizen/otp/start", json={"phone": "+919876543210"})
    token = client.post(
        "/api/auth/citizen/otp/verify", json={"phone": "+919876543210", "code": "123456", "name": "Asha Patil"}
    ).json()["access_token"]
    citizen = {"Authorization": f"Bearer {token}"}
    token = client.post("/api/auth/officer/login", json={"username": "collector", "password": cfg.demo_officer_passcode})
    officer = {"Authorization": f"Bearer {token.json()['access_token']}"}

    rows: dict[str, list[tuple[float, int]]] = {}

    def timed(name, call):
        start, before = perf_counter(), line.trips
        answer = call()
        rows.setdefault(name, []).append((perf_counter() - start, line.trips - before))
        return answer, start

    try:
        cases = []
        for text, category in COMPLAINTS:
            answer, start = timed("citizen waits for the case number", lambda: client.post("/api/grievances", headers=citizen, json={
                "raw_complaint_text": text, "english_complaint_text": text, "category_id": category,
                "broad_location_taluka": "Nanded", "broad_location_locality": "Vazirabad", "confirmed_by_citizen": True}))
            assert answer.status_code < 300, answer.text
            gid = answer.json()["grievance_id"]
            cases.append(gid)
            rows.setdefault("officers are told", []).append((told[gid] - start, 0))
            case_officer.finish()
            shown, _ = timed("list of the officer", lambda: client.get("/api/admin/queue", headers=officer))
            assert gid in shown.text
        for gid in cases:
            timed("one case opens", lambda: client.get(f"/api/grievances/{gid}", headers=officer))
            answer, _ = timed("officer starts the work", lambda: client.patch(
                f"/api/grievances/{gid}/status", headers=officer, json={"status": "In Progress"}))
            assert answer.status_code < 300, answer.text
            case_officer.finish()
        for _ in range(2):
            timed("check of all deadlines", lambda: run_checks(repo, cfg))
    finally:
        bus.publish = publish
        repo.close()
        with psycopg.connect(base, autocommit=True) as admin:
            admin.execute(f"DROP DATABASE IF EXISTS {urlparse(url).path[1:]} WITH (FORCE)")
    return {
        name: {"seconds": round(statistics.median(t for t, _ in found), 2), "trips": int(statistics.median(n for _, n in found))}
        for name, found in rows.items()
    }


if __name__ == "__main__":
    ask = argparse.ArgumentParser()
    ask.add_argument("--delay", type=float, default=105)
    ask.add_argument("--out")
    options = ask.parse_args()
    result = measure(options.delay)
    for name, row in result.items():
        print(f"{name:36} {row['seconds']:6.2f} s  {row['trips'] or '':>4}")
    if options.out:
        with open(options.out, "w", encoding="utf-8") as file:
            json.dump(result, file, indent=1)
