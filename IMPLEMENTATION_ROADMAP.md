# Vendor Onboarding AI — Implementation Roadmap

This roadmap organises implementation into 12 sequential phases. `ARCHITECTURE.md` remains the source of truth for system design. This file is the source of truth for **implementation order, phase boundaries, and completion gates**.

Do not start a later phase until the current phase is Completed and the user explicitly assigns the next phase.

## How to use this roadmap

- Work on only one assigned phase at a time.
- Follow the execution protocol in `CURSOR_RULES.md`.
- Update `IMPLEMENTATION_STATUS.md` after every implementation session.
- Prefer architecture-defined modules, tables, endpoints, and checks. Do not introduce Redis, Celery, Kubernetes, or other extra infrastructure.
- Architecture items marked **Mandatory for MVP** are required for phase completion unless a later phase is the natural owner.
- Architecture items marked **Recommended if time permits** may be deferred and recorded in `IMPLEMENTATION_STATUS.md`.
- Architecture items marked **Future production enhancement** stay out of Phases 1–11 unless the user explicitly expands scope.
- Keep application code in the central `backend/` and `frontend/` directories. Phase folders hold phase-specific documentation, deliverables and tests only.

## Current repository baseline

Inspected on 2026-12-27:

| Path | State |
|---|---|
| `ARCHITECTURE.md` | Present. Intended system design. |
| `problem statement.md` | Present. Original problem brief. |
| Application code | Absent. No `backend/`, `frontend/`, migrations, tests, or deploy files. |
| Dependencies | Not installed. Architecture says do not install until implementation starts. |

Nothing in the current codebase is implemented. All 12 phases start as **Not Started**.

## Sequencing notes

The 12-phase order is fixed. Two architecture details need a phase-local interpretation rather than a redesign:

1. **Worker vs extraction/validation.** Architecture runtime order is upload → enqueue job → worker extracts → validates → decides. This roadmap implements extraction in Phase 5 and validation in Phase 6 as callable modules, then wires them into the Postgres worker in Phase 7. Until Phase 7, those modules may be invoked by tests, not by FastAPI `BackgroundTasks`.
2. **Health checks.** Architecture `/api/health` includes DB, Tesseract, and storage. Phase 2 implements the health endpoint and DB ping. Tesseract reporting is completed in Phase 5. Storage ping is completed in Phase 4. Worker heartbeat `/api/health/worker` is completed in Phase 7.

`ARCHITECTURE.md` section 14 still describes a three-day calendar. That calendar is historical planning context. Day-to-day execution follows this 12-phase roadmap unless the user decides otherwise.

## Phase dependency overview

```text
Phase 0  Codebase audit
   ↓
Phase 1  Database
   ↓
Phase 2  Backend foundation
   ↓
Phase 3  Auth
   ↓
Phase 4  Upload and storage
   ↓
Phase 5  OCR and extraction
   ↓
Phase 6  Validation and decision engine
   ↓
Phase 7  Worker and reliability
   ↓
Phase 8  Vendor portal
   ↓
Phase 9  Admin portal
   ↓
Phase 10 Security and deployment
   ↓
Phase 11 End-to-end release
```

---

## Phase 0 — Codebase Audit and Technical Baseline

**Status target:** first executable phase after this documentation task.

### Objective

Establish a verified baseline of the repository, architecture alignment, environment readiness, and missing work before any feature implementation.

### Dependencies

- None. This is the first implementation phase.
- Requires `ARCHITECTURE.md`, `problem statement.md`, this roadmap, `IMPLEMENTATION_STATUS.md`, and `CURSOR_RULES.md`.

### Tasks

1. Re-inspect the full repository, including hidden files.
2. Compare architecture modules, tables, endpoints, and deploy targets with actual files.
3. Classify each architecture component as implemented, partial, missing, or broken.
4. Record reusable assets. Current expectation: documentation only.
5. Record technical debt and gaps. Current expectation: entire application is missing.
6. Check local toolchain without installing project dependencies unless the user later asks: Python, Node, Tesseract, Git.
7. Identify required external accounts: Supabase, Groq, Render, Vercel.
8. Define the baseline test command and folder layout from architecture section 5.1, without creating application code unless Phase 0 is explicitly assigned and a stub baseline is required.
9. Write a Phase 0 audit note into `IMPLEMENTATION_STATUS.md`.

