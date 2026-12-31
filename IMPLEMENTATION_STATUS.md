# Vendor Onboarding AI — Implementation Status

Live progress tracker. Update this file after every phase or implementation session.

**Last updated:** 2026-12-31
**Current assigned phase:** Phase 10 — Security, Monitoring and Production Deployment.
**Repository state:** Phase 1 schema is applied and seeded. Phase 2 FastAPI foundation is implemented. Phase 3 JWT authentication and role guards are implemented. Phase 4 upload APIs and live private Supabase Storage are verified. Phase 5 hybrid extraction, live Tesseract OCR, and live Groq extraction are verified. Phase 6 deterministic validation and decision logic is implemented. Phase 7 Postgres worker, retries, recovery, stale-worker fencing, and worker health are implemented. Phase 8 vendor portal is implemented and the submit → decision → pending correction → resubmit loop was verified against the real API and an allowlisted worker. Phase 9 admin portal, review APIs, masking, reveal audit, and override rules are implemented and verified against live API data. Phase 10 local security hardening and deploy files are in place. Public reviewer guest vendor sessions are implemented locally. Guest reviewers can switch between the vendor portal and a scoped admin portal in the same session. The local submit → review → correction → resubmit → approval lifecycle passed against the real API and an allowlisted worker. Production deploy is blocked.

Status values: `Not Started` / `In Progress` / `Blocked` / `Completed`

A phase may be marked Completed only when its acceptance criteria in `IMPLEMENTATION_ROADMAP.md` are satisfied and tests have been executed.

---

## Summary

| Phase | Name | Status |
|---|---|---|
| 0 | Codebase Audit and Technical Baseline | Completed |
| 1 | Database and Data Architecture | Completed |
| 2 | Backend Foundation and API | Completed |
| 3 | Authentication and Authorization | Completed |
| 4 | Document Upload and Storage | Completed |
| 5 | OCR and Document Extraction | Completed |
| 6 | Validation and Decision Engine | Completed |
| 7 | Background Processing and Reliability | Completed |
| 8 | Vendor Portal | Completed |
| 9 | Admin Portal and Review Operations | Completed |
| 10 | Security, Monitoring and Production Deployment | Blocked |
| 11 | End-to-End Testing and Production Release | Not Started |

Phase 7 is Completed. The Postgres worker claims queued jobs, fences stale-worker writes, runs Phase 5 extraction and Phase 6 validation, persists the decision, recovers stale locks, and reports heartbeat health. Phase 8 is Completed. The vendor portal completed submit → status → pending correction → resubmit against the real API and an allowlisted worker. Phase 9 is Completed. The admin portal reviews live cases, masks sensitive fields by default, records reviewer notes, and enforces architecture section 8.11 override rules. Phase 10 is Blocked. Local security fixes, environment separation, Dockerfile, Render blueprint, Vercel config, public reviewer guest sessions, and scoped reviewer admin access exist. The system is not deployed.

---

## Baseline inventory

Inspected files:

- `ARCHITECTURE.md`
- `problem statement.md`
- `IMPLEMENTATION_ROADMAP.md`
- `IMPLEMENTATION_STATUS.md`
- `CURSOR_RULES.md`
- `phases/Phase_00_Codebase_Audit_and_Technical_Baseline/CODEBASE_AUDIT.md` (created in Phase 0)
- `phases/` phase folders

Present after Phase 1 file work:

- `backend/migrations/001_extensions.sql` through `015_indexes.sql`
- `backend/app/seed/seed_demo.py`
- `backend/app/seed/seed_config.example.json`
- `backend/.env.example`
- Phase 1 apply script, offline validator, live test script, and results

Present after Phase 1 live apply:

- Applied schema on Supabase host `db.vobhdrkxjsuufhzojnlw.supabase.co`, database `postgres`
- Seeded demo users and Apex `vendor_master`

Present after Phase 2:

- FastAPI foundation in `backend/app/`
- Phase 2 foundation pins in `backend/requirements.txt`

Present after Phase 3:

- Auth modules `security.py`, `deps.py`, `rate_limit.py`, `api/auth.py`, `schemas/auth.py`
- Auth tests in `backend/tests/test_auth.py`
- Phase 3 pins for PyJWT, bcrypt, and SlowAPI

Present after Phase 4 application work:

- Vendor and admin upload/access routes
- File validation, storage client, intake, idempotency, and audit helpers
- Upload tests in `backend/tests/test_upload.py`
- Phase 4 pins for `python-multipart` and Pillow

Present after Phase 6:

- Deterministic validation modules in `backend/app/validation/`
- Phase 6 tests in `backend/tests/test_validation.py`
- Edge-case fixture packets in `backend/tests/fixtures/validation/`

Present after Phase 8 visual implementation:

- `frontend/` Vite + React + TypeScript app with React Router and Tailwind CSS
- Vendor routes, API client, JWT session handling, and submission service functions
- VeriCorp vendor screens for login, document submission, status, corrections, and history
- Real per-file upload progress and Phase 8 acceptance evidence
- `design/DESIGN_SYSTEM.md` and `design/screens/` reference images, including the correction and resubmission screen

Present after Phase 10 local work:

- `backend/Dockerfile`, start scripts, `render.yaml`, `frontend/vercel.json`
- Root `README.md` and Phase 10 deployment/security records
- Demo env loading that refuses the development database host

Not present:

- `demo-docs/`
- A built Docker image
- Live Render or Vercel URLs
- A separate demo/production Supabase project

`backend/.env` exists locally and is gitignored. Secret values are not recorded here. Local `JWT_SECRET`, `SUPABASE_URL`, the storage key, `GROQ_API_KEY`, and `AUDIT_HASH_KEY` are set. `GROQ_MODEL` is `qwen/qwen3.8-27b`. Tesseract `eng` is installed.

Readiness: **not ready for production demo**. Local portals work, including the guest reviewer vendor/admin switch. There is no deployed frontend or API URL. A demo recording also needs a running worker so submissions leave `queued`.

---

## Phase 0 — Codebase Audit and Technical Baseline

| Field | Value |
|---|---|
| Status | Completed |
| Tasks completed | Full repository inspection including hidden items; architecture-to-code mapping; component classification; toolchain verification; credential-name checks without printing secrets; risk and blocker identification; Phase 1 starting structure; `CODEBASE_AUDIT.md` written |
| Tasks pending | None for Phase 0 |
| Known issues | No application code exists. Git repository is not initialized. Node/npm, Tesseract, and Docker are not available. External credentials are unset. Missing credentials do not prove external accounts are absent. Python 3.13 package compatibility has not been verified. |
| Tests executed and results | See checks below. No application tests exist to run. |
| Files created or modified | Created and later corrected `phases/Phase_00_Codebase_Audit_and_Technical_Baseline/CODEBASE_AUDIT.md`. Updated `IMPLEMENTATION_STATUS.md`. |
| Dependencies or blockers | None blocking Phase 0 completion. Git init and an initial commit are prerequisites before substantial implementation. Phase 1 can write and offline-validate migrations without `DATABASE_URL`, but cannot claim successful database application until a live apply is executed. |
| Date of last update | 2026-12-27 |

### Files inspected

- `ARCHITECTURE.md`
- `IMPLEMENTATION_ROADMAP.md`
- `IMPLEMENTATION_STATUS.md`
- `CURSOR_RULES.md`
- `problem statement.md`
- Repository root, recursive and hidden listing

### Toolchain verification results

