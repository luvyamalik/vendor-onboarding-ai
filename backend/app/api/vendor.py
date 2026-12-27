"""Vendor submission intake and document access routes."""

from __future__ import annotations

from uuid import UUID

import json

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, Request, Response, UploadFile

from app.deps import AuthUser, require_vendor
from app.rate_limit import limiter, signed_url_rate_limit, submit_rate_limit
from app.services.files import MAX_FILE_BYTES
from app.services.idempotency import IdempotencyConflict
from app.services.submissions import (
    IntakeError,
    get_current_submission,
    get_owned_submission,
    list_submissions,
    signed_document_url,
    submit_vendor_packet,
)

router = APIRouter(prefix="/api/vendor", tags=["vendor"])


def _raise_intake(exc: IntakeError) -> None:
    raise HTTPException(
        status_code=exc.status_code,
        detail={"code": exc.code, "message": exc.message, "details": {}},
    ) from exc


async def _read_uploads(
    pan_card: UploadFile,
    gst_certificate: UploadFile,
    incorporation_certificate: UploadFile,
    bank_proof: UploadFile,
) -> dict[str, tuple[str | None, str | None, bytes]]:
    files = {
        "pan_card": pan_card,
        "gst_certificate": gst_certificate,
        "incorporation_certificate": incorporation_certificate,
        "bank_proof": bank_proof,
    }
    uploads: dict[str, tuple[str | None, str | None, bytes]] = {}
    for doc_type, upload in files.items():
        uploads[doc_type] = (
            upload.filename,
            upload.content_type,
            await upload.read(MAX_FILE_BYTES + 1),
        )
    return uploads


def _form_payload(
    legal_name: str,
    cin: str,
    pan: str,
    gstin: str,
    registered_address: str,
    contact_name: str,
    email: str,
    phone: str,
    account_holder_name: str,
    account_number: str,
    ifsc: str,
) -> dict[str, str]:
    return {
        "legal_name": legal_name,
        "cin": cin,
        "pan": pan,
        "gstin": gstin,
        "registered_address": registered_address,
        "contact_name": contact_name,
        "email": email,
        "phone": phone,
        "account_holder_name": account_holder_name,
        "account_number": account_number,
        "ifsc": ifsc,
    }


@router.post("/submissions")
@limiter.limit(submit_rate_limit)
async def create_submission(
    request: Request,
    response: Response,
    legal_name: str = Form(...),
    cin: str = Form(...),
    pan: str = Form(...),
    gstin: str = Form(...),
    registered_address: str = Form(...),
    contact_name: str = Form(...),
    email: str = Form(...),
    phone: str = Form(...),
    account_holder_name: str = Form(...),
    account_number: str = Form(...),
    ifsc: str = Form(...),
    pan_card: UploadFile = File(...),
    gst_certificate: UploadFile = File(...),
    incorporation_certificate: UploadFile = File(...),
    bank_proof: UploadFile = File(...),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: AuthUser = Depends(require_vendor),
) -> Response:
    try:
        status_code, body = submit_vendor_packet(
            user=user,
            idempotency_key=idempotency_key or "",
            form=_form_payload(
                legal_name,
                cin,
                pan,
                gstin,
                registered_address,
                contact_name,
                email,
                phone,
                account_holder_name,
                account_number,
                ifsc,
            ),
            uploads=await _read_uploads(
                pan_card, gst_certificate, incorporation_certificate, bank_proof
            ),
        )
    except IdempotencyConflict:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "CONFLICT",
                "message": "Idempotency-Key was reused with a different payload.",
                "details": {},
            },
        ) from None
    except IntakeError as exc:
        _raise_intake(exc)
    return Response(content=json.dumps(body), status_code=status_code, media_type="application/json")


@router.post("/submissions/{submission_id}/resubmit")
@limiter.limit(submit_rate_limit)
async def resubmit(
    submission_id: UUID,
    request: Request,
    response: Response,
    legal_name: str = Form(...),
    cin: str = Form(...),
    pan: str = Form(...),
    gstin: str = Form(...),
    registered_address: str = Form(...),
    contact_name: str = Form(...),
    email: str = Form(...),
    phone: str = Form(...),
    account_holder_name: str = Form(...),
    account_number: str = Form(...),
    ifsc: str = Form(...),
    pan_card: UploadFile = File(...),
    gst_certificate: UploadFile = File(...),
    incorporation_certificate: UploadFile = File(...),
    bank_proof: UploadFile = File(...),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: AuthUser = Depends(require_vendor),
) -> Response:
    try:
        status_code, body = submit_vendor_packet(
            user=user,
            idempotency_key=idempotency_key or "",
            form=_form_payload(
                legal_name,
                cin,
                pan,
                gstin,
                registered_address,
                contact_name,
                email,
                phone,
                account_holder_name,
                account_number,
                ifsc,
            ),
            uploads=await _read_uploads(
                pan_card, gst_certificate, incorporation_certificate, bank_proof
            ),
            previous_submission_id=submission_id,
        )
    except IdempotencyConflict:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "CONFLICT",
                "message": "Idempotency-Key was reused with a different payload.",
                "details": {},
            },
        ) from None
    except IntakeError as exc:
        _raise_intake(exc)
    return Response(content=json.dumps(body), status_code=status_code, media_type="application/json")


@router.get("/submissions/current")
def current_submission(user: AuthUser = Depends(require_vendor)) -> dict:
    try:
        return get_current_submission(user)
    except IntakeError as exc:
        _raise_intake(exc)
        raise


@router.get("/submissions")
def submission_history(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    user: AuthUser = Depends(require_vendor),
) -> dict:
    try:
        return list_submissions(user, page, page_size)
    except IntakeError as exc:
        _raise_intake(exc)
        raise


@router.get("/submissions/{submission_id}")
def submission_detail(submission_id: UUID, user: AuthUser = Depends(require_vendor)) -> dict:
    try:
        return get_owned_submission(user, submission_id)
    except IntakeError as exc:
        _raise_intake(exc)
        raise


@router.get("/documents/{document_id}/url")
@limiter.limit(signed_url_rate_limit)
def vendor_document_url(
    document_id: UUID,
    request: Request,
    response: Response,
    user: AuthUser = Depends(require_vendor),
) -> dict:
    try:
        return signed_document_url(user, document_id, admin=False)
    except IntakeError as exc:
        _raise_intake(exc)
        raise