### Deliverables

- Updated `IMPLEMENTATION_STATUS.md` with audit findings.
- A component inventory: implemented / partial / missing / broken.
- Environment readiness notes: local tools and missing secrets.
- Confirmed starting point for Phase 1.

### Testing requirements

- No feature tests yet.
- Record whether the repo can be listed, whether Git exists, and whether required local tools are present.
- Do not claim tests passed if they were not run.

### Acceptance criteria

- Every architecture major component is classified.
- Existing files are listed accurately.
- No application feature work has started.
- Blockers such as missing Supabase/Groq credentials are documented, not guessed.

### Definition of Done

Phase 0 is done when the audit is written, the inventory matches the repository, and the user can see exactly what Phase 1 must create.

### Conditions before starting Phase 1

- Phase 0 is Completed.
- User explicitly assigns Phase 1.
- Decision recorded if the three-day architecture calendar and this 12-phase roadmap should remain dual documents.

---

## Phase 1 — Database and Data Architecture

### Objective

Create the Supabase Postgres schema, ordered migrations, constraints, and seed foundation required by architecture section 4.

### Dependencies

- Phase 0 Completed.
- Supabase project or local Postgres available. If credentials are missing, document the blocker and do not fake a schema apply.

### Tasks

1. Create `backend/migrations/` using the architecture foreign-key order `001`–`015`.
2. Create tables: `users`, `vendors`, `submissions`, `vendor_master`, `documents`, `processing_jobs`, `extraction_runs`, `extraction_pages`, `extraction_fields`, `validation_checks`, `audit_events`, `idempotency_keys`.
3. Separate `vendors` lifecycle rows from `vendor_master` approved identity.
4. Enforce unique `(vendor_id, version)` on submissions.
5. Enforce unique approved PAN, GSTIN, and CIN. Index `bank_account_number` without making it unique.
6. Add one-active-job unique index on `processing_jobs`.
7. Add evidence uniqueness: `(document_id, attempt)`, `(extraction_run_id, page_number)`, `(extraction_run_id, field_name)`, `(submission_id, attempt, check_code)`.
8. Add `audit_events.dedupe_key` and the append-only trigger.
9. Add indexes from architecture section 4.16.
10. Create seed SQL or seed script for demo users and Apex `vendor_master`, without building the API yet.
11. Document required env vars: `DATABASE_URL`, and later Supabase keys.

### Deliverables

- Ordered migration files.
- Applied schema in the target database, or a documented apply procedure if credentials are pending.
- Seed data for demo accounts and the Apex master vendor.
- Constraint tests or SQL verification notes.

### Testing requirements

- Migrations apply cleanly in order on an empty database.
- Duplicate `(vendor_id, version)` is rejected.
- Duplicate approved PAN/GSTIN/CIN is rejected.
- Duplicate approved bank account numbers are allowed.
- `UPDATE`/`DELETE` on `audit_events` fails.
- Two active jobs for one submission are rejected.

### Acceptance criteria

- Schema matches architecture section 4, including later corrections: no unique bank-account constraint; audit privacy columns exist; job table exists.
- Immutable snapshot tables exist even if APIs are not built yet.
- No application endpoints are required in this phase.

### Definition of Done

Phase 1 is done when migrations, constraints, and seed data exist and the listed database tests have been executed with recorded results.

### Conditions before starting Phase 2

- Phase 1 Completed.
- Database is reachable or the missing credential is an explicit user-owned blocker.
- User explicitly assigns Phase 2.

---

## Phase 2 — Backend Foundation and API

### Objective

Create the FastAPI skeleton, configuration, structured errors, logging, health checks, and OpenAPI surface without implementing auth, upload, OCR, or decisions yet.

### Dependencies

- Phase 1 Completed.
- Python 3.11+ available.

### Tasks