| Tool | Result |
|---|---|
| Python | Available, 3.13.3 |
| pip | Available, 25.1.1 |
| Node.js | Not available |
| npm | Not available |
| Git CLI | Available, 2.56.1.windows.1 |
| Git repository | Not initialized |
| Tesseract | Not available |
| Docker | Not available |
| supabase / render / vercel / groq CLIs | Not found |

### Credential presence checks

Checked names only. All of the following were **UNSET**: `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_STORAGE_BUCKET`, `GROQ_API_KEY`, `GROQ_MODEL`, `JWT_SECRET`, `AUDIT_HASH_KEY`, `TESSERACT_CMD`, `TESSDATA_PREFIX`, `RENDER_API_KEY`, `VERCEL_TOKEN`.

No `.env` files were found. Secret values were not printed. Missing environment credentials do not prove that Supabase, Groq, Render, or Vercel accounts do not exist.

### Checks executed

| Check | Result |
|---|---|
| Recursive file listing | 5 documentation files before audit; 6 after the audit file; no hidden app files |
| `git rev-parse --is-inside-work-tree` | Failed: not a git repository |
| `python --version` | Python 3.13.3 |
| `python -m pip --version` | pip 25.1.1 |
| `node --version` / `npm --version` | Commands not found |
| `git --version` | git 2.56.1.windows.1 |
| `tesseract --version` | Command not found |
| Default Tesseract path exists | False |
| `docker --version` | Command not found |
| Application unit/integration tests | Not run; no application or tests exist |

### Phase 0 acceptance

- Every architecture major component classified: yes, in `phases/Phase_00_Codebase_Audit_and_Technical_Baseline/CODEBASE_AUDIT.md`
- Existing files listed accurately: yes
- No application feature work started: yes
- Missing credentials documented without guessing account state: yes
- Targeted audit corrections applied: Git prerequisite, Node.js LTS plan, credential-vs-account distinction, Phase 1 offline vs live apply distinction, Python pin compatibility requirement

---

## Phase 1 — Database and Data Architecture

| Field | Value |
|---|---|
| Status | Completed |
| Tasks completed | Ordered migrations `001`–`015` applied; all 12 architecture tables; vendor lifecycle vs `vendor_master` separation; unique approved PAN/GSTIN/CIN; non-unique bank-account index; one-active-job index; evidence uniqueness; append-only audit trigger and `dedupe_key`; section 4.16 indexes; seed users and Apex master vendor; live constraint and audit tests |
| Tasks pending | None for Phase 1 |
| Known issues | `seed_demo.py` and `test_schema_live.py` read `DATABASE_URL` from the process environment and do not load `backend/.env` themselves. Live seed and tests were run after loading `backend/.env`. Re-applying migrations on this non-empty schema will fail. |
| Tests executed and results | Migrations applied in order: PASS. Schema verification of 12 tables, foreign keys, indexes, unique constraints, and audit triggers: PASS. Seed verification of three demo users and Apex master: PASS. Live tests: 14/14 PASS, including duplicate version, duplicate PAN/GSTIN/CIN, allowed duplicate bank account, audit UPDATE/DELETE rejection, and second active job rejection. |
| Files created or modified | Updated `TEST_RESULTS.md`, `IMPLEMENTATION_STATUS.md`, Phase 1 `README.md`, `APPLY.md`, and `phases/README.md`. Database objects were created by the existing migration and seed scripts. `ARCHITECTURE.md` was not modified. `backend/.env` remains local and untracked. |
| Dependencies or blockers | None for Phase 1. Phase 2 is Completed. |
| Date of last update | 2026-12-27 |

---

## Phase 2 — Backend Foundation and API

| Field | Value |
|---|---|
| Status | Completed |
| Tasks completed | FastAPI skeleton; config loading from `backend/.env`; Postgres ping; structured errors; redacting request logs; `/api/health`; OpenAPI docs; CORS allowlist; foundation tests |
| Tasks pending | None for Phase 2 |
| Known issues | Tesseract and storage health remain `not_checked` until Phases 5 and 4. `CORS_ORIGINS` must be set before a browser frontend can call the API. Starlette TestClient warns that `httpx` is deprecated in favour of `httpx2`; tests still passed with `httpx==0.28.1`. |
| Tests executed and results | `python -m unittest backend.tests.test_foundation -v`: 8/8 PASS. Live uvicorn smoke test: `/api/health` 200 with real DB ok; `/docs` and `/openapi.json` 200; unknown route 404 structured error. |
| Files created or modified | `backend/app/*`; `backend/tests/*`; `backend/requirements.txt`; env examples; Phase 2 README and TEST_RESULTS.md; this status file; `phases/README.md`. Phase 1 migrations were not modified. `ARCHITECTURE.md` was not modified. |
| Dependencies or blockers | None for Phase 2. Phase 3 is Completed. |
| Date of last update | 2026-12-27 |

---

## Phase 3 — Authentication and Authorization

| Field | Value |
|---|---|
| Status | Completed |
| Tasks completed | bcrypt verification against `users.password_hash`; login/logout/me; HS256 JWT; DB role revalidation; 5-attempt / 15-minute lockout; SlowAPI login limit; vendor/admin/ownership guards; seeded demo login |
| Tasks pending | None for Phase 3 |
| Known issues | Logout does not revoke JWTs server-side. SlowAPI state is in-process. `sessionStorage` XSS risk remains an MVP limitation for Phase 8. Login/logout audit events were not written because `audit_events.vendor_id` is required. Ctrl+C did not stop the normally started API during final verification. |
| Tests executed and results | `python -m unittest backend.tests.test_foundation backend.tests.test_auth -v`: 24/24 PASS on re-run. Normal-start smoke from `backend/.env`: vendor login 200, admin login 200, vendor `/api/auth/me` 200, admin `/api/auth/me` 200, missing token 401, invalid token 401, expired token 401. Role guards remained 403/200 as expected in automated tests. |
| Files created or modified | `backend/app/security.py`, `deps.py`, `rate_limit.py`, `api/auth.py`, `schemas/auth.py`; updated `main.py`, `config.py`, `requirements.txt`, env examples; `backend/tests/test_auth.py`; Phase 3 README and TEST_RESULTS.md; this status file; `phases/README.md`. `ARCHITECTURE.md` and Phase 1 migrations were not modified. |
| Dependencies or blockers | None for Phase 3. Phase 4 is Completed. |
| Date of last update | 2026-12-27 |

---

## Phase 4 — Document Upload and Storage

| Field | Value |
|---|---|
| Status | Completed |
| Tasks completed | Vendor submit/resubmit; four-document validation; private storage client; signed URLs; idempotency; `upload_failed` cleanup; vendor reads; admin signed URL; health storage ping; mocked tests; live private-bucket verification; phase documentation |
| Tasks pending | None for Phase 4 |
| Known issues | Mocked tests left 111 users, 37 submissions, and 132 documents in Postgres. Those document rows have no live storage objects. Periodic uploading sweeper is deferred to Phase 7. Queued jobs are not processed yet. |
| Tests executed and results | Mocked suite earlier: 37/37 PASS. After live storage config, Phase 2 and Phase 3 tests: 24/24 PASS. Live health: `database=ok`, `storage=ok`. Live seeded-vendor upload stored all four objects, wrote four document rows, set `queued`, and created a queued job. Signed URL download succeeded and failed after 310 seconds. Cross-vendor, unauthenticated, admin, and public-access checks passed. Controlled live failure cleaned the current prefix and left previous objects intact. |
| Files created or modified | `backend/app/api/vendor.py`, `api/admin.py`, `schemas/submission.py`, `services/*`; updated `main.py`, `config.py`, `health.py`, `rate_limit.py`, `logging_setup.py`, `requirements.txt`, `.env.example`; `backend/tests/test_upload.py`, `test_foundation.py`; Phase 4 README and TEST_RESULTS.md; this status file; `phases/README.md`. `ARCHITECTURE.md` and Phase 1 migrations were not modified. |
| Dependencies or blockers | None for Phase 4. Phase 5 still requires explicit assignment. Tesseract and Groq remain Phase 5 start items. |
| Date of last update | 2026-12-27 |

