# Phase 03 — Authentication and Authorization

**Status:** Completed

This folder holds Phase 3 documentation, deliverable records, and test results.

Auth application code lives in the central `backend/` directory.

## What was implemented

- bcrypt password verification against the existing `users.password_hash` column
- `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`
- `POST /api/auth/demo-session` for unique public reviewer guest vendor sessions that can also open scoped admin review
- HS256 JWT access tokens with claims `sub`, `role`, `vendor_id`, `exp`, `iat`, and `jti`
- 60-minute default expiry
- Database revalidation of the current user and role on authenticated requests
- Login lockout after 5 failed attempts for 15 minutes
- In-process SlowAPI limit of 10 login requests per minute per IP
- FastAPI dependencies for the authenticated user, vendor role, admin role, and vendor ownership
- Structured Phase 2 error envelopes for auth failures
- Auth tests in `backend/tests/test_auth.py`

Vendor and admin business routes remain unimplemented. Later phases should reuse the guards in `backend/app/deps.py`.

Refresh tokens, cookie auth, MFA, and a server-side `jti` denylist were not implemented.

## Backend structure added in this phase

```text
backend/
  app/
    security.py
    deps.py
    rate_limit.py
    api/auth.py
    schemas/auth.py
  tests/test_auth.py
```

Existing Phase 2 modules `main.py`, `config.py`, and the error handlers were extended. Phase 1 migrations and seed users were reused. No parallel user table was created.

## Configuration

The app loads `backend/.env` without overriding a process environment variable.

Required for Phase 3:

| Variable | Purpose |
|---|---|
| `JWT_SECRET` | HS256 signing secret. Must be at least 32 characters. Never commit the real value. |
| `JWT_EXPIRE_MINUTES` | Access-token lifetime. Default `60`. |
| `LOGIN_MAX_FAILED_ATTEMPTS` | Failed logins before lockout. Default `5`. |
| `LOGIN_LOCKOUT_MINUTES` | Lockout duration. Default `15`. |
| `LOGIN_RATE_LIMIT` | SlowAPI login limit. Default `10/minute`. |

JWT signing is fixed to HS256. Tokens signed with another algorithm are rejected.

If `JWT_SECRET` is missing or shorter than 32 characters, login and token validation fail closed with HTTP 503. The API does not fall back to a hardcoded secret.

Use different JWT secrets for development and demo. Placeholders only belong in `.env.example`.

Local `backend/.env` must contain a real `JWT_SECRET` before a normally started server can issue tokens. Keep that file untracked.

## Endpoints

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/api/auth/login` | No | Email and password to JWT. Throttled. |
| POST | `/api/auth/demo-session` | No | Creates a unique guest vendor and returns a vendor JWT. IP rate-limited. Never issues a seeded admin token. The guest session can call scoped admin review APIs for its own submissions. |
| POST | `/api/auth/logout` | Yes | Confirms logout. Client discards the token. |
| GET | `/api/auth/me` | Yes | Current user from the database. |

### Login request

```json
{
  "email": "vendor@demo.local",
  "password": "<demo-vendor-password>"
}
```

### Login success

```json
{
  "access_token": "<jwt>",
  "token_type": "bearer",
  "expires_in": 3600,
  "user": {
    "id": "22222222-2222-4222-8222-222222222222",
    "email": "vendor@demo.local",
    "role": "vendor",
    "vendor_id": "44444444-4444-4444-8444-444444444444"
  }
}
```

Responses never include `password_hash`.

### Auth errors

All auth failures use the Phase 2 envelope:

```json
{
  "error": {
    "code": "INVALID_CREDENTIALS",
    "message": "Invalid email or password.",
    "details": {}
  }
}
```

| Condition | HTTP | Code |
|---|---|---|
| Unknown user or wrong password | 401 | `INVALID_CREDENTIALS` |
| Missing bearer token | 401 | `UNAUTHORIZED` |
| Invalid token or wrong algorithm | 401 | `TOKEN_INVALID` |
| Expired token | 401 | `TOKEN_EXPIRED` |
| Vendor/admin/ownership failure | 403 | `FORBIDDEN` |
| Account locked | 423 | `ACCOUNT_LOCKED` |
| Login rate limit exceeded | 429 | `RATE_LIMITED` |
| Missing JWT secret or database down | 503 | `SERVICE_UNAVAILABLE` |

Unknown users and wrong passwords share the same message to reduce account enumeration. Unknown-user checks still run a dummy bcrypt verification.

## Authorization guards

Later routes should depend on:

- `get_current_user` — valid JWT and a live `users` row
- `require_vendor` — vendor role only
- `require_admin` — admin role only
- `require_vendor_owner` — vendor role and matching `vendor_id`
- `assert_vendor_owns(user, vendor_id)` — ownership check for a loaded record

Role and `vendor_id` are loaded from the database, not trusted from token claims alone. A seeded vendor token cannot satisfy the admin guard. A guest reviewer vendor token can call scoped admin review APIs for its own submissions only. A vendor cannot read another vendor's record by changing an ID.

## Seeded demo login

Use the existing Phase 1 seed accounts:

| Email | Role |
|---|---|
| `vendor@demo.local` | vendor |
| `vendor2@demo.local` | vendor |
| `admin@demo.local` | admin |

Demo passwords are supplied through `SEED_VENDOR_PASSWORD`, `SEED_VENDOR2_PASSWORD`, and `SEED_ADMIN_PASSWORD`, or untracked `backend/app/seed/seed_config.json`. Each password must be at least 12 characters, must not be a weak or placeholder value, and all three must be different. The committed example file contains no passwords. The database stores only bcrypt hashes.

## How to run

Set `JWT_SECRET` in local untracked `backend/.env`, then from the repository root:

```text
python -m pip install -r backend/requirements.txt
$env:PYTHONPATH = "backend"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Send the access token as `Authorization: Bearer <token>`.

## Tests

```text
$env:PYTHONPATH = "backend"
python -m unittest backend.tests.test_foundation backend.tests.test_auth -v
```

See `TEST_RESULTS.md` for the executed results.

## Security decisions and limitations

- Passwords are verified with bcrypt. Plaintext passwords are not stored.
- JWT secrets are read from the environment. They are not hardcoded.
- Token expiry and the HS256 algorithm are validated on every authenticated request.
- Authorization is enforced in FastAPI dependencies on the backend.
- Request logs continue to redact bearer tokens and JWTs. Auth handlers do not log passwords, hashes, or tokens.
- Validation errors strip password input values from the 422 details payload.
- Logout is a client-side discard of the JWT. The token remains valid until expiry because a server-side `jti` denylist is a future production enhancement.
- The MVP frontend will store the JWT in `sessionStorage`. Any XSS on the frontend origin can read that token. This is accepted only for the seeded demo, with a 60-minute expiry and no token logging. Production should move the token to an HttpOnly, Secure, SameSite cookie.
- SlowAPI state is in-process. It resets when the API process restarts and is not shared across multiple instances.
- Login audit events were not written. `audit_events.vendor_id` is required, so admin login/logout cannot use that table without a schema change. Architecture marks logout audit as optional.
- Operational limitation: during final verification, Ctrl+C did not stop a normally started local API process in this Windows environment. The leftover process had to be stopped separately. This is a local process-control limitation, not an authentication failure.

## Out of scope

- Vendor submission APIs
- Admin review APIs
- Frontend login pages
- Cookie auth, refresh tokens, MFA
- Phase 4 storage work

Do not start Phase 4 until it is explicitly assigned.
