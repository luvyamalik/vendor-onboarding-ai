# Phase 10 security checklist

Date: 2026-12-29

Secret values are not recorded here.

| Check | Result | Evidence |
|---|---|---|
| `backend/.env` and `frontend/.env` are gitignored | Pass | `git check-ignore` |
| Frontend source and production bundle contain no backend secrets | Pass | Source scan and `frontend/dist` scan |
| JWT uses HS256 and requires a 32-character secret | Pass | `security.py`, Phase 10 tests |
| `/api/auth/me` reloads role from the database | Pass | Existing Phase 3 behaviour |
| CORS allowlist rejects unknown origins | Pass | Live local probe and Phase 10 tests |
| CORS wildcard `*` is rejected | Pass | `validate_settings` |
| Demo mode does not load development `.env` | Pass | Phase 10 tests |
| Demo refuses the configured development Supabase project | Pass | Phase 10 tests |
| Demo JWT/audit secrets are independent, strong, and distinct from development fingerprints | Pass | Phase 10 tests |
| Render start scripts trust only private proxies and Cloudflare, not `*` | Pass | Phase 10 tests |
| Private `vendor-docs` bucket | Pass on development project | Bucket `public=false`, 5 MB, PDF/JPEG/PNG |
| Public and anonymous object reads fail | Pass on development project | HTTP 400 |
| Vendor signed URL requires ownership | Pass | Existing upload tests |
| Admin routes require admin role | Pass | Existing admin/auth tests |
| Logs redact database URLs, JWTs, PAN, GSTIN, CIN, account numbers | Pass | Foundation and Phase 10 tests |
| `audit_events` update/delete blocked by trigger | Pass | Live development DB check |
| Application code only inserts audit rows | Pass | Code review |
| Documents processed from storage bytes, not Render disk | Pass | Pipeline downloads into memory |
| Demo JWT/audit secrets are distinct from development | Pass locally | Demo validation compares SHA-256 fingerprints |
| Committed seed example contains no demo passwords | Pass | `seed_config.example.json`, auth test, offline validator |
| Production CORS origin is the Vercel URL | Not verified | Frontend is not deployed |

## Fixes applied

- Demo configuration fails closed when required secrets, HTTPS CORS, development project identity, or development secret fingerprints are missing
- Demo JWT and audit secrets must be independently generated, high-entropy, and different from development fingerprints
- Render start scripts trust forwarded client IPs only from private proxy networks and Cloudflare ranges
- Log redaction now covers PAN, GSTIN, and CIN
- `/api/health` is unhealthy unless storage is `ok`
- CORS methods and headers are limited to the API contract
- Security headers added: `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Cache-Control`
- Local development `AUDIT_HASH_KEY` was set in untracked `backend/.env`
- Committed demo seed passwords were replaced with empty placeholders. Seed now requires environment variables or untracked `backend/app/seed/seed_config.json`

## Residual MVP risks

- JWT remains in `sessionStorage`
- Logout does not revoke tokens server-side
- Login rate limiting is in-process
- OpenAPI docs remain enabled
- Development database still contains leftover test rows and queued jobs
- Previously committed demo seed passwords remain in Git history and still match current development hashes until those accounts are rotated
