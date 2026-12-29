"""Apply numbered backend migrations in order.

Loads DATABASE_URL from the process environment first, then from backend/.env.
Does not claim success unless every pending file executes.
Never prints DATABASE_URL or other secret values.

The live database originally had no project migration-history table. This
runner creates `schema_migrations` if needed, records already-applied files
from schema sentinels, and then applies only pending migrations.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import demo_development_target_error  # noqa: E402

MIGRATIONS_DIR = ROOT / "backend" / "migrations"
ENV_PATH = ROOT / "backend" / ".env"
DEV_ENV_PATH = ROOT / "backend" / ".env.development"
DEMO_ENV_PATH = ROOT / "backend" / ".env.demo"
MIGRATION_NAME = re.compile(r"^(\d{3})_.+\.sql$")

# Sentinels let the runner recognise migrations that were applied before
# schema_migrations existed. Historical SQL files are not re-executed.
APPLIED_SENTINELS = {
    "001_extensions.sql": "SELECT 1 FROM pg_extension WHERE extname = 'pgcrypto'",
    "002_users.sql": "SELECT to_regclass('public.users')",
    "003_vendors.sql": "SELECT to_regclass('public.vendors')",
    "004_submissions.sql": "SELECT to_regclass('public.submissions')",
    "005_vendors_current_submission_fk.sql": (
        "SELECT 1 FROM pg_constraint WHERE conname = 'vendors_current_submission_id_fkey'"
    ),
    "006_vendor_master.sql": "SELECT to_regclass('public.vendor_master')",
    "007_documents.sql": "SELECT to_regclass('public.documents')",
    "008_processing_jobs.sql": "SELECT to_regclass('public.processing_jobs')",
    "009_extraction_runs.sql": "SELECT to_regclass('public.extraction_runs')",
    "010_extraction_pages.sql": "SELECT to_regclass('public.extraction_pages')",
    "011_extraction_fields.sql": "SELECT to_regclass('public.extraction_fields')",
    "012_validation_checks.sql": "SELECT to_regclass('public.validation_checks')",
    "013_audit_events.sql": "SELECT to_regclass('public.audit_events')",
    "014_idempotency_keys.sql": "SELECT to_regclass('public.idempotency_keys')",
    "015_indexes.sql": (
        "SELECT 1 FROM pg_class WHERE relname = 'submissions_status_submitted_at_idx'"
    ),
    "016_worker_heartbeats.sql": "SELECT to_regclass('public.worker_heartbeats')",
}


def demo_mode(argv: list[str] | None = None) -> bool:
    args = sys.argv[1:] if argv is None else argv
    if "--demo" in args:
        return True
    return os.environ.get("APP_ENV", "").strip().lower() == "demo"


def load_environment(demo: bool = False) -> None:
    """Load the matching env file without overriding an explicitly supplied process value.

    Demo mode never reads the development `.env` file.
    """
    if demo:
        load_dotenv(DEMO_ENV_PATH, override=False)
        return
    load_dotenv(DEV_ENV_PATH, override=False)
    load_dotenv(ENV_PATH, override=False)


def resolve_database_url(demo: bool = False) -> str:
    load_environment(demo=demo)
    return os.environ.get("DATABASE_URL", "").strip()


def refuse_development_database_for_demo(database_url: str) -> None:
    target_error = demo_development_target_error(
        database_url=database_url,
        supabase_url=os.environ.get("SUPABASE_URL", "").strip(),
    )
    if target_error:
        raise SystemExit(f"Demo migrations refused: {target_error}")


def migration_files() -> list[Path]:
    numbered: list[tuple[int, Path]] = []
    for path in MIGRATIONS_DIR.glob("*.sql"):
        match = MIGRATION_NAME.match(path.name)
        if match:
            numbered.append((int(match.group(1)), path))
    numbered.sort(key=lambda item: item[0])
    if not numbered:
        raise SystemExit("No numbered migrations were found")
    expected = 1
    files: list[Path] = []
    for number, path in numbered:
        if number != expected:
            raise SystemExit(f"Migration order error: expected {expected:03d}_*, found {path.name}")
        files.append(path)
        expected += 1
    return files


def missing_database_url_error() -> int:
    print("DATABASE_URL is missing. Migrations were not applied.", file=sys.stderr)
    print("Set DATABASE_URL in the process environment or in backend/.env.", file=sys.stderr)
    print("Missing credentials do not prove that a database account does not exist.", file=sys.stderr)
    return 2


def check_env_only(demo: bool = False) -> int:
    database_url = resolve_database_url(demo=demo)
    files = migration_files()
    if not database_url:
        return missing_database_url_error()
    if demo:
        refuse_development_database_for_demo(database_url)
        print("Demo environment selected. Development .env was not loaded.")
    print("DATABASE_URL is set.")
    print("Migration order:")
    for path in files:
        print(path.name)
    print("Environment check completed. Migrations were not applied.")
    return 0


def ensure_tracking_table(cur: psycopg.Cursor) -> None:
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            filename text PRIMARY KEY,
            applied_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )


def recorded_migrations(cur: psycopg.Cursor) -> set[str]:
    cur.execute("SELECT to_regclass('public.schema_migrations')")
    if cur.fetchone()[0] is None:
        return set()
    cur.execute("SELECT filename FROM schema_migrations")
    return {row[0] for row in cur.fetchall()}


def sentinel_applied(cur: psycopg.Cursor, filename: str) -> bool:
    query = APPLIED_SENTINELS.get(filename)
    if not query:
        return False
    cur.execute(query)
    row = cur.fetchone()
    return bool(row) and row[0] is not None


def backfill_applied_migrations(cur: psycopg.Cursor, files: list[Path]) -> list[str]:
    recorded = recorded_migrations(cur)
    filled: list[str] = []
    for path in files:
        if path.name in recorded:
            continue
        if sentinel_applied(cur, path.name):
            cur.execute(
                "INSERT INTO schema_migrations (filename) VALUES (%s) ON CONFLICT DO NOTHING",
                (path.name,),
            )
            filled.append(path.name)
    return filled


def pending_migrations(cur: psycopg.Cursor, files: list[Path]) -> list[Path]:
    recorded = recorded_migrations(cur)
    pending: list[Path] = []
    for path in files:
        if path.name in recorded or sentinel_applied(cur, path.name):
            continue
        pending.append(path)
    return pending


def migration_status(database_url: str) -> dict[str, list[str]]:
    files = migration_files()
    with psycopg.connect(database_url) as conn:
        with conn.cursor() as cur:
            recorded = recorded_migrations(cur)
            applied = []
            pending = []
            for path in files:
                if path.name in recorded or sentinel_applied(cur, path.name):
                    applied.append(path.name)
                else:
                    pending.append(path.name)
    return {"applied": applied, "pending": pending, "discovered": [path.name for path in files]}


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    demo = demo_mode(args)
    if "--check-env" in args:
        return check_env_only(demo=demo)

    database_url = resolve_database_url(demo=demo)
    if not database_url:
        return missing_database_url_error()
    if demo:
        refuse_development_database_for_demo(database_url)

    files = migration_files()
    if "--dry-run" in args:
        status = migration_status(database_url)
        print("Discovered migrations:")
        for name in status["discovered"]:
            print(name)
        print("Already applied:")
        for name in status["applied"]:
            print(name)
        print("Pending:")
        if status["pending"]:
            for name in status["pending"]:
                print(name)
        else:
            print("(none)")
        print("Dry run completed. Migrations were not applied.")
        return 0

    applied_now: list[str] = []
    skipped: list[str] = []
    with psycopg.connect(database_url) as conn:
        conn.autocommit = True
        with conn.cursor() as cur:
            ensure_tracking_table(cur)
            filled = backfill_applied_migrations(cur, files)
            for name in filled:
                print(f"Recorded already-applied {name}")
            recorded = recorded_migrations(cur)
            for path in files:
                if path.name in recorded:
                    skipped.append(path.name)
                    print(f"Skipping already-applied {path.name}")
                    continue
                sql = path.read_text(encoding="utf-8")
                print(f"Applying {path.name}")
                cur.execute(sql)
                cur.execute(
                    "INSERT INTO schema_migrations (filename) VALUES (%s) ON CONFLICT DO NOTHING",
                    (path.name,),
                )
                applied_now.append(path.name)
    print(
        f"Migration run completed. Applied {len(applied_now)}. "
        f"Skipped {len(skipped)}. Discovered {len(files)}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
