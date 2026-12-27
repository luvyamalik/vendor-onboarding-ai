# Phase 04 — Document Upload and Storage

**Status:** Completed

Application intake, validation, signed URL access, mocked tests, and live private Supabase Storage verification are complete.

Upload and storage application code lives in the central `backend/` directory.

## What was implemented

- Authenticated vendor intake for PAN card, GST certificate, Certificate of Incorporation, and bank proof
- `POST /api/vendor/submissions` and `POST /api/vendor/submissions/{id}/resubmit`
- Required `Idempotency-Key` with replay and conflict handling
- Magic-byte validation for PDF, JPEG, and PNG, plus declared MIME checks
- 5 MB per-file limit and 20 megapixel image cap
- Private Supabase Storage REST integration with `x-upsert: false`
- Architecture storage paths `vendor-docs/{vendor_id}/{submission_id}/{doc_type}.{ext}`
- Document metadata persistence in the existing immutable `documents` table
- `uploading` → `queued` or `upload_failed` status transitions
- Submission-scoped cleanup of partial uploads
- Vendor current, history, and detail reads with masked identifiers
- Vendor and admin signed URL endpoints with a 5-minute TTL
- `/api/health` storage ping
- `fail_stale_uploads()` for the 10-minute uploading timeout. The periodic sweeper remains a Phase 7 worker task.

OCR, Groq, worker processing, and frontend upload screens were not started.

## Backend structure added in this phase

```text
backend/
  app/
    api/vendor.py
    api/admin.py
    schemas/submission.py
    services/files.py
    services/storage.py
    services/submissions.py
    services/idempotency.py
    services/audit.py
  tests/test_upload.py
```

Existing Phase 2 and Phase 3 modules were reused: FastAPI app, config, database connection, JWT auth, and role guards. Phase 1 tables `submissions`, `documents`, `processing_jobs`, `idempotency_keys`, and `audit_events` were reused. No new storage provider was added.

## Upload flow

1. The vendor logs in and sends the form plus four files with `Authorization: Bearer <jwt>` and `Idempotency-Key`.
2. FastAPI validates the vendor role, rate limit, required fields, magic bytes, MIME type, and size.
3. In one transaction the API locks the vendor, rejects an active `uploading`/`queued`/`processing` submission, inserts an immutable submission in `uploading`, and writes `submitted`.
4. Files are uploaded outside that transaction to the private bucket. Object paths are `{vendor_id}/{submission_id}/{doc_type}.{ext}`.
5. If any upload fails, the submission becomes `upload_failed`, only that submission prefix is deleted, and no job is created.
6. After all four files store, the API inserts document rows, sets `queued`, inserts a `processing_jobs` row, writes `files_stored` and `job_queued`, and returns `202`.
7. Jobs remain `queued`. This phase does not extract or decide.

Resubmit is allowed only when the latest owned submission is `pending` or `upload_failed`. It creates a new version and a new storage prefix. Previous documents stay immutable.

## Endpoints

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/api/vendor/submissions` | vendor | Create a submission. Requires `Idempotency-Key`. |
| POST | `/api/vendor/submissions/{id}/resubmit` | vendor | New version from `pending` or `upload_failed`. |
| GET | `/api/vendor/submissions/current` | vendor | Latest owned submission and document metadata. |
| GET | `/api/vendor/submissions` | vendor | Paginated history. |
| GET | `/api/vendor/submissions/{id}` | vendor | One owned submission. |
| GET | `/api/vendor/documents/{id}/url` | vendor | Signed URL after ownership check. |
| GET | `/api/admin/documents/{id}/url` | admin | Signed URL after admin role check. |
| GET | `/api/health` | no | Database ping and storage status. |

Submit success is HTTP `202`:

```json
{
  "submission_id": "<uuid>",
  "status": "queued",
  "version": 1,
  "processing_stage": "queued"
}
```

Vendor reads mask PAN, GSTIN, CIN, and account number. They do not return `storage_path` or a public bucket URL.

## File rules

| Rule | Value |
|---|---|
| Slots | `pan_card`, `gst_certificate`, `incorporation_certificate`, `bank_proof` |
| Types | PDF, JPEG, PNG |
| Signature | `%PDF`, JPEG `FF D8 FF`, PNG `89 50 4E 47` |
| Max size | 5 MB per file |
| Image pixels | 20 megapixels after decode |
| PDF `page_count` stored | Capped at 3 |
| Storage path | `vendor-docs/{vendor_id}/{submission_id}/{doc_type}.{ext}` |
| Signed URL TTL | 5 minutes |

Filenames are reduced to a basename and a safe character set. Storage paths are generated from UUIDs and document type. Client filenames are never used as object keys.

## Configuration

The app loads `backend/.env` without overriding a process environment variable.

Required for live storage:

| Variable | Purpose |
|---|---|
| `SUPABASE_URL` | Project API URL, for example `https://YOUR_PROJECT.supabase.co` |
| `SUPABASE_SERVICE_ROLE_KEY` | Backend-only service role key. Never expose it to the frontend. |
| `SUPABASE_STORAGE_BUCKET` | Private bucket name. Default `vendor-docs`. |
| `SUBMIT_RATE_LIMIT` | Submit/resubmit limit. Default `10/hour`. |
| `SIGNED_URL_RATE_LIMIT` | Signed URL limit. Default `60/hour`. |
| `AUDIT_HASH_KEY` | Optional HMAC key for audit identifier hashes. |

