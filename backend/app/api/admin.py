"""Admin document access, queue, review, reveal, and audit routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from app.deps import AuthUser, require_admin_access
from app.rate_limit import admin_review_rate_limit, limiter, signed_url_rate_limit
from app.schemas.review import RevealRequest, ReviewRequest
from app.services.admin import (
    AdminError,
    assert_admin_submission_scope,
    get_admin_submission,
    get_dashboard,
    list_admin_audit,
    list_admin_submissions,
    list_admin_vendors,
    list_submission_audit,
    reveal_sensitive_fields,
    review_submission,
)
from app.services.jobs import ReprocessError, reprocess_submission
from app.services.submissions import IntakeError, signed_document_url

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _raise_admin(exc: AdminError) -> None:
    raise HTTPException(
        status_code=exc.status_code,
        detail={"code": exc.code, "message": exc.message, "details": exc.details},
    ) from exc


@router.get("/dashboard")
def admin_dashboard(user: AuthUser = Depends(require_admin_access)) -> dict:
    try:
        return get_dashboard(user)
    except AdminError as exc:
        _raise_admin(exc)
        raise


@router.get("/submissions")
def admin_submissions(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    status: str | None = Query(default=None),
    search: str | None = Query(default=None),
    needs_human_review: bool | None = Query(default=None),
    sort: str = Query(default="newest"),
    user: AuthUser = Depends(require_admin_access),
) -> dict:
    try:
        return list_admin_submissions(
            user,
            page=page,
            page_size=page_size,
            status=status,
            search=search,
            needs_human_review=needs_human_review,
            sort=sort,
        )
    except AdminError as exc:
        _raise_admin(exc)
        raise


@router.get("/submissions/{submission_id}")
def admin_submission_detail(submission_id: UUID, user: AuthUser = Depends(require_admin_access)) -> dict:
    try:
        return get_admin_submission(user, submission_id)
    except AdminError as exc:
        _raise_admin(exc)
        raise


@router.get("/submissions/{submission_id}/audit")
def admin_submission_audit(
    submission_id: UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=50),
    user: AuthUser = Depends(require_admin_access),
) -> dict:
    try:
        return list_submission_audit(user, submission_id, page=page, page_size=page_size)
    except AdminError as exc:
        _raise_admin(exc)
        raise


@router.post("/submissions/{submission_id}/review")
@limiter.limit(admin_review_rate_limit)
def admin_review(
    submission_id: UUID,
    body: ReviewRequest,
    request: Request,
    response: Response,
    user: AuthUser = Depends(require_admin_access),
) -> dict:
    try:
        return review_submission(user, submission_id, body.action, body.note)
    except AdminError as exc:
        _raise_admin(exc)
        raise


@router.post("/submissions/{submission_id}/reveal")
@limiter.limit(admin_review_rate_limit)
def admin_reveal(
    submission_id: UUID,
    body: RevealRequest,
    request: Request,
    response: Response,
    user: AuthUser = Depends(require_admin_access),
) -> dict:
    try:
        return reveal_sensitive_fields(user, submission_id, body.reason, list(body.fields))
    except AdminError as exc:
        _raise_admin(exc)
        raise


@router.get("/audit")
def admin_audit(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    event_type: str | None = Query(default=None),
    search: str | None = Query(default=None),
    user: AuthUser = Depends(require_admin_access),
) -> dict:
    try:
        return list_admin_audit(user, page=page, page_size=page_size, event_type=event_type, search=search)
    except AdminError as exc:
        _raise_admin(exc)
        raise


@router.get("/vendors")
def admin_vendors(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    search: str | None = Query(default=None),
    user: AuthUser = Depends(require_admin_access),
) -> dict:
    try:
        return list_admin_vendors(user, page=page, page_size=page_size, search=search)
    except AdminError as exc:
        _raise_admin(exc)
        raise


@router.get("/documents/{document_id}/url")
@limiter.limit(signed_url_rate_limit)
def admin_document_url(
    document_id: UUID,
    request: Request,
    response: Response,
    user: AuthUser = Depends(require_admin_access),
) -> dict:
    try:
        return signed_document_url(user, document_id, admin=True)
    except IntakeError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message, "details": {}},
        ) from exc


@router.post("/submissions/{submission_id}/reprocess")
@limiter.limit(admin_review_rate_limit)
def admin_reprocess(
    submission_id: UUID,
    request: Request,
    response: Response,
    user: AuthUser = Depends(require_admin_access),
) -> dict:
    try:
        assert_admin_submission_scope(user, submission_id)
        return reprocess_submission(submission_id, user.id)
    except AdminError as exc:
        _raise_admin(exc)
        raise
    except ReprocessError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message, "details": {}},
        ) from exc
