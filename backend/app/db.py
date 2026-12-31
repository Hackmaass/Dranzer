"""Database repository supporting Supabase PostgreSQL+pgvector and local CSV-backed dev store."""

from __future__ import annotations

import csv
import json
import logging
import math
import selectors
import uuid
from datetime import datetime, timedelta, timezone
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from threading import RLock, local
from time import monotonic
from collections.abc import Callable, Iterable, Iterator
from typing import Any

import httpx
from pgvector.psycopg import register_vector
from psycopg import OperationalError
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from app.config import Settings, get_settings
from app.services.media_service import (
    safe_local_attachment_path,
    validate_legacy_object_key,
    validate_object_key,
)
from app.services.phone_numbers import normalize_e164_phone
from app.services.roles import EVERYTHING, Scope


class AttachmentQuotaExceededError(Exception):
    """Raised when an uploader exceeds the unattached attachment quota."""


def _parse_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in {"true", "1", "yes"}


def _strip_embedding(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    if "embedding" in row:
        return {k: v for k, v in row.items() if k != "embedding"}
    return row


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


# An officer reads these first, so they are never compared with other people's cases.
logger = logging.getLogger(__name__)

# Also covers INTEGRITY_RELEASED: a bribery complaint is never shown next to other people's cases.
_PRIVATE_HOLDS = ("SAFETY_SCREEN_HOLD", "INTEGRITY_")
_MATCH_COLUMNS = (
    "grievance_id", "raw_complaint_text", "english_complaint_text", "category_id", "department_id",
    "broad_location_taluka", "broad_location_locality", "geo_lat", "geo_lng", "location_precision",
    "duplicate_group_id", "status", "created_at",
)
_PHOTO_VERSIONS = ", ".join(
    "(SELECT attachment_id::text FROM media_attachments m WHERE m.grievance_id = grievances.grievance_id"
    f" AND m.media_kind = '{kind}' AND m.status = 'ATTACHED' LIMIT 1) AS {kind}_media_version" for kind in ("before", "after")
)
_DONE_STATUSES = ("Resolved", "Auto-Resolved", "Closed")
_PRIORITY_RANK = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
_SESSION_MEMORY_SECONDS = 30.0
_REMEMBERED_SECONDS = 10.0  # The official lists. A change made here counts at once, one made elsewhere after this time.
_HISTORY_SECONDS = 600.0  # The past cases of the organisers. They only change when somebody loads them again.
_TRUSTED_SECONDS = 30.0  # So long after its last use a connection is taken without asking. Every question is a trip.

# Open work first, then severity, then the nearest deadline. The queue is limited, so
# ordering by newest would silently drop an old critical case.
_QUEUE_ORDER_SQL = (
    "(status IN ('Resolved', 'Auto-Resolved', 'Closed')), "
    "array_position(ARRAY['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'], priority::text), "
    "due_at, created_at"
)


def _queue_order(row: dict[str, Any]) -> tuple[Any, ...]:
    return (
        row["status"] in _DONE_STATUSES,
        _PRIORITY_RANK.get(row["priority"], len(_PRIORITY_RANK)),
        row["due_at"],
        row["created_at"],
    )


class _SteadyPool(ConnectionPool):
    """Never hands out a connection that a database restart cut.

    The pool's own ``check`` waits longer after each dead connection; this one goes straight to the next.
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self._last_used: dict[int, float] = {}
        super().__init__(*args, **kwargs)

    def _is_open(self, conn: Any) -> bool:
        try:
            with selectors.DefaultSelector() as waiting:
                waiting.register(conn.fileno(), selectors.EVENT_READ)
                if waiting.select(0):  # An idle connection has nothing to say, except that it was closed.
                    return False
            # Also ask the database itself after a longer rest. The system's own signs of life notice a cut line sooner.
            now = monotonic()
            if now - self._last_used.get(id(conn), 0.0) > _TRUSTED_SECONDS:
                self.check_connection(conn)
            if len(self._last_used) > 100:
                self._last_used.clear()
            self._last_used[id(conn)] = now
            return True
        except OperationalError:
            return False

    @contextmanager
    def connection(self, timeout: float | None = None) -> Iterator[Any]:
        conn = self.getconn(timeout)
        for _ in range(self.max_size):
            if self._is_open(conn):
                break
            conn.close()
            self.putconn(conn)
            conn = self.getconn(timeout)
        try:
            with conn:
                yield conn
        finally:
            self.putconn(conn)


_DEPARTMENT_COLUMNS = (
    "department_id", "department_name", "service_scope", "jurisdiction_type", "jurisdiction_mapping", "contact_email_demo",
    "contact_channel", "mock_webhook_id", "is_real_contact", "notes",
)
_CATEGORY_COLUMNS = (
    "category_id", "category", "subcategory", "responsible_department_id", "responsible_department", "default_assignee",
    "sla_days", "sensitive", "identity_hiding", "default_priority", "auto_resolution_allowed", "policy_note",
)


class DatabaseRepository:
    """Unified repository over PostgreSQL+pgvector or an in-memory CSV-seeded fallback."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._lock = RLock()
        # Taken before a connection, never after: one group of changes at a time, and one audit chain.
        self.write_lock = RLock()
        self._local = local()
        self._pool: ConnectionPool | None = None

        # Local fallback state (used in unit tests or when DATABASE_URL is unset)
        self._departments: dict[str, dict[str, Any]] = {}
        self._categories: dict[str, dict[str, Any]] = {}
        self._historical: list[dict[str, Any]] = []
        self._citizen_accounts: dict[str, dict[str, Any]] = {}
        self._vault: dict[str, dict[str, Any]] = {}
        self._duplicate_groups: dict[str, dict[str, Any]] = {}
        self._grievances: dict[str, dict[str, Any]] = {}
        self._work_orders: list[dict[str, Any]] = []
        self._audit_logs: list[dict[str, Any]] = []
        self._notifications: list[dict[str, Any]] = []
        self._submission_keys: dict[tuple[str, str], str] = {}
        self._supervisor_alerts: dict[tuple[str, str, int], dict[str, Any]] = {}
        self._media_attachments: dict[str, dict[str, Any]] = {}
        self._chats: dict[str, dict[str, Any]] = {}
        self._officers: dict[str, dict[str, Any]] = {}
        self._officer_sessions: dict[str, dict[str, Any]] = {}
        self._extension_records: dict[tuple[str, str], dict[str, Any]] = {}
        self._grievance_counter = 0

        # Whose sessions were looked up a moment ago. Emptied whenever a login or a session changes.
        self._seen_sessions: dict[str, tuple[float, dict[str, Any] | None]] = {}
        self._session_changes = 0
        # The official lists and the active policy: read many times for every case, changed almost never.
        self._remembered: dict[str, tuple[float, Any]] = {}
        self._remembered_changes = 0
        self.first_account_checked = ""  # Which value of the server's setting the first login has.

        if settings.has_postgres:
            self._init_pool()
        else:
            self._load_csv_fallback()

    @contextmanager
    def _connection(self, *, group: bool = False) -> Iterator[Any]:
        """This thread's open transaction, or a connection of its own.

        Alone, every statement is saved at once: one trip to the database instead of three. ``group``: several statements
        that are saved together or not at all.
        """
        open_one = getattr(self._local, "conn", None)
        if open_one is not None:
            yield open_one
            return
        assert self._pool is not None
        with self._pool.connection() as conn:
            if group:
                with conn.transaction():
                    yield conn
            else:
                yield conn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Save everything inside, or nothing. Never call an outside service in here: others are waiting."""
        if getattr(self._local, "after", None) is not None:
            yield  # Part of the group that is already open.
            return
        after: list[Callable[[], Any]] = []
        with self.write_lock:
            self._local.after = after
            try:
                if self._pool is not None:
                    with self._pool.connection() as conn, conn.transaction():
                        self._local.conn = conn
                        yield
                else:
                    with self._lock:
                        undo = self._memory_copy()
                        try:
                            yield
                        except BaseException:
                            for name, rows in undo.items():
                                current = getattr(self, name)
                                current.clear()
                                current.extend(rows) if isinstance(rows, list) else current.update(rows)
                            raise
            finally:
                self._local.conn = None
                self._local.after = None
                self._local.own_changes = None
        for action in after:
            try:
                action()
            except Exception as exc:  # The case is saved. The outbox shows what was not sent.
                logger.error("A step after saving failed (%s)", type(exc).__name__)

    def remembered(self, name: str, load: Callable[[], Any], seconds: float = _REMEMBERED_SECONDS) -> Any:
        """The value of ``load``, asked at most once in this time. Never change what this returns: copy it."""
        if name in (getattr(self._local, "own_changes", None) or ()):
            return load()  # This thread's own change, which is not saved yet.
        with self._lock:
            changes, seen = self._remembered_changes, self._remembered.get(name)
        if seen and monotonic() - seen[0] < seconds:
            return seen[1]
        value = load()
        with self._lock:
            if changes == self._remembered_changes:  # Nobody changed it while we were asking.
                self._remembered[name] = (monotonic(), value)
        return value

    def forget(self, *names: str) -> None:
        """Call this when one of them changed: at once for this thread, for everybody once it is saved."""
        if getattr(self._local, "after", None) is not None:
            self._local.own_changes = {*(getattr(self._local, "own_changes", None) or ()), *names}

        def gone() -> None:
            with self._lock:
                self._remembered_changes += 1
                for name in names:
                    self._remembered.pop(name, None)

        self.after_commit(gone)

    def after_commit(self, action: Callable[[], Any]) -> None:
        """Run once the open transaction is saved, or now when there is none. For sending things out."""
        waiting = getattr(self._local, "after", None)
        if waiting is None:
            action()
        else:
            waiting.append(action)

    def _memory_copy(self) -> dict[str, Any]:
        names = (
            "_vault", "_duplicate_groups", "_grievances", "_work_orders", "_audit_logs", "_notifications",
            "_submission_keys", "_supervisor_alerts", "_media_attachments", "_chats", "_officers", "_officer_sessions",
            "_extension_records", "_categories", "_departments",
        )
        copy = {}
        for name in names:
            rows = getattr(self, name)
            copy[name] = (
                [dict(r) for r in rows]
                if isinstance(rows, list)
                else {k: dict(v) if isinstance(v, dict) else v for k, v in rows.items()}
            )
        return copy

    def _init_pool(self) -> None:
        def _configure(conn: Any) -> None:
            register_vector(conn)

        self._pool = _SteadyPool(
            conninfo=self.settings.database_url,
            min_size=3,  # A new connection costs several trips, so some always wait ready.
            max_size=8,
            timeout=5.0,  # The longest a request waits for a free or new connection.
            kwargs={
                "row_factory": dict_row,
                "autocommit": True,  # See ``_connection``.
                "connect_timeout": 5,
                # Notice a frozen or unplugged database after about 15 seconds instead of many minutes.
                "keepalives_idle": 5,
                "keepalives_interval": 3,
                "keepalives_count": 3,
                "tcp_user_timeout": 15_000,
            },
            configure=_configure,
        )

    def _load_csv_fallback(self) -> None:
        data_dir = self.settings.data_dir
        dept_path = data_dir / "department_directory.csv"
        cat_path = data_dir / "grievance_category_master.csv"
        hist_path = data_dir / "mock_grievance_history.csv"

        if dept_path.exists():
            with dept_path.open("r", encoding="utf-8-sig", newline="") as f:
                for row in csv.DictReader(f):
                    row["is_real_contact"] = _parse_bool(row.get("is_real_contact", False))
                    self._departments[row["department_id"]] = row

        if cat_path.exists():
            with cat_path.open("r", encoding="utf-8-sig", newline="") as f:
                for row in csv.DictReader(f):
                    row["sla_days"] = int(row["sla_days"])
                    row["sensitive"] = _parse_bool(row["sensitive"])
                    row["identity_hiding"] = _parse_bool(row["identity_hiding"])
                    row["auto_resolution_allowed"] = _parse_bool(row["auto_resolution_allowed"])
                    self._categories[row["category_id"]] = row

        if hist_path.exists():
            with hist_path.open("r", encoding="utf-8-sig", newline="") as f:
                for row in csv.DictReader(f):
                    row["sla_days"] = int(row["sla_days"])
                    row["sensitive"] = _parse_bool(row["sensitive"])
                    row["identity_hiding"] = _parse_bool(row["identity_hiding"])
                    row["ai_auto_closed"] = _parse_bool(row["ai_auto_closed"])
                    row["resolution_date"] = row["resolution_date"] or None
                    row["embedding"] = None
                    self._historical.append(row)

    @property
    def mode(self) -> str:
        return "postgres" if self._pool is not None else "memory_csv"

    def close(self) -> None:
        if self._pool is not None:
            self._pool.close()

    def health_check(self) -> dict[str, Any]:
        if self._pool is not None:
            with self._connection(group=True) as conn:
                row = conn.execute("SELECT COUNT(*) AS count FROM categories").fetchone()
                hist_row = conn.execute(
                    "SELECT COUNT(*) AS total, COUNT(embedding) AS embedded FROM historical_grievances"
                ).fetchone()
            return {
                "backend": "postgres",
                "categories_count": row["count"] if row else 0,
                "historical_total": hist_row["total"] if hist_row else 0,
                "historical_embedded": hist_row["embedded"] if hist_row else 0,
            }
        return {
            "backend": "memory_csv",
            "categories_count": len(self._categories),
            "historical_total": len(self._historical),
            "historical_embedded": sum(1 for h in self._historical if h.get("embedding")),
        }

    # ------------------------------------------------------------------
    # Categories & Departments
    # ------------------------------------------------------------------
    def get_categories(self) -> list[dict[str, Any]]:
        """The types that a new complaint can have. ``get_category`` also finds one that a later policy took back."""
        if self._pool is not None:
            rows = [dict(row) for row in self._official("categories", "category_id").values()]
        else:
            rows = sorted(self._categories.values(), key=lambda x: x["category_id"])
        return [row for row in rows if not row.get("withdrawn")]

    def _official(self, table: str, key: str) -> dict[str, dict[str, Any]]:
        def load() -> dict[str, dict[str, Any]]:
            with self._connection() as conn:
                return {row[key]: row for row in conn.execute(f"SELECT * FROM {table} ORDER BY {key}").fetchall()}

        return self.remembered(table, load)

    def replace_policy(self, departments: list[dict[str, Any]], categories: list[dict[str, Any]]) -> None:
        """Extension 1: a whole new directory and category master at once. Run it in ``transaction()``.

        Nothing is deleted, because old cases point to their type and department. A type that is not in the new master is
        only marked as withdrawn."""
        if self._pool is not None:
            with self._connection(group=True) as conn, conn.cursor() as cur:
                for table, key, columns, rows in (
                    ("departments", "department_id", _DEPARTMENT_COLUMNS, departments),
                    ("categories", "category_id", _CATEGORY_COLUMNS, categories),
                ):
                    cur.executemany(
                        f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join(['%s'] * len(columns))})"
                        f" ON CONFLICT ({key}) DO UPDATE SET {', '.join(f'{c} = EXCLUDED.{c}' for c in columns[1:])}",
                        [[row[column] for column in columns] for row in rows],
                    )
                cur.execute("UPDATE categories SET withdrawn = NOT (category_id = ANY(%s))", ([c["category_id"] for c in categories],))
            self.forget("departments", "categories")
            return
        with self._lock:
            self._departments.update({row["department_id"]: {c: row[c] for c in _DEPARTMENT_COLUMNS} for row in departments})
            now = {row["category_id"]: {c: row[c] for c in _CATEGORY_COLUMNS} for row in categories}
            gone = {key: {**row, "withdrawn": True} for key, row in self._categories.items() if key not in now}
            self._categories.update({**now, **gone})

    def get_category(self, category_id: str) -> dict[str, Any] | None:
        if self._pool is not None:
            row = self._official("categories", "category_id").get(category_id)
            return dict(row) if row else None
        return self._categories.get(category_id)

    def get_departments(self) -> list[dict[str, Any]]:
        if self._pool is not None:
            return [dict(row) for row in self._official("departments", "department_id").values()]
        return sorted(self._departments.values(), key=lambda x: x["department_id"])

    def get_department(self, department_id: str) -> dict[str, Any] | None:
        if self._pool is not None:
            row = self._official("departments", "department_id").get(department_id)
            return dict(row) if row else None
        return self._departments.get(department_id)

    # ------------------------------------------------------------------
    # Historical Grievances (RAG & SLA Baselines)
    # ------------------------------------------------------------------
    def list_historical_grievances(
        self,
        category_id: str | None = None,
        taluka: str | None = None,
        status: str | None = None,
        q: str | None = None,
        limit: int = 50,
        offset: int = 0,
        scope: Scope = EVERYTHING,
    ) -> list[dict[str, Any]]:
        if self._pool is not None:
            clauses = [scope.records_sql]
            if category_id:
                clauses.append("category_id = %(category)s")
            if taluka:
                clauses.append("LOWER(broad_location_taluka) = LOWER(%(taluka)s)")
            if status:
                clauses.append("LOWER(status) = LOWER(%(status)s)")
            if q:
                clauses.append("complaint_text ILIKE %(words)s")
            params = {
                **scope.values, "category": category_id, "taluka": taluka, "status": status,
                "words": f"%{q}%", "limit": limit, "offset": offset,
            }
            sql = (
                "SELECT grievance_id, complaint_text, category_id, category, subcategory, "
                "department_id, broad_location_taluka, broad_location_locality, "
                "submission_date, resolution_date, status, resolution_text, citizen_feedback, "
                "priority, sla_days, sensitive, identity_hiding, resolution_actor, ai_auto_closed "
                f"FROM historical_grievances WHERE {' AND '.join(clauses)} "
                "ORDER BY grievance_id LIMIT %(limit)s OFFSET %(offset)s"
            )
            with self._connection() as conn:
                return conn.execute(sql, params).fetchall()

        results = [r for r in self._historical if scope.allows_record(r)]
        if category_id:
            results = [r for r in results if r["category_id"] == category_id]
        if taluka:
            results = [r for r in results if r["broad_location_taluka"].lower() == taluka.lower()]
        if status:
            results = [r for r in results if r["status"].lower() == status.lower()]
        if q:
            ql = q.lower()
            results = [r for r in results if ql in r["complaint_text"].lower()]
        return [
            {k: v for k, v in r.items() if k != "embedding"}
            for r in results[offset : offset + limit]
        ]

    def match_historical_grievances(
        self,
        query_embedding: list[float] | None,
        query_text: str = "",
        top_k: int = 5,
    ) -> list[dict[str, Any]]:
        """Past cases that may help an officer. Private ones are never shown as evidence."""
        if self._pool is not None and query_embedding:
            with self._connection() as conn:
                return conn.execute(
                    """
                    SELECT grievance_id, complaint_text, category_id, category, subcategory, department_id,
                           broad_location_taluka, broad_location_locality, status, resolution_text,
                           citizen_feedback, resolution_actor, 1 - (embedding <=> %(v)s::vector) AS similarity
                    FROM historical_grievances
                    WHERE embedding IS NOT NULL AND NOT sensitive AND NOT identity_hiding
                    ORDER BY embedding <=> %(v)s::vector LIMIT %(top)s
                    """,
                    {"v": query_embedding, "top": top_k},
                ).fetchall()

        # Fallback: vector similarity if available, otherwise lexical overlap against CSV history
        scored: list[tuple[float, dict[str, Any]]] = []
        tokens = {t for t in query_text.lower().split() if len(t) > 2}
        for row in self._historical:
            if row["sensitive"] or row["identity_hiding"]:
                continue
            if query_embedding and row.get("embedding"):
                sim = _cosine_similarity(query_embedding, row["embedding"])
            elif tokens:
                row_tokens = set(row["complaint_text"].lower().split()) | set(row["subcategory"].lower().split())
                overlap = len(tokens & row_tokens)
                sim = overlap / max(len(tokens), 1)
            else:
                sim = 0.0
            if sim > 0.0:
                copy = {k: v for k, v in row.items() if k != "embedding"}
                copy["similarity"] = round(float(sim), 4)
                scored.append((sim, copy))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [item[1] for item in scored[:top_k]]

    def get_historical_grievances_by_ids(self, grievance_ids: list[str]) -> list[dict[str, Any]]:
        """Fetch full historical precedent rows by grievance_id (excluding vector)."""
        clean_ids = [str(gid).strip() for gid in grievance_ids if gid]
        if not clean_ids:
            return []
        if self._pool is not None:
            sql = (
                "SELECT grievance_id, complaint_text, category_id, category, subcategory, "
                "department_id, broad_location_taluka, broad_location_locality, "
                "submission_date, resolution_date, status, resolution_text, citizen_feedback, "
                "priority, sla_days, sensitive, identity_hiding, resolution_actor, ai_auto_closed "
                "FROM historical_grievances WHERE grievance_id = ANY(%s)"
            )
            with self._connection() as conn:
                rows = conn.execute(sql, (clean_ids,)).fetchall()
            by_id = {r["grievance_id"]: r for r in rows}
            return [by_id[gid] for gid in clean_ids if gid in by_id]

        by_id = {r["grievance_id"]: r for r in self._historical}
        return [
            {k: v for k, v in by_id[gid].items() if k != "embedding"}
            for gid in clean_ids
            if gid in by_id
        ]

    def get_historical_sla_stats(self) -> dict[str, dict[str, Any]]:
        """Return breach rate, satisfaction metrics & avg resolution days by category_id."""
        if self._pool is not None:
            sql = """
                SELECT
                    category_id,
                    COUNT(*) AS total_cases,
                    COUNT(resolution_date) AS resolved_cases,
                    SUM(
                        CASE WHEN resolution_date IS NOT NULL
                             AND (resolution_date - submission_date) > sla_days THEN 1 ELSE 0 END
                    ) AS breached_cases,
                    SUM(
                        CASE WHEN LOWER(COALESCE(citizen_feedback, '')) = 'satisfied' THEN 1 ELSE 0 END
                    ) AS satisfied_cases,
                    SUM(
                        CASE WHEN LOWER(COALESCE(citizen_feedback, '')) = 'not satisfied' THEN 1 ELSE 0 END
                    ) AS not_satisfied_cases,
                    AVG(
                        CASE WHEN resolution_date IS NOT NULL
                             THEN (resolution_date - submission_date)::float ELSE NULL END
                    ) AS avg_resolution_days
                FROM historical_grievances
                GROUP BY category_id
            """

            def load() -> list[dict[str, Any]]:
                with self._connection() as conn:
                    return conn.execute(sql).fetchall()

            rows = self.remembered("history", load, _HISTORY_SECONDS)
            out: dict[str, dict[str, Any]] = {}
            for r in rows:
                resolved = r["resolved_cases"] or 0
                breached = r["breached_cases"] or 0
                satisfied = r["satisfied_cases"] or 0
                not_sat = r["not_satisfied_cases"] or 0
                out[r["category_id"]] = {
                    "total_cases": r["total_cases"],
                    "resolved_cases": resolved,
                    "breached_cases": breached,
                    "breach_rate": round(breached / resolved, 3) if resolved else 0.0,
                    "satisfied_cases": satisfied,
                    "not_satisfied_cases": not_sat,
                    "satisfaction_rate": round(satisfied / resolved, 3) if resolved else 0.0,
                    "avg_resolution_days": round(float(r["avg_resolution_days"] or 0.0), 2),
                }
            return out

        grouped: dict[str, list[dict[str, Any]]] = {}
        for row in self._historical:
            grouped.setdefault(row["category_id"], []).append(row)
        out = {}
        for cat_id, rows in grouped.items():
            resolved_durations: list[int] = []
            breached = 0
            satisfied = 0
            not_sat = 0
            for r in rows:
                fb = str(r.get("citizen_feedback") or "").strip().lower()
                if fb == "satisfied":
                    satisfied += 1
                elif fb == "not satisfied":
                    not_sat += 1
                if r.get("resolution_date"):
                    d1 = datetime.strptime(str(r["submission_date"]), "%Y-%m-%d").date()
                    d2 = datetime.strptime(str(r["resolution_date"]), "%Y-%m-%d").date()
                    days = (d2 - d1).days
                    resolved_durations.append(days)
                    if days > int(r["sla_days"]):
                        breached += 1
            resolved_count = len(resolved_durations)
            out[cat_id] = {
                "total_cases": len(rows),
                "resolved_cases": resolved_count,
                "breached_cases": breached,
                "breach_rate": round(breached / resolved_count, 3) if resolved_count else 0.0,
                "satisfied_cases": satisfied,
                "not_satisfied_cases": not_sat,
                "satisfaction_rate": round(satisfied / resolved_count, 3) if resolved_count else 0.0,
                "avg_resolution_days": round(sum(resolved_durations) / resolved_count, 2)
                if resolved_count
                else 0.0,
            }
        return out

    def get_command_analytics(self, scope: Scope = EVERYTHING) -> dict[str, Any]:
        """Aggregate live + 800-record dataset workload across departments, talukas, and categories."""
        from collections import Counter

        def _parse_day(val: Any) -> Any:
            if not val:
                return None
            if isinstance(val, datetime):
                return val.date()
            if hasattr(val, "year") and hasattr(val, "month"):
                return val
            try:
                return datetime.strptime(str(val)[:10], "%Y-%m-%d").date()
            except ValueError:
                return None

        if self._pool is not None:
            with self._connection() as conn:
                hist_rows = conn.execute(
                    f"""
                    SELECT grievance_id, category_id, category, subcategory, department_id,
                           broad_location_taluka, broad_location_locality, submission_date,
                           resolution_date, status, resolution_text, citizen_feedback, sla_days,
                           sensitive, identity_hiding, resolution_actor, ai_auto_closed
                    FROM historical_grievances WHERE {scope.records_sql}
                    """,
                    scope.values,
                ).fetchall()
        else:
            hist_rows = [h for h in self._historical if scope.allows_record(h)]

        live_rows = self.list_grievances(scope=scope, limit=None)
        depts = self.get_departments()
        cats = self.get_categories()
        if scope.department_id:
            depts = [d for d in depts if d["department_id"] == scope.department_id]
            cats = [c for c in cats if c["responsible_department_id"] == scope.department_id]
        cat_map = {c["category_id"]: c for c in cats}
        dept_map = {d["department_id"]: d for d in depts}

        urgent_statuses = {"In Review", "Disputed", "Escalated", "Submitted"}
        closed_live_statuses = {"Closed", "Resolved", "Auto-Resolved"}
        open_hist_statuses = {"Submitted", "In Progress"}

        # Department accumulators
        dept_buckets: dict[str, dict[str, Any]] = {
            d["department_id"]: {
                "department_id": d["department_id"],
                "department_name": d["department_name"],
                "service_scope": d["service_scope"],
                "live_total": 0,
                "live_open": 0,
                "live_urgent": 0,
                "live_sla_risk": 0,
                "historical_total": 0,
                "historical_open": 0,
                "historical_resolved": 0,
                "historical_breached": 0,
                "historical_satisfied": 0,
                "historical_not_satisfied": 0,
                "_res_days": [],
            }
            for d in depts
        }

        # Taluka accumulators
        taluka_buckets: dict[str, dict[str, Any]] = {}
        taluka_localities: dict[str, Counter[str]] = {}
        taluka_issues: dict[str, Counter[str]] = {}

        def _ensure_taluka(name: str) -> dict[str, Any]:
            if name not in taluka_buckets:
                taluka_buckets[name] = {
                    "taluka": name,
                    "live_total": 0,
                    "live_open": 0,
                    "live_sensitive": 0,
                    "live_sla_risk": 0,
                    "historical_total": 0,
                    "historical_open": 0,
                    "historical_breached": 0,
                }
                taluka_localities[name] = Counter()
                taluka_issues[name] = Counter()
            return taluka_buckets[name]

        # Category accumulators
        cat_buckets: dict[str, dict[str, Any]] = {
            c["category_id"]: {
                "category_id": c["category_id"],
                "category": c["category"],
                "subcategory": c["subcategory"],
                "department_id": c["department_id"] if "department_id" in c else c["responsible_department_id"],
                "department_name": c["responsible_department"],
                "sla_days": c["sla_days"],
                "sensitive": bool(c["sensitive"]),
                "live_total": 0,
                "live_open": 0,
                "historical_total": 0,
                "historical_open": 0,
                "historical_resolved": 0,
                "historical_breached": 0,
                "historical_satisfied": 0,
                "historical_not_satisfied": 0,
                "_res_days": [],
            }
            for c in cats
        }

        hist_open_total = 0
        hist_resolved_total = 0
        hist_breached_total = 0
        hist_sat_total = 0
        hist_unsat_total = 0

        for h in hist_rows:
            did = h.get("department_id") or ""
            cid = h.get("category_id") or ""
            taluka = (h.get("broad_location_taluka") or "Unknown").strip()
            locality = (h.get("broad_location_locality") or "").strip()
            fb = str(h.get("citizen_feedback") or "").strip().lower()
            is_open = h.get("status") in open_hist_statuses
            is_sensitive = bool(h.get("sensitive") or h.get("identity_hiding"))

            d1 = _parse_day(h.get("submission_date"))
            d2 = _parse_day(h.get("resolution_date"))
            days = (d2 - d1).days if d1 and d2 else None
            breached = days is not None and days > int(h.get("sla_days") or 7)

            if is_open:
                hist_open_total += 1
            if days is not None:
                hist_resolved_total += 1
            if breached:
                hist_breached_total += 1
            if fb == "satisfied":
                hist_sat_total += 1
            elif fb == "not satisfied":
                hist_unsat_total += 1

            if did in dept_buckets:
                db = dept_buckets[did]
                db["historical_total"] += 1
                if is_open:
                    db["historical_open"] += 1
                if days is not None:
                    db["historical_resolved"] += 1
                    db["_res_days"].append(days)
                if breached:
                    db["historical_breached"] += 1
                if fb == "satisfied":
                    db["historical_satisfied"] += 1
                elif fb == "not satisfied":
                    db["historical_not_satisfied"] += 1

            tb = _ensure_taluka(taluka)
            tb["historical_total"] += 1
            if is_open:
                tb["historical_open"] += 1
            if breached:
                tb["historical_breached"] += 1
            if locality and not is_sensitive:
                taluka_localities[taluka][locality] += 1
            sub_label = h.get("subcategory") or cat_map.get(cid, {}).get("subcategory") or cid
            if sub_label:
                taluka_issues[taluka][sub_label] += 1

            if cid in cat_buckets:
                cb = cat_buckets[cid]
                cb["historical_total"] += 1
                if is_open:
                    cb["historical_open"] += 1
                if days is not None:
                    cb["historical_resolved"] += 1
                    cb["_res_days"].append(days)
                if breached:
                    cb["historical_breached"] += 1
                if fb == "satisfied":
                    cb["historical_satisfied"] += 1
                elif fb == "not satisfied":
                    cb["historical_not_satisfied"] += 1

        live_open_total = 0
        live_urgent_total = 0
        live_sensitive_total = 0
        live_disputed_total = 0
        live_risk_total = 0

        for g in live_rows:
            did = g.get("department_id") or ""
            cid = g.get("category_id") or ""
            taluka = (g.get("broad_location_taluka") or "Unknown").strip()
            locality = (g.get("broad_location_locality") or "").strip()
            is_open = g.get("status") not in closed_live_statuses
            is_risk = g.get("sla_alert_status") in {"AT_RISK", "BREACHED", "ESCALATED"}
            is_urgent = g.get("status") in urgent_statuses or is_risk
            is_sensitive = bool(g.get("sensitive") or g.get("identity_hiding"))

            if is_open:
                live_open_total += 1
            if is_urgent:
                live_urgent_total += 1
            if is_sensitive:
                live_sensitive_total += 1
            if g.get("status") == "Disputed":
                live_disputed_total += 1
            if is_risk:
                live_risk_total += 1

            if did in dept_buckets:
                db = dept_buckets[did]
                db["live_total"] += 1
                if is_open:
                    db["live_open"] += 1
                if is_urgent:
                    db["live_urgent"] += 1
                if is_risk:
                    db["live_sla_risk"] += 1

            tb = _ensure_taluka(taluka)
            tb["live_total"] += 1
            if is_open:
                tb["live_open"] += 1
            if is_sensitive:
                tb["live_sensitive"] += 1
            if is_risk:
                tb["live_sla_risk"] += 1
            if locality and not is_sensitive:
                taluka_localities[taluka][locality] += 1
            sub_label = cat_map.get(cid, {}).get("subcategory") or cid
            if sub_label:
                taluka_issues[taluka][sub_label] += 1

            if cid in cat_buckets:
                cb = cat_buckets[cid]
                cb["live_total"] += 1
                if is_open:
                    cb["live_open"] += 1

        dept_list: list[dict[str, Any]] = []
        for db in dept_buckets.values():
            res_days = db.pop("_res_days")
            resolved = db["historical_resolved"]
            breach_rate = round(db["historical_breached"] / resolved, 3) if resolved else 0.0
            sat_rate = round(db["historical_satisfied"] / resolved, 3) if resolved else 0.0
            avg_days = round(sum(res_days) / len(res_days), 1) if res_days else 0.0
            combined = db["live_total"] + db["historical_total"]
            score = round(
                db["live_urgent"] * 24
                + db["live_sla_risk"] * 15
                + db["live_open"] * 8
                + breach_rate * 40
                + db["historical_open"] * 0.5
                + db["historical_not_satisfied"] * 1.4,
                1,
            )
            level = (
                "High Focus"
                if (db["live_urgent"] > 0 or score >= 45.0)
                else ("Watch" if (score >= 25.0 or db["live_open"] > 0) else "Steady")
            )
            reasons: list[str] = []
            if db["live_urgent"] > 0:
                reasons.append(f"{db['live_urgent']} active needing decision")
            elif db["live_open"] > 0:
                reasons.append(f"{db['live_open']} active open")
            if db["historical_breached"] > 0:
                reasons.append(f"{db['historical_breached']} delayed in past records")
            if db["historical_open"] > 0:
                reasons.append(f"{db['historical_open']} unresolved in dataset")
            if db["historical_not_satisfied"] > 0:
                reasons.append(f"{db['historical_not_satisfied']} dissatisfied ratings")
            db.update(
                {
                    "combined_queries": combined,
                    "breach_rate": breach_rate,
                    "satisfaction_rate": sat_rate,
                    "avg_resolution_days": avg_days,
                    "attention_score": score,
                    "attention_level": level,
                    "focus_reason": " · ".join(reasons[:3]) if reasons else "Operating within target limits",
                }
            )
            dept_list.append(db)
        dept_list.sort(key=lambda x: (x["attention_score"], x["combined_queries"]), reverse=True)

        taluka_list: list[dict[str, Any]] = []
        for tname, tb in taluka_buckets.items():
            combined = tb["live_total"] + tb["historical_total"]
            locs = [
                {"locality": loc, "count": cnt}
                for loc, cnt in taluka_localities[tname].most_common(3)
            ]
            top_issue_pair = taluka_issues[tname].most_common(1)
            top_issue = top_issue_pair[0][0] if top_issue_pair else "General Civic"
            score = round(
                tb["live_open"] * 12
                + tb["live_sla_risk"] * 15
                + tb["live_sensitive"] * 10
                + tb["historical_open"] * 0.8
                + tb["historical_breached"] * 0.6
                + combined * 0.25,
                1,
            )
            level = (
                "High Focus"
                if (tb["live_sla_risk"] > 0 or tb["live_sensitive"] > 0 or score >= 45.0)
                else ("Watch" if (score >= 35.0 or tb["live_open"] > 0) else "Steady")
            )
            reasons = []
            if tb["live_total"] > 0:
                reasons.append(f"{tb['live_total']} active")
            if tb["historical_open"] > 0:
                reasons.append(f"{tb['historical_open']} open backlog")
            if tb["historical_breached"] > 0:
                reasons.append(f"{tb['historical_breached']} delayed past cases")
            tb.update(
                {
                    "combined_queries": combined,
                    "top_issue": top_issue,
                    "top_localities": locs,
                    "attention_score": score,
                    "attention_level": level,
                    "focus_reason": " · ".join(reasons[:3]) if reasons else "Balanced load",
                }
            )
            taluka_list.append(tb)
        taluka_list.sort(key=lambda x: (x["attention_score"], x["combined_queries"]), reverse=True)

        cat_list: list[dict[str, Any]] = []
        for cb in cat_buckets.values():
            res_days = cb.pop("_res_days")
            resolved = cb["historical_resolved"]
            cb["combined_queries"] = cb["live_total"] + cb["historical_total"]
            cb["breach_rate"] = round(cb["historical_breached"] / resolved, 3) if resolved else 0.0
            cb["satisfaction_rate"] = round(cb["historical_satisfied"] / resolved, 3) if resolved else 0.0
            cb["avg_resolution_days"] = round(sum(res_days) / len(res_days), 1) if res_days else 0.0
            cat_list.append(cb)
        cat_list.sort(key=lambda x: (x["combined_queries"], x["historical_breached"]), reverse=True)

        top_dept = dept_list[0] if dept_list else None
        top_taluka = taluka_list[0] if taluka_list else None
        top_cat = cat_list[0] if cat_list else None

        hist_auto_rows = [h for h in hist_rows if h.get("ai_auto_closed")]
        hist_auto_cat_counts = Counter(
            (h.get("category_id") or "", h.get("subcategory") or cat_map.get(h.get("category_id") or "", {}).get("subcategory", ""))
            for h in hist_auto_rows
        )
        live_auto_rows = [
            g
            for g in live_rows
            if g.get("ai_auto_closed")
            or g.get("status") == "Auto-Resolved"
            or str(g.get("policy_gate_reason") or "").startswith("AUTO_WORKFLOW_APPROVED")
        ]
        live_auto_list = []
        for g in live_auto_rows:
            c = cat_map.get(g.get("category_id") or "", {})
            d = dept_map.get(g.get("department_id") or "", {})
            conf = float(g.get("confidence_score") or 0.0)
            live_auto_list.append(
                {
                    "grievance_id": g["grievance_id"],
                    "category_id": g["category_id"],
                    "subcategory": c.get("subcategory") or g["category_id"],
                    "department_name": d.get("department_name") or g["department_id"],
                    "taluka": g["broad_location_taluka"],
                    "locality": g["broad_location_locality"],
                    "status": g["status"],
                    "confidence_score": round(conf, 2),
                    "sla_days": g["sla_days"],
                    "policy_gate_reason": g["policy_gate_reason"],
                    "ai_summary": g["ai_summary"],
                    "resolution_text": g.get("resolution_text") or "",
                    "reasons": [
                        "Simple question about the official directory",
                        "Answered from the department directory and service list",
                        "The citizen accepts or disputes the answer",
                    ]
                    if g.get("ai_auto_closed")
                    else [
                        f"Category {g['category_id']} allows routine automated workflow",
                        "Non-sensitive & non-identity-hiding report",
                        f"AI classification confidence {int(conf * 100)}% (>= 85% threshold)",
                        "Single standalone report with work-order auto-dispatched",
                    ],
                }
            )

        auto_closed_brief = {
            "live_count": len(live_auto_list),
            "live_cases": live_auto_list,
            "historical_count": len(hist_auto_rows),
            "historical_top_categories": [
                {"category_id": cid, "subcategory": sub, "count": cnt}
                for (cid, sub), cnt in hist_auto_cat_counts.most_common(6)
            ],
            "historical_samples": [
                {
                    "grievance_id": h["grievance_id"],
                    "category_id": h.get("category_id"),
                    "subcategory": h.get("subcategory") or "",
                    "taluka": h.get("broad_location_taluka") or "",
                    "resolution_text": h.get("resolution_text") or "",
                    "citizen_feedback": h.get("citizen_feedback") or "No feedback received",
                }
                for h in hist_auto_rows[:6]
            ],
            "guardrails_summary": (
                "Only simple questions about the official directory are answered automatically. "
                "Repairs and sensitive cases never are. Citizens can dispute and reopen anytime."
            ),
        }

        return {
            "summary": {
                "live_total": len(live_rows),
                "live_open": live_open_total,
                "live_needs_review": live_urgent_total,
                "live_sensitive": live_sensitive_total,
                "live_disputed": live_disputed_total,
                "live_at_risk": live_risk_total,
                "historical_total": len(hist_rows),
                "historical_open": hist_open_total,
                "historical_resolved": hist_resolved_total,
                "historical_breached": hist_breached_total,
                "historical_satisfied": hist_sat_total,
                "historical_not_satisfied": hist_unsat_total,
                "departments_count": len(depts),
                "categories_count": len(cats),
                "talukas_count": len(taluka_list),
            },
            "focus_highlights": {
                "top_department_id": top_dept["department_id"] if top_dept else None,
                "top_department_name": top_dept["department_name"] if top_dept else "No department",
                "top_department_reason": top_dept["focus_reason"] if top_dept else "",
                "top_taluka_name": top_taluka["taluka"] if top_taluka else "",
                "top_taluka_reason": (
                    f"{top_taluka['combined_queries']} combined complaints · Top issue: {top_taluka['top_issue']}"
                    if top_taluka
                    else ""
                ),
                "top_category_name": top_cat["subcategory"] if top_cat else "Civic Infrastructure",
                "top_category_reason": (
                    f"{top_cat['combined_queries']} cases ({int(top_cat['breach_rate'] * 100)}% past delayed)"
                    if top_cat
                    else ""
                ),
            },
            "departments": dept_list,
            "talukas": taluka_list,
            "categories": cat_list,
            "auto_closed_brief": auto_closed_brief,
        }

    # ------------------------------------------------------------------
    # Verified Citizen Accounts & Citizen Vault (Isolated PII)
    # ------------------------------------------------------------------
    @staticmethod
    def _vault_phones_match(phones: list[str | None], verified_e164: str) -> bool:
        matched = False
        for raw in phones:
            if not raw or not str(raw).strip():
                continue
            try:
                if normalize_e164_phone(str(raw)) != verified_e164:
                    return False
                matched = True
            except ValueError:
                return False
        return matched

    def has_citizen_account(self, auth_user_id: str) -> bool:
        """Only a phone number that was checked with a code by SMS has an account here."""
        if self._pool is not None:
            with self._connection() as conn:
                return conn.execute(
                    "SELECT 1 FROM citizen_accounts WHERE auth_user_id = %s::uuid", (auth_user_id,)
                ).fetchone() is not None
        return any(str(a["auth_user_id"]) == auth_user_id for a in self._citizen_accounts.values())

    def get_or_create_citizen_account(
        self,
        *,
        phone_lookup_hash: str,
        verified_e164_phone: str,
        legacy_candidate_ids: tuple[str, ...] = (),
    ) -> str:
        """Atomically resolve or create the persistent auth_user_id for a verified phone."""
        if self._pool is not None:
            with self._connection() as conn:
                with conn.transaction():
                    existing = conn.execute(
                        """
                        UPDATE citizen_accounts
                        SET updated_at = NOW()
                        WHERE phone_lookup_hash = %s
                        RETURNING auth_user_id
                        """,
                        (phone_lookup_hash,),
                    ).fetchone()
                    if existing:
                        return str(existing["auth_user_id"])

                    chosen_id: str | None = None
                    for candidate in legacy_candidate_ids:
                        taken = conn.execute(
                            "SELECT 1 FROM citizen_accounts WHERE auth_user_id = %s::uuid",
                            (candidate,),
                        ).fetchone()
                        if taken:
                            continue
                        vault_rows = conn.execute(
                            "SELECT phone FROM citizen_vault WHERE auth_user_id = %s::uuid",
                            (candidate,),
                        ).fetchall()
                        if vault_rows and self._vault_phones_match(
                            [r.get("phone") for r in vault_rows], verified_e164_phone
                        ):
                            chosen_id = candidate
                            break

                    final_id = chosen_id or str(uuid.uuid4())
                    row = conn.execute(
                        """
                        INSERT INTO citizen_accounts (auth_user_id, phone_lookup_hash)
                        VALUES (%s::uuid, %s)
                        ON CONFLICT (phone_lookup_hash) DO UPDATE
                            SET updated_at = NOW()
                        RETURNING auth_user_id
                        """,
                        (final_id, phone_lookup_hash),
                    ).fetchone()
                    return str(row["auth_user_id"])

        with self._lock:
            now = datetime.now(timezone.utc)
            existing = self._citizen_accounts.get(phone_lookup_hash)
            if existing:
                existing["updated_at"] = now
                return str(existing["auth_user_id"])

            claimed_ids = {str(a["auth_user_id"]) for a in self._citizen_accounts.values()}
            chosen_id = None
            for candidate in legacy_candidate_ids:
                if candidate in claimed_ids:
                    continue
                vault_rows = [
                    v for v in self._vault.values() if str(v.get("auth_user_id")) == candidate
                ]
                if vault_rows and self._vault_phones_match(
                    [v.get("phone") for v in vault_rows], verified_e164_phone
                ):
                    chosen_id = candidate
                    break

            auth_user_id = chosen_id or str(uuid.uuid4())
            self._citizen_accounts[phone_lookup_hash] = {
                "auth_user_id": auth_user_id,
                "phone_lookup_hash": phone_lookup_hash,
                "created_at": now,
                "updated_at": now,
            }
            return auth_user_id

    def create_citizen_vault(
        self,
        *,
        auth_user_id: str | None,
        anonymized_alias: str,
        full_name: str | None,
        phone: str | None,
        email: str | None,
        precise_address: str | None,
        precise_lat: float | None,
        precise_lng: float | None,
    ) -> str:
        vault_id = str(uuid.uuid4())
        if self._pool is not None:
            with self._connection() as conn:
                conn.execute(
                    """
                    INSERT INTO citizen_vault (
                        vault_id, auth_user_id, anonymized_alias, full_name, phone, email,
                        precise_address, precise_lat, precise_lng
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        vault_id,
                        auth_user_id,
                        anonymized_alias,
                        full_name,
                        phone,
                        email,
                        precise_address,
                        precise_lat,
                        precise_lng,
                    ),
                )
            return vault_id

        with self._lock:
            self._vault[vault_id] = {
                "vault_id": vault_id,
                "auth_user_id": auth_user_id,
                "anonymized_alias": anonymized_alias,
                "full_name": full_name,
                "phone": phone,
                "email": email,
                "precise_address": precise_address,
                "precise_lat": precise_lat,
                "precise_lng": precise_lng,
                "created_at": datetime.now(timezone.utc),
            }
        return vault_id

    def get_citizen_vault(self, vault_id: str | None) -> dict[str, Any] | None:
        if not vault_id:
            return None
        if self._pool is not None:
            with self._connection() as conn:
                return conn.execute(
                    "SELECT * FROM citizen_vault WHERE vault_id = %s", (vault_id,)
                ).fetchone()
        return self._vault.get(vault_id)

    def get_vault_aliases(self, vault_ids: list[str]) -> dict[str, str]:
        """Aliases for many tickets in one query, without reading any contact details."""
        if not vault_ids:
            return {}
        if self._pool is not None:
            with self._connection() as conn:
                rows = conn.execute(
                    "SELECT vault_id, anonymized_alias FROM citizen_vault WHERE vault_id = ANY(%s::uuid[])",
                    (vault_ids,),
                ).fetchall()
            return {str(r["vault_id"]): r["anonymized_alias"] for r in rows}
        return {v: self._vault[v]["anonymized_alias"] for v in vault_ids if v in self._vault}

    def list_grievances_by_auth_user(self, auth_user_id: str) -> list[dict[str, Any]]:
        """Return tickets owned by a specific authenticated citizen auth_user_id."""
        if self._pool is not None:
            with self._connection() as conn:
                rows = conn.execute(
                    """
                    SELECT g.*, cv.anonymized_alias
                    FROM grievances g
                    JOIN citizen_vault cv ON cv.vault_id = g.vault_id
                    WHERE cv.auth_user_id = %s::uuid
                    ORDER BY g.created_at DESC
                    """,
                    (auth_user_id,),
                ).fetchall()
            return self._attach_media_versions([_strip_embedding(r) for r in rows if r is not None])

        matching_vaults = {
            vid: v["anonymized_alias"]
            for vid, v in self._vault.items()
            if str(v.get("auth_user_id")) == str(auth_user_id)
        }
        rows = []
        for g in sorted(self._grievances.values(), key=lambda r: r["created_at"], reverse=True):
            if g.get("vault_id") in matching_vaults:
                copy = {k: v for k, v in g.items() if k != "embedding"}
                copy["anonymized_alias"] = matching_vaults[g["vault_id"]]
                rows.append(copy)
        return self._attach_media_versions(rows)

    # ------------------------------------------------------------------
    # Live Grievances & Duplicate Groups
    # ------------------------------------------------------------------
    def next_grievance_id(self) -> str:
        if self._pool is not None:
            with self._connection() as conn:
                row = conn.execute("SELECT COUNT(*) AS cnt FROM grievances").fetchone()
                seq = (row["cnt"] if row else 0) + 1
            return f"GRV-2026-{seq:04d}-{uuid.uuid4().hex[:4].upper()}"
        with self._lock:
            self._grievance_counter += 1
            return f"GRV-2026-{self._grievance_counter:04d}"

    def match_live_grievances(
        self,
        query_embedding: list[float] | None,
        taluka: str,
        window_days: int = 14,
        query_text: str = "",
        top_k: int = 200,
        category_id: str | None = None,
        closed_too: bool = False,
    ) -> list[dict[str, Any]]:
        """Recent open cases in the taluka, the same problem type first. Private cases are left out."""
        if self._pool is not None:
            with self._connection() as conn:
                return conn.execute(
                    """
                    SELECT grievance_id, raw_complaint_text, english_complaint_text, category_id, department_id,
                           broad_location_taluka, broad_location_locality, geo_lat, geo_lng, location_precision,
                           duplicate_group_id, status, created_at,
                           COALESCE(1 - (embedding <=> %(v)s::vector), 0) AS similarity
                    FROM grievances
                    WHERE LOWER(broad_location_taluka) = LOWER(%(taluka)s)
                      AND created_at >= NOW() - make_interval(days => %(days)s)
                      AND (%(closed)s OR status <> 'Closed') AND NOT ai_auto_closed AND NOT sensitive
                      AND policy_gate_reason NOT LIKE '%%SAFETY_SCREEN_HOLD%%'
                      AND policy_gate_reason NOT LIKE '%%INTEGRITY\\_%%'
                    ORDER BY (category_id = %(cat)s) DESC NULLS LAST, similarity DESC, created_at DESC
                    LIMIT %(top)s
                    """,
                    {"v": query_embedding, "taluka": taluka, "days": window_days, "cat": category_id, "top": top_k,
                     "closed": closed_too},
                ).fetchall()

        cutoff = datetime.now(timezone.utc) - timedelta(days=window_days)
        tokens = {t for t in query_text.lower().split() if len(t) > 2}
        matches: list[dict[str, Any]] = []
        for g in list(self._grievances.values()):
            if (
                g["broad_location_taluka"].lower() != taluka.lower()
                or g["created_at"] < cutoff
                or (g["status"] == "Closed" and not closed_too)
                or g["ai_auto_closed"]
                or g["sensitive"]
                or any(hold in g["policy_gate_reason"] for hold in _PRIVATE_HOLDS)
            ):
                continue
            if query_embedding and g.get("embedding"):
                sim = _cosine_similarity(query_embedding, g["embedding"])
            else:
                g_tokens = set(g["english_complaint_text"].lower().split())
                sim = len(tokens & g_tokens) / max(len(tokens | g_tokens), 1)
            matches.append({**{key: g.get(key) for key in _MATCH_COLUMNS}, "similarity": round(float(sim), 4)})
        matches.sort(key=lambda m: (m["category_id"] == category_id, m["similarity"], m["created_at"]), reverse=True)
        return matches[:top_k]

    def create_duplicate_group(
        self,
        *,
        title: str,
        category_id: str,
        taluka: str,
        locality: str | None,
    ) -> str:
        group_id = str(uuid.uuid4())
        if self._pool is not None:
            with self._connection() as conn:
                conn.execute(
                    """
                    INSERT INTO duplicate_groups (
                        group_id, title, category_id, broad_location_taluka, broad_location_locality, status
                    ) VALUES (%s, %s, %s, %s, %s, 'SUGGESTED')
                    """,
                    (group_id, title, category_id, taluka, locality),
                )
            return group_id

        with self._lock:
            self._duplicate_groups[group_id] = {
                "group_id": group_id,
                "title": title,
                "category_id": category_id,
                "broad_location_taluka": taluka,
                "broad_location_locality": locality,
                "status": "SUGGESTED",
                "created_at": datetime.now(timezone.utc),
            }
        return group_id

    def list_duplicate_groups(self, scope: Scope = EVERYTHING) -> list[dict[str, Any]]:
        """Groups with their cases. An officer sees only the own cases, and no empty groups."""
        if self._pool is not None:
            with self._connection(group=True) as conn:
                groups = conn.execute(
                    "SELECT * FROM duplicate_groups ORDER BY created_at DESC"
                ).fetchall()
                tickets = conn.execute(
                    f"""
                    SELECT duplicate_group_id, grievance_id, status, broad_location_locality, ai_summary, created_at
                    FROM grievances
                    WHERE duplicate_group_id IS NOT NULL AND {scope.sql}
                    ORDER BY created_at ASC
                    """,
                    scope.values,
                ).fetchall()
        else:
            groups = [
                dict(g)
                for g in sorted(self._duplicate_groups.values(), key=lambda x: x["created_at"], reverse=True)
            ]
            tickets = [
                {
                    "duplicate_group_id": g["duplicate_group_id"],
                    "grievance_id": g["grievance_id"],
                    "status": g["status"],
                    "broad_location_locality": g["broad_location_locality"],
                    "ai_summary": g["ai_summary"],
                    "created_at": g["created_at"],
                }
                for g in self._grievances.values()
                if g.get("duplicate_group_id") and scope.allows(g)
            ]
        by_group: dict[str, list[dict[str, Any]]] = {}
        for ticket in tickets:
            by_group.setdefault(str(ticket.pop("duplicate_group_id")), []).append(ticket)
        for group in groups:
            group["tickets"] = by_group.get(str(group["group_id"]), [])
        return [g for g in groups if g["tickets"] or scope.everything]

    def update_duplicate_group_status(self, group_id: str, status: str) -> dict[str, Any] | None:
        if self._pool is not None:
            with self._connection() as conn:
                return conn.execute(
                    "UPDATE duplicate_groups SET status = %s WHERE group_id = %s RETURNING *",
                    (status, group_id),
                ).fetchone()
        with self._lock:
            grp = self._duplicate_groups.get(group_id)
            if grp:
                grp["status"] = status
            return grp

    def _attach_media_versions(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not rows:
            return rows
        versions: dict[str, dict[str, str | None]] = {
            r["grievance_id"]: {"before": None, "after": None}
            for r in rows
            if r.get("grievance_id")
        }
        gids = list(versions.keys())
        if not gids:
            return rows

        if self._pool is not None:
            with self._connection() as conn:
                att_rows = conn.execute(
                    """
                    SELECT grievance_id, media_kind, attachment_id::text AS version_id
                    FROM media_attachments
                    WHERE grievance_id = ANY(%s) AND status = 'ATTACHED'
                    """,
                    (gids,),
                ).fetchall()
            for att in att_rows:
                gid = att.get("grievance_id")
                kind = att.get("media_kind")
                if gid in versions and kind in ("before", "after"):
                    versions[gid][kind] = str(att["version_id"])
        else:
            with self._lock:
                for att in self._media_attachments.values():
                    if att.get("status") != "ATTACHED":
                        continue
                    gid = att.get("grievance_id")
                    kind = att.get("media_kind")
                    if gid in versions and kind in ("before", "after"):
                        versions[gid][kind] = str(att["attachment_id"])

        for row in rows:
            ver = versions.get(row.get("grievance_id", ""), {})
            row["before_media_version"] = ver.get("before")
            row["after_media_version"] = ver.get("after")
        return rows

    def create_grievance(
        self,
        record: dict[str, Any],
        *,
        vault_payload: dict[str, Any] | None = None,
        attachment_id: str | None = None,
        submission_key: tuple[str, str] | None = None,
    ) -> dict[str, Any]:
        normalized_att_id: str | None = None
        if attachment_id:
            normalized_att_id = str(uuid.UUID(str(attachment_id).strip()))
        # In a demo with a moved clock, a new case starts at the moved time, like its deadline.
        filed_at = record.get("filed_at")

        if self._pool is not None:
            with self._connection() as conn:
                with conn.transaction():
                    if vault_payload is not None:
                        conn.execute(
                            """
                            INSERT INTO citizen_vault (
                                vault_id, auth_user_id, anonymized_alias, full_name, phone, email,
                                precise_address, precise_lat, precise_lng, contact_phone
                            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                            """,
                            (
                                vault_payload["vault_id"],
                                vault_payload["auth_user_id"],
                                vault_payload["anonymized_alias"],
                                vault_payload["full_name"],
                                vault_payload["phone"],
                                vault_payload["email"],
                                vault_payload["precise_address"],
                                vault_payload["precise_lat"],
                                vault_payload["precise_lng"],
                                vault_payload.get("contact_phone"),
                            ),
                        )
                    row = conn.execute(
                        """
                        INSERT INTO grievances (
                            grievance_id, vault_id, duplicate_group_id,
                            original_language, raw_complaint_text, english_complaint_text,
                            image_url, ai_image_assessment,
                            category_id, department_id, assigned_officer,
                            broad_location_taluka, broad_location_locality,
                            geo_lat, geo_lng, location_precision,
                            priority, status, sensitive, identity_hiding, auto_resolution_allowed,
                            ai_summary, ai_explanation, sentiment, confidence_score,
                            policy_gate_reason, retrieved_case_ids,
                            sla_days, due_at, sla_risk_score, sla_alert_status,
                            langfuse_trace_id, langfuse_trace_url,
                            resolution_actor, resolution_text, ai_auto_closed,
                            embedding, case_notes, created_at
                        ) VALUES (
                            %(grievance_id)s, %(vault_id)s, %(duplicate_group_id)s,
                            %(original_language)s, %(raw_complaint_text)s, %(english_complaint_text)s,
                            %(image_url)s, %(ai_image_assessment)s,
                            %(category_id)s, %(department_id)s, %(assigned_officer)s,
                            %(broad_location_taluka)s, %(broad_location_locality)s,
                            %(geo_lat)s, %(geo_lng)s, %(location_precision)s,
                            %(priority)s, %(status)s, %(sensitive)s, %(identity_hiding)s, %(auto_resolution_allowed)s,
                            %(ai_summary)s, %(ai_explanation)s, %(sentiment)s, %(confidence_score)s,
                            %(policy_gate_reason)s, %(retrieved_case_ids_json)s,
                            %(sla_days)s, %(due_at)s, %(sla_risk_score)s, %(sla_alert_status)s,
                            %(langfuse_trace_id)s, %(langfuse_trace_url)s,
                            %(resolution_actor)s, %(resolution_text)s, %(ai_auto_closed)s,
                            %(embedding)s, %(case_notes_json)s, COALESCE(%(filed_at)s, NOW())
                        )
                        RETURNING *
                        """,
                        {
                            **record,
                            "retrieved_case_ids_json": Jsonb(record.get("retrieved_case_ids", [])),
                            "case_notes_json": Jsonb(record.get("case_notes") or {}),
                            "filed_at": filed_at,
                        },
                    ).fetchone()
                    if normalized_att_id is not None:
                        linked = conn.execute(
                            """
                            UPDATE media_attachments
                            SET grievance_id = %s, media_kind = 'before', status = 'ATTACHED',
                                attached_at = NOW(), updated_at = NOW()
                            WHERE attachment_id = %s AND status = 'CLAIMING'
                            RETURNING attachment_id
                            """,
                            (record["grievance_id"], normalized_att_id),
                        ).fetchone()
                        if not linked:
                            raise RuntimeError("Failed to bind claimed attachment to grievance.")
                    if submission_key:
                        # Same transaction as the case: both exist, or neither does.
                        conn.execute(
                            "INSERT INTO submission_keys (owner, idempotency_key, grievance_id) VALUES (%s, %s, %s)",
                            (*submission_key, record["grievance_id"]),
                        )
            clean = _strip_embedding(row)
            assert clean is not None
            clean["before_media_version"] = normalized_att_id
            clean["after_media_version"] = None
            return clean

        with self._lock:
            now = filed_at or datetime.now(timezone.utc)
            att_row: dict[str, Any] | None = None
            if normalized_att_id is not None:
                att_row = self._media_attachments.get(normalized_att_id)
                if not att_row or att_row.get("status") != "CLAIMING":
                    raise RuntimeError("Failed to bind claimed attachment to grievance.")
            if vault_payload is not None:
                self._vault[vault_payload["vault_id"]] = {
                    **vault_payload,
                    "created_at": now,
                }
            stored = {
                "case_notes": {},
                "assigned_officer_id": None,
                "field_work": {},
                **record,
                "after_image_url": None,
                "ai_verification_assessment": None,
                "dispute_reason": None,
                "dispute_count": 0,
                "created_at": now,
                "updated_at": now,
                "resolved_at": now if record.get("ai_auto_closed") else None,
            }
            stored.pop("filed_at", None)
            self._grievances[record["grievance_id"]] = stored
            if submission_key:
                self._submission_keys[submission_key] = record["grievance_id"]
            if att_row is not None:
                att_row["grievance_id"] = record["grievance_id"]
                att_row["media_kind"] = "before"
                att_row["status"] = "ATTACHED"
                att_row["attached_at"] = now
                att_row["updated_at"] = now
            out = {k: v for k, v in stored.items() if k != "embedding"}
            out["before_media_version"] = normalized_att_id
            out["after_media_version"] = None
            return out

    def _case_sql(self, conn: Any) -> str:
        """Everything about a case and the versions of its two photos in one question, without the long search numbers."""
        def load() -> str:
            names = [column.name for column in conn.execute("SELECT * FROM grievances LIMIT 0").description]
            return ", ".join(f"grievances.{name}" for name in names if name != "embedding")

        return f"SELECT {self.remembered('columns', load, _HISTORY_SECONDS)}, {_PHOTO_VERSIONS} FROM grievances"

    def get_grievance(self, grievance_id: str) -> dict[str, Any] | None:
        if self._pool is not None:
            with self._connection() as conn:
                return conn.execute(f"{self._case_sql(conn)} WHERE grievance_id = %s", (grievance_id,)).fetchone()
        g = self._grievances.get(grievance_id)
        if not g:
            return None
        clean = {k: v for k, v in g.items() if k != "embedding"}
        return self._attach_media_versions([clean])[0]

    def list_grievances(
        self,
        *,
        department_id: str | None = None,
        status: str | None = None,
        priority: str | None = None,
        sensitive: bool | None = None,
        sla_alert_status: str | None = None,
        vault_id: str | None = None,
        limit: int | None = 100,
        offset: int = 0,
        scope: Scope = EVERYTHING,
    ) -> list[dict[str, Any]]:
        """``scope`` is what the officer may see. The other arguments only choose among those."""
        wanted = {
            "department_id": department_id, "status": status, "priority": priority, "sensitive": sensitive,
            "sla_alert_status": sla_alert_status, "vault_id": vault_id,
        }
        wanted = {column: value for column, value in wanted.items() if value not in (None, "")}
        if self._pool is not None:
            where = " AND ".join([scope.sql, *(f"{column} = %({column})s" for column in wanted)])
            sql = (
                f" WHERE {where} "
                f"ORDER BY {_QUEUE_ORDER_SQL}, grievance_id LIMIT %(limit)s OFFSET %(offset)s"
            )
            with self._connection() as conn:
                return conn.execute(
                    self._case_sql(conn) + sql, {**scope.values, **wanted, "limit": limit, "offset": offset}
                ).fetchall()

        rows = [
            r
            for r in list(self._grievances.values())
            if scope.allows(r) and all(r.get(column) == value for column, value in wanted.items())
        ]
        rows.sort(key=lambda r: (_queue_order(r), r["grievance_id"]))
        rows = rows[offset : None if limit is None else offset + limit]
        return self._attach_media_versions([{k: v for k, v in r.items() if k != "embedding"} for r in rows])

    def get_grievances(self, grievance_ids: Iterable[str]) -> dict[str, dict[str, Any]]:
        """Many cases by their number, with one question to the database."""
        wanted = sorted({gid for gid in grievance_ids if gid})
        if not wanted:
            return {}
        if self._pool is not None:
            with self._connection() as conn:
                rows = conn.execute(f"{self._case_sql(conn)} WHERE grievance_id = ANY(%s)", (wanted,)).fetchall()
            return {row["grievance_id"]: row for row in rows}
        return {gid: case for gid in wanted if (case := self.get_grievance(gid))}

    def list_open_grievances(self, finished: set[str]) -> list[dict[str, Any]]:
        """Every unfinished case, however many there are, with only what the deadline check needs."""
        if self._pool is not None:
            with self._connection() as conn:
                return conn.execute(
                    "SELECT grievance_id, category_id, department_id, broad_location_taluka, status, priority, "
                    "sensitive, policy_gate_reason, sla_days, due_at, created_at, sla_alert_status, sla_risk_score, "
                    "dispute_count, assigned_officer_id, original_language, identity_hiding, case_notes, resolved_at "
                    "FROM grievances WHERE status <> ALL(%s) ORDER BY due_at",
                    (sorted(finished),),
                ).fetchall()
        with self._lock:
            return [
                {k: v for k, v in g.items() if k != "embedding"}
                for g in self._grievances.values()
                if g["status"] not in finished
            ]

    def update_grievance(
        self,
        grievance_id: str,
        updates: dict[str, Any],
        *,
        after_attachment_id: str | None = None,
        only_if: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Change a case. With ``only_if``, returns None when someone else changed those fields first.

        A new status is told to the extensions when ``only_if`` names the old one, as every step of a case does."""
        from app.extensions import hooks

        before = (only_if or {}).get("status")
        updated = self._save_changes(grievance_id, updates, after_attachment_id=after_attachment_id, only_if=only_if)
        if before and updated and before != updated["status"]:
            now = dict(updated)  # The caller may change its copy before this is saved.
            self.after_commit(lambda: hooks.fire("status_changed", self, self.settings, now, before))
        return updated

    def _save_changes(
        self, grievance_id: str, updates: dict[str, Any], *, after_attachment_id: str | None, only_if: dict[str, Any] | None
    ) -> dict[str, Any] | None:
        if not updates and not after_attachment_id:
            return self.get_grievance(grievance_id)
        normalized_after_id: str | None = None
        if after_attachment_id:
            normalized_after_id = str(uuid.UUID(str(after_attachment_id).strip()))

        if self._pool is not None:
            with self._connection() as conn:
                with conn.transaction():
                    if updates:
                        set_parts = [f"{k} = %s" for k in updates]
                        set_parts.append("updated_at = NOW()")
                        same = "".join(f" AND {k} IS NOT DISTINCT FROM %s" for k in only_if or {})
                        values = [Jsonb(v) if isinstance(v, dict) else v for v in updates.values()]
                        params = [*values, grievance_id, *(only_if or {}).values()]
                        sql = f"UPDATE grievances SET {', '.join(set_parts)} WHERE grievance_id = %s{same} RETURNING *"
                        row = conn.execute(sql, params).fetchone()
                    else:
                        row = conn.execute(
                            "SELECT * FROM grievances WHERE grievance_id = %s",
                            (grievance_id,),
                        ).fetchone()
                    if not row:
                        return None
                    if normalized_after_id is not None:
                        conn.execute(
                            """
                            UPDATE media_attachments
                            SET status = 'REPLACED', updated_at = NOW()
                            WHERE grievance_id = %s AND media_kind = 'after' AND status = 'ATTACHED'
                            """,
                            (grievance_id,),
                        )
                        linked = conn.execute(
                            """
                            UPDATE media_attachments
                            SET grievance_id = %s, media_kind = 'after', status = 'ATTACHED',
                                attached_at = NOW(), updated_at = NOW()
                            WHERE attachment_id = %s AND status = 'CLAIMING'
                            RETURNING attachment_id
                            """,
                            (grievance_id, normalized_after_id),
                        ).fetchone()
                        if not linked:
                            raise RuntimeError("Failed to bind after-repair photo to grievance.")
            clean = _strip_embedding(row)
            return self._attach_media_versions([clean])[0] if clean else None

        with self._lock:
            g = self._grievances.get(grievance_id)
            if not g or any(g.get(k) != v for k, v in (only_if or {}).items()):
                return None
            after_row: dict[str, Any] | None = None
            if normalized_after_id is not None:
                after_row = self._media_attachments.get(normalized_after_id)
                if not after_row or after_row.get("status") != "CLAIMING":
                    raise RuntimeError("Failed to bind after-repair photo to grievance.")
            now = datetime.now(timezone.utc)
            g.update(updates)
            g["updated_at"] = now
            if after_row is not None:
                for existing_att in self._media_attachments.values():
                    if (
                        existing_att.get("grievance_id") == grievance_id
                        and existing_att.get("media_kind") == "after"
                        and existing_att.get("status") == "ATTACHED"
                    ):
                        existing_att["status"] = "REPLACED"
                        existing_att["updated_at"] = now
                after_row["grievance_id"] = grievance_id
                after_row["media_kind"] = "after"
                after_row["status"] = "ATTACHED"
                after_row["attached_at"] = now
                after_row["updated_at"] = now
            clean = {k: v for k, v in g.items() if k != "embedding"}
            return self._attach_media_versions([clean])[0]

    # ------------------------------------------------------------------
    # Work-Orders, Audit Logs & Notifications Outbox
    # ------------------------------------------------------------------
    def create_work_order(
        self,
        *,
        grievance_id: str,
        department_id: str,
        mock_webhook_id: str,
        webhook_payload: dict[str, Any],
        created_by: str,
        dispatch_status: str = "SIMULATED_SENT",
    ) -> dict[str, Any]:
        wo_id = str(uuid.uuid4())
        if self._pool is not None:
            with self._connection() as conn:
                return conn.execute(
                    """
                    INSERT INTO work_orders (
                        work_order_id, grievance_id, department_id, mock_webhook_id,
                        webhook_payload, dispatch_status, created_by
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                    RETURNING *
                    """,
                    (
                        wo_id,
                        grievance_id,
                        department_id,
                        mock_webhook_id,
                        Jsonb(webhook_payload),
                        dispatch_status,
                        created_by,
                    ),
                ).fetchone()

        with self._lock:
            row = {
                "work_order_id": wo_id,
                "grievance_id": grievance_id,
                "department_id": department_id,
                "mock_webhook_id": mock_webhook_id,
                "webhook_payload": webhook_payload,
                "dispatch_status": dispatch_status,
                "created_by": created_by,
                "created_at": datetime.now(timezone.utc),
            }
            self._work_orders.append(row)
            return row

    def get_work_order(self, work_order_id: str) -> dict[str, Any] | None:
        try:
            wo_id = str(uuid.UUID(str(work_order_id)))
        except ValueError:
            return None
        if self._pool is not None:
            with self._connection() as conn:
                return conn.execute(
                    "SELECT * FROM work_orders WHERE work_order_id = %s", (wo_id,)
                ).fetchone()
        return next((w for w in self._work_orders if w["work_order_id"] == wo_id), None)

    def update_work_order_status(
        self, work_order_id: str, new_status: str, *, only_from: str | None = None
    ) -> bool:
        """Move a work-order on. Returns False if it was not in the expected state."""
        if self._pool is not None:
            with self._connection() as conn:
                return (
                    conn.execute(
                        """
                        UPDATE work_orders SET dispatch_status = %s
                        WHERE work_order_id = %s AND dispatch_status <> %s
                          AND (%s::text IS NULL OR dispatch_status = %s)
                        """,
                        (new_status, work_order_id, new_status, only_from, only_from),
                    ).rowcount
                    == 1
                )
        with self._lock:
            row = self.get_work_order(work_order_id)
            if (
                row is None
                or row["dispatch_status"] == new_status
                or (only_from is not None and row["dispatch_status"] != only_from)
            ):
                return False
            row["dispatch_status"] = new_status
            return True

    def _in_scope(self, rows: list[dict[str, Any]], scope: Scope) -> list[dict[str, Any]]:
        """In-memory records whose case this officer may see now."""
        if scope.everything:
            return rows
        cases = self._grievances
        return [r for r in rows if r["grievance_id"] in cases and scope.allows(cases[r["grievance_id"]])]

    def list_work_orders(
        self, grievance_id: str | None = None, scope: Scope = EVERYTHING
    ) -> list[dict[str, Any]]:
        if self._pool is not None:
            with self._connection() as conn:
                return conn.execute(
                    f"""
                    SELECT * FROM work_orders
                    WHERE (%(case)s::text IS NULL OR grievance_id = %(case)s)
                      AND (%(all)s OR grievance_id IN (SELECT grievance_id FROM grievances WHERE {scope.sql}))
                    ORDER BY created_at DESC LIMIT CASE WHEN %(case)s::text IS NULL THEN 100 END
                    """,
                    {"case": grievance_id, "all": scope.everything, **scope.values},
                ).fetchall()
        rows = self._in_scope(self._work_orders, scope)
        if grievance_id:
            rows = [r for r in rows if r["grievance_id"] == grievance_id]
        return list(reversed(rows))

    def get_latest_audit_hash(self) -> str:
        if self._pool is not None:
            with self._connection() as conn:
                row = conn.execute(
                    "SELECT entry_hash FROM audit_logs ORDER BY id DESC LIMIT 1"
                ).fetchone()
                return row["entry_hash"] if row else "GENESIS"
        return self._audit_logs[-1]["entry_hash"] if self._audit_logs else "GENESIS"

    def append_audit_log(self, entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Lines of the log in this order, with one question to the database."""
        entries = [{"created_at": datetime.now(timezone.utc), **entry} for entry in entries]
        if self._pool is not None:
            columns = (
                "grievance_id", "actor", "agent_or_user_name", "model_name", "confidence_score", "action",
                "policy_rule_applied", "decision_summary", "metadata", "prev_hash", "entry_hash", "created_at",
            )
            one = f"({', '.join(['%s'] * len(columns))})"
            values = [
                Jsonb(entry.get("metadata") or {}) if name == "metadata" else entry[name]
                for entry in entries
                for name in columns
            ]
            with self._connection() as conn:
                rows = conn.execute(
                    f"INSERT INTO audit_logs ({', '.join(columns)}) VALUES {', '.join([one] * len(entries))} RETURNING *",
                    values,
                ).fetchall()
            return sorted(rows, key=lambda row: row["id"])

        with self._lock:
            rows = [
                {"id": len(self._audit_logs) + n, **entry}
                for n, entry in enumerate(entries, start=1)
            ]
            self._audit_logs.extend(rows)
            return rows

    def audit_chain(self) -> Iterator[dict[str, Any]]:
        """Every entry, oldest first, in parts so that a long chain does not fill the memory."""
        if self._pool is None:
            yield from list(self._audit_logs)
            return
        last_id = 0
        while True:
            with self._connection() as conn:
                rows = conn.execute(
                    "SELECT * FROM audit_logs WHERE id > %s ORDER BY id LIMIT 2000", (last_id,)
                ).fetchall()
            if not rows:
                return
            yield from rows
            last_id = rows[-1]["id"]

    def list_audit_logs(
        self, grievance_id: str | None = None, limit: int = 200, scope: Scope = EVERYTHING
    ) -> list[dict[str, Any]]:
        """One case oldest first, or the newest entries of all cases."""
        if self._pool is not None:
            direction = "ASC" if grievance_id else "DESC"
            with self._connection() as conn:
                return conn.execute(
                    f"""
                    SELECT * FROM audit_logs
                    WHERE (%(case)s::text IS NULL OR grievance_id = %(case)s)
                      AND (%(all)s OR grievance_id IN (SELECT grievance_id FROM grievances WHERE {scope.sql}))
                    ORDER BY id {direction} LIMIT %(limit)s
                    """,
                    {"case": grievance_id, "all": scope.everything, **scope.values, "limit": limit},
                ).fetchall()

        rows = self._in_scope(self._audit_logs, scope)
        if grievance_id:
            return [r for r in rows if r["grievance_id"] == grievance_id][:limit]
        return list(reversed(rows))[:limit]

    def create_notification(
        self,
        *,
        grievance_id: str,
        channel: str,
        recipient_masked: str,
        message_body: str,
        status: str = "SIMULATED_SENT",
        dedupe_key: str | None = None,
    ) -> dict[str, Any] | None:
        """Record a message. Returns None when this exact update was already recorded."""
        notif_id = str(uuid.uuid4())
        if self._pool is not None:
            with self._connection() as conn:
                return conn.execute(
                    """
                    INSERT INTO notifications_outbox (
                        id, grievance_id, channel, recipient_masked, message_body, status, dedupe_key
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (dedupe_key) DO NOTHING
                    RETURNING *
                    """,
                    (notif_id, grievance_id, channel, recipient_masked, message_body, status, dedupe_key),
                ).fetchone()

        with self._lock:
            if dedupe_key and any(n.get("dedupe_key") == dedupe_key for n in self._notifications):
                return None
            row = {
                "id": notif_id,
                "grievance_id": grievance_id,
                "channel": channel,
                "recipient_masked": recipient_masked,
                "message_body": message_body,
                "status": status,
                "dedupe_key": dedupe_key,
                "created_at": datetime.now(timezone.utc),
            }
            self._notifications.append(row)
            return dict(row)

    def get_notification(self, *, notification_id: str | None = None, dedupe_key: str | None = None) -> dict[str, Any] | None:
        if self._pool is not None:
            with self._connection() as conn:
                return conn.execute(
                    "SELECT * FROM notifications_outbox WHERE id::text = %s OR dedupe_key = %s",
                    (notification_id, dedupe_key),
                ).fetchone()
        for row in self._notifications:
            if row["id"] == notification_id or (dedupe_key and row.get("dedupe_key") == dedupe_key):
                return dict(row)
        return None

    def update_notification_status(self, notification_id: str, new_status: str, *, only_from: str) -> bool:
        if self._pool is not None:
            with self._connection() as conn:
                done = conn.execute(
                    "UPDATE notifications_outbox SET status = %s WHERE id::text = %s AND status = %s",
                    (new_status, str(notification_id), only_from),
                )
                return done.rowcount == 1
        with self._lock:
            for row in self._notifications:
                if row["id"] == notification_id and row["status"] == only_from:
                    row["status"] = new_status
                    return True
        return False

    # ------------------------------------------------------------------
    # Submission keys, supervisor alerts and unfinished deliveries
    # ------------------------------------------------------------------
    def find_submission(self, owner: str, key: str) -> str | None:
        if self._pool is not None:
            with self._connection() as conn:
                row = conn.execute(
                    "SELECT grievance_id FROM submission_keys WHERE owner = %s AND idempotency_key = %s", (owner, key)
                ).fetchone()
                return row["grievance_id"] if row else None
        return self._submission_keys.get((owner, key))

    # ------------------------------------------------------------------
    # The open conversation of a citizen
    # ------------------------------------------------------------------
    def get_chat(self, owner: str) -> tuple[int, dict[str, Any]] | None:
        """(version, conversation), or None when this person has not written yet."""
        if self._pool is not None:
            with self._connection() as conn:
                row = conn.execute("SELECT version, state FROM citizen_chats WHERE auth_user_id = %s", (owner,)).fetchone()
                return (row["version"], row["state"]) if row else None
        with self._lock:
            row = self._chats.get(owner)
            return (row["version"], json.loads(row["state"])) if row else None

    def save_chat(self, owner: str, state: dict[str, Any], version: int) -> bool:
        """Save what was read as ``version`` (0 for a new conversation). False: somebody else saved in between."""
        text = json.dumps(state, ensure_ascii=False)
        if self._pool is not None:
            with self._connection(group=True) as conn:
                if version == 0:
                    done = conn.execute(
                        "INSERT INTO citizen_chats (auth_user_id, state) VALUES (%s, %s::jsonb) ON CONFLICT DO NOTHING",
                        (owner, text),
                    )
                else:
                    done = conn.execute(
                        "UPDATE citizen_chats SET state = %s::jsonb, version = version + 1, updated_at = NOW()"
                        " WHERE auth_user_id = %s AND version = %s",
                        (text, owner, version),
                    )
                return done.rowcount == 1
        with self._lock:
            row = self._chats.get(owner)
            if (row["version"] if row else 0) != version:
                return False
            self._chats[owner] = {"version": version + 1, "state": text, "updated_at": datetime.now(timezone.utc)}
            return True

    def delete_chat(self, owner: str) -> None:
        if self._pool is not None:
            with self._connection() as conn:
                conn.execute("DELETE FROM citizen_chats WHERE auth_user_id = %s", (owner,))
            return
        with self._lock:
            self._chats.pop(owner, None)

    def purge_old_chats(self, *, days: int) -> int:
        """Forget conversations nobody continued. Filed cases stay. Returns how many were deleted."""
        limit = datetime.now(timezone.utc) - timedelta(days=days)
        if self._pool is not None:
            with self._connection() as conn:
                return conn.execute("DELETE FROM citizen_chats WHERE updated_at < %s", (limit,)).rowcount
        with self._lock:
            old = [owner for owner, row in self._chats.items() if row["updated_at"] < limit]
            for owner in old:
                del self._chats[owner]
            return len(old)

    # ------------------------------------------------------------------
    # Officer logins and their open sessions
    # ------------------------------------------------------------------
    @staticmethod
    def _account(row: dict[str, Any] | None) -> dict[str, Any] | None:
        return {**row, "officer_id": str(row["officer_id"])} if row else None

    def _forget_sessions(self) -> None:
        with self._lock:
            self._session_changes += 1
            self._seen_sessions.clear()

    def create_officer(self, account: dict[str, Any]) -> dict[str, Any] | None:
        """Returns None when the name is taken."""
        if self._pool is not None:
            with self._connection() as conn:
                row = conn.execute(
                    f"INSERT INTO officer_accounts ({', '.join(account)}) VALUES ({', '.join(['%s'] * len(account))}) "
                    "ON CONFLICT (username) DO NOTHING RETURNING *",
                    list(account.values()),
                ).fetchone()
            return self._account(row)
        with self._lock:
            if any(o["username"] == account["username"] for o in self._officers.values()):
                return None
            created = datetime.now(timezone.utc)
            row = {
                "must_change_password": True, "active": True, "last_login_at": None,
                **account, "created_at": created, "updated_at": created,
            }
            self._officers[account["officer_id"]] = row
            return dict(row)

    def get_officer(self, *, officer_id: str | None = None, username: str | None = None) -> dict[str, Any] | None:
        if self._pool is not None:
            with self._connection() as conn:
                row = conn.execute(
                    "SELECT * FROM officer_accounts WHERE officer_id::text = %s OR username = %s", (officer_id, username)
                ).fetchone()
            return self._account(row)
        with self._lock:
            found = (o for o in self._officers.values() if officer_id == o["officer_id"] or username == o["username"])
            return self._account(next(found, None))

    def list_officers(self) -> list[dict[str, Any]]:
        if self._pool is not None:
            with self._connection() as conn:
                rows = conn.execute("SELECT * FROM officer_accounts ORDER BY created_at, username").fetchall()
            return [self._account(r) for r in rows]
        with self._lock:
            return [dict(o) for o in sorted(self._officers.values(), key=lambda o: (o["created_at"], o["username"]))]

    def update_officer(self, officer_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        if self._pool is not None:
            changes = ", ".join(f"{column} = %s" for column in updates)
            with self._connection() as conn:
                row = conn.execute(
                    f"UPDATE officer_accounts SET {changes}, updated_at = NOW() WHERE officer_id::text = %s RETURNING *",
                    [*updates.values(), officer_id],
                ).fetchone()
        else:
            with self._lock:
                row = self._officers.get(officer_id)
                if row:
                    row.update(updates, updated_at=datetime.now(timezone.utc))
        self._forget_sessions()
        return self._account(row)

    def open_officer_session(self, token_hash: str, officer_id: str, expires_at: datetime) -> None:
        """Also removes sessions that ran out."""
        if self._pool is not None:
            with self._connection(group=True) as conn:
                conn.execute("DELETE FROM officer_sessions WHERE expires_at < NOW()")
                conn.execute(
                    "INSERT INTO officer_sessions (token_hash, officer_id, expires_at) VALUES (%s, %s, %s)",
                    (token_hash, officer_id, expires_at),
                )
            return
        with self._lock:
            self._officer_sessions[token_hash] = {"officer_id": officer_id, "expires_at": expires_at}

    def officer_of_session(self, token_hash: str) -> dict[str, Any] | None:
        """The login of an open session, with ``expires_at``. Every request asks, so the answer is remembered briefly."""
        with self._lock:
            changes = self._session_changes
            seen = self._seen_sessions.get(token_hash)
            if seen and monotonic() - seen[0] < _SESSION_MEMORY_SECONDS:
                return dict(seen[1]) if seen[1] else None
        if self._pool is not None:
            with self._connection() as conn:
                row = self._account(
                    conn.execute(
                        "SELECT a.*, s.expires_at FROM officer_sessions s JOIN officer_accounts a USING (officer_id) "
                        "WHERE s.token_hash = %s",
                        (token_hash,),
                    ).fetchone()
                )
        else:
            session = self._officer_sessions.get(token_hash)
            row = {**self._officers[session["officer_id"]], "expires_at": session["expires_at"]} if session else None
        with self._lock:
            if changes == self._session_changes:  # Nobody signed out or was stopped while we were asking.
                if len(self._seen_sessions) > 2000:
                    self._seen_sessions.clear()
                self._seen_sessions[token_hash] = (monotonic(), row)
        return dict(row) if row else None

    def close_officer_session(self, token_hash: str) -> None:
        if self._pool is not None:
            with self._connection() as conn:
                conn.execute("DELETE FROM officer_sessions WHERE token_hash = %s", (token_hash,))
        else:
            with self._lock:
                self._officer_sessions.pop(token_hash, None)
        self._forget_sessions()

    def close_officer_sessions(self, officer_id: str, *, keep: str = "") -> None:
        """Every session of one person, except the one with the hash ``keep``."""
        if self._pool is not None:
            with self._connection() as conn:
                conn.execute(
                    "DELETE FROM officer_sessions WHERE officer_id::text = %s AND token_hash <> %s", (officer_id, keep)
                )
        else:
            with self._lock:
                ended = [t for t, s in self._officer_sessions.items() if s["officer_id"] == officer_id and t != keep]
                for token_hash in ended:
                    del self._officer_sessions[token_hash]
        self._forget_sessions()

    def create_supervisor_alert(self, grievance_id: str, level: str, reopened_count: int, *, again: bool = False) -> bool:
        """Returns False when the supervisor was already told about this. ``again``: there is news, so tell them anyway."""
        if self._pool is not None:
            with self._connection() as conn:
                done = conn.execute(
                    """
                    INSERT INTO supervisor_alerts (grievance_id, level, reopened_count) VALUES (%s, %s, %s)
                    ON CONFLICT (grievance_id, level, reopened_count)
                    DO UPDATE SET created_at = NOW(), acknowledged_at = NULL, acknowledged_by = NULL WHERE %s
                    """,
                    (grievance_id, level, reopened_count, again),
                )
                return done.rowcount == 1
        with self._lock:
            key = (grievance_id, level, reopened_count)
            if key in self._supervisor_alerts and not again:
                return False
            self._supervisor_alerts[key] = {
                "alert_id": str(uuid.uuid4()),
                "grievance_id": grievance_id,
                "level": level,
                "reopened_count": reopened_count,
                "created_at": datetime.now(timezone.utc),
                "acknowledged_at": None,
                "acknowledged_by": None,
            }
            return True

    def list_supervisor_alerts(self, *, include_seen: bool = False) -> list[dict[str, Any]]:
        if self._pool is not None:
            with self._connection() as conn:
                return conn.execute(
                    "SELECT * FROM supervisor_alerts WHERE %s OR acknowledged_at IS NULL ORDER BY created_at DESC",
                    (include_seen,),
                ).fetchall()
        with self._lock:
            rows = [dict(a) for a in self._supervisor_alerts.values() if include_seen or not a["acknowledged_at"]]
        return sorted(rows, key=lambda a: a["created_at"], reverse=True)

    def acknowledge_supervisor_alert(self, alert_id: str, who: str) -> dict[str, Any] | None:
        """Returns the alert, or None when it does not exist or was already seen."""
        if self._pool is not None:
            with self._connection() as conn:
                return conn.execute(
                    """
                    UPDATE supervisor_alerts SET acknowledged_at = NOW(), acknowledged_by = %s
                    WHERE alert_id::text = %s AND acknowledged_at IS NULL RETURNING *
                    """,
                    (who, alert_id),
                ).fetchone()
        with self._lock:
            for alert in self._supervisor_alerts.values():
                if alert["alert_id"] == alert_id and not alert["acknowledged_at"]:
                    alert.update(acknowledged_at=datetime.now(timezone.utc), acknowledged_by=who)
                    return dict(alert)
        return None

    def list_stuck_work_orders(self, status: str, older_than: datetime) -> list[dict[str, Any]]:
        if self._pool is not None:
            with self._connection() as conn:
                return conn.execute(
                    "SELECT * FROM work_orders WHERE dispatch_status = %s AND created_at < %s ORDER BY created_at",
                    (status, older_than),
                ).fetchall()
        return [dict(w) for w in self._work_orders if w["dispatch_status"] == status and w["created_at"] < older_than]

    def list_notifications(
        self, grievance_id: str | None = None, scope: Scope = EVERYTHING
    ) -> list[dict[str, Any]]:
        if self._pool is not None:
            with self._connection() as conn:
                return conn.execute(
                    f"""
                    SELECT * FROM notifications_outbox
                    WHERE (%(case)s::text IS NULL OR grievance_id = %(case)s)
                      AND (%(all)s OR grievance_id IN (SELECT grievance_id FROM grievances WHERE {scope.sql}))
                    ORDER BY created_at DESC LIMIT CASE WHEN %(case)s::text IS NULL THEN 100 END
                    """,
                    {"case": grievance_id, "all": scope.everything, **scope.values},
                ).fetchall()
        rows = self._in_scope(self._notifications, scope)
        if grievance_id:
            rows = [r for r in rows if r["grievance_id"] == grievance_id]
        return list(reversed(rows))

    # ------------------------------------------------------------------
    # Media Attachments & Storage (Supabase Private Bucket or Local Disk)
    # ------------------------------------------------------------------
    def store_attachment_bytes(self, object_key: str, data: bytes, content_type: str) -> str:
        key = validate_object_key(object_key)
        if self.settings.has_remote_storage:
            bucket = self.settings.supabase_storage_bucket
            url = f"{self.settings.supabase_url.rstrip('/')}/storage/v1/object/{bucket}/{key}"
            headers = {
                "Authorization": f"Bearer {self.settings.supabase_service_role_key}",
                "apikey": self.settings.supabase_service_role_key,
                "Content-Type": content_type,
                "x-upsert": "true",
            }
            resp = httpx.post(url, content=data, headers=headers, timeout=15.0)
            resp.raise_for_status()
            return "supabase"

        if self.settings.require_remote_storage:
            raise RuntimeError(
                "Supabase Storage credentials missing while REQUIRE_REMOTE_STORAGE=true; "
                "refusing local disk fallback."
            )

        out_path = safe_local_attachment_path(key)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(data)
        return "local"

    def delete_attachment_bytes(self, storage_backend: str, object_key: str) -> bool:
        try:
            key = validate_object_key(object_key)
        except ValueError:
            return False
        if storage_backend == "local":
            try:
                safe_local_attachment_path(key).unlink(missing_ok=True)
                return True
            except Exception:
                return False
        if (
            storage_backend == "supabase"
            and self.settings.supabase_url
            and self.settings.supabase_service_role_key
        ):
            bucket = self.settings.supabase_storage_bucket
            url = f"{self.settings.supabase_url.rstrip('/')}/storage/v1/object/{bucket}/{key}"
            headers = {
                "Authorization": f"Bearer {self.settings.supabase_service_role_key}",
                "apikey": self.settings.supabase_service_role_key,
            }
            try:
                resp = httpx.delete(url, headers=headers, timeout=10.0)
                return resp.status_code in (200, 204, 404)
            except Exception:
                return False
        return False

    def read_legacy_attachment_bytes(self, storage_backend: str, legacy_key: str) -> bytes | None:
        try:
            key = validate_legacy_object_key(legacy_key)
        except ValueError:
            return None
        if storage_backend == "local":
            try:
                candidate = safe_local_attachment_path(key, allow_legacy=True)
            except ValueError:
                return None
            if candidate.exists() and candidate.is_file():
                return candidate.read_bytes()
            return None
        if (
            storage_backend == "supabase"
            and self.settings.supabase_url
            and self.settings.supabase_service_role_key
        ):
            bucket = self.settings.supabase_storage_bucket
            url = f"{self.settings.supabase_url.rstrip('/')}/storage/v1/object/{bucket}/{key}"
            headers = {
                "Authorization": f"Bearer {self.settings.supabase_service_role_key}",
                "apikey": self.settings.supabase_service_role_key,
            }
            try:
                resp = httpx.get(url, headers=headers, timeout=15.0)
            except Exception:
                return None
            if resp.status_code == 200:
                return resp.content
        return None

    def read_attachment_bytes(self, storage_backend: str, object_key: str) -> bytes | None:
        try:
            key = validate_object_key(object_key)
        except ValueError:
            return None
        if storage_backend == "local":
            try:
                candidate = safe_local_attachment_path(key)
            except ValueError:
                return None
            if candidate.exists() and candidate.is_file():
                return candidate.read_bytes()
            return None
        if (
            storage_backend == "supabase"
            and self.settings.supabase_url
            and self.settings.supabase_service_role_key
        ):
            bucket = self.settings.supabase_storage_bucket
            url = f"{self.settings.supabase_url.rstrip('/')}/storage/v1/object/{bucket}/{key}"
            headers = {
                "Authorization": f"Bearer {self.settings.supabase_service_role_key}",
                "apikey": self.settings.supabase_service_role_key,
            }
            try:
                resp = httpx.get(url, headers=headers, timeout=15.0)
            except Exception:
                return None
            if resp.status_code == 200:
                return resp.content
        return None

    def count_unattached_media_attachments(self, uploader_auth_user_id: str) -> int:
        if self._pool is not None:
            with self._connection() as conn:
                row = conn.execute(
                    """
                    SELECT COUNT(*) AS cnt
                    FROM media_attachments
                    WHERE uploader_auth_user_id = %s::uuid
                      AND status IN ('UPLOADED', 'CLAIMING')
                    """,
                    (uploader_auth_user_id,),
                ).fetchone()
                return int(row["cnt"] if row else 0)
        with self._lock:
            return sum(
                1
                for r in self._media_attachments.values()
                if str(r.get("uploader_auth_user_id")) == uploader_auth_user_id
                and r.get("status") in ("UPLOADED", "CLAIMING")
            )

    def create_media_attachment(
        self,
        *,
        attachment_id: str,
        uploader_auth_user_id: str | None,
        uploader_role: str,
        provenance_source: str = "authenticated_upload",
        storage_backend: str,
        object_key: str,
        content_type: str,
        byte_size: int,
        fingerprint: str = "",
        max_unattached_per_user: int | None = None,
    ) -> dict[str, Any]:
        if self._pool is not None:
            with self._connection() as conn:
                with conn.transaction():
                    if (
                        provenance_source == "authenticated_upload"
                        and uploader_auth_user_id is not None
                        and max_unattached_per_user is not None
                    ):
                        conn.execute(
                            "SELECT pg_advisory_xact_lock(hashtext(%s))",
                            (uploader_auth_user_id,),
                        )
                        cnt_row = conn.execute(
                            """
                            SELECT COUNT(*) AS cnt
                            FROM media_attachments
                            WHERE uploader_auth_user_id = %s::uuid
                              AND status IN ('UPLOADED', 'CLAIMING')
                            """,
                            (uploader_auth_user_id,),
                        ).fetchone()
                        if int(cnt_row["cnt"] if cnt_row else 0) >= max_unattached_per_user:
                            raise AttachmentQuotaExceededError(
                                f"Maximum {max_unattached_per_user} unattached uploads allowed."
                            )
                    return conn.execute(
                        """
                        INSERT INTO media_attachments (
                            attachment_id, uploader_auth_user_id, uploader_role,
                            provenance_source, storage_backend, object_key,
                            content_type, byte_size, fingerprint, status
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'UPLOADED')
                        RETURNING *
                        """,
                        (
                            attachment_id,
                            uploader_auth_user_id,
                            uploader_role,
                            provenance_source,
                            storage_backend,
                            object_key,
                            content_type,
                            byte_size,
                            fingerprint or None,
                        ),
                    ).fetchone()

        with self._lock:
            if (
                provenance_source == "authenticated_upload"
                and uploader_auth_user_id is not None
                and max_unattached_per_user is not None
            ):
                active_cnt = sum(
                    1
                    for r in self._media_attachments.values()
                    if str(r.get("uploader_auth_user_id")) == uploader_auth_user_id
                    and r.get("status") in ("UPLOADED", "CLAIMING")
                )
                if active_cnt >= max_unattached_per_user:
                    raise AttachmentQuotaExceededError(
                        f"Maximum {max_unattached_per_user} unattached uploads allowed."
                    )
            now = datetime.now(timezone.utc)
            row = {
                "attachment_id": attachment_id,
                "uploader_auth_user_id": uploader_auth_user_id,
                "uploader_role": uploader_role,
                "provenance_source": provenance_source,
                "storage_backend": storage_backend,
                "object_key": object_key,
                "content_type": content_type,
                "byte_size": byte_size,
                "fingerprint": fingerprint or None,
                "grievance_id": None,
                "media_kind": None,
                "status": "UPLOADED",
                "created_at": now,
                "updated_at": now,
                "attached_at": None,
            }
            self._media_attachments[attachment_id] = row
            return dict(row)

    def get_media_attachment(self, attachment_id: str) -> dict[str, Any] | None:
        try:
            normalized_id = str(uuid.UUID(str(attachment_id).strip()))
        except ValueError:
            return None
        if self._pool is not None:
            with self._connection() as conn:
                return conn.execute(
                    "SELECT * FROM media_attachments WHERE attachment_id = %s",
                    (normalized_id,),
                ).fetchone()
        with self._lock:
            row = self._media_attachments.get(normalized_id)
            return dict(row) if row else None

    def list_photo_fingerprints(self) -> list[dict[str, Any]]:
        """The photos that belong to a case, with their fingerprint."""
        if self._pool is not None:
            with self._connection() as conn:
                return conn.execute(
                    "SELECT grievance_id, media_kind, fingerprint FROM media_attachments "
                    "WHERE grievance_id IS NOT NULL AND fingerprint IS NOT NULL ORDER BY created_at"
                ).fetchall()
        with self._lock:
            return [
                {name: row[name] for name in ("grievance_id", "media_kind", "fingerprint")}
                for row in self._media_attachments.values() if row["grievance_id"] and row.get("fingerprint")
            ]

    def get_grievance_media_attachment(
        self, grievance_id: str, media_kind: str
    ) -> dict[str, Any] | None:
        if media_kind not in {"before", "after"}:
            return None
        if self._pool is not None:
            with self._connection() as conn:
                return conn.execute(
                    """
                    SELECT * FROM media_attachments
                    WHERE grievance_id = %s AND media_kind = %s AND status = 'ATTACHED'
                    ORDER BY attached_at DESC NULLS LAST, created_at DESC
                    LIMIT 1
                    """,
                    (grievance_id, media_kind),
                ).fetchone()
        with self._lock:
            for row in self._media_attachments.values():
                if (
                    row.get("grievance_id") == grievance_id
                    and row.get("media_kind") == media_kind
                    and row.get("status") == "ATTACHED"
                ):
                    return dict(row)
            return None

    def claim_media_attachment(
        self, attachment_id: str, *, uploader_auth_user_id: str
    ) -> tuple[str, dict[str, Any] | None]:
        try:
            normalized_id = str(uuid.UUID(str(attachment_id).strip()))
        except ValueError:
            return "NOT_FOUND", None

        if self._pool is not None:
            with self._connection() as conn:
                with conn.transaction():
                    row = conn.execute(
                        "SELECT * FROM media_attachments WHERE attachment_id = %s FOR UPDATE",
                        (normalized_id,),
                    ).fetchone()
                    if not row:
                        return "NOT_FOUND", None
                    if str(row["uploader_auth_user_id"]) != uploader_auth_user_id:
                        return "FORBIDDEN", None
                    if row["status"] != "UPLOADED":
                        return "CONFLICT", None
                    updated = conn.execute(
                        """
                        UPDATE media_attachments
                        SET status = 'CLAIMING', updated_at = NOW()
                        WHERE attachment_id = %s AND status = 'UPLOADED'
                        RETURNING *
                        """,
                        (normalized_id,),
                    ).fetchone()
                    return ("OK", updated) if updated else ("CONFLICT", None)

        with self._lock:
            row = self._media_attachments.get(normalized_id)
            if not row:
                return "NOT_FOUND", None
            if str(row["uploader_auth_user_id"]) != uploader_auth_user_id:
                return "FORBIDDEN", None
            if row["status"] != "UPLOADED":
                return "CONFLICT", None
            row["status"] = "CLAIMING"
            row["updated_at"] = datetime.now(timezone.utc)
            return "OK", dict(row)

    def release_media_attachment_claim(self, attachment_id: str) -> None:
        try:
            normalized_id = str(uuid.UUID(str(attachment_id).strip()))
        except ValueError:
            return
        if self._pool is not None:
            with self._connection() as conn:
                conn.execute(
                    """
                    UPDATE media_attachments
                    SET status = 'UPLOADED', updated_at = NOW()
                    WHERE attachment_id = %s AND status = 'CLAIMING'
                    """,
                    (normalized_id,),
                )
            return
        with self._lock:
            row = self._media_attachments.get(normalized_id)
            if row and row["status"] == "CLAIMING":
                row["status"] = "UPLOADED"
                row["updated_at"] = datetime.now(timezone.utc)

    def finalize_media_attachment(
        self, attachment_id: str, *, grievance_id: str, media_kind: str
    ) -> dict[str, Any] | None:
        try:
            normalized_id = str(uuid.UUID(str(attachment_id).strip()))
        except ValueError:
            return None
        if self._pool is not None:
            with self._connection() as conn:
                with conn.transaction():
                    conn.execute(
                        """
                        UPDATE media_attachments
                        SET status = 'REPLACED', updated_at = NOW()
                        WHERE grievance_id = %s AND media_kind = %s AND status = 'ATTACHED'
                        """,
                        (grievance_id, media_kind),
                    )
                    return conn.execute(
                        """
                        UPDATE media_attachments
                        SET grievance_id = %s, media_kind = %s, status = 'ATTACHED',
                            attached_at = NOW(), updated_at = NOW()
                        WHERE attachment_id = %s AND status = 'CLAIMING'
                        RETURNING *
                        """,
                        (grievance_id, media_kind, normalized_id),
                    ).fetchone()

        with self._lock:
            now = datetime.now(timezone.utc)
            for existing in self._media_attachments.values():
                if (
                    existing.get("grievance_id") == grievance_id
                    and existing.get("media_kind") == media_kind
                    and existing.get("status") == "ATTACHED"
                ):
                    existing["status"] = "REPLACED"
                    existing["updated_at"] = now
            row = self._media_attachments.get(normalized_id)
            if not row or row["status"] != "CLAIMING":
                return None
            row["grievance_id"] = grievance_id
            row["media_kind"] = media_kind
            row["status"] = "ATTACHED"
            row["attached_at"] = now
            row["updated_at"] = now
            return dict(row)

    def bind_legacy_media_attachment(
        self,
        *,
        attachment_id: str,
        grievance_id: str,
        media_kind: str,
        canonical_url: str,
        storage_backend: str,
        object_key: str,
        content_type: str,
        byte_size: int,
    ) -> str:
        """Atomically insert legacy_migration attachment and rewrite grievance canonical URL."""
        column = "image_url" if media_kind == "before" else "after_image_url"
        if self._pool is not None:
            with self._connection() as conn:
                with conn.transaction():
                    g_row = conn.execute(
                        f"SELECT {column} AS cur_url FROM grievances WHERE grievance_id = %s FOR UPDATE",
                        (grievance_id,),
                    ).fetchone()
                    if not g_row:
                        return "NOT_FOUND"
                    existing_att = conn.execute(
                        """
                        SELECT attachment_id FROM media_attachments
                        WHERE grievance_id = %s AND media_kind = %s AND status = 'ATTACHED'
                        FOR UPDATE
                        """,
                        (grievance_id, media_kind),
                    ).fetchone()
                    if existing_att:
                        if g_row["cur_url"] != canonical_url:
                            conn.execute(
                                f"UPDATE grievances SET {column} = %s, updated_at = NOW() WHERE grievance_id = %s",
                                (canonical_url, grievance_id),
                            )
                        return "ALREADY_MIGRATED"
                    conn.execute(
                        """
                        INSERT INTO media_attachments (
                            attachment_id, uploader_auth_user_id, uploader_role,
                            provenance_source, storage_backend, object_key,
                            content_type, byte_size, grievance_id, media_kind,
                            status, attached_at
                        ) VALUES (
                            %s, NULL, 'legacy_unknown', 'legacy_migration',
                            %s, %s, %s, %s, %s, %s, 'ATTACHED', NOW()
                        )
                        """,
                        (
                            attachment_id,
                            storage_backend,
                            object_key,
                            content_type,
                            byte_size,
                            grievance_id,
                            media_kind,
                        ),
                    )
                    conn.execute(
                        f"UPDATE grievances SET {column} = %s, updated_at = NOW() WHERE grievance_id = %s",
                        (canonical_url, grievance_id),
                    )
            return "MIGRATED"

        with self._lock:
            g = self._grievances.get(grievance_id)
            if not g:
                return "NOT_FOUND"
            for att in self._media_attachments.values():
                if (
                    att.get("grievance_id") == grievance_id
                    and att.get("media_kind") == media_kind
                    and att.get("status") == "ATTACHED"
                ):
                    if g.get(column) != canonical_url:
                        g[column] = canonical_url
                        g["updated_at"] = datetime.now(timezone.utc)
                    return "ALREADY_MIGRATED"
            now = datetime.now(timezone.utc)
            self._media_attachments[attachment_id] = {
                "attachment_id": attachment_id,
                "uploader_auth_user_id": None,
                "uploader_role": "legacy_unknown",
                "provenance_source": "legacy_migration",
                "storage_backend": storage_backend,
                "object_key": object_key,
                "content_type": content_type,
                "byte_size": byte_size,
                "grievance_id": grievance_id,
                "media_kind": media_kind,
                "status": "ATTACHED",
                "created_at": now,
                "updated_at": now,
                "attached_at": now,
            }
            g[column] = canonical_url
            g["updated_at"] = now
            return "MIGRATED"

    def list_grievances_with_legacy_media(self) -> list[dict[str, Any]]:
        if self._pool is not None:
            with self._connection() as conn:
                return conn.execute(
                    """
                    SELECT grievance_id, image_url, after_image_url
                    FROM grievances
                    WHERE (image_url IS NOT NULL AND image_url NOT LIKE '/api/grievances/%/media/%')
                       OR (after_image_url IS NOT NULL AND after_image_url NOT LIKE '/api/grievances/%/media/%')
                    ORDER BY created_at ASC
                    """
                ).fetchall()
        with self._lock:
            out: list[dict[str, Any]] = []
            for g in self._grievances.values():
                img = g.get("image_url")
                after = g.get("after_image_url")
                if (img and not str(img).startswith("/api/grievances/")) or (
                    after and not str(after).startswith("/api/grievances/")
                ):
                    out.append(
                        {
                            "grievance_id": g["grievance_id"],
                            "image_url": img,
                            "after_image_url": after,
                        }
                    )
            return out

    def purge_expired_media_attachments(
        self,
        *,
        uploaded_ttl_seconds: int,
        claiming_ttl_seconds: int,
        now: datetime | None = None,
        batch_size: int = 50,
    ) -> dict[str, int]:
        """Safely lock & purge expired UPLOADED, stale CLAIMING, REPLACED, or retrying PURGING media."""
        current = now or datetime.now(timezone.utc)
        uploaded_cutoff = current - timedelta(seconds=max(1, int(uploaded_ttl_seconds)))
        claiming_cutoff = current - timedelta(seconds=max(1, int(claiming_ttl_seconds)))

        candidates: list[dict[str, Any]] = []
        if self._pool is not None:
            with self._connection() as conn:
                with conn.transaction():
                    candidates = conn.execute(
                        """
                        SELECT * FROM media_attachments
                        WHERE (
                            (status = 'UPLOADED' AND created_at < %s)
                            OR (status = 'CLAIMING' AND updated_at < %s)
                            OR status IN ('REPLACED', 'PURGING')
                        )
                        ORDER BY created_at ASC
                        LIMIT %s
                        FOR UPDATE SKIP LOCKED
                        """,
                        (uploaded_cutoff, claiming_cutoff, batch_size),
                    ).fetchall()
                    if candidates:
                        cids = [c["attachment_id"] for c in candidates]
                        conn.execute(
                            """
                            UPDATE media_attachments
                            SET status = 'PURGING', updated_at = NOW()
                            WHERE attachment_id = ANY(%s)
                              AND status <> 'ATTACHED'
                            """,
                            (cids,),
                        )
        else:
            with self._lock:
                for row in sorted(self._media_attachments.values(), key=lambda r: r["created_at"]):
                    if len(candidates) >= batch_size:
                        break
                    st = row.get("status")
                    if st == "ATTACHED":
                        continue
                    created = row.get("created_at") or current
                    updated = row.get("updated_at") or created
                    if (
                        (st == "UPLOADED" and created < uploaded_cutoff)
                        or (st == "CLAIMING" and updated < claiming_cutoff)
                        or st in ("REPLACED", "PURGING")
                    ):
                        row["status"] = "PURGING"
                        row["updated_at"] = current
                        candidates.append(dict(row))

        deleted_ids: list[Any] = []
        failed = 0
        for row in candidates:
            if row.get("status") == "ATTACHED":
                continue
            ok = self.delete_attachment_bytes(
                str(row.get("storage_backend") or ""),
                str(row.get("object_key") or ""),
            )
            if ok:
                deleted_ids.append(row["attachment_id"])
            else:
                failed += 1

        if deleted_ids:
            if self._pool is not None:
                with self._connection() as conn:
                    with conn.transaction():
                        conn.execute(
                            """
                            DELETE FROM media_attachments
                            WHERE attachment_id = ANY(%s) AND status = 'PURGING'
                            """,
                            (deleted_ids,),
                        )
            else:
                with self._lock:
                    for aid in deleted_ids:
                        existing = self._media_attachments.get(str(aid))
                        if existing and existing.get("status") == "PURGING":
                            self._media_attachments.pop(str(aid), None)

        return {"candidates": len(candidates), "deleted": len(deleted_ids), "failed": failed}


@lru_cache(maxsize=1)
def get_repo() -> DatabaseRepository:
    """Return cached repository singleton."""
    return DatabaseRepository(get_settings())
