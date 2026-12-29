"""Idempotent PostgreSQL SQL migration runner for Takrarsathi.

Discovers numbered SQL files in ``database/migrations/`` (e.g. ``001_initial_schema.sql``),
validates sequential numbering, and applies pending migrations inside transactions using
a ``schema_migrations`` ledger table protected by a Postgres advisory lock.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
import sys

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import REPO_ROOT, get_settings  # noqa: E402

MIGRATIONS_DIR = REPO_ROOT / "database" / "migrations"
FILENAME_RE = re.compile(r"^(\d{3})_([a-z0-9_]+)\.sql$")
ADVISORY_LOCK_KEY = 8420260401
# Kept free for the UI teammate, who works at the same time on another branch. Every other gap is a lost file.
RESERVED = range(9, 20)


@dataclass(frozen=True)
class MigrationFile:
    version: int
    filename: str
    path: Path
    checksum: str


def discover_migrations(migrations_dir: Path = MIGRATIONS_DIR) -> list[MigrationFile]:
    """Return strictly ordered migration files and fail fast on naming/sequence errors."""
    if not migrations_dir.exists():
        raise RuntimeError(f"Migrations directory not found: {migrations_dir}")

    sql_paths = sorted(p for p in migrations_dir.iterdir() if p.is_file() and p.suffix == ".sql")
    if not sql_paths:
        raise RuntimeError(f"No .sql migration files found in {migrations_dir}")

    parsed: list[MigrationFile] = []
    seen_versions: set[int] = set()
    for path in sql_paths:
        match = FILENAME_RE.match(path.name)
        if not match:
            raise ValueError(
                f"Invalid migration filename '{path.name}'. Expected NNN_snake_case.sql (e.g. 002_citizen_accounts.sql)."
            )
        version = int(match.group(1))
        if version in seen_versions:
            raise ValueError(f"Duplicate migration version {version:03d} in {migrations_dir}")
        content = path.read_text(encoding="utf-8").strip()
        if not content:
            raise ValueError(f"Migration file '{path.name}' is empty.")
        seen_versions.add(version)
        checksum = hashlib.sha256(content.encode("utf-8")).hexdigest()
        parsed.append(MigrationFile(version=version, filename=path.name, path=path, checksum=checksum))

    parsed.sort(key=lambda item: item.version)
    actual = [item.version for item in parsed]
    expected = [n for n in range(1, actual[-1] + 1) if n in seen_versions or n not in RESERVED]
    if actual != expected:
        raise ValueError(
            f"Non-contiguous migration sequence in {migrations_dir}: got {actual}, expected {expected}."
        )
    return parsed


def apply_migrations(
    database_url: str,
    migrations_dir: Path = MIGRATIONS_DIR,
) -> tuple[list[str], list[str]]:
    """Apply pending migrations idempotently; returns (applied, skipped)."""
    migrations = discover_migrations(migrations_dir)
    if not database_url.strip():
        return [], [m.filename for m in migrations]

    applied: list[str] = []
    skipped: list[str] = []

    with psycopg.connect(database_url, connect_timeout=15) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT pg_advisory_lock(%s)", (ADVISORY_LOCK_KEY,))
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version TEXT PRIMARY KEY,
                    checksum TEXT NOT NULL,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )
            cur.execute("SELECT version, checksum FROM schema_migrations")
            existing = {row[0]: row[1] for row in cur.fetchall()}
        conn.commit()

        try:
            for item in migrations:
                if item.filename in existing:
                    if existing[item.filename] != item.checksum:
                        print(
                            f"[migrate] WARNING: checksum changed for already-applied {item.filename}; keeping existing schema ledger entry."
                        )
                    skipped.append(item.filename)
                    continue

                sql = item.path.read_text(encoding="utf-8")
                with conn.cursor() as cur:
                    cur.execute(sql)
                    cur.execute(
                        "INSERT INTO schema_migrations (version, checksum) VALUES (%s, %s)",
                        (item.filename, item.checksum),
                    )
                conn.commit()
                applied.append(item.filename)
                print(f"[migrate] Applied {item.filename}")
        except Exception:
            conn.rollback()
            raise
        finally:
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT pg_advisory_unlock(%s)", (ADVISORY_LOCK_KEY,))
                conn.commit()
            except Exception:
                pass

    return applied, skipped


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate or apply Takrarsathi SQL migrations.")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Validate SQL migration file numbering and non-empty contents without touching Postgres.",
    )
    args = parser.parse_args()

    migrations = discover_migrations()
    print(f"[migrate] Validated {len(migrations)} migration file(s): {[m.filename for m in migrations]}")
    if args.check:
        return 0

    cfg = get_settings()
    if not cfg.has_postgres:
        print("[migrate] DATABASE_URL is empty; skipping live migration execution.")
        return 0

    applied, skipped = apply_migrations(cfg.database_url)
    print(f"[migrate] Done. Applied={len(applied)}, Skipped(already present)={len(skipped)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