---

## Phase 5 — OCR and Document Extraction

| Field | Value |
|---|---|
| Status | Completed |
| Tasks completed | Hybrid extraction modules; native PDF routing; OCR retry/rotation/timeouts; Groq `httpx` client with Pydantic validation; vision verification; combined confidence; fixture mode; evidence persistence; health Tesseract and `eng` checks; live Tesseract OCR; live Groq text and vision extraction; Phase 5 tests; Phase 2–4 regression; GST conditional PAN handling; 540-second document timeout across Groq calls; `GROQ_MODEL` validation |
| Tasks pending | None for Phase 5 |
| Known issues | `needs_review` is persisted through the 0.60 confidence cap because `extraction_fields` has no such column. Extraction mode is stored in `groq_response` and `model_name`. Live text/vision disagreement was not induced on a synthetic sample. Isolated dummy extraction rows remain because documents are immutable. Groq HTTP 429 can occur if live calls are issued too quickly. GSTIN/PAN consistency remains a Phase 6 validation check. Production Docker Tesseract packaging remains a Phase 10 task. |
| Tests executed and results | Full suite after pre-commit corrections: 73 ran, OK, 0 failed, 0 skipped. Live Tesseract OCR tests passed. GST conditional PAN, document-timeout, and `GROQ_MODEL` tests passed with mocked or fixture interpretation. Previously recorded live Groq extraction remains separate evidence. See `phases/Phase_05_OCR_and_Document_Extraction/TEST_RESULTS.md`. |
| Files created or modified | `backend/app/services/pdf_text.py`, `pdf_render.py`, `ocr.py`, `image_prep.py`, `extraction.py`; `backend/app/schemas/extraction.py`; `backend/app/config.py`; `backend/tests/test_extraction.py`; `backend/tests/fixtures/regression/`; updated `health.py`, `main.py`, `requirements.txt`, `.env.example`, `test_foundation.py`; Phase 5 README and TEST_RESULTS.md; this status file; `phases/README.md`. `ARCHITECTURE.md` and Phase 1 migrations were not modified. |
| Dependencies or blockers | None for Phase 5. Phase 6 was later assigned and completed. |
| Date of last update | 2026-12-28 |

---

## Phase 6 — Validation and Decision Engine

| Field | Value |
|---|---|
| Status | Completed |
| Tasks completed | Format, checksum, name, bank, cross-document, and duplicate checks; confident-evidence rejection; masked-account review; deterministic Approved/Pending/Rejected decisions; template explanations and `correction_fields`; persistence of checks, decisions, audit events, and approved master rows; Phase 6 tests; Phase 2–5 regression; audit corrections for missing bank evidence, uniqueness races, in-flight normalization, the 0.70 field-confidence gate, `needs_human_review`, rejected `correction_fields`, and duplicate audit vendor references |
| Tasks pending | None for Phase 6 |
| Known issues | Architecture section 8.7 refers to a previous check-code matrix that is not listed in the current `ARCHITECTURE.md`; derived codes are documented in the Phase 6 README. Address comparison uses GST `raw_text` because extraction has no address field. Worker wiring remains Phase 7. Isolated dummy persistence rows remain. Concurrent unique-index tests hide in-flight identifier matches so both packets can reach approval. |
| Tests executed and results | Full suite: 126 ran, OK, 0 failed, 0 skipped. Phase 6: 53/53 PASS. Live OCR tests ran with Tesseract `eng`. See `phases/Phase_06_Validation_and_Decision_Engine/TEST_RESULTS.md`. |
| Files created or modified | `backend/app/validation/`; `backend/tests/test_validation.py`; `backend/tests/fixtures/validation/`; Phase 6 README and TEST_RESULTS.md; this status file; `phases/README.md`. `ARCHITECTURE.md`, Phase 1 migrations, authentication, upload, and Phase 5 extraction modules were not modified. |
| Dependencies or blockers | None for Phase 6. Phase 7 still requires explicit assignment. |
| Date of last update | 2026-12-28 |

---

## Phase 7 — Background Processing and Reliability

| Field | Value |
|---|---|
| Status | Completed |
| Tasks completed | Postgres worker; claim/retry/recovery; stale-worker fencing; heartbeat health; admin reprocess; migration 016 |
| Tasks pending | None for Phase 7 |
| Known issues | Phase 4 upload tests still leave synthetic queued jobs. Two legitimate queued submissions remain and must not be processed until assigned. Current Phase 7 tests cancel their own leftover active jobs |
| Tests executed and results | Phase 2–7 suite: 152 ran, OK, 0 failed, 0 skipped. Phase 7: 26/26 PASS, including live PostgreSQL stale-worker fencing |
| Files created or modified | `backend/app/worker.py`, `services/jobs.py`, `services/pipeline.py`, `services/extraction.py`, `validation/persistence.py`, migration 016, worker tests, migration runner, Phase 7 docs |
| Dependencies or blockers | None for Phase 7. Phase 8 is Completed. |
| Date of last update | 2026-12-29 |

---

## Phase 8 — Vendor Portal

| Field | Value |
|---|---|
| Status | Completed |
| Tasks completed | Vendor portal screens; real per-file upload progress; live submit, status, pending correction, and resubmit; allowlisted worker processing; authorization checks; extraction-result reads; owner-only resubmit prefill; approved-vendor submission blocking; isolated failed-upload retry; acceptance report |
| Tasks pending | None for Phase 8. |
| Known issues | The live upload contract accepts files up to 5 MB. Local backend `CORS_ORIGINS` must include `http://localhost:5173`. `sessionStorage` JWT storage remains an MVP XSS limitation. Phase 4 tests leave synthetic queued jobs. |
| Tests executed and results | Frontend `npm run build`: PASS. Backend Phase 2–7 suite: 158 ran, OK. Browser Tests A, B, and C passed. Closure checks covered extraction display, owner-only prefill, approved-vendor blocking, and isolated failed-upload retry as recorded in `phases/Phase_08_Vendor_Portal/ACCEPTANCE_REPORT.md`. |
| Files created or modified | `design/`; `frontend/` vendor screens; `backend/app/services/submissions.py`; `backend/app/schemas/submission.py`; `backend/app/validation/persistence.py`; upload and validation tests; `IMPLEMENTATION_STATUS.md`; `IMPLEMENTATION_ROADMAP.md`; Phase 8 README and acceptance report; `phases/README.md`. |
| Dependencies or blockers | None for Phase 8 completion. Phase 9 is Completed. |
| Date of last update | 2026-12-29 |

---

## Phase 9 — Admin Portal and Review Operations