1. Create `backend/app/` using the architecture layout, limited to foundation modules: `main.py`, `config.py`, `db.py`, `api/health.py`, `schemas/errors.py`.
2. Load environment from `.env.example` / `.env.development.example`. Do not commit secrets.
3. Connect to Postgres.
4. Implement structured error responses `{ "error": { "code", "message", "details" } }`.
5. Implement request logging that redacts secrets and full account numbers.
6. Implement `GET /api/health` with DB ping. Return Tesseract and storage as `not_checked` or equivalent until later phases.
7. Enable OpenAPI docs.
8. Add CORS allowlist from config, even if the frontend does not exist yet.
9. Add `backend/requirements.txt` with foundation packages only if later-phase packages are not yet needed. Do not add unused AI/OCR packages until Phases 5+.

### Deliverables

- Runnable FastAPI app.
- Config module and env examples.
- Health endpoint.
- Structured errors and logging.
- Foundation tests.

### Testing requirements

- App starts.
- `/api/health` returns DB status.
- Unknown route returns structured error.
- Secrets are not printed in logs.

### Acceptance criteria

- Backend folder structure exists and matches architecture names where those modules are in scope.
- No mock “always healthy” response if DB is down.
- Auth, upload, OCR, and portals remain unimplemented.

### Definition of Done

Phase 2 is done when the API boots locally, health reflects real DB connectivity, and foundation tests have recorded results.

### Conditions before starting Phase 3

- Phase 2 Completed.
- User explicitly assigns Phase 3.

---

## Phase 3 — Authentication and Authorization

### Objective

Implement vendor and admin login, JWT session handling, role checks, and protected-route foundations.

### Dependencies

- Phase 2 Completed.
- Phase 1 `users` table and seed accounts available.

### Tasks

1. Implement bcrypt password verification against `users.password_hash`.
2. Implement `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`.
3. Issue HS256 JWT with `sub`, `role`, `vendor_id`, `exp`, `jti`, 60-minute expiry.
4. Revalidate role from the database in `/api/auth/me`.
5. Implement login throttling: 5 failed attempts lock for 15 minutes.
6. Add SlowAPI or equivalent in-process rate limit on login.
7. Add FastAPI dependencies for authenticated user, vendor role, and admin role.
8. Document MVP `sessionStorage` usage and XSS implication. Do not implement cookie auth unless the user expands scope.
9. Keep vendor/admin business routes unimplemented except for auth guards that later phases will reuse.

### Deliverables

- Auth endpoints.
- Role guards.
- Seeded login for `vendor@demo.local`, `vendor2@demo.local`, `admin@demo.local`.
- Auth tests.

### Testing requirements

- Valid login returns JWT and role.
- Invalid login fails and increments throttle counters.
- Locked account cannot log in.
- Vendor token cannot satisfy admin guard.
- Expired or missing token is rejected.
- `/api/auth/me` returns DB role, not only token claims.

### Acceptance criteria

- Architecture auth endpoints work against real seeded users.
- No hardcoded success path that skips password checks.
- Refresh tokens and cookie auth remain deferred unless already required by a user decision.

### Definition of Done

Phase 3 is done when seeded users can log in, role guards work, throttle tests pass, and results are recorded.

### Conditions before starting Phase 4

- Phase 3 Completed.
- User explicitly assigns Phase 4.

---

## Phase 4 — Document Upload and Storage

### Objective

Implement submission intake, file validation, private Supabase Storage, signed URL access, idempotency, and `upload_failed` cleanup.

### Dependencies

- Phase 3 Completed.
- Supabase Storage bucket `vendor-docs` available, private.
- `processing_jobs` table exists from Phase 1.

### Tasks

1. Implement `POST /api/vendor/submissions` and `POST /api/vendor/submissions/{id}/resubmit` for intake only.
2. Require `Idempotency-Key`. Same key + same payload replays; same key + different payload returns `409`.
3. Validate magic bytes for PDF, JPEG, and PNG. Enforce 5 MB limit.
4. Create submission in `uploading`, store files under `vendor-docs/{vendor_id}/{submission_id}/{doc_type}.{ext}`.
5. On any file failure, set `upload_failed`, delete only that submission prefix, write `upload_failed`, enqueue nothing.
6. After all four files store, insert document rows, set `queued`, insert a `processing_jobs` row, write audit events.
7. Do **not** run OCR or decisions in this phase. Jobs may sit `queued`.
8. Implement vendor document signed URL with ownership checks.
9. Implement vendor current/history/detail read APIs needed to confirm intake state.
10. Add 10-minute uploading sweeper hook or document that the sweeper is completed with the worker in Phase 7 if the worker process does not yet exist. Prefer implementing the DB status transition in Phase 4 and the periodic sweeper in Phase 7 if no worker loop exists.

