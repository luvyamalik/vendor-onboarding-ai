"""FastAPI application entry point for the Vendor Onboarding API."""

from __future__ import annotations

import logging
import time
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.admin import router as admin_router
from app.api.auth import router as auth_router
from app.api.health import router as health_router
from app.api.vendor import router as vendor_router
from app.config import ConfigurationError, get_settings
from app.logging_setup import configure_logging, redact_text
from app.rate_limit import limiter, rate_limit_exceeded_handler
from app.schemas.errors import error_payload
from app.services.ocr import configure_tesseract

logger = logging.getLogger("app.main")


def _http_error_code(status_code: int) -> str:
    mapping = {
        400: "BAD_REQUEST",
        401: "UNAUTHORIZED",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        405: "METHOD_NOT_ALLOWED",
        409: "CONFLICT",
        422: "VALIDATION_ERROR",
        423: "ACCOUNT_LOCKED",
        429: "RATE_LIMITED",
        500: "INTERNAL_ERROR",
        503: "SERVICE_UNAVAILABLE",
    }
    return mapping.get(status_code, "HTTP_ERROR")


def _http_exception_response(exc: StarletteHTTPException) -> JSONResponse:
    details: dict[str, Any] = {}
    if isinstance(exc.detail, dict) and "code" in exc.detail:
        code = str(exc.detail.get("code") or _http_error_code(exc.status_code))
        message = str(exc.detail.get("message") or "Request failed.")
        raw_details = exc.detail.get("details")
        if isinstance(raw_details, dict):
            details = raw_details
    else:
        message = exc.detail if isinstance(exc.detail, str) else "Request failed."
        code = _http_error_code(exc.status_code)
    return JSONResponse(
        status_code=exc.status_code,
        content=error_payload(code, message, details),
        headers=exc.headers,
    )


def _safe_validation_errors(errors: list[Any]) -> list[Any]:
    cleaned: list[Any] = []
    for item in errors:
        if not isinstance(item, dict):
            cleaned.append(item)
            continue
        entry = dict(item)
        loc = entry.get("loc") or []
        if any(str(part).lower() in {"password", "passwd", "token", "authorization"} for part in loc):
            entry.pop("input", None)
            entry.pop("ctx", None)
        cleaned.append(entry)
    return cleaned


def create_app() -> FastAPI:
    try:
        settings = get_settings()
    except ConfigurationError as exc:
        raise RuntimeError(str(exc)) from exc
    configure_logging(settings.log_level)
    configure_tesseract()

    app = FastAPI(
        title="Vendor Onboarding AI",
        version="0.7.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "Accept"],
    )

    @app.middleware("http")
    async def log_requests(request: Request, call_next):  # type: ignore[no-untyped-def]
        started = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        logger.info(
            "request method=%s path=%s status=%s duration_ms=%s",
            request.method,
            redact_text(request.url.path),
            response.status_code,
            elapsed_ms,
        )
        return response

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return _http_exception_response(exc)

    @app.exception_handler(HTTPException)
    async def fastapi_http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        return _http_exception_response(exc)

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        details: dict[str, Any] = {"errors": _safe_validation_errors(exc.errors())}
        return JSONResponse(
            status_code=422,
            content=error_payload("VALIDATION_ERROR", "Request validation failed.", details),
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled_error class=%s", exc.__class__.__name__)
        return JSONResponse(
            status_code=500,
            content=error_payload("INTERNAL_ERROR", "An unexpected error occurred."),
        )

    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(vendor_router)
    app.include_router(admin_router)
    return app


app = create_app()
