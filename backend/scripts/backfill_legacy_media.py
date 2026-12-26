"""CLI utility to audit (dry-run default) or migrate legacy grievance evidence URLs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings  # noqa: E402
from app.db import DatabaseRepository  # noqa: E402
from app.services.legacy_media_migration import migrate_legacy_grievance_media  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Idempotent legacy /uploads and supabase:// media backfill (dry-run by default)."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Execute sanitization, new UUID object storage, media_attachments inserts, and URL updates.",
    )
    args = parser.parse_args()

    cfg = get_settings()
    repo = DatabaseRepository(cfg)
    try:
        res = migrate_legacy_grievance_media(repo, cfg, apply=args.apply)
        print(
            json.dumps(
                {
                    "dry_run": res.dry_run,
                    "inspected": res.inspected,
                    "migrated": res.migrated,
                    "already_migrated": res.already_migrated,
                    "rejected": res.rejected,
                    "missing_bytes": res.missing_bytes,
                    "failed": res.failed,
                    "details": res.details,
                },
                indent=2,
            )
        )
        return 1 if res.failed > 0 else 0
    finally:
        repo.close()


if __name__ == "__main__":
    raise SystemExit(main())
