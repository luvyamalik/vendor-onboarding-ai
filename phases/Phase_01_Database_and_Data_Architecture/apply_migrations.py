"""Apply Phase 1 migrations 001-015 in order.

Requires DATABASE_URL. Does not claim success unless every file executes.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS_DIR = ROOT / "backend" / "migrations"
EXPECTED = [f"{index:03d}_" for index in range(1, 16)]


def migration_files() -> list[Path]:
    files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    numbered = [path for path in files if path.name[:4] in {f"{i:03d}_" for i in range(1, 16)}]
    if len(numbered) != 15:
        raise SystemExit(f"Expected 15 numbered migrations, found {len(numbered)}")
    for index, path in enumerate(numbered, start=1):
        if not path.name.startswith(f"{index:03d}_"):
            raise SystemExit(f"Migration order error: expected {index:03d}_*, found {path.name}")
    return numbered


def main() -> int:
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if not database_url:
        print("DATABASE_URL is unset. Migrations were not applied.", file=sys.stderr)
        print("Missing credentials do not prove that a database account does not exist.", file=sys.stderr)
        return 2

    files = migration_files()
    with psycopg.connect(database_url) as conn:
        conn.autocommit = True
        with conn.cursor() as cur:
            for path in files:
                sql = path.read_text(encoding="utf-8")
                print(f"Applying {path.name}")
                cur.execute(sql)
    print("All 15 migrations applied.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
