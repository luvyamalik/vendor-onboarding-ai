"""Thread-safe in-process TTL cache for health and availability checks."""

from __future__ import annotations

import threading
import time
from typing import Generic, TypeVar

T = TypeVar("T")

_MISSING = object()


class TtlCache(Generic[T]):
    """Single-value cache with optional expiry. Expired entries are treated as misses."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._value: T | object = _MISSING
        self._expires_at: float | None = None

    def get(self) -> T | None:
        with self._lock:
            if self._value is _MISSING:
                return None
            if self._expires_at is not None and time.monotonic() >= self._expires_at:
                self._value = _MISSING
                self._expires_at = None
                return None
            return self._value  # type: ignore[return-value]

    def set(self, value: T, ttl_seconds: float | None) -> None:
        with self._lock:
            self._value = value
            if ttl_seconds is None:
                self._expires_at = None
            else:
                self._expires_at = time.monotonic() + ttl_seconds

    def clear(self) -> None:
        with self._lock:
            self._value = _MISSING
            self._expires_at = None
