"""Authentication and authorization dependencies for protected routes."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt

from app.db import DatabaseUnavailable
from app.guest import is_demo_reviewer
from app.security import AuthConfigurationError, decode_access_token, fetch_user_by_id

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthUser:
    id: UUID
    email: str
    role: str
    vendor_id: UUID | None


def _auth_error(status_code: int, code: str, message: str) -> HTTPException:
    headers = {"WWW-Authenticate": "Bearer"} if status_code == 401 else None
    return HTTPException(
        status_code=status_code,
        detail={"code": code, "message": message, "details": {}},
        headers=headers,
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> AuthUser:
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise _auth_error(401, "UNAUTHORIZED", "Authentication required.")

    try:
        payload = decode_access_token(credentials.credentials)
    except AuthConfigurationError:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "SERVICE_UNAVAILABLE",
                "message": "Authentication is not configured.",
                "details": {},
            },
        ) from None
    except jwt.ExpiredSignatureError:
        raise _auth_error(401, "TOKEN_EXPIRED", "Access token has expired.") from None
    except jwt.InvalidTokenError:
        raise _auth_error(401, "TOKEN_INVALID", "Access token is invalid.") from None

    try:
        user_id = UUID(str(payload.get("sub")))
    except (TypeError, ValueError):
        raise _auth_error(401, "TOKEN_INVALID", "Access token is invalid.") from None

    try:
        row = fetch_user_by_id(user_id)
    except DatabaseUnavailable:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "SERVICE_UNAVAILABLE",
                "message": "Database is unavailable.",
                "details": {},
            },
        ) from None

    if row is None:
        raise _auth_error(401, "TOKEN_INVALID", "Access token is invalid.")

    vendor_id = row["vendor_id"]
    return AuthUser(
        id=row["id"],
        email=row["email"],
        role=row["role"],
        vendor_id=vendor_id,
    )


def require_vendor(user: AuthUser = Depends(get_current_user)) -> AuthUser:
    if user.role != "vendor":
        raise _auth_error(403, "FORBIDDEN", "Vendor access is required.")
    return user


def require_admin(user: AuthUser = Depends(get_current_user)) -> AuthUser:
    if user.role != "admin":
        raise _auth_error(403, "FORBIDDEN", "Admin access is required.")
    return user


def require_admin_access(user: AuthUser = Depends(get_current_user)) -> AuthUser:
    """Allow seeded admins and guest reviewer sessions. Scope is enforced in admin services."""
    if user.role == "admin" or is_demo_reviewer(user.email, user.role, user.vendor_id):
        return user
    raise _auth_error(403, "FORBIDDEN", "Admin access is required.")


def assert_vendor_owns(user: AuthUser, vendor_id: UUID) -> None:
    """Reject a vendor who is trying to access another vendor's record."""
    if user.role == "admin":
        return
    if user.role == "vendor" and user.vendor_id == vendor_id:
        return
    raise _auth_error(403, "FORBIDDEN", "You do not have access to this vendor record.")


def require_vendor_owner(
    vendor_id: UUID,
    user: AuthUser = Depends(require_vendor),
) -> AuthUser:
    assert_vendor_owns(user, vendor_id)
    return user
