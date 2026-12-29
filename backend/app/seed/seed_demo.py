"""Seed demo users and the Apex approved vendor master.

Requires DATABASE_URL. Does not start the API or worker.
Passwords are read from environment variables or untracked seed_config.json
and stored only as bcrypt hashes. The committed example file contains no passwords.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import bcrypt
import psycopg
from dotenv import load_dotenv
from psycopg.types.json import Jsonb

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import demo_development_target_error  # noqa: E402

SEED_DIR = Path(__file__).resolve().parent
EXAMPLE_CONFIG_PATH = SEED_DIR / "seed_config.example.json"
LOCAL_CONFIG_PATH = SEED_DIR / "seed_config.json"
PASSWORD_ENV_BY_EMAIL = {
    "vendor@demo.local": "SEED_VENDOR_PASSWORD",
    "vendor2@demo.local": "SEED_VENDOR2_PASSWORD",
    "admin@demo.local": "SEED_ADMIN_PASSWORD",
}
MIN_SEED_PASSWORD_LENGTH = 12
WEAK_SEED_PASSWORDS = {
    "",
    "changeme",
    "changeme1234",
    "password",
    "password123",
    "password1234",
    "password12345",
    "placeholder",
    "placeholder1",
    "123456789012",
    "1234567890123",
    "qwertyuiopas",
    "qwerty123456",
    "abcdefghijkl",
    "letmein12345",
    "welcome12345",
    "adminadmin12",
    "administrator",
    "iloveyou1234",
    "demo12345678",
    "vendordemo12",
    "admindemo123",
}

IDS = {
    "admin_user": "11111111-1111-4111-8111-111111111111",
    "vendor_user": "22222222-2222-4222-8222-222222222222",
    "vendor2_user": "33333333-3333-4333-8333-333333333333",
    "vendor": "44444444-4444-4444-8444-444444444444",
    "vendor2": "55555555-5555-4555-8555-555555555555",
    "apex_vendor": "66666666-6666-4666-8666-666666666666",
    "apex_submission": "77777777-7777-4777-8777-777777777777",
}


class SeedPasswordError(Exception):
    """Raised when demo seed passwords are missing, weak, short, or duplicated."""


def _is_placeholder_password(password: str) -> bool:
    value = password.strip()
    if not value:
        return True
    if value.lower() in WEAK_SEED_PASSWORDS:
        return True
    return value.startswith("<") and value.endswith(">")


def _is_weak_seed_password(password: str) -> bool:
    value = password.strip()
    if _is_placeholder_password(value):
        return True
    if len(set(value)) == 1:
        return True
    return False


def seed_password_problem(password: str) -> str | None:
    """Return a non-secret reason code, or None when the password is acceptable."""
    value = password.strip()
    if not value:
        return "missing"
    if len(value) < MIN_SEED_PASSWORD_LENGTH:
        return "too_short"
    if _is_weak_seed_password(value):
        return "weak"
    return None


def _local_passwords() -> dict[str, str]:
    if not LOCAL_CONFIG_PATH.exists():
        return {}
    with LOCAL_CONFIG_PATH.open(encoding="utf-8") as handle:
        payload = json.load(handle)
    passwords: dict[str, str] = {}
    for item in payload.get("users", []):
        email = str(item.get("email") or "").strip()
        if email:
            passwords[email] = str(item.get("password") or "").strip()
    return passwords


def load_config(*, require_passwords: bool = True) -> dict:
    with EXAMPLE_CONFIG_PATH.open(encoding="utf-8") as handle:
        config = json.load(handle)
    local_passwords = _local_passwords()
    problems: list[str] = []
    accepted: list[str] = []
    for user in config["users"]:
        email = str(user["email"])
        env_name = PASSWORD_ENV_BY_EMAIL[email]
        password = os.environ.get(env_name, "").strip() or local_passwords.get(email, "")
        problem = seed_password_problem(password) if require_passwords else None
        if problem == "missing":
            problems.append(f"{env_name} is not configured")
            user["password"] = ""
        elif problem == "too_short":
            problems.append(f"{env_name} must be at least {MIN_SEED_PASSWORD_LENGTH} characters")
            user["password"] = ""
        elif problem == "weak":
            problems.append(f"{env_name} is a weak or placeholder value")
            user["password"] = ""
        else:
            user["password"] = password
            if require_passwords:
                accepted.append(password)
    if require_passwords and len(accepted) == len(config["users"]) and len(set(accepted)) != len(accepted):
        problems.append("Demo seed passwords must all be different")
        for user in config["users"]:
            user["password"] = ""
    if problems:
        raise SeedPasswordError(
            "Demo seed passwords are invalid. "
            + "; ".join(problems)
            + ". Set SEED_VENDOR_PASSWORD, SEED_VENDOR2_PASSWORD, and "
            "SEED_ADMIN_PASSWORD, or create untracked backend/app/seed/seed_config.json."
        )
    return config


def load_seed_users(*, require_passwords: bool = True) -> dict[str, dict]:
    config = load_config(require_passwords=require_passwords)
    return {item["email"]: item for item in config["users"]}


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
    demo = "--demo" in sys.argv[1:] or os.environ.get("APP_ENV", "").strip().lower() == "demo"
    backend_dir = Path(__file__).resolve().parents[2]
    if demo:
        load_dotenv(backend_dir / ".env.demo", override=False)
    else:
        load_dotenv(backend_dir / ".env.development", override=False)
        load_dotenv(backend_dir / ".env", override=False)
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if not database_url:
        print("DATABASE_URL is unset. Seed data was not applied.", file=sys.stderr)
        print("Missing credentials do not prove that a database account does not exist.", file=sys.stderr)
        return 2
    if demo:
        target_error = demo_development_target_error(
            database_url=database_url,
            supabase_url=os.environ.get("SUPABASE_URL", "").strip(),
        )
        if target_error:
            print(f"Demo seed refused: {target_error}", file=sys.stderr)
            return 3
    try:
        seed(database_url)
    except SeedPasswordError as exc:
        print(str(exc), file=sys.stderr)
        return 4
    print("Seed completed: demo users and Apex vendor_master.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
