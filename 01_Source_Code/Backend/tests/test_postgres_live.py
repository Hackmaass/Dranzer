"""Checks that only make sense on a real PostgreSQL. Run with TEST_POSTGRES_URL and TEST_POSTGRES_DISPOSABLE=1."""

from __future__ import annotations

import shutil
from urllib.parse import urlparse
import uuid

import pytest

from app.config import REPO_ROOT
from app.db import DatabaseRepository
from tests.test_known_gaps import submit


@pytest.fixture()
def empty_db(postgres_url):
    """Makes extra empty databases next to the test database, and removes them."""
    if not postgres_url:
        pytest.skip("No throwaway PostgreSQL")
    import psycopg

    names: list[str] = []

    def make() -> str:
        names.append(f"takrarsathi_extra_{uuid.uuid4().hex[:12]}")
        with psycopg.connect(postgres_url, autocommit=True) as admin:
            admin.execute(f"CREATE DATABASE {names[-1]}")
        return urlparse(postgres_url)._replace(path=f"/{names[-1]}").geturl()

    yield make
    with psycopg.connect(postgres_url, autocommit=True) as admin:
        for name in names:
            admin.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")


def shape(url: str) -> set[tuple]:
    import psycopg

    with psycopg.connect(url) as conn:
        columns = conn.execute(
            "SELECT table_name, column_name, data_type, is_nullable FROM information_schema.columns"
            " WHERE table_schema = 'public' AND table_name <> 'schema_migrations'"
        ).fetchall()
        indexes = conn.execute(
            "SELECT tablename, indexname FROM pg_indexes WHERE schemaname = 'public' AND tablename <> 'schema_migrations'"
        ).fetchall()
        locked = conn.execute("SELECT relname FROM pg_class WHERE relrowsecurity").fetchall()
    return {*columns, *indexes, *locked}


def test_migrations_and_schema_file_give_the_same_database(postgres_url, empty_db):
    import psycopg

    url = empty_db()
    with psycopg.connect(url) as conn:
        conn.execute((REPO_ROOT / "Database" / "schema.sql").read_text(encoding="utf-8"))
    assert shape(url) == shape(postgres_url)


def test_upgrading_a_running_system_keeps_its_data(empty_db, tmp_path):
    """The live server is on migration 004 and already has data."""
    import psycopg

    from scripts.run_migrations import MIGRATIONS_DIR, apply_migrations

    url = empty_db()
    files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    for path in files[:4]:
        shutil.copy(path, tmp_path)
    apply_migrations(url, tmp_path)
    with psycopg.connect(url) as conn:
        for sql in (
            "INSERT INTO departments (department_id, department_name, service_scope, jurisdiction_type, jurisdiction_mapping,"
            " contact_email_demo, contact_channel, mock_webhook_id) VALUES ('D1','d','s','j','m','e','c','w')",
            "INSERT INTO categories (category_id, category, subcategory, responsible_department_id, responsible_department,"
            " default_assignee, sla_days, sensitive, identity_hiding, default_priority, auto_resolution_allowed, policy_note)"
            " VALUES ('C1','c','s','D1','d','a',5,false,false,'LOW',true,'n')",
        ):
            conn.execute(sql)
    applied, skipped = apply_migrations(url)
    assert applied == [path.name for path in files[4:]] and len(skipped) == 4
    assert apply_migrations(url)[0] == [], "running it again changes nothing"
    with psycopg.connect(url) as conn:
        assert conn.execute("SELECT count(*) FROM categories").fetchone()[0] == 1


def test_a_case_survives_a_restart(client, citizen_headers, repo, settings, postgres_url):
    if not postgres_url:
        pytest.skip("No throwaway PostgreSQL")
    headers = {**citizen_headers, "Idempotency-Key": "restart-0001"}
    case = submit(client, headers, "Large pothole on main road", "C001").json()
    after_restart = DatabaseRepository(settings)
    try:
        assert after_restart.get_grievance(case["grievance_id"])["raw_complaint_text"] == "Large pothole on main road"
        owner = after_restart._pool
        with owner.connection() as conn:
            row = conn.execute("SELECT owner, idempotency_key FROM submission_keys").fetchone()
        assert after_restart.find_submission(row["owner"], "restart-0001") == case["grievance_id"]
    finally:
        after_restart.close()


def test_officer_search_and_similar_cases_use_the_database(client, citizen_headers, officer_headers, postgres_url):
    if not postgres_url:
        pytest.skip("No throwaway PostgreSQL")
    case = submit(client, citizen_headers, "Water pipe leaking near the bus stand", "C003").json()
    full = client.get(f"/api/admin/grievances/{case['grievance_id']}/full", headers=officer_headers).json()
    assert len(case["retrieved_case_ids"]) == 5 and full["grievance"]["grievance_id"] == case["grievance_id"]
