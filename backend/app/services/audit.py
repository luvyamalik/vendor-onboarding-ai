"""Append-only audit writes with masked identifiers."""

from __future__ import annotations

import hashlib
import hmac
from typing import Any
from uuid import UUID

from psycopg.types.json import Jsonb

from app.config import get_settings


def mask_identifier(value: str, keep_start: int = 4, keep_end: int = 1) -> str:
    text = value.strip()
    if len(text) <= keep_start + keep_end:
        return "*" * len(text)
    return f"{text[:keep_start]}{'*' * (len(text) - keep_start - keep_end)}{text[-keep_end:]}"


def mask_account(value: str) -> str:
    digits = value.strip()
    if len(digits) <= 4:
        return "*" * len(digits)
    return f"{'*' * (len(digits) - 4)}{digits[-4:]}"


def hash_identifier(value: str) -> str | None:
    key = get_settings().audit_hash_key.strip()
    if not key:
        return None
    return hmac.new(key.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()


def write_audit_event(
    cur: Any,
    *,
    vendor_id: UUID,
    submission_id: UUID | None,
    event_type: str,
    actor_type: str,
    actor_id: UUID | None,
    payload: dict[str, Any],
    dedupe_key: str | None = None,
) -> None:
    cur.execute(
        """
        INSERT INTO audit_events (
            vendor_id, submission_id, event_type, actor_type, actor_id, payload, dedupe_key
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (dedupe_key) DO NOTHING
        """,
        (vendor_id, submission_id, event_type, actor_type, actor_id, Jsonb(payload), dedupe_key),
    )
