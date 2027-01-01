"""Guest vendor session identity for the public reviewer demo.

Guest accounts use the existing users and vendors tables. The email pattern
`guest.{uuid}@demo.guest` identifies sessions for later cleanup. No schema
change is required.
"""

from __future__ import annotations

import secrets
import uuid
from typing import Any
from uuid import UUID

from psycopg.rows import dict_row

from app.db import DatabaseUnavailable, get_connection
from app.security import hash_password

GUEST_EMAIL_PREFIX = "guest."
GUEST_EMAIL_DOMAIN = "demo.guest"
GUEST_EMAIL_SUFFIX = f"@{GUEST_EMAIL_DOMAIN}"
SEEDED_VENDOR_EMAILS = frozenset(
    {
        "vendor@demo.local",
        "vendor2@demo.local",
        "admin@demo.local",
    }
)
SEEDED_VENDOR_IDS = frozenset(
    {
        UUID("44444444-4444-4444-8444-444444444444"),
        UUID("55555555-5555-4555-8555-555555555555"),
        UUID("66666666-6666-4666-8666-666666666666"),
    }
)


class GuestSessionError(Exception):
    """Raised when a guest vendor session cannot be created safely."""


def guest_email_for_user(user_id: UUID) -> str:
    return f"{GUEST_EMAIL_PREFIX}{user_id.hex}{GUEST_EMAIL_SUFFIX}"


def is_guest_email(email: str | None) -> bool:
    value = (email or "").strip().lower()
    if not value.startswith(GUEST_EMAIL_PREFIX) or not value.endswith(GUEST_EMAIL_SUFFIX):
        return False
    local = value[: -len(GUEST_EMAIL_SUFFIX)]
    token = local[len(GUEST_EMAIL_PREFIX) :]
    return len(token) == 32 and all(char in "0123456789abcdef" for char in token)


def is_demo_reviewer(email: str | None, role: str | None, vendor_id: Any) -> bool:
    """Guest vendor sessions may review only their own public-demo submissions."""
    return role == "vendor" and vendor_id is not None and is_guest_email(email)


def vendor_is_guest(cur: Any, vendor_id: Any) -> bool:
    """Return True when the vendor belongs to a public demo guest session."""
    if vendor_id is None:
        return False
    cur.execute(
        """
        SELECT email, role, vendor_id
        FROM users
        WHERE vendor_id = %s
        """,
        (str(vendor_id),),
    )
    row = cur.fetchone()
    if row is None:
        return False
    if isinstance(row, dict):
        return is_demo_reviewer(row.get("email"), row.get("role"), row.get("vendor_id"))
    return is_demo_reviewer(row[0], row[1], row[2])


def create_guest_vendor_user() -> dict[str, Any]:
    """Insert a unique vendor and vendor user. Never creates an admin."""
    user_id = uuid.uuid4()
    vendor_id = uuid.uuid4()
    email = guest_email_for_user(user_id)
    if email in SEEDED_VENDOR_EMAILS or vendor_id in SEEDED_VENDOR_IDS:
        raise GuestSessionError("Guest session collided with a reserved demo account.")
    password_hash = hash_password(secrets.token_urlsafe(32))
    try:
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute("INSERT INTO vendors (id) VALUES (%s)", (vendor_id,))
                cur.execute(
                    """
                    INSERT INTO users (id, email, password_hash, role, vendor_id)
                    VALUES (%s, %s, %s, 'vendor', %s)
                    RETURNING id, email, role, vendor_id
                    """,
                    (user_id, email, password_hash, vendor_id),
                )
                row = cur.fetchone()
            conn.commit()
    except DatabaseUnavailable:
        raise
    except Exception as exc:
        raise GuestSessionError("Guest session could not be created.") from exc

    if (
        row is None
        or row["role"] != "vendor"
        or row["vendor_id"] is None
        or not is_guest_email(str(row["email"]))
        or UUID(str(row["vendor_id"])) in SEEDED_VENDOR_IDS
        or str(row["email"]) in SEEDED_VENDOR_EMAILS
    ):
        raise GuestSessionError("Guest session did not create a vendor account.")
    return row
