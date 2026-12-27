"""Live Postgres constraint tests for Phase 1.

Requires DATABASE_URL and an already migrated empty-or-seeded database.
Each check uses a transaction that is rolled back, except where noted.
"""

from __future__ import annotations

import os
import sys
import uuid

import psycopg

RESULTS: list[tuple[str, str]] = []


def record(name: str, passed: bool, detail: str = "") -> None:
    status = "PASS" if passed else "FAIL"
    RESULTS.append((name, status if not detail else f"{status}: {detail}"))
    print(f"{status}: {name}" + (f" ({detail})" if detail else ""))


def expect_error(cur, sql: str, params=None) -> bool:
    try:
        cur.execute(sql, params)
        return False
    except psycopg.Error:
        cur.connection.rollback()
        return True


def main() -> int:
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if not database_url:
        print("DATABASE_URL is unset. Live schema tests were not executed.")
        return 2

    with psycopg.connect(database_url) as conn:
        conn.autocommit = False
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT tablename
                FROM pg_tables
                WHERE schemaname = 'public'
                ORDER BY tablename
                """
            )
            tables = {row[0] for row in cur.fetchall()}
            required = {
                "users",
                "vendors",
                "vendor_master",
                "submissions",
                "documents",
                "processing_jobs",
                "extraction_runs",
                "extraction_pages",
                "extraction_fields",
                "validation_checks",
                "audit_events",
                "idempotency_keys",
            }
            record("required tables exist", required.issubset(tables), f"missing={sorted(required - tables)}")

            cur.execute(
                """
                SELECT indexname, indexdef
                FROM pg_indexes
                WHERE tablename = 'vendor_master'
                """
            )
            indexes = {row[0]: row[1] for row in cur.fetchall()}
            record("unique approved PAN index", "vendor_master_pan_uidx" in indexes and "UNIQUE" in indexes["vendor_master_pan_uidx"])
            record("unique approved GSTIN index", "vendor_master_gstin_uidx" in indexes and "UNIQUE" in indexes["vendor_master_gstin_uidx"])
            record("unique approved CIN index", "vendor_master_cin_uidx" in indexes and "UNIQUE" in indexes["vendor_master_cin_uidx"])
            account_def = indexes.get("vendor_master_account_idx", "")
            record(
                "bank account index is not unique",
                "vendor_master_account_idx" in indexes and "UNIQUE" not in account_def,
                account_def,
            )

            vendor_id = str(uuid.uuid4())
            user_id = str(uuid.uuid4())
            submission_id = str(uuid.uuid4())
            cur.execute("INSERT INTO vendors (id, current_status) VALUES (%s, 'queued')", (vendor_id,))
            cur.execute(
                """
                INSERT INTO users (id, email, password_hash, role, vendor_id)
                VALUES (%s, %s, 'hash', 'vendor', %s)
                """,
                (user_id, f"{user_id}@example.test", vendor_id),
            )
            cur.execute(
                """
                INSERT INTO submissions (
                    id, vendor_id, version, status, processing_stage, form_payload,
                    submitted_legal_name, submitted_pan, submitted_gstin, submitted_cin,
                    submitted_account_number, submitted_by
                )
                VALUES (
                    %s, %s, 1, 'queued', 'queued', '{}'::jsonb,
                    'Test Vendor Private Limited', 'AABCT1234C', '27AABCT1234C1Z5',
                    'U25190MH2018PTC654321', '123456789012', %s
                )
                """,
                (submission_id, vendor_id, user_id),
            )

            cur.execute("SAVEPOINT dup_version")
            duplicate_version_rejected = False
            try:
                cur.execute(
                    """
                    INSERT INTO submissions (
                        vendor_id, version, status, processing_stage, form_payload,
                        submitted_legal_name, submitted_pan, submitted_gstin, submitted_cin,
                        submitted_account_number, submitted_by
                    )
                    VALUES (
                        %s, 1, 'queued', 'queued', '{}'::jsonb,
                        'Test Vendor Private Limited', 'AABCT1234C', '27AABCT1234C1Z5',
                        'U25190MH2018PTC654321', '123456789012', %s
                    )
                    """,
                    (vendor_id, user_id),
                )
            except psycopg.Error:
                duplicate_version_rejected = True
                cur.execute("ROLLBACK TO SAVEPOINT dup_version")
            record("duplicate (vendor_id, version) rejected", duplicate_version_rejected)

            cur.execute("SAVEPOINT snapshot_update")
            snapshot_blocked = False
            try:
                cur.execute(
                    "UPDATE submissions SET form_payload = '{\"changed\": true}'::jsonb WHERE id = %s",
                    (submission_id,),
                )
            except psycopg.Error:
                snapshot_blocked = True
                cur.execute("ROLLBACK TO SAVEPOINT snapshot_update")
            record("submission snapshot update rejected", snapshot_blocked)

            cur.execute(
                """
                INSERT INTO processing_jobs (submission_id, attempt, status, stage, idempotency_key)
                VALUES (%s, 1, 'queued', 'queued', %s)
                """,
                (submission_id, f"{submission_id}:1"),
            )
            cur.execute("SAVEPOINT dup_job")
            second_active_rejected = False
            try:
                cur.execute(
                    """
                    INSERT INTO processing_jobs (submission_id, attempt, status, stage, idempotency_key)
                    VALUES (%s, 2, 'running', 'extracting', %s)
                    """,
                    (submission_id, f"{submission_id}:2"),
                )
            except psycopg.Error:
                second_active_rejected = True
                cur.execute("ROLLBACK TO SAVEPOINT dup_job")
            record("second active job for one submission rejected", second_active_rejected)

            cur.execute(
                """
                INSERT INTO audit_events (vendor_id, submission_id, event_type, actor_type, payload, dedupe_key)
                VALUES (%s, %s, 'submitted', 'vendor', '{"pan_masked": "AABC****4C"}'::jsonb, %s)
                """,
                (vendor_id, submission_id, f"{submission_id}:1:submitted"),
            )
            cur.execute("SAVEPOINT audit_update")
            audit_update_blocked = False
            try:
                cur.execute("UPDATE audit_events SET event_type = 'changed' WHERE submission_id = %s", (submission_id,))
            except psycopg.Error:
                audit_update_blocked = True
                cur.execute("ROLLBACK TO SAVEPOINT audit_update")
            record("audit_events UPDATE rejected", audit_update_blocked)

            cur.execute("SAVEPOINT audit_delete")
            audit_delete_blocked = False
            try:
                cur.execute("DELETE FROM audit_events WHERE submission_id = %s", (submission_id,))
            except psycopg.Error:
                audit_delete_blocked = True
                cur.execute("ROLLBACK TO SAVEPOINT audit_delete")
            record("audit_events DELETE rejected", audit_delete_blocked)

            cur.execute("SELECT pan, gstin, cin, bank_account_number FROM vendor_master LIMIT 1")
            master = cur.fetchone()
            if master is None:
                record("duplicate approved PAN rejected", False, "no vendor_master row; seed first")
                record("duplicate approved GSTIN rejected", False, "no vendor_master row; seed first")
                record("duplicate approved CIN rejected", False, "no vendor_master row; seed first")
                record("duplicate approved bank account allowed", False, "no vendor_master row; seed first")
            else:
                pan, gstin, cin, account = master
                other_vendor = str(uuid.uuid4())
                other_user = str(uuid.uuid4())
                other_submission = str(uuid.uuid4())
                cur.execute("INSERT INTO vendors (id, current_status) VALUES (%s, 'approved')", (other_vendor,))
                cur.execute(
                    """
                    INSERT INTO users (id, email, password_hash, role, vendor_id)
                    VALUES (%s, %s, 'hash', 'vendor', %s)
                    """,
                    (other_user, f"{other_user}@example.test", other_vendor),
                )
                cur.execute(
                    """
                    INSERT INTO submissions (
                        id, vendor_id, version, status, processing_stage, form_payload,
                        submitted_legal_name, submitted_pan, submitted_gstin, submitted_cin,
                        submitted_account_number, submitted_by, decision, decision_source
                    )
                    VALUES (
                        %s, %s, 1, 'approved', 'completed', '{}'::jsonb,
                        'Other Vendor Private Limited', 'AABCO1234C', '27AABCO1234C1Z5',
                        'U25190MH2019PTC111111', %s, %s, 'approved', 'admin'
                    )
                    """,
                    (other_submission, other_vendor, account, other_user),
                )

                def master_insert(pan_value, gstin_value, cin_value, account_value) -> bool:
                    cur.execute("SAVEPOINT master_insert")
                    try:
                        cur.execute(
                            """
                            INSERT INTO vendor_master (
                                vendor_id, legal_name, pan, gstin, cin, bank_account_number,
                                ifsc, registered_address, source_submission_id, approved_by
                            )
                            VALUES (%s, 'Other Vendor Private Limited', %s, %s, %s, %s,
                                    'HDFC0001234', 'Test Address', %s, 'admin')
                            """,
                            (other_vendor, pan_value, gstin_value, cin_value, account_value, other_submission),
                        )
                        cur.execute("ROLLBACK TO SAVEPOINT master_insert")
                        return True
                    except psycopg.Error:
                        cur.execute("ROLLBACK TO SAVEPOINT master_insert")
                        return False

                record("duplicate approved PAN rejected", not master_insert(pan, "27AABCO1234C1Z5", "U25190MH2019PTC111111", "999999999999"))
                record("duplicate approved GSTIN rejected", not master_insert("AABCO1234C", gstin, "U25190MH2019PTC111111", "999999999999"))
                record("duplicate approved CIN rejected", not master_insert("AABCO1234C", "27AABCO1234C1Z5", cin, "999999999999"))
                record(
                    "duplicate approved bank account allowed",
                    master_insert("AABCO1234C", "27AABCO1234C1Z5", "U25190MH2019PTC111111", account),
                )

        conn.rollback()

    failed = [name for name, result in RESULTS if result.startswith("FAIL")]
    print(f"Live tests failed: {len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
