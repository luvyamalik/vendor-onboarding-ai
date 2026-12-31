"""Login, logout, and current-user endpoints."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.config import get_settings
from app.db import DatabaseUnavailable
from app.deps import AuthUser, get_current_user
from app.guest import GuestSessionError, create_guest_vendor_user, is_guest_email
from app.rate_limit import demo_session_rate_limit, limiter, login_rate_limit
from app.schemas.auth import LoginRequest, LoginResponse, LogoutResponse, UserPublic
from app.security import (
    AuthConfigurationError,
    create_access_token,
    dummy_verify_password,
    fetch_user_by_email,
    jwt_secret,
    public_user,
    record_failed_login,
    reset_login_throttle,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _http_error(status_code: int, code: str, message: str) -> HTTPException:
    headers = {"WWW-Authenticate": "Bearer"} if status_code == 401 else None
    return HTTPException(
        status_code=status_code,
        detail={"code": code, "message": message, "details": {}},
        headers=headers,
    )


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def _is_locked(locked_until: datetime | None) -> bool:
    if locked_until is None:
        return False
    current = locked_until
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return current > datetime.now(timezone.utc)


@router.post("/login", response_model=LoginResponse)
@limiter.limit(login_rate_limit)
def login(request: Request, body: LoginRequest, response: Response) -> LoginResponse:
    try:
        jwt_secret()
    except AuthConfigurationError:
        raise _http_error(503, "SERVICE_UNAVAILABLE", "Authentication is not configured.") from None

    email = _normalize_email(body.email)
    settings = get_settings()

    try:
        user = fetch_user_by_email(email)
    except DatabaseUnavailable:
        raise _http_error(503, "SERVICE_UNAVAILABLE", "Database is unavailable.") from None

    if user is None:
        dummy_verify_password(body.password)
        raise _http_error(401, "INVALID_CREDENTIALS", "Invalid email or password.")

    if _is_locked(user.get("locked_until")):
        raise _http_error(423, "ACCOUNT_LOCKED", "Account is temporarily locked.")

    if user.get("locked_until") is not None:
        reset_login_throttle(user["id"])
        user["failed_login_count"] = 0
        user["locked_until"] = None

    if not verify_password(body.password, user["password_hash"]):
        record_failed_login(
            user["id"],
            settings.login_max_failed_attempts,
            settings.login_lockout_minutes,
        )
        raise _http_error(401, "INVALID_CREDENTIALS", "Invalid email or password.")

    reset_login_throttle(user["id"])
    token, expires_in = create_access_token(
        user_id=user["id"],
        role=user["role"],
        vendor_id=user["vendor_id"],
    )
    return LoginResponse(
        access_token=token,
        expires_in=expires_in,
        user=UserPublic.model_validate(public_user(user)),
    )


@router.post("/demo-session", response_model=LoginResponse)
@limiter.limit(demo_session_rate_limit)
def demo_session(request: Request, response: Response) -> LoginResponse:
    """Create a unique guest vendor session. Never issues a seeded admin token."""
    try:
        jwt_secret()
    except AuthConfigurationError:
        raise _http_error(503, "SERVICE_UNAVAILABLE", "Authentication is not configured.") from None

    try:
        user = create_guest_vendor_user()
    except DatabaseUnavailable:
        raise _http_error(503, "SERVICE_UNAVAILABLE", "Database is unavailable.") from None
    except GuestSessionError:
        raise _http_error(500, "INTERNAL_ERROR", "Guest session could not be created.") from None

    if user.get("role") != "vendor" or not is_guest_email(str(user.get("email") or "")):
        raise _http_error(500, "INTERNAL_ERROR", "Guest session could not be created.")

    token, expires_in = create_access_token(
        user_id=user["id"],
        role="vendor",
        vendor_id=user["vendor_id"],
    )
    return LoginResponse(
        access_token=token,
        expires_in=expires_in,
        user=UserPublic.model_validate(public_user(user)),
    )


@router.post("/logout", response_model=LogoutResponse)
def logout(user: AuthUser = Depends(get_current_user)) -> LogoutResponse:
    # MVP logout is client-side token discard. Server-side jti denylist is deferred.
    return LogoutResponse(ok=True)


@router.get("/me", response_model=UserPublic)
def me(user: AuthUser = Depends(get_current_user)) -> UserPublic:
    return UserPublic(
        id=user.id,
        email=user.email,
        role=user.role,  # type: ignore[arg-type]
        vendor_id=user.vendor_id,
    )