Placeholders only belong in `.env.example`. Do not commit real keys.

If `SUPABASE_URL` or `SUPABASE_SERVICE_ROLE_KEY` is missing, `/api/health` reports `storage: not_configured`. Upload then fails closed because the live storage client cannot be created.

Local live verification used project host `vobhdrkxjsuufhzojnlw.supabase.co`, matching the Phase 1 database host. The `vendor-docs` bucket was missing at the first live check and was created as a private bucket with a 5 MB limit and PDF/JPEG/PNG MIME types.

## Storage setup

1. Open the same Supabase project used for the Phase 1 database.
2. Create a Storage bucket named `vendor-docs`.
3. Leave **Public bucket** off. Do not add a public read policy.
4. Copy the project URL into local untracked `backend/.env` as `SUPABASE_URL`.
5. Copy the service role key into `SUPABASE_SERVICE_ROLE_KEY`. Keep it backend-only.
6. Set `SUPABASE_STORAGE_BUCKET=vendor-docs`.
7. Restart the API.
8. Confirm `GET /api/health` returns `storage: ok`. The ping also checks that the bucket is not public.

The backend uses the Storage REST API with the service role key. It does not create public object URLs. Clients receive only short-lived signed URLs after authorization.

## How to run

```text
python -m pip install -r backend/requirements.txt
$env:PYTHONPATH = "backend"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## Tests

```text
$env:PYTHONPATH = "backend"
python -m unittest backend.tests.test_foundation backend.tests.test_auth backend.tests.test_upload -v
```

Automated Phase 4 tests use isolated database rows and in-memory storage. They do not prove live Supabase Storage.

Live verification used seeded vendor accounts and dummy PDF/JPEG/PNG files against the private `vendor-docs` bucket.

See `TEST_RESULTS.md` for executed results. Separated mocked, live Postgres, and live Storage results are recorded there.

## Security decisions and limitations

- Only authenticated vendors can upload. Admin users cannot submit.
- Vendors can resubmit or read only their own submissions and documents.
- Admin signed URLs require the admin role.
- The storage bucket must remain private. Public URLs are not issued.
- File type is decided from content signatures, not from the extension alone.
- Document contents, PAN, GSTIN, CIN, and full account numbers are not logged. Vendor responses mask those identifiers.
- Failed uploads delete only the current submission prefix. Previous versions stay intact.
- Existing documents are immutable. A new version is required instead of overwriting files.
- Live private-bucket upload, signed URL download, five-minute expiry, public-access denial, and failure cleanup were verified.
- Automated mocked tests leave Phase 4 users, submissions, documents, and audit rows in the database. Documents and audit events cannot be deleted. Those leftover document rows have no live storage objects.
- `vendor@demo.local` currently has a queued live submission from verification. `vendor2@demo.local` currently shows `upload_failed` after the controlled failure test.
- The 10-minute uploading sweeper function exists. Periodic execution belongs to the Phase 7 worker.
- Queued jobs are not processed in this phase.
- SlowAPI submit and signed-URL limits are in-process.

## Out of scope

- OCR and document extraction
- Groq interpretation
- Worker processing of queued jobs
- Vendor and admin portals
- Phase 5 work

Phase 4 is Completed. Do not start Phase 5 until it is explicitly assigned.