### Deliverables

- Upload APIs.
- Storage integration.
- Idempotency table usage.
- Cleanup behaviour.
- Signed URL access with ownership checks.

### Testing requirements

- Valid four-file submit stores objects and creates a queued job.
- Bad signature or oversize file is rejected.
- Partial upload becomes `upload_failed` and leaves previous submission files intact.
- Vendor A cannot fetch vendor B signed URL.
- Idempotent replay does not create a second submission.

### Acceptance criteria

- Files live in Supabase Storage, not local disk.
- Status transitions: `uploading` → `queued` or `upload_failed`.
- No extraction results are fabricated.

### Definition of Done

Phase 4 is done when a seeded vendor can submit files to private storage, failures clean up only the current submission, and tests are recorded.

### Conditions before starting Phase 5

- Phase 4 Completed.
- User explicitly assigns Phase 5.
- Tesseract install can be a Phase 5 start task, but missing Tesseract must be recorded if still absent.

---

## Phase 5 — OCR and Document Extraction

### Objective

Implement hybrid extraction: PyMuPDF native PDF text, `pypdfium2` rendering, Tesseract OCR, Groq interpretation and vision verification, Pydantic validation, and stored evidence.

### Dependencies

- Phase 4 Completed.
- Tesseract binary with `eng` installed locally.
- `GROQ_API_KEY` available for live extraction. Fixture mode may be used for offline tests, but live extraction must be demonstrated before claiming Phase 5 complete.

### Tasks

1. Implement `pdf_text.py`, `pdf_render.py`, `ocr.py`, `image_prep.py`, `extraction.py`, `schemas/extraction.py`.
2. Process up to 3 PDF pages.
3. Route digital PDF pages to PyMuPDF; scanned pages and images to Tesseract.
4. Apply OCR retries, rotation retry, 20s page timeout, and 540s document timeout.
5. Send combined text to Groq; use vision verification when architecture section 7.6 requires it.
6. Compute combined confidence. Do not trust Groq confidence alone.
7. Persist `extraction_runs`, `extraction_pages`, and `extraction_fields`.
8. Fail closed on unreadable documents.
9. Extend `/api/health` with Tesseract status.
10. Support `EXTRACTION_MODE=live|fixture` for tests and demo fallback, without using fixtures as proof of live readiness.
11. Keep extraction invocable from tests. Do not require the Phase 7 worker to finish Phase 5, but do not use FastAPI `BackgroundTasks` as the production processor.

### Deliverables

- Extraction modules.
- Evidence persistence.
- Local Tesseract verification.
- Extraction tests and a starter regression fixture set.

### Testing requirements

- Digital PDF uses native text.
- Scanned PDF and JPG/PNG use Tesseract.
- Multi-page sample can find an identifier on page 2.
- Low-resolution and rotated samples are covered.
- Missing Tesseract fails closed.
- Pydantic rejects malformed Groq JSON.
- Combined confidence cannot be Groq-only.

### Acceptance criteria

- Evidence rows store method, page references, OCR quality, and field evidence.
- Unreadable extraction cannot be treated as success.
- Live Groq extraction works on at least one clear sample document.

### Definition of Done

Phase 5 is done when the hybrid pipeline stores real evidence for PDF and image samples and the required extraction tests have recorded results.

### Conditions before starting Phase 6

- Phase 5 Completed.
- User explicitly assigns Phase 6.

---

## Phase 6 — Validation and Decision Engine

### Objective

Implement deterministic validation, cross-checks, duplicate detection, bank matching, and Approved/Pending/Rejected rules independent of Groq.

### Dependencies

- Phase 5 Completed, so extraction evidence shape is stable.
- Validation unit tests may use fixture extraction JSON.

### Tasks

