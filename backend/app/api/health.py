"""Health-check endpoint.

Reports a real database ping and, in Phase 4, storage status.
Tesseract remains not_checked until Phase 5.
"""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.db import ping_database
from app.services.storage import ping_storage

router = APIRouter(tags=["health"])


@router.get("/api/health")
def health() -> JSONResponse:
    database_ok = ping_database()
    storage_status = ping_storage()
    healthy = database_ok and storage_status != "error"
    payload = {
        "status": "ok" if healthy else "error",
        "database": "ok" if database_ok else "error",
        "tesseract": "not_checked",
        "storage": storage_status,
    }
    return JSONResponse(status_code=200 if healthy else 503, content=payload)
