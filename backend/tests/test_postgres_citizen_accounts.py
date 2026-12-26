"""PostgreSQL schema, SQL execution path, and live-Postgres tests for WP-01B citizen_accounts."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import threading
import uuid

import pytest

from app.config import Settings
from app.db import DatabaseRepository
from app.security import hash_citizen_phone, to_auth_uuid


def test_schema_sql_defines_citizen_accounts_constraints_and_rls() -> None:
    schema_path = Path(__file__).resolve().parents[2] / "database" / "schema.sql"
    sql = schema_path.read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS citizen_accounts" in sql
    assert "auth_user_id UUID PRIMARY KEY" in sql
    assert "phone_lookup_hash TEXT NOT NULL UNIQUE" in sql
    assert "ALTER TABLE citizen_accounts ENABLE ROW LEVEL SECURITY;" in sql
    assert "ALTER TABLE citizen_vault ENABLE ROW LEVEL SECURITY;" in sql


def test_postgres_sql_branch_get_or_create_behavior_with_sql_stub() -> None:
    """Verify exact parameterized SQL branching without mocking away DatabaseRepository logic."""
    cfg = Settings(
        app_env="development",
        jwt_secret="test-jwt-secret-key-at-least-32-chars-wp01b",
        citizen_identity_pepper="test-citizen-identity-pepper-at-least-32-chars",
        database_url="",
    )
    repo = DatabaseRepository(cfg)

    class _FakeCursor:
        def __init__(self, *, one=None, all_rows=None) -> None:
            self._one = one
            self._all = all_rows or []

        def fetchone(self):
            return self._one

        def fetchall(self):
            return self._all

    class _FakeTx:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    class _FakeConn:
        def __init__(self, state: dict, lock: threading.Lock) -> None:
            self.state = state
            self._lock = lock
            self.queries: list[tuple[str, tuple]] = []

        def transaction(self) -> _FakeTx:
            return _FakeTx()

        def execute(self, query: str, params: tuple = ()) -> _FakeCursor:
            q = " ".join(query.split())
            self.queries.append((q, params))
            with self._lock:
                if q.startswith("UPDATE citizen_accounts SET updated_at = NOW()"):
                    row = self.state["accounts"].get(params[0])
                    return _FakeCursor(one={"auth_user_id": row} if row else None)
                if q.startswith("SELECT 1 FROM citizen_accounts WHERE auth_user_id"):
                    taken = params[0] in self.state["accounts"].values()
                    return _FakeCursor(one={"?column?": 1} if taken else None)
                if q.startswith("SELECT phone FROM citizen_vault WHERE auth_user_id"):
                    return _FakeCursor(all_rows=list(self.state["vaults"].get(params[0], [])))
                if q.startswith("INSERT INTO citizen_accounts"):
                    final_id, phone_hash = params
                    persisted = self.state["accounts"].setdefault(phone_hash, final_id)
                    return _FakeCursor(one={"auth_user_id": persisted})
            raise AssertionError(f"Unexpected SQL: {q}")

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    class _FakePool:
        def __init__(self, state: dict) -> None:
            self.state = state
            self._lock = threading.Lock()
            self.last_conn: _FakeConn | None = None

        def connection(self) -> _FakeConn:
            self.last_conn = _FakeConn(self.state, self._lock)
            return self.last_conn

    legacy_match_id = to_auth_uuid("citizen-+919811112222")
    legacy_null_id = to_auth_uuid("citizen-+919811113333")
    legacy_mismatch_id = to_auth_uuid("citizen-+919811114444")
    legacy_race_id = to_auth_uuid("citizen-+919811115555")
    state = {
        "accounts": {},
        "vaults": {
            legacy_match_id: [{"phone": "+919811112222"}],
            legacy_null_id: [{"phone": None}],
            legacy_mismatch_id: [{"phone": "+919800009999"}],
            legacy_race_id: [{"phone": "+919811115555"}],
        },
    }
    pool = _FakePool(state)
    repo._pool = pool  # type: ignore[assignment]

    # 1. Legacy recovery with matching verified phone inserts candidate UUID atomically
    h_match = hash_citizen_phone("+919811112222", cfg)
    uid1 = repo.get_or_create_citizen_account(
        phone_lookup_hash=h_match,
        verified_e164_phone="+919811112222",
        legacy_candidate_ids=(legacy_match_id,),
    )
    assert uid1 == legacy_match_id
    assert any("ON CONFLICT (phone_lookup_hash) DO UPDATE" in q for q, _ in pool.last_conn.queries)  # type: ignore[union-attr]

    # 2. Returning login hits UPDATE ... RETURNING cleanly without creating second row
    uid2 = repo.get_or_create_citizen_account(
        phone_lookup_hash=h_match,
        verified_e164_phone="+919811112222",
        legacy_candidate_ids=(legacy_match_id,),
    )
    assert uid2 == legacy_match_id
    assert pool.last_conn.queries[0][0].startswith("UPDATE citizen_accounts")  # type: ignore[union-attr]

    # 3. NULL/empty legacy vault rows are rejected by SQL branch and receive a fresh UUID
    h_null = hash_citizen_phone("+919811113333", cfg)
    uid_null = repo.get_or_create_citizen_account(
        phone_lookup_hash=h_null,
        verified_e164_phone="+919811113333",
        legacy_candidate_ids=(legacy_null_id,),
    )
    assert uid_null != legacy_null_id

    # 4. Mismatched legacy vault phone is rejected by SQL branch and receives a fresh UUID
    h_mismatch = hash_citizen_phone("+919811114444", cfg)
    uid_mismatch = repo.get_or_create_citizen_account(
        phone_lookup_hash=h_mismatch,
        verified_e164_phone="+919811114444",
        legacy_candidate_ids=(legacy_mismatch_id,),
    )
    assert uid_mismatch != legacy_mismatch_id

    # 5. Concurrent SQL-branch ownership recovery converges cleanly to legacy_race_id
    h_concurrent = hash_citizen_phone("+919811115555", cfg)
    c_barrier = threading.Barrier(4)

    def sql_race(_: int) -> str:
        c_barrier.wait()
        return repo.get_or_create_citizen_account(
            phone_lookup_hash=h_concurrent,
            verified_e164_phone="+919811115555",
            legacy_candidate_ids=(legacy_race_id,),
        )

    with ThreadPoolExecutor(max_workers=4) as executor:
        raced_ids = list(executor.map(sql_race, range(4)))
    assert raced_ids == [legacy_race_id] * 4


@pytest.mark.skipif(
    not os.getenv("TEST_POSTGRES_URL") or os.getenv("TEST_POSTGRES_DISPOSABLE") != "1",
    reason=(
        "Dedicated disposable PostgreSQL unavailable; set TEST_POSTGRES_URL and "
        "TEST_POSTGRES_DISPOSABLE=1 to execute live SQL & RLS integration tests."
    ),
)
def test_live_postgres_citizen_accounts_and_rls_integration() -> None:
    """Real PostgreSQL + non-BYPASSRLS RLS + concurrency suite in an isolated disposable schema."""
    import psycopg
    from psycopg import sql as pg_sql
    from urllib.parse import parse_qsl, quote, urlencode, urlparse, urlunparse

    base_url = os.environ["TEST_POSTGRES_URL"]
    temp_schema = f"wp01b_it_{uuid.uuid4().hex[:12]}"
    rls_role = f"wp01b_rls_{uuid.uuid4().hex[:12]}"

    # Scope pool connections exclusively to the throwaway schema (keeps public clean).
    parsed = urlparse(base_url)
    qs = dict(parse_qsl(parsed.query))
    qs["options"] = f"-c search_path={temp_schema},public"
    scoped_url = urlunparse(parsed._replace(query=urlencode(qs, quote_via=quote)))

    cfg = Settings(
        app_env="development",
        jwt_secret="live-pg-jwt-secret-at-least-32-chars-0001",
        citizen_identity_pepper="live-pg-pepper-secret-at-least-32-chars-0001",
        database_url=scoped_url,
    )
    schema_sql = (Path(__file__).resolve().parents[2] / "database" / "schema.sql").read_text(
        encoding="utf-8"
    )
    repo: DatabaseRepository | None = None
    try:
        with psycopg.connect(base_url, autocommit=True) as admin_conn:
            admin_conn.execute(pg_sql.SQL("CREATE SCHEMA {}").format(pg_sql.Identifier(temp_schema)))
            admin_conn.execute(
                pg_sql.SQL("SET search_path TO {}, public").format(pg_sql.Identifier(temp_schema))
            )
            admin_conn.execute(schema_sql)
            admin_conn.execute(
                pg_sql.SQL("CREATE ROLE {} NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOLOGIN").format(
                    pg_sql.Identifier(rls_role)
                )
            )
            admin_conn.execute(
                pg_sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(
                    pg_sql.Identifier(temp_schema), pg_sql.Identifier(rls_role)
                )
            )
            admin_conn.execute(
                pg_sql.SQL(
                    "GRANT SELECT, INSERT ON TABLE {}.citizen_accounts, {}.citizen_vault, {}.media_attachments TO {}"
                ).format(
                    pg_sql.Identifier(temp_schema),
                    pg_sql.Identifier(temp_schema),
                    pg_sql.Identifier(temp_schema),
                    pg_sql.Identifier(rls_role),
                )
            )

        repo = DatabaseRepository(cfg)

        # 1. Concurrent new-citizen creation resolves identically via ON CONFLICT
        phone_e164 = f"+9198{str(uuid.uuid4().int % 10**8).zfill(8)}"
        phone_hash = hash_citizen_phone(phone_e164, cfg)
        barrier = threading.Barrier(6)

        def create_concurrent(_: int) -> str:
            barrier.wait()
            return repo.get_or_create_citizen_account(
                phone_lookup_hash=phone_hash,
                verified_e164_phone=phone_e164,
            )

        with ThreadPoolExecutor(max_workers=6) as pool:
            ids = list(pool.map(create_concurrent, range(6)))
        assert len(set(ids)) == 1

        # 2. Returning-citizen lookup across fresh repo instance resolves identical persistent UUID
        repo2 = DatabaseRepository(cfg)
        try:
            assert (
                repo2.get_or_create_citizen_account(
                    phone_lookup_hash=phone_hash,
                    verified_e164_phone=phone_e164,
                )
                == ids[0]
            )
        finally:
            repo2.close()

        # 3. Concurrent legacy vault ownership recovery + rejection of NULL & mismatched phones
        match_phone = "+919877665544"
        match_uid = to_auth_uuid(f"citizen-{match_phone}")
        null_phone = "+919877665533"
        null_uid = to_auth_uuid(f"citizen-{null_phone}")
        mismatch_phone = "+919877665522"
        mismatch_uid = to_auth_uuid(f"citizen-{mismatch_phone}")

        repo.create_citizen_vault(
            auth_user_id=match_uid,
            anonymized_alias=f"ANON-{uuid.uuid4().hex[:6]}",
            full_name="SQL Legacy Citizen",
            phone=match_phone,
            email=None,
            precise_address=None,
            precise_lat=None,
            precise_lng=None,
        )
        repo.create_citizen_vault(
            auth_user_id=null_uid,
            anonymized_alias=f"ANON-{uuid.uuid4().hex[:6]}",
            full_name=None,
            phone=None,
            email=None,
            precise_address=None,
            precise_lat=None,
            precise_lng=None,
        )
        repo.create_citizen_vault(
            auth_user_id=mismatch_uid,
            anonymized_alias=f"ANON-{uuid.uuid4().hex[:6]}",
            full_name="Other Citizen",
            phone="+919800001111",
            email=None,
            precise_address=None,
            precise_lat=None,
            precise_lng=None,
        )

        rec_barrier = threading.Barrier(4)
        match_hash = hash_citizen_phone(match_phone, cfg)

        def recover_concurrent(_: int) -> str:
            rec_barrier.wait()
            return repo.get_or_create_citizen_account(  # type: ignore[union-attr]
                phone_lookup_hash=match_hash,
                verified_e164_phone=match_phone,
                legacy_candidate_ids=(match_uid,),
            )

        with ThreadPoolExecutor(max_workers=4) as pool:
            recovered_ids = list(pool.map(recover_concurrent, range(4)))
        assert recovered_ids == [match_uid] * 4

        assert (
            repo.get_or_create_citizen_account(
                phone_lookup_hash=hash_citizen_phone(null_phone, cfg),
                verified_e164_phone=null_phone,
                legacy_candidate_ids=(null_uid,),
            )
            != null_uid
        )
        assert (
            repo.get_or_create_citizen_account(
                phone_lookup_hash=hash_citizen_phone(mismatch_phone, cfg),
                verified_e164_phone=mismatch_phone,
                legacy_candidate_ids=(mismatch_uid,),
            )
            != mismatch_uid
        )

        # 4. Duplicate phone_lookup_hash with distinct auth_user_id actually executes INSERT & triggers UniqueViolation
        with psycopg.connect(scoped_url) as conn:
            with pytest.raises(psycopg.errors.UniqueViolation):
                with conn.transaction():
                    conn.execute(
                        "INSERT INTO citizen_accounts (auth_user_id, phone_lookup_hash) VALUES (%s::uuid, %s)",
                        (str(uuid.uuid4()), phone_hash),
                    )

        # 5. Live Postgres media_attachments lifecycle: quota & concurrent claim
        m_uid = str(uuid.uuid4())
        m_att = str(uuid.uuid4())
        repo.create_media_attachment(
            attachment_id=m_att,
            uploader_auth_user_id=m_uid,
            uploader_role="citizen",
            storage_backend="local",
            object_key=f"{uuid.uuid4().hex}.jpg",
            content_type="image/jpeg",
            byte_size=64,
            max_unattached_per_user=1,
        )
        claim_barrier = threading.Barrier(4)
        with ThreadPoolExecutor(max_workers=4) as pool:
            def _live_claim(_: int) -> str:
                claim_barrier.wait()
                return repo.claim_media_attachment(m_att, uploader_auth_user_id=m_uid)[0]  # type: ignore[union-attr]
            assert sorted(pool.map(_live_claim, range(4))) == ["CONFLICT", "CONFLICT", "CONFLICT", "OK"]
        repo.release_media_attachment_claim(m_att)

        # 6. Actual non-owner, NOBYPASSRLS role access-control verification (not metadata-only)
        with psycopg.connect(scoped_url) as rls_conn:
            with rls_conn.transaction():
                # Owner sees committed rows first (proves rows exist before role switch)
                owner_acct_cnt = rls_conn.execute("SELECT COUNT(*) FROM citizen_accounts").fetchone()
                owner_vault_cnt = rls_conn.execute("SELECT COUNT(*) FROM citizen_vault").fetchone()
                owner_media_cnt = rls_conn.execute("SELECT COUNT(*) FROM media_attachments").fetchone()
                assert owner_acct_cnt and owner_acct_cnt[0] >= 1
                assert owner_vault_cnt and owner_vault_cnt[0] >= 1
                assert owner_media_cnt and owner_media_cnt[0] >= 1

                rls_conn.execute(pg_sql.SQL("SET LOCAL ROLE {}").format(pg_sql.Identifier(rls_role)))
                # Without permissive RLS policies, non-owner NOBYPASSRLS role sees 0 rows & cannot insert
                assert rls_conn.execute("SELECT auth_user_id FROM citizen_accounts").fetchall() == []
                assert rls_conn.execute("SELECT vault_id, phone FROM citizen_vault").fetchall() == []
                assert rls_conn.execute("SELECT attachment_id, object_key FROM media_attachments").fetchall() == []
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    with rls_conn.transaction():
                        rls_conn.execute(
                            "INSERT INTO citizen_accounts (auth_user_id, phone_lookup_hash) VALUES (%s::uuid, %s)",
                            (str(uuid.uuid4()), "rls-blocked-hash"),
                        )
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    with rls_conn.transaction():
                        rls_conn.execute(
                            """
                            INSERT INTO media_attachments (
                                attachment_id, uploader_auth_user_id, uploader_role,
                                storage_backend, object_key, content_type, byte_size
                            ) VALUES (%s::uuid, %s::uuid, 'citizen', 'local', 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.jpg', 'image/jpeg', 12)
                            """,
                            (str(uuid.uuid4()), str(uuid.uuid4())),
                        )
    finally:
        if repo is not None:
            repo.close()
        with psycopg.connect(base_url, autocommit=True) as cleanup_conn:
            cleanup_conn.execute(pg_sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(pg_sql.Identifier(temp_schema)))
            cleanup_conn.execute(pg_sql.SQL("DROP ROLE IF EXISTS {}").format(pg_sql.Identifier(rls_role)))
