"""Structured request logging with secret redaction."""

from __future__ import annotations

import logging
import re
from typing import Any

SENSITIVE_KEY_PATTERN = re.compile(
    r"(password|passwd|secret|token|authorization|api[_-]?key|database_url|"
    r"jwt|service_role|groq|audit_hash)",
    re.IGNORECASE,
)
POSTGRES_URL_PATTERN = re.compile(r"postgres(?:ql)?://[^\s]+", re.IGNORECASE)
BEARER_PATTERN = re.compile(r"Bearer\s+[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE)
ACCOUNT_PATTERN = re.compile(r"\b\d{9,18}\b")
JWT_PATTERN = re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b")
SIGNED_TOKEN_PATTERN = re.compile(r"([?&]token=)[^&\s\"]+", re.IGNORECASE)
PAN_PATTERN = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
GSTIN_PATTERN = re.compile(r"\b[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b")
CIN_PATTERN = re.compile(r"\b[LU][0-9]{5}[A-Z]{2}[0-9]{4}[A-Z]{3}[0-9]{6}\b")


def redact_text(value: str) -> str:
    redacted = POSTGRES_URL_PATTERN.sub("[REDACTED_DATABASE_URL]", value)
    redacted = BEARER_PATTERN.sub("Bearer [REDACTED]", redacted)
    redacted = JWT_PATTERN.sub("[REDACTED_JWT]", redacted)
    redacted = SIGNED_TOKEN_PATTERN.sub(r"\1[REDACTED]", redacted)
    redacted = GSTIN_PATTERN.sub("[REDACTED_GSTIN]", redacted)
    redacted = CIN_PATTERN.sub("[REDACTED_CIN]", redacted)
    redacted = PAN_PATTERN.sub("[REDACTED_PAN]", redacted)
    redacted = ACCOUNT_PATTERN.sub("[REDACTED_ACCOUNT]", redacted)
    return redacted


def redact_value(value: Any) -> Any:
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for key, item in value.items():
            if SENSITIVE_KEY_PATTERN.search(str(key)):
                cleaned[str(key)] = "[REDACTED]"
            else:
                cleaned[str(key)] = redact_value(item)
        return cleaned
    if isinstance(value, list):
        return [redact_value(item) for item in value]
    return value


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact_text(str(record.msg))
        if record.args:
            if isinstance(record.args, dict):
                record.args = redact_value(record.args)
            else:
                record.args = tuple(
                    redact_value(arg if isinstance(arg, (str, dict, list, int, float, bool)) or arg is None else str(arg))
                    for arg in record.args
                )
        return True


def configure_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    root.setLevel(level.upper())
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
        )
        root.addHandler(handler)
    for handler in root.handlers:
        if not any(isinstance(item, RedactingFilter) for item in handler.filters):
            handler.addFilter(RedactingFilter())
    logging.getLogger("uvicorn.access").addFilter(RedactingFilter())
    logging.getLogger("httpx").addFilter(RedactingFilter())