| Field | Value |
|---|---|
| Status | Completed |
| Tasks completed | Admin login and role-based routing; dashboard KPIs; submission queue with search, filters, and pagination; submission detail with document previews, extraction, and validation evidence; approve/pending/reject with required notes; section 8.11 override enforcement; masked identifiers; timed reveal with audit logging; audit history; vendor-master list; reprocess action; loading/empty/error/responsive states |
| Tasks pending | None for Phase 9 |
| Known issues | Isolated Phase 9 test rows remain in the shared database. Earlier phases still leave synthetic queued jobs. The live browser reveal click was not submitted; backend tests cover reveal, expiry, and audit without storing secrets. `sessionStorage` JWT storage remains an MVP XSS limitation. |
| Tests executed and results | Phase 9 admin tests: 12 ran, OK. Frontend `npm run build`: PASS. Full backend suite: 170 ran, OK. Browser checks covered admin login, live dashboard, queue, processed-case evidence, original versus normalized values, the happy path and four edge cases, keep-pending, masked reveal controls, audit search, vendor-route blocking, and 390px layout. See `phases/Phase_09_Admin_Portal_and_Review_Operations/ACCEPTANCE_REPORT.md`. |
| Files created or modified | `design/admin/`; `design/README.md`; `backend/app/api/admin.py`; `backend/app/services/admin.py`; `backend/app/schemas/review.py`; `backend/tests/test_admin.py`; `frontend/` admin pages, layout, routes, and API client; Phase 9 README and acceptance report; `frontend/README.md`; `phases/README.md`; `IMPLEMENTATION_ROADMAP.md`; this status file. |
| Dependencies or blockers | None for Phase 9 completion. Phase 10 is Blocked. |
| Date of last update | 2026-12-29 |

---

## Phase 10 — Security, Monitoring and Production Deployment

| Field | Value |
|---|---|
| Status | Blocked |
| Tasks completed | Security audit and local fixes; demo/development env separation; Dockerfile and start scripts; Render API/worker blueprint; Vercel SPA config; deployment docs; security checklist; local health, CORS, storage-privacy, and audit-immutability checks; trusted-proxy allowlist; configured development-project refusal; independent demo secret checks; committed seed example no longer contains demo passwords; seed passwords must be at least 12 characters, not weak, and all different; public reviewer guest vendor sessions with `POST /api/auth/demo-session`; scoped reviewer access to both vendor and admin portals in the same guest session |
| Tasks pending | Docker image build and `tesseract --list-langs`; Render API and worker deploy; Vercel frontend deploy; separate Supabase demo project, migrations, private bucket, and seed; deployed smoke tests; deployed demo-video recording |
| Known issues | Docker is not installed. Docker Desktop install failed with exit code 8. Current user is not Administrator. WSL is not installed. No Git remote. Render/Vercel tokens unset. No separate demo Supabase credentials. Development host `db.vobhdrkxjsuufhzojnlw.supabase.co` was not used as production. Local worker heartbeat is stale because no unrestricted worker was started. Previously committed demo seed passwords remain in Git history and still match the current development database hashes until those accounts are rotated. Seed inserts use `ON CONFLICT DO NOTHING`, so reseeding does not rotate existing hashes. Guest sessions are identified by `guest.{uuid}@demo.guest` emails; no automated cleanup job was added. Reviewers who reuse the same sample PAN, GSTIN, or CIN can hit duplicate detection against Apex or another approved guest. The Harborlane sample packet was approved during the 2026-12-31 local lifecycle verification, so that packet cannot be reused on this development database. Guest rows created during local verification remain because `audit_events` is append-only. `backend/.env` currently has an empty `SUPABASE_URL`; live local API storage checks needed `SUPABASE_URL` in the process environment. |
| Tests executed and results | Guest/admin/auth tests: 39 ran, OK, 2 skipped. Frontend guest-session tests: 7/7 PASS. Health cache tests: 14/14 PASS after fixing a leading-space syntax error in `test_health_cache.py`. Full backend suite: 221 ran, OK, 2 skipped. Frontend production build: PASS. Live local lifecycle with sample documents and an allowlisted worker: PASS. Guest submit `75b88439-cf39-4e79-be09-e0cd0e945738` processed to `pending`; the same guest token requested corrections; vendor current showed the admin remarks; resubmit created `c2d7c144-4883-4e0c-8035-3006c3416592`; second processing returned `pending`; guest admin approve set `approved`; vendor current showed approved. Guest admin dashboard counted only that guest vendor. Seeded submission `7c039864-246a-4e42-b2b4-4c564bd481fa` returned 403 to the guest token and remained `queued`. Browser checks: `/` created a guest session; vendor and admin portal switch stayed in the same session; guest admin queue and dashboard showed only that session's empty scoped data; `/login` remained available. A full browser click-through of upload, worker wait, review, resubmit, and approve was not recorded. Docker build and deployed smoke tests were not run. |
| Files created or modified | `backend/app/guest.py`, `deps.py`, `api/auth.py`, `api/admin.py`, `services/admin.py`, `services/submissions.py`; `backend/tests/test_guest_session.py`, `test_health_cache.py`; `frontend/src/auth/guestSession.ts`, `auth/ProtectedRoute.tsx`, `components/layout/VendorLayout.tsx`, `AdminLayout.tsx`, `PortalSwitch.tsx`, `pages/LoginPage.tsx`, `pages/admin/AdminProfilePage.tsx`, `pages/admin/AdminSubmissionPage.tsx`; `frontend/tests/guestSession.test.ts`; `frontend/README.md`; root `README.md`; `sample_documents/README.md`; Phase 3 README; Phase 10 `DEPLOYMENT.md`; this status file. No new database migrations. |
| Dependencies or blockers | Docker Desktop with administrator rights and WSL2; a separate demo/production Supabase project; Render and Vercel access; an approved Git remote if Render/Vercel deploy from Git; a running worker on the demo environment; unused sample identifiers or a fresh demo database for the Harborlane packet. Do not reuse development JWT secrets or the development database. |
| Date of last update | 2026-12-31 |

---

## Phase 11 — End-to-End Testing and Production Release

| Field | Value |
|---|---|
| Status | Not Started |
| Tasks completed | None |
| Tasks pending | Full workflow tests; regression; per-identifier accuracy; edge cases; recovery; security; production smoke tests; release checklist |
| Known issues | No runnable system exists |
| Tests executed and results | None |
| Files created or modified | None |
| Dependencies or blockers | Phase 10 incomplete |
| Date of last update | 2026-12-27 |

---

## Session log

### 2026-12-27 — Phased documentation setup

- Created `IMPLEMENTATION_ROADMAP.md`, `IMPLEMENTATION_STATUS.md`, and `CURSOR_RULES.md`.
- Inspected `ARCHITECTURE.md`, `problem statement.md`, and the project root.
- Did not start Phase 0.
- Did not modify application code, schema, deployment config, or existing architecture documents.

### 2026-12-27 — Phase 0 codebase audit

- Read architecture, roadmap, status, and Cursor rules.
- Inspected the full repository, including hidden items.
- Verified local toolchain and credential-name presence without printing secrets.
- Created `CODEBASE_AUDIT.md`.
- Updated this status file.
- Did not implement application features, migrations, or Phase 1.

### 2026-12-27 — Phase-wise folder structure

- Created `phases/` with one folder per phase, named by phase number and phase work.
- Moved the Phase 0 audit into `phases/Phase_00_Codebase_Audit_and_Technical_Baseline/`.
- Kept project-wide documents in the repository root.
- Did not start Phase 1.

### 2026-12-27 — Phase folder scope clarification

- Clarified that phase folders hold phase-specific documentation, deliverables and tests.
- Confirmed that application code stays in the central `backend/` and `frontend/` directories.
- Updated `phases/README.md`, phase READMEs, `CURSOR_RULES.md`, and `IMPLEMENTATION_ROADMAP.md`.
- Did not start Phase 1 or create application code.

### 2026-12-27 — Phase 0 audit review corrections

