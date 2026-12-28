"""Health-check endpoint.

Reports database, storage, and Tesseract availability.
"""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.db import DatabaseUnavailable, ping_database
from app.services.jobs import worker_health_payload
from app.services.ocr import ping_tesseract, ping_tesseract_eng
from app.services.storage import ping_storage

router = APIRouter(tags=["health"])


@router.get("/api/health")
def health() -> JSONResponse:
    database_ok = ping_database()
    storage_status = ping_storage()
    tesseract_status = ping_tesseract()
    tesseract_eng_status = ping_tesseract_eng()
    healthy = (
        database_ok
        and storage_status != "error"
        and tesseract_status == "ok"
        and tesseract_eng_status == "ok"
    )
    payload = {
        "status": "ok" if healthy else "error",
        "database": "ok" if database_ok else "error",
        "tesseract": tesseract_status,
        "tesseract_eng": tesseract_eng_status,
        "storage": storage_status,
    }
    return JSONResponse(status_code=200 if healthy else 503, content=payload)


@router.get("/api/health/worker")
def worker_health() -> JSONResponse:
    try:
        payload = worker_health_payload()
    except DatabaseUnavailable:
        return JSONResponse(
            status_code=503,
            content={"status": "error", "state": "unknown", "database": "error"},
        )
    except Exception:
        return JSONResponse(
            status_code=503,
            content={"status": "error", "state": "unknown"},
        )
    http_status = 200 if payload["status"] in {"ok", "stale", "absent", "stopped"} else 503
    return JSONResponse(status_code=http_status, content=payload)
