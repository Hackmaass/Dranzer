"""Records of the extensions: one table, in memory and in PostgreSQL. Every call joins the open ``repo.transaction()``.

A record is ``{kind, key, grievance_id, data, created_at, updated_at}``. ``created_at`` is real time: put a time that
counts for a deadline into ``data``, from ``clock.now``.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
import json
from typing import Any

from psycopg.types.json import Jsonb

from app.db import DatabaseRepository

Record = dict[str, Any]
# Read many times for every case and changed almost never, so they stay in memory (see ``repo.remembered``).
_REMEMBERED = {"clock", "policy_active"}
_FIELDS = "kind, key, grievance_id, data, created_at, updated_at"


def _plain(data: dict[str, Any]) -> dict[str, Any]:
    """A copy, as the database gives it back. A value that JSON cannot hold fails here, also in memory."""
    return json.loads(json.dumps(data, ensure_ascii=False))


def _out(row: Record | None) -> Record | None:
    return {**row, "data": _plain(row["data"])} if row else None


def put_once(repo: DatabaseRepository, kind: str, key: str, data: dict[str, Any], *, grievance_id: str | None = None) -> bool:
    """False: the key exists already, and nothing changed."""
    data = _plain(data)
    if repo._pool is not None:
        with repo._connection() as conn:
            new = conn.execute(
                "INSERT INTO extension_records (kind, key, grievance_id, data) VALUES (%s, %s, %s, %s)"
                " ON CONFLICT (kind, key) DO NOTHING",
                (kind, key, grievance_id, Jsonb(data)),
            ).rowcount == 1
        if new and kind in _REMEMBERED:
            repo.forget(f"{kind}|{key}")
        return new
    with repo._lock:
        if (kind, key) in repo._extension_records:
            return False
        now = datetime.now(timezone.utc)
        repo._extension_records[kind, key] = {
            "kind": kind, "key": key, "grievance_id": grievance_id, "data": data, "created_at": now, "updated_at": now,
        }
        return True


def put(repo: DatabaseRepository, kind: str, key: str, data: dict[str, Any], *, grievance_id: str | None = None) -> None:
    """Create or replace. Without ``grievance_id`` a record keeps the one it has."""
    data = _plain(data)
    if repo._pool is not None:
        with repo._connection() as conn:
            conn.execute(
                "INSERT INTO extension_records (kind, key, grievance_id, data) VALUES (%s, %s, %s, %s)"
                " ON CONFLICT (kind, key) DO UPDATE SET data = EXCLUDED.data, updated_at = NOW(),"
                " grievance_id = COALESCE(EXCLUDED.grievance_id, extension_records.grievance_id)",
                (kind, key, grievance_id, Jsonb(data)),
            )
        if kind in _REMEMBERED:
            repo.forget(f"{kind}|{key}")
        return
    with repo._lock:
        if not put_once(repo, kind, key, data, grievance_id=grievance_id):
            row = repo._extension_records[kind, key]
            row.update(data=data, updated_at=datetime.now(timezone.utc), grievance_id=grievance_id or row["grievance_id"])


def _read(repo: DatabaseRepository, kind: str, key: str, *, lock: bool = False) -> Record | None:
    if repo._pool is not None:
        with repo._connection() as conn:
            return conn.execute(
                f"SELECT {_FIELDS} FROM extension_records WHERE kind = %s AND key = %s{' FOR UPDATE' if lock else ''}",
                (kind, key),
            ).fetchone()
    with repo._lock:
        return _out(repo._extension_records.get((kind, key)))


def get(repo: DatabaseRepository, kind: str, key: str) -> Record | None:
    if kind in _REMEMBERED and repo._pool is not None:
        return _out(repo.remembered(f"{kind}|{key}", lambda: _read(repo, kind, key)))
    return _read(repo, kind, key)


def find(repo: DatabaseRepository, kind: str, *, grievance_id: str | None = None) -> list[Record]:
    """Oldest first."""
    if repo._pool is not None:
        with repo._connection() as conn:
            return conn.execute(
                f"SELECT {_FIELDS} FROM extension_records WHERE kind = %s AND (%s::text IS NULL OR grievance_id = %s)"
                " ORDER BY record_id",
                (kind, grievance_id, grievance_id),
            ).fetchall()
    with repo._lock:
        return [
            _out(row) for row in repo._extension_records.values()
            if row["kind"] == kind and grievance_id in (None, row["grievance_id"])
        ]


def change(
    repo: DatabaseRepository, kind: str, key: str, edit: Callable[[dict[str, Any]], dict[str, Any]]
) -> Record:
    """Read, edit and save as one step: two changes at the same time never lose one. KeyError: there is no such record."""
    with repo.transaction():
        row = _read(repo, kind, key, lock=True)
        if row is None:
            raise KeyError(f"{kind}: {key}")
        put(repo, kind, key, edit(row["data"]))
        return get(repo, kind, key)