- Reviewed `phases/Phase_00_Codebase_Audit_and_Technical_Baseline/CODEBASE_AUDIT.md`.
- Added Git initialisation and an initial commit as a prerequisite before substantial implementation.
- Added Node.js LTS installation to the environment preparation plan.
- Documented that missing environment credentials do not prove external accounts do not exist.
- Clarified that Phase 1 can complete migration-file development and offline validation without Supabase credentials, but cannot claim successful database application.
- Required Python dependency compatibility verification before finalising version pins.
- Did not modify `ARCHITECTURE.md`.
- Did not initialise Git, install Node.js, or start Phase 1.

### 2026-12-27 — Phase 1 database architecture

- Confirmed Phase 0 is Completed and Phase 1 was explicitly assigned.
- Rechecked Git, credentials, Python, and SQL tooling. Git is still not initialized. `DATABASE_URL` is unset. No local PostgreSQL or `psql` is available.
- Verified `pglast` 8.9, `psycopg` 3.3.11, and `bcrypt` 5.1.0 on Python 3.13.3 before using them.
- Created ordered migrations `001`–`015`, seed assets, apply procedure, and offline/live test scripts.
- Offline validation passed. Live apply, seed, and constraint tests were not executed.
- Did not claim successful database application.
- Did not modify `ARCHITECTURE.md`.
- Did not start Phase 2.
- Phase 1 marked Blocked, not Completed.

### 2026-12-27 — Phase 1 connection pre-check

- Re-read architecture, roadmap, status, Cursor rules, and Phase 1 apply/test docs.
- Confirmed `backend/.env` is not present on disk. `backend/.env.example` still has an empty `DATABASE_URL`.
- Confirmed Git ignores `backend/.env`.
- Did not print any credential values.
- Did not test the PostgreSQL connection, inspect the target database, apply migrations, or run seed scripts.
- Phase 1 remains Blocked pending a saved `backend/.env` and a successful read-only connection check.

### 2026-12-27 — Phase 1 connection pre-check after `.env` creation

- Confirmed `backend/.env` exists, `DATABASE_URL` is nonempty, and Git ignores the file.
- Connection with the stored URL failed because the password contains an unencoded `@`.
- A read-only diagnostic connection after encoding that character succeeded.
- Connected host `db.ccwsxkslkbksssvyxnqd.supabase.co`, database `postgres`, PostgreSQL 17.12.
- No Vendor Onboarding application tables and no project migration history were found.
- Did not modify the database, apply migrations, or run seed scripts.
- Phase 1 remains Blocked pending approval to correct the URL encoding and apply migrations.

### 2026-12-27 — Phase 1 migration-runner environment loading

- Updated `apply_migrations.py` to load `backend/.env` with `python-dotenv==1.2.5`.
- An explicit process `DATABASE_URL` still takes precedence.
- Added `--check-env` so loading can be verified without connecting.
- Added `backend/requirements.txt` with Phase 1 runner pins only.
- Env-loading tests passed. Migrations and seed scripts were not run.
- SQL migration files were not changed.

### 2026-12-27 — Final pre-migration connection verification

- Read Phase 1 documentation and Cursor rules.
- Ran `apply_migrations.py --check-env`; `DATABASE_URL` loaded from `backend/.env`.
- Attempted a read-only PostgreSQL connection using the runner’s environment loading.
- Connection failed because the stored password still contains an unencoded `@`.
- Did not apply migrations, run seed scripts, or modify database objects.
- Database is not ready for initialisation until the URL is corrected and a successful read-only connection is repeated.

### 2026-12-27 — Phase 1 resume connection check

- Re-read architecture, roadmap, status, Cursor rules, and Phase 1 apply/test docs.
- Inspected the migration runner and all 15 SQL files. Apply order remains `001`–`015`. The runner does not create a migration-history table.
- Confirmed `backend/.env` exists, `DATABASE_URL` is nonempty, and Git ignores `backend/.env`. Secret values were not printed.
- Connection with the stored URL failed because the password `@` is still unencoded.
- A read-only diagnostic after encoding that character also failed: `db.ccwsxkslkbksssvyxnqd.supabase.co` and the project API host currently return NXDOMAIN.
- Live application tables and migration history could not be re-checked because the database was unreachable.
- Did not apply migrations, run seed scripts, or modify database objects.
- Database is not safe to initialise until a reachable URL is saved and a successful read-only empty-schema check is repeated.

### 2026-12-27 — New Supabase Connect details

- Received dashboard connection parameters for host `db.vobhdrkxjsuufhzojnlw.supabase.co`, port `5432`, database `postgres`, user `postgres`.
- Confirmed that host resolves. `backend/.env` still points at the previous project host.
- A read-only diagnostic to the new host reached Postgres and failed password authentication with the password currently stored in `.env`.
- Did not modify `.env`, apply migrations, run seed scripts, or install optional Agent Skills.
- Database is not safe to initialise until `.env` contains the new project's encoded connection string and a successful read-only check is repeated.

### 2026-12-27 — Phase 1 connection retry

- Retried the read-only connection check after the user asked to retry.
- Saved `backend/.env` on disk was last written at 18:47 and still points at `db.ccwsxkslkbksssvyxnqd.supabase.co` with an unencoded password `@`.
- Connection with the saved URL failed. Migrations, seed scripts, and `.env` were not modified.
- Database is not safe to initialise until the new Connect string is saved in `backend/.env` and a successful read-only check is repeated.

### 2026-12-27 — Saved `.env` connection check

- Confirmed `backend/.env` was saved at 19:14 and still gitignored. Secret values were not printed.
- `DATABASE_URL` loaded. Host is `db.vobhdrkxjsuufhzojnlw.supabase.co`, database `postgres`.
- Read-only connection succeeded. PostgreSQL 17.12.
- `public` has no tables, no application tables, and no project migration history.
- Supabase internal schemas `auth`, `storage`, `realtime`, and `vault` are present. `pgcrypto` is already installed.
- Did not apply migrations, run seed scripts, or modify database objects.
- Database is safe to initialise, pending user approval.

### 2026-12-27 — Phase 1 database initialisation

- Applied migrations `001`–`015` with `apply_migrations.py`. All 15 files succeeded.
- Verified 12 application tables, foreign keys, indexes, unique constraints, and audit triggers.
- Ran `seed_demo.py` after loading `backend/.env`. Verified `vendor@demo.local`, `vendor2@demo.local`, `admin@demo.local`, and Apex Industrial Supplies Private Limited.
- Live constraint and audit tests: 14/14 PASS. Test writes were rolled back. Seed rows remained.
- Updated `TEST_RESULTS.md` and this status file with actual results.
- Did not modify `ARCHITECTURE.md`. Did not start Phase 2. Did not print credentials.
- Phase 1 marked Completed.

### 2026-12-27 — Phase 2 backend foundation

- Confirmed Phase 1 is Completed and the Git working tree was clean.
- Verified FastAPI foundation packages on Python 3.13.3 and pinned them in `backend/requirements.txt`.
- Implemented config, database ping, structured errors, redacting logs, `/api/health`, OpenAPI, and CORS.
- Foundation tests: 8/8 PASS. Live health smoke test returned database `ok`.
- Did not implement auth, uploads, OCR, Groq, worker, or frontend.
- Did not modify `ARCHITECTURE.md` or Phase 1 migrations.
- Phase 2 marked Completed. Stopped before Phase 3.

### 2026-12-27 — Phase 3 authentication and authorization

