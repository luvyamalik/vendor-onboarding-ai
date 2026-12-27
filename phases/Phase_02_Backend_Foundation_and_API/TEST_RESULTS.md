# Phase 2 test results

**Date:** 2026-12-27  
**Python:** 3.13.3

## Package compatibility

Verified on Python 3.13.3 before pinning:

| Package | Version | Result |
|---|---|---|
| `fastapi` | 0.169.0 | Installed and imported |
| `uvicorn` | 0.58.0 | Installed and imported |
| `pydantic` | 2.14.4 | Installed and imported |
| `pydantic-settings` | 2.16.4 | Installed and imported |
| `httpx` | 0.28.1 | Installed; FastAPI TestClient returned 200 |
| `psycopg` | 3.3.11 | Already present from Phase 1 |
| `python-dotenv` | 1.2.5 | Already present from Phase 1 |

`starlette.testclient` emitted a deprecation warning recommending `httpx2`. TestClient still functioned with `httpx==0.28.1`.

## Foundation tests

Command:

```text
$env:PYTHONPATH = "backend"
python -m unittest backend.tests.test_foundation -v
```

Result: **PASS**. 8 tests, OK.

| Test | Result |
|---|---|
| App starts and OpenAPI is available | PASS |
| CORS allows configured origin `http://localhost:5173` | PASS |
| Health is not ok when database ping fails | PASS. HTTP 503, `status=error` |
| Health reports real database status | PASS. HTTP 200, `database=ok` |
| Logs do not print `DATABASE_URL` | PASS |
| Secrets and account numbers are redacted | PASS |
| Settings safe dict omits secret values | PASS |
| Unknown route returns structured error | PASS. HTTP 404, `error.code=NOT_FOUND` |

## Live server smoke test

Started:

```text
$env:PYTHONPATH = "backend"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

| Request | Result |
|---|---|
| `GET /api/health` | HTTP 200. `{"status":"ok","database":"ok","tesseract":"not_checked","storage":"not_checked"}` |
| `GET /openapi.json` | HTTP 200 |
| `GET /docs` | HTTP 200 |
| `GET /api/does-not-exist` | HTTP 404. Structured `NOT_FOUND` error |

No `postgresql://` value appeared in the smoke-test responses. The temporary server was stopped after the checks.

## Not implemented in this phase

- Authentication
- Document upload and storage ping
- OCR / Tesseract health
- Worker heartbeat
- Frontend
