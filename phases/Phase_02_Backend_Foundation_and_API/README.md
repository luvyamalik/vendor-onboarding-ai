# Phase 02 — Backend Foundation and API

**Status:** Completed

This folder holds Phase 2 documentation, deliverable records, and test results.

Backend application code lives in the central `backend/` directory.

## What was implemented

- FastAPI application entry point: `backend/app/main.py`
- Central configuration: `backend/app/config.py`
- Postgres connection and ping helpers: `backend/app/db.py`
- Structured error envelope: `backend/app/schemas/errors.py`
- Request logging with secret redaction: `backend/app/logging_setup.py`
- Health endpoint: `backend/app/api/health.py`
- Foundation tests: `backend/tests/test_foundation.py`
- Env examples: `backend/.env.example`, `backend/.env.development.example`, `backend/.env.demo.example`

`logging_setup.py` is a Phase 2 supporting module. It is not named in the architecture folder tree, but structured redacting logs are required by the Phase 2 roadmap.

Auth, uploads, OCR, Groq, worker processing, and the frontend remain unimplemented.

## Backend structure

```text
backend/
  app/
    main.py
    config.py
    db.py
    logging_setup.py
    api/health.py
    schemas/errors.py
    seed/
  migrations/
  tests/test_foundation.py
  requirements.txt
  .env.example
  .env.development.example
  .env.demo.example
```

## Configuration

The app loads `backend/.env` without overriding a process environment variable.

Required for Phase 2:

- `DATABASE_URL`
- `APP_ENV`
- `CORS_ORIGINS`
- `LOG_LEVEL`

Other architecture variables are loaded for later phases and are unused here. Do not commit `backend/.env`.

If `CORS_ORIGINS` is empty, the API starts with an empty allowlist.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Real database ping. Tesseract and storage are `not_checked`. |
| GET | `/docs` | OpenAPI Swagger UI |
| GET | `/redoc` | OpenAPI ReDoc UI |
| GET | `/openapi.json` | OpenAPI schema |

Unknown routes return:

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Not Found",
    "details": {}
  }
}
```

If the database ping fails, `/api/health` returns HTTP 503 with `"status": "error"` and `"database": "error"`.

## How to run

From the repository root, with `backend/.env` present:

```text
python -m pip install -r backend/requirements.txt
$env:PYTHONPATH = "backend"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Then open `http://127.0.0.1:8000/docs` or `http://127.0.0.1:8000/api/health`.

## Tests

```text
$env:PYTHONPATH = "backend"
python -m unittest backend.tests.test_foundation -v
```

See `TEST_RESULTS.md` for the executed results.

Do not start Phase 3 until it is explicitly assigned.