- Confirmed Phase 2 is Completed and the Git working tree was clean.
- Verified PyJWT 2.15.1, bcrypt 5.1.0, and SlowAPI 0.1.10 on Python 3.13.3 and pinned them.
- Implemented login, logout, `/api/auth/me`, JWT validation, role guards, vendor ownership checks, lockout, and login rate limiting against the existing `users` table.
- Phase 2 and Phase 3 tests: 24/24 PASS. Live login smoke checks passed with a process-only `JWT_SECRET`.
- Isolated test users were removed. Demo users remained unlocked.
- Did not modify `ARCHITECTURE.md` or Phase 1 migrations.
- Did not start Phase 4.
- Phase 3 marked Completed. Stopped before Phase 4.

### 2026-12-27 — Phase 3 final authentication verification

- Confirmed `JWT_SECRET` loads from local `backend/.env` and meets the 32-character minimum. The secret was not printed.
- Confirmed `backend/.env` remains untracked and ignored by Git.
- Started the API normally from `backend/.env` with no process-level secret override.
- Vendor login 200, admin login 200, vendor and admin `/api/auth/me` 200, missing token 401, invalid token 401, expired token 401.
- Re-ran Phase 2 and Phase 3 automated tests: 24/24 PASS, including vendor and admin role restrictions.
- Ctrl+C did not stop the normally started API. The leftover process was stopped afterwards. Port 8000 was closed.
- Did not start Phase 4.

### 2026-12-27 — Phase 4 document upload and storage

- Confirmed Phase 3 is Completed and committed as `ef97157`. The working tree was clean at Phase 4 start.
- Implemented authenticated four-document intake, magic-byte and size checks, private storage client, signed URLs, idempotency, ownership checks, and `upload_failed` cleanup.
- Phase 2, Phase 3, and Phase 4 automated tests: 37/37 PASS. Phase 4 tests used in-memory storage and live Postgres.
- Live `/api/health` returned `database=ok` and `storage=not_configured`. `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` are unset. Live bucket upload was not run.
- Did not modify `ARCHITECTURE.md` or Phase 1 migrations. Did not start Phase 5.
- Phase 4 marked Blocked pending live private-storage verification.

### 2026-12-27 — Phase 4 live Supabase Storage verification

- Confirmed `SUPABASE_URL` and the storage key load. Secret values were not printed.
- Confirmed API host `vobhdrkxjsuufhzojnlw.supabase.co` matches database host `db.vobhdrkxjsuufhzojnlw.supabase.co`.
- The `vendor-docs` bucket was missing. Created a private bucket with a 5 MB limit and PDF/JPEG/PNG MIME types.
- Seeded `vendor@demo.local` uploaded four dummy documents to live storage. Status became `queued` and a queued job was created.
- Signed URL download succeeded, then failed after 310 seconds. Cross-vendor, unauthenticated, admin, and public-access checks passed.
- Controlled live failure cleaned the current prefix and left previous submissions and objects intact.
- Reviewed leftover mocked-test rows and did not delete them. 132 mocked document rows have no live objects. Live storage has 8 objects and 0 orphans.
- Re-ran Phase 2 and Phase 3 tests: 24/24 PASS.
- Did not modify `ARCHITECTURE.md`. Did not start Phase 5. Did not commit.
- Phase 4 marked Completed.

### 2026-12-28 — Phase 5 OCR and document extraction

- Confirmed Phase 4 is Completed and committed as `1ffe8cd`. The working tree was clean at Phase 5 start.
- Confirmed Tesseract and `eng` are missing, `GROQ_API_KEY` is unset, and `GROQ_MODEL` is `qwen/qwen3.8-27b`. Secret values were not printed.
- Implemented hybrid extraction, fixture mode, evidence persistence, and health Tesseract/`eng` reporting.
- Automated suite: 58 ran, OK, 4 live OCR tests skipped. Phase 2–4 regression passed.
- Live native PDF extraction succeeded on a dummy sample. Fixture evidence persisted in Postgres with mode `fixture`, confidence `0.9`, and status `success`.
- Live Tesseract, live OCR, and live Groq extraction were not demonstrated.
- `/api/health` returned HTTP 503 with `database=ok`, `storage=ok`, `tesseract=error`, and `tesseract_eng=error`.
- Did not use the existing queued vendor submission. Did not modify `ARCHITECTURE.md` or Phase 1 migrations. Did not start Phase 6. Did not commit.
- Phase 5 marked Blocked.

### 2026-12-28 — Phase 5 live Groq verification

- Confirmed `EXTRACTION_MODE=live`, `GROQ_API_KEY` set, and `GROQ_MODEL=qwen/qwen3.8-27b`. Secret values were not printed.
- Confirmed Tesseract `v5.5.6` and `eng` are available. `/api/health` returned HTTP 200 with database, storage, Tesseract, and `eng` ok.
- First live Groq calls reached the API, but Pydantic rejected object-shaped `document_type` and `classification_confidence`. Prompt rules and payload normalization were corrected. HTTP 429 backoff was increased.
- Live `extract_document()` succeeded on synthetic PAN, GST, incorporation, and bank PDFs. Required fields matched the dummy source values. A PAN PDF with the identifier omitted returned `low_confidence` and left PAN null.
- Live PNG OCR triggered Groq vision verification. Vision supported the extracted PAN and legal name.
- Successful live runs were persisted with method, page evidence, field evidence, confidence `0.9`, status `success`, and mode `live`.
- Full regression suite: 63 ran, OK, 0 failed, 0 skipped.
- Did not install the Groq SDK. Did not use the existing queued vendor submission. Did not modify `ARCHITECTURE.md` or Phase 1 migrations. Did not start Phase 6. Did not commit.
- Phase 5 marked Completed.

### 2026-12-28 — Phase 5 pre-commit corrections

- GST certificates now require PAN only when a standalone PAN or PAN label is visible in the source text, or when vision reports PAN as visible. PAN is not inferred from GSTIN. A GST certificate with no visible PAN can still succeed.
- The 540-second document deadline now covers page extraction, Groq interpretation, and vision verification. Remaining time is checked before each expensive operation, and Groq HTTP timeouts cannot exceed the remaining deadline.
- `GROQ_MODEL` is validated during settings loading. The default remains `qwen/qwen3.8-27b`. Any other value is rejected with an explicit configuration error. The API key is not included in that error.
- Full regression suite: 73 ran, OK, 0 failed, 0 skipped. Live Tesseract and `eng` checks remained `ok`.
- Did not start Phase 6. Did not modify `ARCHITECTURE.md` or Phase 1 migrations. Did not commit.

### 2026-12-28 — Phase 6 validation and decision engine

- Confirmed Phase 5 is Completed and committed as `61581b1`. The working tree was clean at Phase 6 start.
- Implemented deterministic format, name, bank, cross-document, duplicate, and decision modules. Groq is not used for approval, rejection, or pending decisions.
- Reused existing `validation_checks`, `extraction_fields`, `extraction_runs`, `submissions`, `vendor_master`, and `audit_events`. No migration was added.
- Full regression suite: 101 ran, OK, 0 failed, 0 skipped. Phase 6 tests: 28/28 PASS, including the four architecture edge-case fixtures.
- Demo queued submission remained `queued`. Apex `vendor_master` was not modified.
- Did not start Phase 7. Did not add validation API endpoints. Did not commit.

### 2026-12-28 — Phase 6 audit corrections

