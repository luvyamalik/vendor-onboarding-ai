"""Offline Phase 1 validation. Does not connect to Postgres."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from pglast import parse_sql

ROOT = Path(__file__).resolve().parents[3]
MIGRATIONS_DIR = ROOT / "backend" / "migrations"
SEED_CONFIG = ROOT / "backend" / "app" / "seed" / "seed_config.example.json"

REQUIRED_TABLES = [
    "users",
    "vendors",
    "submissions",
    "vendor_master",
    "documents",
    "processing_jobs",
    "extraction_runs",
    "extraction_pages",
    "extraction_fields",
    "validation_checks",
    "audit_events",
    "idempotency_keys",
]

REQUIRED_SNIPPETS = {
    "001_extensions.sql": ["CREATE EXTENSION IF NOT EXISTS pgcrypto"],
    "002_users.sql": ["CREATE TABLE users", "vendor_id uuid"],
    "003_vendors.sql": ["CREATE TABLE vendors", "users_vendor_id_fkey"],
    "004_submissions.sql": [
        "CREATE TABLE submissions",
        "UNIQUE (vendor_id, version)",
        "submission snapshot columns are immutable",
    ],
    "005_vendors_current_submission_fk.sql": ["vendors_current_submission_id_fkey"],
    "006_vendor_master.sql": [
        "CREATE TABLE vendor_master",
        "vendor_master_pan_uidx",
        "vendor_master_gstin_uidx",
        "vendor_master_cin_uidx",
        "vendor_master_account_idx",
    ],
    "007_documents.sql": ["UNIQUE (submission_id, doc_type)"],
    "008_processing_jobs.sql": ["processing_jobs_one_active_uidx", "WHERE status IN ('queued', 'running')"],
    "009_extraction_runs.sql": ["UNIQUE (document_id, attempt)"],
    "010_extraction_pages.sql": ["UNIQUE (extraction_run_id, page_number)"],
    "011_extraction_fields.sql": ["UNIQUE (extraction_run_id, field_name)"],
    "012_validation_checks.sql": ["UNIQUE (submission_id, attempt, check_code)"],
    "013_audit_events.sql": [
        "dedupe_key text",
        "audit_events is append-only",
        "BEFORE UPDATE OR DELETE ON audit_events",
    ],
    "014_idempotency_keys.sql": ["UNIQUE (user_id, route, key)"],
    "015_indexes.sql": [
        "submissions (status, submitted_at)",
        "processing_jobs (status, available_at)",
        "audit_events (submission_id, created_at)",
    ],
    "016_worker_heartbeats.sql": [
        "CREATE TABLE IF NOT EXISTS worker_heartbeats",
        "worker_heartbeats_state_check",
    ],
}


def fail(message: str) -> None:
    print(f"FAIL: {message}")
    raise SystemExit(1)


def main() -> int:
    files = sorted(path for path in MIGRATIONS_DIR.glob("*.sql") if re.match(r"^\d{3}_", path.name))
    expected_names = [
        "001_extensions.sql",
        "002_users.sql",
        "003_vendors.sql",
        "004_submissions.sql",
        "005_vendors_current_submission_fk.sql",
        "006_vendor_master.sql",
        "007_documents.sql",
        "008_processing_jobs.sql",
        "009_extraction_runs.sql",
        "010_extraction_pages.sql",
        "011_extraction_fields.sql",
        "012_validation_checks.sql",
        "013_audit_events.sql",
        "014_idempotency_keys.sql",
        "015_indexes.sql",
        "016_worker_heartbeats.sql",
    ]
    actual_names = [path.name for path in files]
    if actual_names[:16] != expected_names or actual_names != sorted(actual_names):
        fail(f"Migration order mismatch: {actual_names}")

    combined = []
    for path in files:
        sql = path.read_text(encoding="utf-8")
        try:
            parse_sql(sql)
        except Exception as exc:  # noqa: BLE001 - report parser error as test failure
            fail(f"{path.name} failed PostgreSQL parse: {exc}")
        for snippet in REQUIRED_SNIPPETS[path.name]:
            if snippet not in sql:
                fail(f"{path.name} missing required snippet: {snippet}")
        combined.append(sql)
        print(f"PASS parse+snippets {path.name}")

    all_sql = "\n".join(combined)
    for table in REQUIRED_TABLES:
        if f"CREATE TABLE {table}" not in all_sql:
            fail(f"Missing CREATE TABLE {table}")

    if re.search(r"UNIQUE.*bank_account_number|bank_account_number.*UNIQUE", all_sql, re.IGNORECASE):
        fail("bank_account_number must not be unique")
    if "CREATE UNIQUE INDEX vendor_master_account" in all_sql:
        fail("bank account index must not be unique")
    if "CREATE INDEX vendor_master_account_idx ON vendor_master (bank_account_number);" not in all_sql:
        fail("missing non-unique bank account index")

    vendors_sql = (MIGRATIONS_DIR / "003_vendors.sql").read_text(encoding="utf-8")
    if "legal_name" in vendors_sql or "pan text" in vendors_sql:
        fail("vendors lifecycle table must not store approved identity columns")

    config = json.loads(SEED_CONFIG.read_text(encoding="utf-8"))
    emails = {item["email"] for item in config["users"]}
    if emails != {"vendor@demo.local", "vendor2@demo.local", "admin@demo.local"}:
        fail(f"Unexpected seed emails: {emails}")
    if any(str(item.get("password") or "").strip() for item in config["users"]):
        fail("Committed seed_config.example.json must not contain demo passwords")
    apex = config["apex_master"]
    if apex["legal_name"] != "Apex Industrial Supplies Private Limited":
        fail("Apex legal name mismatch")
    if not re.fullmatch(r"^[A-Z]{5}[0-9]{4}[A-Z]$", apex["pan"]) or apex["pan"][3] != "C":
        fail("Apex PAN format invalid")
    if not re.fullmatch(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$", apex["gstin"]):
        fail("Apex GSTIN format invalid")
    if apex["gstin"][2:12] != apex["pan"]:
        fail("Apex GSTIN embedded PAN mismatch")
    if not re.fullmatch(r"^[LU][0-9]{5}[A-Z]{2}[0-9]{4}[A-Z]{3}[0-9]{6}$", apex["cin"]):
        fail("Apex CIN format invalid")
    if not re.fullmatch(r"^[0-9]{9,18}$", apex["bank_account_number"]):
        fail("Apex bank account format invalid")
    print("PASS seed config identifiers")
    print("OFFLINE VALIDATION PASSED")
    print("Live database application was not executed by this script.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
