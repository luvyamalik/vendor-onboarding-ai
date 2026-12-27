"""Apply Phase 1 migrations 001-015 in order.

Loads DATABASE_URL from the process environment first, then from backend/.env.
Does not claim success unless every file executes.
Never prints DATABASE_URL or other secret values.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS_DIR = ROOT / "backend" / "migrations"
ENV_PATH = ROOT / "backend" / ".env"


def load_environment() -> None:
    """Load backend/.env without overriding an explicitly supplied process value."""
    load_dotenv(ENV_PATH, override=False)


def resolve_database_url() -> str:
    load_environment()
    return os.environ.get("DATABASE_URL", "").strip()


def migration_files() -> list[Path]:
    files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    numbered = [path for path in files if path.name[:4] in {f"{i:03d}_" for i in range(1, 16)}]
    if len(numbered) != 15:
        raise SystemExit(f"Expected 15 numbered migrations, found {len(numbered)}")
    for index, path in enumerate(numbered, start=1):
        if not path.name.startswith(f"{index:03d}_"):
            raise SystemExit(f"Migration order error: expected {index:03d}_*, found {path.name}")
    return numbered


def missing_database_url_error() -> int:
    print("DATABASE_URL is missing. Migrations were not applied.", file=sys.stderr)
    print("Set DATABASE_URL in the process environment or in backend/.env.", file=sys.stderr)
    print("Missing credentials do not prove that a database account does not exist.", file=sys.stderr)
    return 2


def check_env_only() -> int:
    database_url = resolve_database_url()
    files = migration_files()
    if not database_url:
        return missing_database_url_error()
    print("DATABASE_URL is set.")
    print("Migration order:")
    for path in files:
        print(path.name)
    print("Environment check completed. Migrations were not applied.")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if "--check-env" in args:
        return check_env_only()

    database_url = resolve_database_url()
    if not database_url:
        return missing_database_url_error()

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