- Missing, failed, or low-confidence bank extraction no longer rejects a name mismatch. Form holder names are not used as bank-proof evidence.
- Decision persistence locks the submission first, re-checks PAN/GSTIN/CIN, normalizes master identifiers, and records `DUPLICATE_CONFIRMED` after a unique-index race.
- In-flight PAN, GSTIN, and CIN comparisons normalize both sides without rewriting stored values.
- Approval now requires field confidence ≥ 0.70 and OCR or vision support.
- `needs_human_review` follows architecture section 8.11. Rejected decisions return no `correction_fields`. Duplicate audit events include `matched_vendor_id`.
- Full regression suite: 126 ran, OK, 0 failed, 0 skipped. Phase 6: 53/53 PASS. Live OCR tests ran. This was not live Groq verification.
- Apex `vendor_master` and the demo queued submission were not modified. Did not start Phase 7. Did not commit.

### 2026-12-29 — Phase 7 background processing and reliability

- Confirmed Phase 6 is Completed and committed as `0be224a`. The working tree was clean at Phase 7 start.
- Implemented `python -m app.worker`, `services/jobs.py`, and `services/pipeline.py`. Jobs are claimed with `FOR UPDATE SKIP LOCKED`. Extraction and validation reuse the existing Phase 5 and Phase 6 services.
- Added authenticated storage download, uploading sweeper execution, stale-lock recovery, bounded retry with exponential backoff, idempotent evidence reuse, `GET /api/health/worker`, and admin reprocess.
- Added additive migration `016_worker_heartbeats.sql` because `processing_jobs` cannot store an idle worker heartbeat across separate API and worker processes.
- Full regression suite: 148 ran, OK, 0 failed, 0 skipped. Phase 7: 22/22 PASS.
- Isolated live worker run used real extraction, live Groq, storage download, and validation. The job succeeded and stored Pending after a bank-name review check. The demo queued submission remained `queued`.
- Did not deploy to Render. Did not start Phase 8. Did not commit.

### 2026-12-29 — Phase 7 stale-worker fencing correction

- Pre-commit audit found that a worker whose lease had expired could still persist extraction, validation, approval, `vendor_master`, and `decision_made`.
- Consequential worker writes now lock the job row and require `status='running'`, matching `locked_by`, and `timeout_at > now()` in the same transaction.
- Extraction, OCR audit, Phase 6 persistence, retry, and job completion are fenced. `LostOwnershipError` is not retried as a processing failure.
- Migration runner now discovers numbered files, records `schema_migrations`, and skipped already-applied 001–016. Migration 016 uses `CREATE TABLE IF NOT EXISTS`.
- Full regression suite: 152 ran, OK, 0 failed, 0 skipped. Phase 7: 26/26 PASS. Live PostgreSQL A/B fencing tests passed.
- Demo queued submission and Apex master data remained unchanged. Did not start Phase 8. Did not commit.

### 2026-12-29 — Phase 8 vendor portal technical foundation

- Confirmed Phase 7 is Completed and committed as `f1400e9`. The working tree was clean at Phase 8 start.
- Inspected live auth and vendor request/response contracts. Login returns `access_token`, `token_type`, `expires_in`, and `user`. Vendor reads return masked identifiers, `correction_fields`, `vendor_message`, and document metadata.
- Installed Node.js LTS 26.15.1 because Node and npm were missing. Created `frontend/` with Vite, React, TypeScript, React Router, and Tailwind CSS.
- Added `/login`, `/vendor/submit`, `/vendor/status`, `/vendor/resubmit`, and `/vendor/history`, plus a reusable API client, JWT `sessionStorage` auth, and protected vendor routes.
- Phase 3 and Phase 7 tests: 42 ran, OK. Frontend production build passed. The browser login page reached `/api/health`, vendor login loaded the live current submission, and history loaded live rows.
- Did not submit or resubmit, did not start the worker, did not process the two legitimate queued submissions, did not change backend APIs, and did not start Phase 9. Did not commit.
- Phase 8 remains In Progress pending Stitch designs and the visual vendor interface.

### 2026-12-29 — Phase 8 vendor portal visual screens

- Saved the VeriCorp design system to `design/DESIGN_SYSTEM.md` and the four reference screens to `design/screens/`.
- Implemented login, document submission, submission status, corrections, and submission history with the VeriCorp light theme, sidebar layout, and live FastAPI data. Sample names and identifiers from the mockups were not copied into the app.
- Status polling, document viewing, history filters, masked identifiers, and correction gating use the existing vendor APIs. Submit and resubmit were not posted. The worker was not started.
- Frontend production build passed. Browser checks covered login, live status, history, corrections, mobile drawer, and unauthenticated redirect.
- Phase 8 remains In Progress because the full submit-to-decision loop and a pending resubmit were not executed. Phase 9 was not started. Did not commit.

### 2026-12-29 — Phase 8 correction and resubmission screen

- Saved `design/screens/correction-resubmission.png` and rebuilt `/vendor/resubmit` to follow that layout.
- The page uses live submission status, `correction_fields`, masked identifiers, and existing document filenames. Mockup names and unmasked identifiers were not copied in.
- Resubmit still requires the full form and all four documents, matching the current API. The footer does not claim that only corrected items are re-queued.
- Frontend production build passed. Browser checks covered the live queued corrections state on desktop and 390px. The current package is queued, so flagged correction cards were not shown with live pending data. Did not resubmit, start the worker, or commit.

### 2026-12-29 — Phase 8 acceptance testing

- Implemented real per-file upload progress with `XMLHttpRequest`. Document metadata and resubmit prefill stayed within the existing vendor API.
- Created dedicated vendor `88888888-8888-4888-8888-888888888888` and processed only allowlisted Phase 8 jobs. The unrestricted worker was not started.
- Test A submission `ad6127f8-f8b6-4192-814c-450014b93e12` reached `approved`. Test B submission `6324d000-69d0-4d77-a778-097742b98071` reached `pending` with live correction fields, then resubmitted as `f43a9221-1e75-4cd4-b1aa-afcf333956c8`, which the worker decided as `rejected`.
- The 13 pre-existing queued jobs, including protected demo submission `7c039864-246a-4e42-b2b4-4c564bd481fa`, remained queued. Three Phase 8 jobs were processed.
- Frontend build passed. Backend suite: 152 ran, OK. The regression suite left 11 additional Phase 4 synthetic queued jobs; they were not cancelled.
- Phase 8 is Completed with documented MVP deviations. Phase 9 was not started. Did not commit.

### 2026-12-29 — Phase 8 closure

- Implemented the approved extraction-read contract and status-page extraction states.
- Added owner-only `form_prefill` for current and owned submission reads. History remains masked and omits prefill. Account numbers stay masked and must be re-entered on resubmit.
- Blocked new submissions and resubmits after `vendor_master` exists. Same-vendor unique conflicts are no longer recorded as PAN `DUPLICATE_CONFIRMED`. Other-vendor duplicate detection remains.
- Isolated failed-upload retry used dedicated vendor `99999999-9999-4999-8999-999999999999`. Version 1 `208f5a0a-88d0-491a-a17e-9db66d87eae2` failed upload; retry created queued version 2 `0db232c6-993e-43c7-a70a-d79642f490e8`. The retry job was not processed.
- Protected submissions remained queued. The unrestricted worker was not started.
- Frontend build passed. Backend suite: 158 ran, OK. Phase 9 was not started. Did not commit.

### 2026-12-29 — Phase 9 admin portal and review operations

