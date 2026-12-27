"""PostgreSQL connection helpers.

Uses DATABASE_URL from settings. Connection failures are reported without
including the connection string or password.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import psycopg

from app.config import get_settings


class DatabaseUnavailable(Exception):
    """Raised when Postgres cannot be reached or pinged."""


def _database_url() -> str:
    url = get_settings().database_url.strip()
    if not url:
        raise DatabaseUnavailable("DATABASE_URL is not configured")
    return url


@contextmanager
def get_connection() -> Iterator[psycopg.Connection]:
    """Yield a short-lived Postgres connection."""
    try:
        conn = psycopg.connect(_database_url(), connect_timeout=5)
    except DatabaseUnavailable:
        raise
    except Exception as exc:
        raise DatabaseUnavailable("Database connection failed") from exc
    try:
        yield conn
    finally:
        conn.close()


def ping_database() -> bool:
    """Return True only when Postgres answers SELECT 1."""
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                row = cur.fetchone()
                return bool(row) and row[0] == 1
    except DatabaseUnavailable:
        return False
