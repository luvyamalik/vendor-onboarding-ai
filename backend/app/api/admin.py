"""Admin document access routes required for Phase 4."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.deps import AuthUser, require_admin
from app.rate_limit import admin_review_rate_limit, limiter, signed_url_rate_limit
from app.services.jobs import ReprocessError, reprocess_submission
from app.services.submissions import IntakeError, signed_document_url

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/documents/{document_id}/url")
@limiter.limit(signed_url_rate_limit)
def admin_document_url(
    document_id: UUID,
    request: Request,
    response: Response,
    user: AuthUser = Depends(require_admin),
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
    user: AuthUser = Depends(require_admin),
) -> dict:
    try:
        return reprocess_submission(submission_id, user.id)
    except ReprocessError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message, "details": {}},
        ) from exc