- Saved the four Stitch admin screens to `design/admin/` and extended the existing Vite React app with admin routes, layout, dashboard, queue, detail, reveal, audit, vendors, and profile pages.
- Added FastAPI admin dashboard, queue, detail, audit, review, reveal, and vendor-list APIs. Sensitive identifiers stay masked by default. Reveal requires a reason, remasks after 60 seconds, and writes `sensitive_unmasked` without storing the revealed value.
- Review actions require a note. Approve is blocked for architecture section 8.11 non-overridable failures, including confirmed duplicates and unreadable mandatory documents. Near-match approval writes `vendor_master` with `approved_by=admin`.
- Browser verification used live API data. Isolated case `82a906bb-6fad-4b72-8ded-f2d2cc2cd208` was kept pending. Processed case `ad6127f8-f8b6-4192-814c-450014b93e12` was opened read-only. Vendor login could not open `/admin/dashboard`.
- Protected submissions remained queued. The unrestricted worker was not started. Phase 9 tests: 12 ran, OK. Frontend build passed. Full backend suite: 170 ran, OK.
- Phase 9 is Completed. Phase 10 was not started.

### 2026-12-29 — Phase 9 completion review

- Added original and normalized values to the admin extraction table and validation evidence, matching the roadmap evidence-inspection task.
- Opened the happy path and the four architecture edge cases in the admin portal without issuing new decisions on those existing packets.
- Confirmed duplicate, mismatched tax identity, and unreadable-document cases showed approval locked. The bank-name near-match case remained reviewable after a required note.
- Frontend production build passed. Phase 10 was not started.

### 2026-12-29 — Phase 10 security, monitoring and production deployment

- Confirmed Phase 9 is Completed and Phase 10 was explicitly assigned.
- Audited secrets handling, JWT HS256, CORS allowlist, private `vendor-docs` storage, vendor ownership, admin authorization, log redaction, and audit immutability on the development environment.
- Demo mode now refuses to load `backend/.env` and refuses the development database host. CORS wildcard origins are rejected. Logs redact PAN, GSTIN, and CIN. `/api/health` requires storage `ok`.
- Created the backend Dockerfile, Render API/worker blueprint, and Vercel SPA config. Documents remain in Supabase Storage.
- Local checks: health 200 with database/storage/Tesseract/`eng` ok; unknown CORS origin rejected; bucket private; audit update/delete rejected.
- Frontend production build passed. Full backend suite: 181 ran, OK.
- Docker is unavailable. Docker Desktop install failed with exit code 8. No separate Supabase, Render, or Vercel credentials were provided. No Git remote exists. The development database was not treated as production. The unrestricted worker was not started. Queued jobs were not deleted.
- Phase 10 is Blocked, not Completed. Phase 11 was not started. Did not commit.

### 2026-12-30 — Phase 10 security audit remediations

- Replaced wildcard `--forwarded-allow-ips='*'` with a Render/Cloudflare trusted-proxy allowlist so client-IP rate limiting still works and public peers cannot spoof `X-Forwarded-For`.
- Demo database protection now uses configured `DEVELOPMENT_SUPABASE_PROJECT_REF` / `DEVELOPMENT_DATABASE_HOST`, not local development `.env` files.
- Demo `JWT_SECRET` and `AUDIT_HASH_KEY` must be independently generated, high-entropy, different from each other, and different from configured development secret fingerprints.
- Phase 10 security tests: 19/19 PASS. Migration env-loading tests: 7/7 PASS. Full backend suite: 189 ran, OK, 4 skipped. Did not commit.

### 2026-12-30 — Demo seed password placeholders

- Confirmed `backend/app/seed/seed_config.example.json` previously held fixed demo passwords, not placeholders. Those values could authenticate the current development database users.
- Seed is not run automatically on API or worker start. `seed_demo.py` previously loaded the committed example file and hashed those passwords.
- Replaced committed example passwords with empty placeholders. Seed now reads `SEED_VENDOR_PASSWORD`, `SEED_VENDOR2_PASSWORD`, and `SEED_ADMIN_PASSWORD`, or untracked `backend/app/seed/seed_config.json`. Missing or placeholder passwords are refused.
- Auth tests that log in seeded demo users skip unless those passwords are configured. Offline validation and the example-password test passed. Did not modify real environment files. Did not commit.

### 2026-12-30 — Stronger demo seed password validation

- Seed now requires each demo password to be at least 12 characters, rejects common weak and placeholder values, and requires all three passwords to be different.
- Environment variables and untracked `backend/app/seed/seed_config.json` remain the only password sources. Validation errors name the setting and the rule, and do not include password values.
- Added `backend/tests/test_seed_passwords.py` for short, weak, duplicate, and valid passwords. Did not modify real environment files. Did not commit.

### 2026-12-30 — Public reviewer guest vendor sessions

- Added `POST /api/auth/demo-session`. Each call creates a unique vendor and vendor user, then returns a normal vendor-only JWT from the existing authentication helpers. Seeded vendor accounts are not reused. Admin tokens are never issued.
- Guest sessions are IP rate-limited and identified by `guest.{uuid}@demo.guest` emails for later cleanup. Existing vendor ownership, document access, masking, and API authentication were left in place.
- Opening `/` creates or restores a guest session and sends new guests to `/vendor/submit`. `/login` and admin routes stay protected. Guest logout starts a fresh demo session. The vendor portal tells reviewers to upload sample documents only.
- No schema migration was required. Did not deploy. Did not commit.
- Guest session tests: 9/9 PASS. Frontend guest-session tests: 6/6 PASS. Full backend suite: 206 ran, OK, 2 skipped. Frontend production build passed.

### 2026-12-31 — Reviewer vendor and admin portal access

- Kept the existing guest vendor session architecture. `POST /api/auth/demo-session` still creates a unique guest vendor JWT and never issues a seeded admin token.
- Guest reviewer sessions can open the admin portal with the same token. Admin reads and decisions are limited to submissions owned by that guest vendor. Seeded vendors still cannot call admin APIs. Seeded admin login is unchanged.
- Added a vendor/admin portal switch for guest sessions. Review actions reuse the existing approve, pending, and reject APIs. The pending action is labelled Request corrections in the admin review panel.
- Live local verification used the sample documents, the real API, and an allowlisted worker. The sequence submit → pending → request corrections → vendor sees remarks → resubmit → pending → approve → vendor sees approved passed. No mock responses or hardcoded status writes were used for that lifecycle.
- Guest session tests now cover scoped admin access, isolation from other guests and the seeded demo submission, correction remarks, resubmit, and approval. Full backend suite: 221 ran, OK, 2 skipped. Frontend tests: 7/7 PASS.
- Did not deploy. Did not commit. The Harborlane sample identifiers are now approved on the development database and cannot be reused there.

---

## Open decisions

1. `ARCHITECTURE.md` section 14 still describes a three-day calendar. Confirm that day-to-day execution now follows the 12-phase roadmap.
2. Phase 10 prepared a dedicated Render worker service. Co-located mode remains the fallback in `backend/start-colocated.sh` if a second service is not feasible.
3. Phase 9 is Completed. Phase 10 is Blocked pending Docker, a separate Supabase target, and Render/Vercel access. Local reviewer vendor/admin access is implemented, but the production demo is not deployed.
4. Git is initialized. The repository contains the Phase 1–9 commit history after the Phase 9 completion commit. There is no Git remote. Phase 10 changes are uncommitted.
5. Node.js LTS is installed. Docker is still needed before local Phase 10 image builds. Docker Desktop install requires administrator rights and WSL2.
6. Render and Vercel credentials are still required. Missing local credentials do not prove those accounts are absent.
7. Phase 2–5 pins, including `pymupdf==2.3`, `pypdfium2==5.16.1`, `pytesseract==0.3.13`, and `Pillow==13.0.0`, were verified on Python 3.13.3.
