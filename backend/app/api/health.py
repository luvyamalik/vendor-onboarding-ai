"""Health-check endpoint.

Phase 2 reports a real database ping. Tesseract and storage remain
not_checked until later phases implement those dependencies.
"""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.db import ping_database

router = APIRouter(tags=["health"])


@router.get("/api/health")
def health() -> JSONResponse:
    database_ok = ping_database()
    payload = {
        "status": "ok" if database_ok else "error",
        "database": "ok" if database_ok else "error",
        "tesseract": "not_checked",
        "storage": "not_checked",
    }
    return JSONResponse(status_code=200 if database_ok else 503, content=payload)