1. Implement `validation/formats.py`, `names.py`, `banking.py`, `cross_checks.py`, `duplicates.py`, `decision.py`, `engine.py`.
2. Implement PAN, GSTIN checksum, CIN, IFSC, phone, and account-format checks. Document that IFSC/account format is not bank verification.
3. Implement name normalization and match bands.
4. Require confident evidence before rejection.
5. Treat uncertain OCR mismatches as `needs_review` / Pending.
6. Handle masked bank accounts with last-four compare; never auto-approve masked-only proof.
7. Detect PAN/GSTIN/CIN duplicates against `vendor_master` as Rejected.
8. Treat shared bank accounts as `DUPLICATE_BANK_ACCOUNT_REVIEW` / Pending.
9. Produce `correction_fields` and template explanations from check results.
10. Keep Groq out of the decision function. Optional explanation rewrite can wait if needed, but template explanations are mandatory.

### Deliverables

- Pure Python validation engine.
- Decision function.
- Unit tests for formats, names, banking, duplicates, and decision priority.

### Testing requirements

- Known valid/invalid GSTIN checksums.
- Embedded PAN mismatch.
- `Pvt Ltd` vs `Private Limited` accepted variation.
- Genuine legal-name mismatch.
- Masked account last-four match/mismatch.
- Duplicate PAN against Apex master.
- Shared account review, not unique-constraint reject.
- Any extraction failure cannot Approve.
- Rejected beats Pending beats Approved.

### Acceptance criteria

- Engine outputs architecture check codes and statuses.
- Four edge-case fixture packets produce the architecture outcomes when fed extraction fixtures.
- Decisions do not call Groq.

### Definition of Done

Phase 6 is done when the deterministic engine and its unit tests pass and results are recorded.

### Conditions before starting Phase 7

- Phase 6 Completed.
- User explicitly assigns Phase 7.

---

## Phase 7 — Background Processing and Reliability

### Objective

Implement the Postgres-backed worker, retries, idempotency, timeouts, recovery, and transactional decision/audit writes.

### Dependencies

- Phases 4, 5, and 6 Completed.
- Queued jobs from Phase 4 can be used as worker input.

### Tasks

1. Implement `app/worker.py` and `services/jobs.py` and `services/pipeline.py`.
2. Claim jobs with `FOR UPDATE SKIP LOCKED`.
3. Enforce one active job per submission.
4. Run extraction, validation, decision, explanation, and audit writes.
5. Apply `DOCUMENT_TIMEOUT_SECONDS=540` and `JOB_TIMEOUT_SECONDS=2400`.
6. Recover stale `running` jobs.
7. Make evidence writes idempotent using unique keys.
8. Commit decision, optional `vendor_master` insert, and `decision_made` in one transaction.
9. Use audit `dedupe_key` and masked payloads.
10. Implement uploading sweeper for stale `uploading` rows.
11. Implement `GET /api/health/worker`.
12. Implement admin reprocess API if it is backend-only; UI can wait for Phase 9. Prefer adding the API here so reliability can be tested.
13. Do not use FastAPI `BackgroundTasks` as the processor.

### Deliverables

- Worker process.
- Pipeline orchestration.
- Recovery and idempotency behaviour.
- Worker health.
- Reliability tests.

### Testing requirements

- Queued submission is processed to a terminal decision.
- Two workers cannot claim the same job.
- Crash after partial extraction resumes without duplicate evidence.
- Crash after decision commit does not write a second decision.
- Job timeout marks submission `failed`.
- Reprocess creates a new attempt and preserves prior evidence.
- Audit update/delete still fails.

### Acceptance criteria

- End-to-end backend loop works without the React portals: submit → queue → worker → decision stored.
- Uncertain extraction cannot Approve.
- Duplicate PAN cannot create a second `vendor_master` row.

### Definition of Done

Phase 7 is done when the worker processes real queued submissions reliably and the listed recovery tests have recorded results.

### Conditions before starting Phase 8

- Phase 7 Completed.
- User explicitly assigns Phase 8.

---

## Phase 8 — Vendor Portal

### Objective

Build the React vendor experience for login, submit, upload progress, status, correction feedback, history, and resubmission.

### Dependencies

- Phase 7 Completed, so status polling can observe real worker progress.
- Phase 3 auth APIs available.

### Tasks

