# Phase 3 test results

**Date:** 2026-12-27  
**Python:** 3.13.3

## Package compatibility

Verified on Python 3.13.3 before pinning:

| Package | Version | Result |
|---|---|---|
| `PyJWT` | 2.15.1 | Installed and imported; HS256 encode succeeded |
| `bcrypt` | 5.1.0 | Already present from Phase 1 |
| `slowapi` | 0.1.10 | Installed and imported |
| `limits` | 5.8.0 | Installed as a SlowAPI dependency |

## Commands executed

```text
$env:PYTHONPATH = "backend"
python -m unittest backend.tests.test_foundation backend.tests.test_auth -v
```

Result: **PASS**. 24 tests, OK.

Phase 2 foundation tests: 8/8 PASS.  
Phase 3 auth tests: 16/16 PASS.

| Test | Result |
|---|---|
| App starts and OpenAPI is available | PASS |
| CORS allows configured origin | PASS |
| Health is not ok when database ping fails | PASS |
| Health reports real database status | PASS |
| Logs do not print `DATABASE_URL` | PASS |
| Secrets and account numbers are redacted | PASS |
| Settings safe dict omits secret values | PASS |
| Unknown route returns structured error | PASS |
| Successful login returns JWT and role | PASS |
| Seeded `vendor@demo.local`, `vendor2@demo.local`, and `admin@demo.local` can log in | PASS |
| Incorrect password is rejected and increments throttle | PASS |
| Unknown user is rejected | PASS |
| Locked account cannot log in | PASS. HTTP 423 `ACCOUNT_LOCKED` |
| Missing token is rejected | PASS. HTTP 401 `UNAUTHORIZED` |
| Invalid token is rejected | PASS. HTTP 401 `TOKEN_INVALID` |
| Expired JWT is rejected | PASS. HTTP 401 `TOKEN_EXPIRED` |
| Token signed with HS512 is rejected | PASS. HTTP 401 `TOKEN_INVALID` |
| `/api/auth/me` returns the database role, not only token claims | PASS |
| Logout requires authentication and succeeds with a valid token | PASS |
| Vendor token cannot satisfy the admin guard | PASS. HTTP 403 |
| Vendor can access own record and is blocked from another vendor ID | PASS |
| Admin guard allows admin and blocks the vendor-only guard | PASS |
| Login rate limit returns structured 429 | PASS. HTTP 429 `RATE_LIMITED` |
| Password hashes are never returned | PASS |

Isolated test users `phase3.vendor.a.*@test.local` and `phase3.vendor.b.*@test.local` were created for throttle and ownership checks, then deleted. After the suite, leftover Phase 3 users = 0 and extra vendors = 0. Demo users remained unlocked with `failed_login_count = 0`.

`starlette.testclient` continued to emit the existing `httpx` deprecation warning. Tests still passed with `httpx==0.28.1`.

## Final authentication verification

**Date:** 2026-12-27

Configuration checks, with no secret value printed:

| Check | Result |
|---|---|
| `JWT_SECRET` loaded from `backend/.env` | Yes |
| Loaded secret meets the 32-character minimum | Yes |
| Process-level `JWT_SECRET` override used for the normal start | No |
| `backend/.env` ignored by Git | Yes. `.gitignore` rule `.env` |
| `backend/.env` tracked by Git | No |

The API was started normally from `backend/.env`. Demo passwords, tokens, and the JWT secret were not printed.

| Request | HTTP status | Result |
|---|---|---|
| `GET /api/health` | 200 | `database=ok` |
| `POST /api/auth/login` as `vendor@demo.local` | 200 | Role `vendor`. Token present. No `password_hash`. |
| `GET /api/auth/me` with vendor token | 200 | Role `vendor`. Email `vendor@demo.local`. No `password_hash`. |
| `POST /api/auth/login` as `admin@demo.local` | 200 | Role `admin`. Token present. No `password_hash`. |
| `GET /api/auth/me` with admin token | 200 | Role `admin`. Email `admin@demo.local`. No `password_hash`. |
| `GET /api/auth/me` without a token | 401 | `UNAUTHORIZED` |
| `GET /api/auth/me` with an invalid token | 401 | `TOKEN_INVALID` |
| `GET /api/auth/me` with an expired token | 401 | `TOKEN_EXPIRED` |

Vendor and admin role restrictions were rechecked with the automated Phase 3 tests:

| Check | Result |
|---|---|
| Vendor token on admin guard | PASS. HTTP 403 |
| Admin token on admin guard | PASS. HTTP 200 |
| Admin token on vendor-only guard | PASS. HTTP 403 |
| Vendor access to own record | PASS. HTTP 200 |
| Vendor access to another vendor ID | PASS. HTTP 403 |

The live API still has no vendor or admin business routes. Those remain later phases. Live `/api/auth/me` confirmed the vendor and admin roles from the database.

Automated re-run:

```text
$env:PYTHONPATH = "backend"
python -m unittest backend.tests.test_foundation backend.tests.test_auth -v
```

Result: **PASS**. 24/24 OK.

Shutdown was requested with Ctrl+C and is recorded separately from the HTTP results. Keyboard Ctrl+C and console Ctrl+C events were sent to a normally started API process. The server stayed listening on port 8000 and printed no uvicorn shutdown message. A Ctrl+C exit code was therefore not obtained. The leftover process was then stopped so port 8000 would not remain open.

## Earlier live server smoke test

A temporary uvicorn process was started with a process-only `JWT_SECRET`. The secret, tokens, and passwords were not printed. Local `backend/.env` was not modified.

| Request | Result |
|---|---|
| `GET /api/health` | HTTP 200, `database=ok` |
| `GET /api/auth/me` without a token | HTTP 401, `UNAUTHORIZED` |
| `POST /api/auth/login` as `vendor@demo.local` | HTTP 200, role `vendor`, token present, no `password_hash` |
| `GET /api/auth/me` with vendor token | HTTP 200, role `vendor`, no `password_hash` |
| `POST /api/auth/logout` with vendor token | HTTP 200, `{"ok": true}` |
| `POST /api/auth/login` as `admin@demo.local` | HTTP 200, role `admin` |
| `POST /api/auth/login` with wrong vendor password | HTTP 401, `INVALID_CREDENTIALS` |

The demo vendor account was logged in again after the intentional failed attempt so `failed_login_count` returned to 0. The temporary server was stopped after the checks.

## Security review

Checked after implementation:

- Passwords are verified with bcrypt against `users.password_hash`.
- JWT secrets are loaded from the environment and must be at least 32 characters.
- Decode accepts HS256 only and requires `sub`, `exp`, and `jti`.
- Authenticated requests reload the user from the database.
- Vendor ownership is enforced by backend dependencies.
- Login and `/api/auth/me` responses omit password hashes.
- Existing log redaction for bearer tokens and JWTs remains in place.
- Auth failures use the Phase 2 `{error:{code,message,details}}` envelope.

## Not tested in this phase

- Browser login or `sessionStorage` handling. The frontend is Phase 8.
- Automatic unlock after the 15-minute lockout window elapsed.
- Whether a JWT remains usable after logout. Architecture defers server-side `jti` denylist.
- Graceful uvicorn shutdown by Ctrl+C. Ctrl+C was attempted and did not stop the normally started API in this environment.
- Multi-instance rate limiting. SlowAPI is in-process only.
- Vendor submission or admin review APIs. Those routes are later phases.

## Not implemented in this phase

- Refresh tokens
- Cookie auth
- MFA
- Server-side token denylist
- Frontend
- Document upload, OCR, worker, or admin/vendor business APIs
