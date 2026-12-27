"""Password hashing and JWT helpers.

Secrets come from settings. This module never logs passwords, hashes, or tokens.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

import bcrypt
import jwt
from psycopg.rows import dict_row

from app.config import get_settings
from app.db import DatabaseUnavailable, get_connection

JWT_ALGORITHM = "HS256"
DUMMY_PASSWORD_HASH = bcrypt.hashpw(b"timing-oracle-placeholder", bcrypt.gensalt(rounds=12)).decode(
    "utf-8"
)


class AuthConfigurationError(Exception):
    """Raised when JWT configuration is missing or unusable."""


def jwt_secret() -> str:
    secret = get_settings().jwt_secret.strip()
    if len(secret) < 32:
        raise AuthConfigurationError("JWT_SECRET is not configured")
    return secret


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def dummy_verify_password(password: str) -> None:
    """Spend bcrypt time for unknown users to reduce account-enumeration timing."""
    verify_password(password, DUMMY_PASSWORD_HASH)


def create_access_token(*, user_id: UUID, role: str, vendor_id: UUID | None) -> tuple[str, int]:
    settings = get_settings()
    expires_minutes = settings.jwt_expire_minutes
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=expires_minutes)
    payload = {
        "sub": str(user_id),
        "role": role,
        "vendor_id": str(vendor_id) if vendor_id else None,
        "exp": expires_at,
        "iat": now,
        "jti": str(uuid.uuid4()),
    }
    token = jwt.encode(payload, jwt_secret(), algorithm=JWT_ALGORITHM)
    return token, expires_minutes * 60


def decode_access_token(token: str) -> dict[str, Any]:
    return jwt.decode(
        token,
        jwt_secret(),
        algorithms=[JWT_ALGORITHM],
        options={"require": ["sub", "exp", "jti"]},
    )


def fetch_user_by_email(email: str) -> dict[str, Any] | None:
    try:
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT id, email, password_hash, role, vendor_id,
                           failed_login_count, locked_until
                    FROM users
                    WHERE email = %s
                    """,
                    (email,),
                )
                return cur.fetchone()
    except DatabaseUnavailable:
        raise


def fetch_user_by_id(user_id: UUID) -> dict[str, Any] | None:
    try:
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT id, email, role, vendor_id
                    FROM users
                    WHERE id = %s
                    """,
                    (user_id,),
                )
                return cur.fetchone()
    except DatabaseUnavailable:
        raise


def record_failed_login(user_id: UUID, max_attempts: int, lockout_minutes: int) -> dict[str, Any]:
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                UPDATE users
                SET failed_login_count = failed_login_count + 1,
                    locked_until = CASE
                        WHEN failed_login_count + 1 >= %s
                        THEN now() + (%s * interval '1 minute')
                        ELSE locked_until
                    END
                WHERE id = %s
                RETURNING failed_login_count, locked_until
                """,
                (max_attempts, lockout_minutes, user_id),
            )
            row = cur.fetchone()
        conn.commit()
    return row or {}


def reset_login_throttle(user_id: UUID) -> None:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE users
                SET failed_login_count = 0,
                    locked_until = NULL
                WHERE id = %s
                """,
                (user_id,),
            )
        conn.commit()


def public_user(row: dict[str, Any]) -> dict[str, Any]:
    vendor_id = row.get("vendor_id")
    return {
        "id": str(row["id"]),
        "email": row["email"],
        "role": row["role"],
        "vendor_id": str(vendor_id) if vendor_id else None,
    }