1. Create `frontend/` with Vite, React, TypeScript, and React Router.
2. Implement `/login`, `/vendor/submit`, `/vendor/status`, `/vendor/resubmit`, `/vendor/history`.
3. Store JWT in `sessionStorage` for the MVP and document the XSS implication in the UI or README notes if a README is created later. Do not create extra docs in this phase unless needed for run instructions.
4. Show per-file upload progress.
5. Poll while status is `uploading`, `queued`, or `processing`.
6. Show processing stage, document-level extraction results, and exact `correction_fields`.
7. Mask account numbers to last four digits.
8. Allow resubmit from `pending` or `upload_failed`.
9. Keep admin pages out of this phase except for shared auth shell if needed.

### Deliverables

- Vendor portal.
- Frontend env `VITE_API_BASE_URL`.
- Manual or automated UI verification notes.

### Testing requirements

- Vendor login and role redirect.
- Submit happy-path packet and observe processing to a decision.
- Pending case shows correction fields and can resubmit.
- Vendor cannot open admin routes.
- Account number is masked by default.

### Acceptance criteria

- A vendor can complete submit → status → resubmit against the real API and worker.
- No placeholder status values.

### Definition of Done

Phase 8 is done when the vendor loop works in the browser against the local backend and verification results are recorded.

### Completion record — 2026-12-29

Evidence: `phases/Phase_08_Vendor_Portal/ACCEPTANCE_REPORT.md`.

**Passed and evidenced**

- Vendor login, protected routes, live submit, status polling, and decision display.
- Real per-file upload progress and the 5 MB limit.
- Pending correction fields and resubmit from `pending`.
- Allowlisted worker processing of the designated Phase 8 jobs.
- Masking and vendor authorization checks.
- No placeholder status values.

**Failed**

- None of the executed mandatory loop checks failed.

**Closure — 2026-12-29**

- Vendor document reads now return safe extraction status and masked extracted fields.
- Owning-vendor current and detail reads return `form_prefill`. History stays masked.
- Approved vendors cannot submit or resubmit.
- Isolated failed-upload retry created a new submission version against real storage.

Phase 8 is Completed. Phase 9 is Completed.

### Conditions before starting Phase 9

- Phase 8 Completed.
- User explicitly assigns Phase 9.

---

## Phase 9 — Admin Portal and Review Operations

### Objective

Build the admin queue, evidence review, overrides, reprocess, vendor master visibility, and audit history.

### Dependencies

- Phase 8 Completed.
- Admin APIs from earlier phases available or completed in this phase if any admin endpoint was deferred.

### Tasks

1. Implement `/admin/queue`, `/admin/submissions/:id`, and `/admin/vendors` if not deferred.
2. Paginate the queue.
3. Show form snapshot, documents, OCR quality, extraction quality, original vs normalized values, and check results.
4. Mask sensitive fields by default; reveal writes `sensitive_unmasked` without storing the revealed value in audit payload.
5. Implement review actions with required note.
6. Enforce overridable vs non-overridable checks from architecture section 8.11.
7. On approved override, write `vendor_master`, set `decision_source=admin`, and audit the action.
8. Show audit timeline.
9. Support reprocess for `failed` or stuck jobs.

### Deliverables

- Admin portal.
- Review and reprocess flows.
- Evidence inspection UI.

### Testing requirements

- Admin can open a processed case and see evidence.
- Confirmed PAN duplicate cannot be approved.
- Unreadable mandatory document cannot be approved.
- Near-match name can be approved with a note.
- Vendor token cannot access admin APIs or pages.
- Audit timeline shows masked identifiers only.

### Acceptance criteria

- Admin can review the four edge cases and the happy path.
- Override rules match architecture section 8.11.

### Definition of Done

Phase 9 is done when admin review operations work against real cases and tests/verification results are recorded.

### Completion record — 2026-12-29

Evidence: `phases/Phase_09_Admin_Portal_and_Review_Operations/ACCEPTANCE_REPORT.md`.

**Passed and evidenced**

- Admin login, role-based routing, live dashboard KPIs, queue search/filter/pagination, and processed-case evidence.
- Admin review of the happy path and the four architecture edge cases, including original versus normalized values.
- Masked identifiers by default, required reviewer notes, and architecture section 8.11 approve blockers.
- Near-match approval, confirmed-duplicate block, unreadable-document block, keep-pending, and reject in isolated tests.
- Vendor token cannot access admin APIs or pages.
- Audit timeline and audit history show masked identifiers only.

