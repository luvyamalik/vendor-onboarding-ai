"""Idempotency-Key replay protection for submit and resubmit."""

from __future__ import annotations

import hashlib
import json
from typing import Any
from uuid import UUID

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.db import get_connection


class IdempotencyConflict(Exception):
    """Same key was reused with a different payload."""


def request_hash(form_fields: dict[str, str], file_hashes: dict[str, str]) -> str:
    payload = {"form": form_fields, "files": file_hashes}
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def load_idempotent_response(user_id: UUID, route: str, key: str) -> dict[str, Any] | None:
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT request_hash, response_code, response_body
                FROM idempotency_keys
                WHERE user_id = %s AND route = %s AND key = %s
                """,
                (user_id, route, key),
            )
            return cur.fetchone()


def save_idempotent_response(
    user_id: UUID,
    route: str,
    key: str,
    payload_hash: str,
    response_code: int,
    response_body: dict[str, Any],
) -> None:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO idempotency_keys (
                    user_id, key, route, request_hash, response_code, response_body
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (user_id, route, key) DO NOTHING
                """,
                (user_id, key, route, payload_hash, response_code, Jsonb(response_body)),
            )
        conn.commit()
