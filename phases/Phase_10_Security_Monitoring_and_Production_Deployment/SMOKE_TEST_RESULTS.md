# Phase 10 smoke-test and deployment record

Date: 2026-12-29

No production URLs exist. Render and Vercel were not deployed.

## Local / development checks

| Check | Result |
|---|---|
| Local `GET /api/health` | 200, `database=ok`, `storage=ok`, `tesseract=ok`, `tesseract_eng=ok` |
| Local `GET /api/health/worker` | 200, `status=stale`, last heartbeat age 1302s, worker `phase7-health` |
| CORS allowed origin `http://localhost:5173` | `Access-Control-Allow-Origin` echoed |
| CORS unknown origin `https://evil.example` | No allow-origin header; preflight 400 |
| Unauthenticated vendor read | 401 |
| Development bucket `vendor-docs` | `public=false`, 5 MB, PDF/JPEG/PNG |
| Public/anonymous object read | HTTP 400 |
| Audit update/delete of a real row | Rejected: `audit_events is append-only` |
| Frontend production build | Pass |
| Frontend bundle secret scan | No backend secret markers |
| Phase 10 security tests | 19/19 PASS |
| Foundation tests after health change | PASS |
| Migration env-loading tests | 7/7 PASS |
| Full backend suite | 189 ran, OK, 4 skipped |
| Demo migration `--check-env` | Accepted the separate demo database; refused a development `DATABASE_URL` |

## Docker

| Check | Result |
|---|---|
| `docker --version` | Command not found |
| Docker Desktop install | Failed, installer exit code 8. Current user is not Administrator. WSL is not installed. |
| Image build | Not run |
| `tesseract --list-langs` in image | Not run |

## Deployment smoke tests

| Check | Result |
|---|---|
| Deployed API URL | None |
| Deployed frontend URL | None |
| Deployed vendor/admin login | Not run |
| Digital PDF packet | Not run |
| Image/scanned packet | Not run |
| Worker terminal decisions | Not run |
| Signed document preview | Not run |
| Vendor isolation on deployed URLs | Not run |

These smoke tests were not run against the development database. An unrestricted worker was not started. Existing queued jobs were not deleted.

## Blockers

1. Docker is not installed, so the image could not be built or `eng` verified in-container.
2. No separate demo/production Supabase project credentials were provided.
3. Render and Vercel tokens/account access were not provided.
4. The Git repository has no remote. Push was not requested.
5. Development host `db.vobhdrkxjsuufhzojnlw.supabase.co` was left unchanged and was not treated as production.