**Failed**

- None of the executed Phase 9 acceptance checks failed.

**Residual**

- The live browser reveal of full account number and PAN was not clicked. The masked reveal page and backend reveal tests were verified.

Phase 9 is Completed. Phase 10 has not been started.

### Conditions before starting Phase 10

- Phase 9 Completed.
- User explicitly assigns Phase 10.

---

## Phase 10 — Security, Monitoring and Production Deployment

### Objective

Harden configuration and deploy the API, worker, frontend, database, and storage to the architecture targets.

### Dependencies

- Phase 9 Completed.
- Render, Vercel, Supabase, and Groq credentials available.

### Tasks

1. Review secrets, CORS, storage privacy, ownership checks, log redaction, and audit immutability.
2. Separate development and demo env configuration.
3. Create backend Docker image with Tesseract and English language data.
4. Deploy API to Render Docker. Deploy worker as a separate service if feasible; otherwise co-locate worker in the API container and record that choice.
5. Deploy frontend to Vercel.
6. Configure Supabase production/demo project, private bucket, and migrations.
7. Confirm files are never served from Render local disk.
8. Add basic monitoring: health endpoints, structured error logs. Full APM is recommended, not mandatory.
9. Run deployment smoke tests from architecture section 12.5.

### Deliverables

- Dockerfile and deploy configuration.
- Live frontend and API URLs.
- Smoke-test record.
- Security checklist results.

### Testing requirements

- `/api/health` reports DB, storage, and Tesseract `ok`.
- Worker heartbeat is fresh.
- Login works on deployed frontend.
- Digital PDF and image/scanned packet both process.
- Vendor isolation holds on deployed signed URLs.
- CORS allows only configured origins.

### Acceptance criteria

- Deployed system uses the same architecture stack.
- No secret is present in frontend bundles.
- Smoke tests are executed, not assumed.

### Definition of Done

Phase 10 is done when the deployed environment passes smoke tests and remaining production gaps are documented.

### Conditions before starting Phase 11

- Phase 10 Completed.
- User explicitly assigns Phase 11.

---

## Phase 11 — End-to-End Testing and Production Release

### Objective

Prove the full vendor-to-admin workflow, regression set, edge cases, recovery, security, and release readiness.

### Dependencies

- Phase 10 Completed.
- Demo documents and regression dataset available.

### Tasks

1. Execute the architecture demo script.
2. Run the 20-document mandatory regression set; 30 documents if available.
3. Report PAN, GSTIN, CIN, and IFSC exact-match accuracy separately, each with a ≥ 90% clear-document gate.
4. Test the four edge cases.
5. Test pending resubmission and audit history across versions.
6. Test interrupted jobs, reprocess, upload failure cleanup, and vendor isolation.
7. Test login throttle and ownership checks.
8. Run production smoke tests again on the release candidate.
9. Write a release checklist and known residual issues.

### Deliverables

- End-to-end test report in `IMPLEMENTATION_STATUS.md`.
- Per-identifier accuracy numbers.
- Edge-case results.
- Release checklist.
- Documented residual risks.

### Testing requirements

- All mandatory architecture test layers that apply to the finished system.
- No phase is marked complete on unexecuted tests.

### Acceptance criteria

- Architecture definition of done in section 15.4 is met on the deployed app.
- Four edge cases match architecture section 13.
- Clear-document extraction meets each identifier gate, or failures are fixed/fixtured and disclosed.

### Definition of Done

Phase 11 is done when release evidence is recorded, residual issues are listed, and the user accepts the release state.

### Conditions after Phase 11

- Stop. Do not start extra production enhancements unless the user assigns them.

---

## Cross-phase testing rule

Every phase must execute the tests it owns and record actual results in `IMPLEMENTATION_STATUS.md`. Later phases must re-run earlier critical tests if they change shared contracts.

## Out of scope unless the user expands it

- Other countries or entity types
- Live GST/MCA/bank verification
- Email/SMS, ERP, payments
- Cookie auth, MFA, Redis, Celery
- Pages beyond the configured cap
