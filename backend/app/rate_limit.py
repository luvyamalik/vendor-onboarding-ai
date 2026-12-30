"""In-process login rate limiting. Redis is out of scope for the MVP."""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.config import get_settings
from app.schemas.errors import error_payload

limiter = Limiter(key_func=get_remote_address, default_limits=[])


def login_rate_limit() -> str:
    return get_settings().login_rate_limit


def demo_session_rate_limit() -> str:
    return get_settings().demo_session_rate_limit


def submit_rate_limit() -> str:
    return get_settings().submit_rate_limit


def signed_url_rate_limit() -> str:
    return get_settings().signed_url_rate_limit


def admin_review_rate_limit() -> str:
    return get_settings().admin_review_rate_limit


async def rate_limit_exceeded_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    return JSONResponse(
        status_code=429,
        content=error_payload(
            "RATE_LIMITED",
            "Too many requests. Try again later.",
        ),
    )
