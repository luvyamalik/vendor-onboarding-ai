"""Seed demo users and the Apex approved vendor master.

Requires DATABASE_URL. Does not start the API or worker.
Passwords are read from seed_config.example.json and stored only as bcrypt hashes.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import bcrypt
import psycopg
from psycopg.types.json import Jsonb

SEED_DIR = Path(__file__).resolve().parent
CONFIG_PATH = SEED_DIR / "seed_config.example.json"

IDS = {
    "admin_user": "11111111-1111-4111-8111-111111111111",
    "vendor_user": "22222222-2222-4222-8222-222222222222",
    "vendor2_user": "33333333-3333-4333-8333-333333333333",
    "vendor": "44444444-4444-4444-8444-444444444444",
    "vendor2": "55555555-5555-4555-8555-555555555555",
    "apex_vendor": "66666666-6666-4666-8666-666666666666",
    "apex_submission": "77777777-7777-4777-8777-777777777777",
}


def load_config() -> dict:
    with CONFIG_PATH.open(encoding="utf-8") as handle:
        return json.load(handle)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def apex_form_payload(master: dict) -> dict:
    return {
        "legal_name": master["legal_name"],
        "pan": master["pan"],
        "gstin": master["gstin"],
        "cin": master["cin"],
        "bank_account_number": master["bank_account_number"],
        "ifsc": master["ifsc"],
        "registered_address": master["registered_address"],
        "seeded": True,
    }


def seed(database_url: str) -> None:
    config = load_config()
    master = config["apex_master"]
    users_by_email = {item["email"]: item for item in config["users"]}

    with psycopg.connect(database_url) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO vendors (id, current_status, current_submission_id)
                VALUES
                    (%s, NULL, NULL),
                    (%s, NULL, NULL),
                    (%s, 'approved', NULL)
                ON CONFLICT (id) DO NOTHING
                """,
                (IDS["vendor"], IDS["vendor2"], IDS["apex_vendor"]),
            )

            user_rows = [
                (
                    IDS["vendor_user"],
                    "vendor@demo.local",
                    hash_password(users_by_email["vendor@demo.local"]["password"]),
                    "vendor",
                    IDS["vendor"],
                ),
                (
                    IDS["vendor2_user"],
                    "vendor2@demo.local",
                    hash_password(users_by_email["vendor2@demo.local"]["password"]),
                    "vendor",
                    IDS["vendor2"],
                ),
                (
                    IDS["admin_user"],
                    "admin@demo.local",
                    hash_password(users_by_email["admin@demo.local"]["password"]),
                    "admin",
                    None,
                ),
            ]
            cur.executemany(
                """
                INSERT INTO users (id, email, password_hash, role, vendor_id)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (id) DO NOTHING
                """,
                user_rows,
            )

            cur.execute(
                """
                INSERT INTO submissions (
                    id, vendor_id, version, previous_submission_id, status,
                    processing_stage, form_payload, submitted_legal_name,
                    submitted_pan, submitted_gstin, submitted_cin,
                    submitted_account_number, decision, decision_source,
                    needs_human_review, explanation, vendor_message,
                    correction_fields, submitted_by, decided_at, current_attempt
                )
                VALUES (
                    %s, %s, 1, NULL, 'approved',
                    'completed', %s, %s,
                    %s, %s, %s,
                    %s, 'approved', 'admin',
                    false, %s, %s,
                    %s, %s, now(), 1
                )
                ON CONFLICT (id) DO NOTHING
                """,
                (
                    IDS["apex_submission"],
                    IDS["apex_vendor"],
                    Jsonb(apex_form_payload(master)),
                    master["legal_name"],
                    master["pan"],
                    master["gstin"],
                    master["cin"],
                    master["bank_account_number"],
                    "Seeded approved master vendor for duplicate detection.",
                    "This vendor is already approved.",
                    Jsonb([]),
                    IDS["admin_user"],
                ),
            )

            cur.execute(
                """
                UPDATE vendors
                SET current_status = 'approved',
                    current_submission_id = %s,
                    updated_at = now()
                WHERE id = %s
                """,
                (IDS["apex_submission"], IDS["apex_vendor"]),
            )

            cur.execute(
                """
                INSERT INTO vendor_master (
                    vendor_id, legal_name, pan, gstin, cin, bank_account_number,
                    ifsc, registered_address, source_submission_id, approved_by
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'admin')
                ON CONFLICT (vendor_id) DO NOTHING
                """,
                (
                    IDS["apex_vendor"],
                    master["legal_name"],
                    master["pan"],
                    master["gstin"],
                    master["cin"],
                    master["bank_account_number"],
                    master["ifsc"],
                    master["registered_address"],
                    IDS["apex_submission"],
                ),
            )

            cur.execute(
                """
                INSERT INTO audit_events (
                    vendor_id, submission_id, event_type, actor_type, actor_id,
                    payload, dedupe_key
                )
                VALUES (
                    %s, %s, 'decision_made', 'admin', %s,
                    %s, %s
                )
                ON CONFLICT (dedupe_key) DO NOTHING
                """,
                (
                    IDS["apex_vendor"],
                    IDS["apex_submission"],
                    IDS["admin_user"],
                    Jsonb(
                        {
                            "decision": "approved",
                            "legal_name": master["legal_name"],
                            "pan_masked": "AABC****4C",
                            "gstin_masked": "27AABC****1ZF",
                            "account_last4": "5678",
                            "seeded": True,
                        }
                    ),
                    f"{IDS['apex_submission']}:1:decision_made",
                ),
            )
        conn.commit()


def main() -> int:
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if not database_url:
        print("DATABASE_URL is unset. Seed data was not applied.", file=sys.stderr)
        print("Missing credentials do not prove that a database account does not exist.", file=sys.stderr)
        return 2
    seed(database_url)
    print("Seed completed: demo users and Apex vendor_master.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
