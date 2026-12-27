# Vendor Onboarding — Technical Architecture

This document is the implementation blueprint for the three-day Vendor Onboarding prototype. It revises the previous architecture without changing the agreed MVP: India-only private limited companies, four documents, vendor and admin portals, a deterministic Python validation engine, hybrid document extraction, Groq-assisted interpretation and explanations, immutable resubmissions, and an append-only audit trail.

The design goal is a reliable end-to-end loop:

**vendor submits → system extracts → system validates → system decides → vendor sees status and message → vendor resubmits if pending → admin inspects evidence and history**

Priority labels used throughout:

| Label | Meaning |
|---|---|
| **Mandatory for MVP** | Must work for the three-day demo |
| **Recommended if time permits** | Improves reliability or polish; cut only after mandatory items work |
| **Future production enhancement** | Out of the three-day build |

---

## 0. Revision summary

This revision keeps React, FastAPI, Supabase, Render, Vercel, and Groq. It does not add Redis, Celery, Kubernetes, or a separate OCR SaaS. The main changes are a stronger extraction pipeline, safer persistence, a database-backed worker, and tighter review evidence.

### 0.1 Document extraction and OCR

**What changed.** Tesseract is mandatory. PyMuPDF extracts native PDF text. Tesseract reads scanned PDFs and images. `pypdfium2` renders PDF pages for OCR and vision. Processing covers multiple relevant pages, not only page 1. Groq interprets OCR/native text and uses vision as additional verification. OCR output, method, page references, and field evidence are stored. Model confidence alone is never enough.

**Why.** Page-1-only extraction misses identifiers on later pages. Vision-only extraction is hard to audit. Model confidence can be high on a wrong value.

**How.** Per document: extract or OCR each relevant page, store page evidence, send combined text to Groq, run vision verification when required, then score fields from OCR evidence + format checks + Groq agreement.

**Responsible modules.** `services/pdf_text.py`, `services/pdf_render.py`, `services/ocr.py`, `services/extraction.py`, `schemas/extraction.py`.

**Testing.** Regression dataset, identifier accuracy tests, OCR failure, multi-page, low-resolution, and rotated-document cases.

**Priority.** Mandatory for MVP, with a page cap of 3.

### 0.2 Database improvements

**What changed.** Approved master data is separate from submitted snapshots. Submission versions are unique per vendor. Approved identities are unique in the database. Approval is transactional. `audit_events` is immutable at database level. Migrations have a defined foreign-key order. Incomplete uploads cannot remain stuck in `processing`.

**Why.** Mixing submitted and approved data makes duplicates and audit history unreliable. Application-only uniqueness fails under concurrent submits.

**How.** Add `vendor_master`, unique `(vendor_id, version)`, unique indexes on approved PAN, GSTIN, and CIN, `SELECT … FOR UPDATE` during approval, audit triggers, and an `uploading` status with a sweeper. Matching bank accounts are a review signal, not a unique master key.

**Responsible modules.** `backend/migrations/*.sql`, `services/vendors.py`, `services/pipeline.py`.

**Testing.** Concurrent duplicate submissions, approval races, audit update/delete rejection, abandoned upload recovery.

**Priority.** Mandatory for MVP.

### 0.3 Background processing

**What changed.** FastAPI `BackgroundTasks` is no longer the processing mechanism. A Postgres `processing_jobs` table and a worker process own extraction and decisioning.

**Why.** In-process background tasks die with the API process and can double-run a submission.

**How.** Intake enqueues a job. The worker claims jobs with `FOR UPDATE SKIP LOCKED`, enforces one active job per submission, retries with backoff, times out, and recovers stale locks.

**Responsible modules.** `app/worker.py`, `services/jobs.py`, `services/pipeline.py`.

**Testing.** Interrupted jobs, lock recovery, reprocessing, duplicate claim prevention.

**Priority.** Mandatory for MVP. A separate Render worker service is recommended; a co-located worker in the API container is acceptable for the demo.

### 0.4 Validation engine

**What changed.** Name matching distinguishes minor spelling variation from a different legal entity. Rejection requires confident evidence. Uncertain OCR mismatches go to manual review. Masked bank accounts are supported. IFSC and account-format checks are documented as format checks, not bank verification.

**Why.** OCR noise can look like fraud. Masked cheques are common. Format validity is not proof that an account exists.

**How.** Normalize, then classify match bands. Reject only when both sources are confident. Compare last-four digits when an account is masked. Keep Groq out of the decision function.

**Responsible modules.** `validation/names.py`, `validation/banking.py`, `validation/decision.py`, `validation/engine.py`.

**Testing.** Suffix variants, spelling variants, genuine mismatches, masked accounts, low-confidence OCR mismatches.

**Priority.** Mandatory for MVP.

### 0.5 Backend, frontend, security, deployment, testing, roadmap

The remaining revisions add idempotent submit/resubmit, paginated admin queues, visible processing stages, rate limits, structured errors, transaction boundaries, safer reprocessing, richer evidence UI, masking, file-signature checks, login throttling, environment separation, worker deploy, smoke tests, a 20–30 document regression set, and a roadmap ordered as foundation → OCR/extraction → product integration → deployment reliability.

Existing features and the four edge cases remain in scope.

---

## 1. Overall system architecture

### 1.1 System context

```text
┌─────────────────────┐         ┌─────────────────────┐
│   Vendor Portal     │         │    Admin Portal     │
│   React + Vite      │         │    React + Vite     │
└──────────┬──────────┘         └──────────┬──────────┘
           │  HTTPS / JSON + multipart     │
           └──────────────┬────────────────┘
                          ▼
                 ┌─────────────────┐
                 │  FastAPI API    │
                 │  Auth, intake,  │
                 │  enqueue, audit │
                 └────────┬────────┘
                          │
          ┌───────────────┼────────────────┐
          ▼               ▼                ▼
 ┌────────────────┐ ┌─────────────┐ ┌─────────────────┐
 │ Supabase       │ │ Supabase    │ │ processing_jobs │
 │ Postgres       │ │ Storage     │ │ queued work     │
 └────────────────┘ └─────────────┘ └────────┬────────┘
                                             ▼
                                    ┌─────────────────┐
                                    │ Worker process  │
                                    │ OCR + Groq +    │
                                    │ validation      │
                                    └────────┬────────┘
                     ┌───────────────────────┼────────────────┐
                     ▼                       ▼                ▼
            ┌────────────────┐     ┌─────────────────┐ ┌──────────────┐
            │ PyMuPDF        │     │ Tesseract       │ │ Groq         │
            │ native PDF text│     │ OCR             │ │ interpret +  │
            │ pypdfium2      │     │ scans + images  │ │ vision check │
            │ page render    │     └─────────────────┘ └──────────────┘
            └────────────────┘
                                             ▼
                                    ┌─────────────────┐
                                    │ Validation      │
                                    │ Engine (Python) │
                                    └─────────────────┘
```

The React app never talks to Groq, Tesseract, or the Supabase service role. The browser talks only to FastAPI. FastAPI authenticates, stores files in Supabase Storage, and enqueues jobs. The worker performs OCR, Groq calls, validation, and decision writes. Original files never live on Render’s ephemeral disk as the system of record.

### 1.2 Component responsibilities

| Component | Responsibility |
|---|---|
| Vendor portal | Login, submit, upload progress, processing status, document-level results, correction fields, resubmit |
| Admin portal | Paginated queue, evidence inspection, original vs normalized values, OCR vs extraction quality, audit history |
| FastAPI | Auth, authorization, intake, idempotency, enqueue, review APIs, signed URLs |
| Worker | Claim jobs, extract, validate, decide, write explanations and audit events |
| PyMuPDF | Native text extraction from digital PDFs, page by page |
| pypdfium2 | Render PDF pages to images for Tesseract and Groq vision |
| Tesseract / pytesseract | OCR scanned PDF pages and JPG/PNG documents |
| Groq | Interpret extracted text into JSON; visually verify classification and identifiers when required; phrase explanations |
| Pydantic | Validate API bodies and Groq JSON |
| Validation engine | Deterministic checks and final status |
| Supabase Postgres | Users, vendor master, submissions, jobs, evidence, audit |
| Supabase Storage | Original uploaded files in a private bucket |

### 1.3 Request and processing flow

1. Vendor logs in and submits the form plus four files, with an `Idempotency-Key`.
2. FastAPI validates auth, rate limit, file signatures, and size. In one transaction it creates a vendor if needed, creates an immutable submission in `uploading`, and writes `submitted`.
3. FastAPI uploads each file to Supabase Storage. If any upload fails, the submission becomes `upload_failed`, partial files for that submission id only are deleted, and no job is created.
4. After all four files are stored, FastAPI sets the submission to `queued`, inserts a `processing_jobs` row, writes `files_stored` and `job_queued`, and returns `202`.
5. The worker claims the job, sets submission status to `processing`, and runs extraction page by page.
6. For each PDF page, PyMuPDF attempts native text. If text is insufficient, `pypdfium2` renders the page and Tesseract OCRs it. JPG/PNG files go directly to Tesseract.
7. Combined page text is sent to Groq for structured interpretation. Groq vision verifies document type and identifiers when required.
8. The worker stores page evidence, field evidence, OCR quality, and extraction quality, then runs the deterministic validation engine.
9. The decision service applies **Rejected > Pending > Approved**. Uncertain extraction cannot produce Approved. Rejection requires confident evidence.
10. The worker writes the decision, vendor message, and `decision_made` audit event in one transaction, then marks the job `succeeded`.
11. The vendor portal polls processing stage, document results, and correction fields.
12. If pending, the vendor resubmits with a new idempotency key. A new immutable version is created.
13. Admin inspects evidence and may reprocess or review. Reprocess enqueues a new job attempt and never deletes prior evidence.

### 1.4 Status model

**Submission status**

| Status | Meaning |
|---|---|
| `uploading` | Submission row exists; files are still being stored |
| `upload_failed` | One or more files failed to store; vendor may retry with a new attempt |
| `queued` | Files stored; job waiting for the worker |
| `processing` | Worker is extracting and validating |
| `approved` | All required checks passed, or admin confirmed a reviewable approval |
| `pending` | Correctable issue, uncertain extraction, or human review needed |
| `rejected` | Hard identity failure with confident evidence, or confirmed duplicate |
| `failed` | Job exhausted retries or timed out; admin can reprocess |

**Vendor current status** mirrors the latest submission status.

**Job status**

| Status | Meaning |
|---|---|
| `queued` | Ready to claim |
| `running` | Claimed by a worker |
| `succeeded` | Pipeline finished and decision stored |
| `failed` | Attempts exhausted |
| `cancelled` | Superseded by a newer reprocess job |

**Check status**

| Status | Meaning |
|---|---|
| `pass` | Check succeeded |
| `fail` | Check failed |
| `needs_review` | Result is uncertain; human or vendor action required |
| `skipped` | Check could not run because a prerequisite failed |

**Processing stage**, stored on the job and shown in the UI:

`queued` → `extracting` → `interpreting` → `validating` → `deciding` → `completed`

---

## 2. Technology stack and justification

| Layer | Choice | Why |
|---|---|---|
| Frontend | React 18 + Vite + TypeScript + React Router | Fast to build, clear routing for two portals |
| UI | Plain CSS or a small utility set | Three-day reliability over visual complexity |
| Backend | Python 3.11+ and FastAPI | Validation engine, OpenAPI, simple worker companion |
| Worker | Python process polling Postgres | Durable jobs without Redis or Celery |
| Validation | Pydantic + pure Python modules | Deterministic, testable, independent of AI |
| Database | Supabase Postgres | Managed Postgres, constraints, transactions |
| File storage | Supabase Storage, private bucket | Persistent originals; not Render local disk |
| Auth | FastAPI JWT + bcrypt, seeded users | Enough for the prototype |
| Native PDF text | PyMuPDF (`pymupdf`) | Reliable digital-PDF text extraction |
| PDF rendering | `pypdfium2` | Page images for OCR and vision without Poppler |
| OCR | Tesseract OCR + `pytesseract` + Pillow | Mandatory for scans and images |
| AI | Groq `qwen/qwen3.8-27b` | Structured interpretation and visual verification |
| Rate limiting | In-process limiter such as SlowAPI | Enough for a single API instance |
| Hosting | Vercel frontend, Render Docker API, Render worker or co-located worker, Supabase data | Tesseract requires Docker on Render |
| Local dev | Vite `:5173`, FastAPI `:8000`, worker process, Windows Tesseract | Same contracts as demo |

### 2.1 Stack constraints

- Frontend environment may contain only `VITE_API_BASE_URL`.
- Secrets stay on the backend and worker.
- Groq never decides Approved, Pending, or Rejected.
- Tesseract is a system binary. `pip install pytesseract` is not enough.
- Files are stored in Supabase Storage before a job is queued.
- No live MCA, GST, bank-account, or income-tax lookups in the MVP.
- A vendor is never approved from uncertain extraction.
- IFSC and account-number format checks are not bank verification.

### 2.2 Dependencies

**Python packages** (`backend/requirements.txt`):

```text
fastapi
uvicorn[standard]
python-multipart
pydantic
pydantic-settings
PyJWT
bcrypt
psycopg[binary]
supabase
groq
pymupdf
pypdfium2
pytesseract
Pillow
python-dotenv
slowapi
```

**System packages**

| Environment | Required system software |
|---|---|
| Local Windows | Tesseract OCR binary with English language data |
| Render Docker | `tesseract-ocr` and `tesseract-ocr-eng` |
| All | PyMuPDF for text; `pypdfium2` for rendering; no Poppler |

Pin versions at implementation time. Do not install dependencies until implementation starts.

### 2.3 Priority of stack items

| Item | Priority |
|---|---|
| React, FastAPI, Supabase, Groq, PyMuPDF, pypdfium2, Tesseract, worker | Mandatory for MVP |
| SlowAPI rate limiting | Mandatory for MVP |
| Separate Render worker service | Recommended if time permits |
| Redis, Celery, Kubernetes, virus scanning SaaS | Future production enhancement |

---

## 3. MVP product boundaries

### 3.1 In scope

- India-only onboarding of private limited companies.
- Form fields: legal name, CIN, PAN, GSTIN, registered address, contact name, email, phone, bank account holder name, account number, IFSC.
- Documents: PAN card, GST certificate, certificate of incorporation, bank proof.
- Vendor portal: register/submit, upload progress, status, document results, correction fields, resubmit, history.
- Admin portal: paginated queue, evidence inspection, discrepancies, decisions, audit history, review and reprocess.
- Hybrid multi-page extraction with stored OCR evidence.
- Deterministic validation and decisioning.
- Four seeded edge cases.
- Append-only audit trail.
- Deployed demo with sample packets.

### 3.2 Out of scope

- Other countries and other entity types.
- Extra documents such as MSME, ISO, or board resolutions.
- Live government or bank-account verification.
- Email/SMS, payments, ERP sync, e-sign.
- Multi-level approval workflows.
- Custom OCR model training.
- Production-grade KYC, SSO, and vendor self-signup hardening.
- Editing or offboarding an already approved vendor.
- Hindi or other non-English Tesseract language packs, unless a demo document requires them.
- Processing more than 3 PDF pages in the MVP. Pages 4–5 are recommended if time permits. Unbounded page counts are a future enhancement.

### 3.3 Demo accounts

| Email | Role | Purpose |
|---|---|---|
| `vendor@demo.local` | vendor | Happy path and resubmission |
| `vendor2@demo.local` | vendor | Edge-case submissions |
| `admin@demo.local` | admin | Review queue and audit |

Passwords live in seed config, not in the frontend source.

Seed one already approved vendor master, **Apex Industrial Supplies Private Limited**, with known PAN, GSTIN, CIN, and bank account. The duplicate edge case submits against this master record.

---

## 4. Database schema, tables, relationships, and migrations

Use UUID primary keys, `timestamptz` timestamps, and JSONB for snapshots. Submission payloads, files, extraction evidence, and audit rows are immutable.

### 4.1 Entity relationship

```text
users 1───0..1 vendors
vendors 1───0..1 vendor_master
vendors 1───* submissions
submissions 1───* documents
submissions 1───* processing_jobs
submissions 1───* extraction_runs
extraction_runs 1───* extraction_pages
extraction_runs 1───* extraction_fields
submissions 1───* validation_checks
submissions 1───* audit_events
vendors 1───* audit_events
users 1───* idempotency_keys
submissions 0..1─── submissions   (previous_submission_id)
```

### 4.2 `users`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | |
| `email` | text unique | |
| `password_hash` | text | bcrypt |
| `role` | text | `vendor` or `admin` |
| `vendor_id` | uuid nullable | FK to `vendors.id` added after `vendors` exists; set for vendor users |
| `failed_login_count` | int | Default 0 |
| `locked_until` | timestamptz nullable | Login throttle |
| `created_at` | timestamptz | |

### 4.3 `vendors`

Lifecycle record only. It does **not** store the approved legal identity.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | |
| `current_status` | text | Latest submission status |
| `current_submission_id` | uuid FK → `submissions.id` nullable | Added after `submissions` exists |
| `created_at` | timestamptz | |
| `updated_at` | timestamptz | |

### 4.4 `vendor_master`

Approved identity only. Written in the approval transaction. Never updated from a later pending submission.

| Column | Type | Notes |
|---|---|---|
| `vendor_id` | uuid PK FK → `vendors.id` | |
| `legal_name` | text | Approved legal name |
| `pan` | text unique | Uppercase |
| `gstin` | text unique | Uppercase |
| `cin` | text unique | Uppercase |
| `bank_account_number` | text | Full digits only; not unique; masked values cannot be approved into master |
| `ifsc` | text | |
| `registered_address` | text | |
| `source_submission_id` | uuid FK → `submissions.id` | Submission that was approved |
| `approved_at` | timestamptz | |
| `approved_by` | text | `engine` or `admin` |

Database-level duplicate protection:

```sql
CREATE UNIQUE INDEX vendor_master_pan_uidx ON vendor_master (pan);
CREATE UNIQUE INDEX vendor_master_gstin_uidx ON vendor_master (gstin);
CREATE UNIQUE INDEX vendor_master_cin_uidx ON vendor_master (cin);
CREATE INDEX vendor_master_account_idx ON vendor_master (bank_account_number);
```

PAN, GSTIN, and CIN are database-enforced unique identifiers. `bank_account_number` is indexed for lookup only. A matching bank account across different vendors is a review signal, not an automatic unique-constraint failure.

If two approvals race on the same PAN, GSTIN, or CIN, one transaction fails on the unique index and that submission is marked `rejected` with `DUPLICATE_CONFIRMED`.

### 4.5 `submissions`

Immutable submitted snapshot. Submitted details live here, not in `vendor_master`.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | |
| `vendor_id` | uuid FK | |
| `version` | int | Starts at 1 |
| `previous_submission_id` | uuid FK nullable | |
| `status` | text | See status model |
| `processing_stage` | text | UI progress |
| `form_payload` | jsonb | Immutable form snapshot |
| `submitted_legal_name` | text | Copied from form for queue search |
| `submitted_pan` | text | |
| `submitted_gstin` | text | |
| `submitted_cin` | text | |
| `submitted_account_number` | text | Full number as entered on the form |
| `decision` | text nullable | |
| `decision_source` | text | `engine` or `admin` |
| `needs_human_review` | boolean | |
| `explanation` | text | |
| `vendor_message` | text | |
| `correction_fields` | jsonb | Exact fields/documents to fix |
| `submitted_by` | uuid FK → `users.id` | |
| `submitted_at` | timestamptz | |
| `decided_at` | timestamptz nullable | |
| `processing_error` | text nullable | |
| `current_attempt` | int | Starts at 1; increments on reprocess |

Constraints:

```sql
UNIQUE (vendor_id, version)
```

`form_payload` shape is unchanged from the previous architecture and remains the canonical submitted snapshot.

### 4.6 `documents`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | |
| `submission_id` | uuid FK | |
| `doc_type` | text | `pan_card`, `gst_certificate`, `incorporation_certificate`, `bank_proof` |
| `storage_path` | text | Private bucket path |
| `original_filename` | text | |
| `mime_type` | text | Declared type after signature check |
| `detected_signature` | text | `pdf`, `jpeg`, or `png` |
| `file_size_bytes` | int | Max 5 MB |
| `page_count` | int | 1 for images; PDF page count capped at processing limit |
| `sha256` | text | Integrity and idempotent retry aid |
| `uploaded_at` | timestamptz | |

Unique: one document per `doc_type` per submission.

Storage path:

```text
vendor-docs/{vendor_id}/{submission_id}/{doc_type}.{ext}
```

### 4.7 `processing_jobs`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | |
| `submission_id` | uuid FK | |
| `attempt` | int | |
| `status` | text | `queued`, `running`, `succeeded`, `failed`, `cancelled` |
| `stage` | text | Processing stage |
| `idempotency_key` | text | Unique per submission attempt |
| `locked_by` | text nullable | Worker id |
| `locked_at` | timestamptz nullable | |
| `attempts` | int | Claim/run count |
| `max_attempts` | int | Default 3 |
| `available_at` | timestamptz | Retry backoff |
| `timeout_at` | timestamptz nullable | Set from `JOB_TIMEOUT_SECONDS` when claimed |
| `last_error` | text nullable | |
| `created_at` | timestamptz | |
| `updated_at` | timestamptz | |

Partial unique index: only one `queued` or `running` job per submission.

```sql
CREATE UNIQUE INDEX processing_jobs_one_active_uidx
  ON processing_jobs (submission_id)
  WHERE status IN ('queued', 'running');
```

### 4.8 `extraction_runs`

One row per document per processing attempt.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | |
| `submission_id` | uuid FK | |
| `document_id` | uuid FK | |
| `attempt` | int | |
| `extraction_method` | text | `native_pdf`, `tesseract`, `hybrid`, `failed` |
| `ocr_mean_confidence` | numeric nullable | 0 to 1; null if no OCR page was used |
| `text_char_count` | int | |
| `pages_processed` | int | |
| `used_vision_verification` | boolean | |
| `detected_doc_type` | text | |
| `doc_type_confidence` | numeric | Groq classification score, advisory only |
| `overall_confidence` | numeric | Combined score, not Groq-only |
| `raw_text` | text | Combined page text |
| `groq_response` | jsonb | Full model JSON |
| `status` | text | `success`, `low_confidence`, `failed` |
| `error_message` | text nullable | |
| `model_name` | text | |
| `created_at` | timestamptz | |

Unique `(document_id, attempt)`. Retries reuse this row key and must not insert a second run for the same document and attempt.

### 4.9 `extraction_pages`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | |
| `extraction_run_id` | uuid FK | |
| `page_number` | int | 1-based |
| `extraction_method` | text | `native_pdf` or `tesseract` |
| `raw_text` | text | |
| `ocr_mean_confidence` | numeric nullable | |
| `rotation_applied` | int | 0, 90, 180, or 270 |
| `render_dpi` | int nullable | |
| `char_count` | int | |
| `status` | text | `success`, `low_confidence`, `failed` |

Unique `(extraction_run_id, page_number)`.

### 4.10 `extraction_fields`

Field-level evidence used by validation and the admin UI.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | |
| `extraction_run_id` | uuid FK | |
| `field_name` | text | e.g. `gstin` |
| `raw_value` | text nullable | As extracted |
| `normalized_value` | text nullable | |
| `page_number` | int nullable | Page where evidence was found |
| `evidence_snippet` | text nullable | Nearby OCR/native text |
| `ocr_supported` | boolean | Identifier or value found in stored text |
| `vision_supported` | boolean nullable | Null if vision was not used |
| `format_valid` | boolean nullable | |
| `groq_confidence` | numeric nullable | Advisory |
| `combined_confidence` | numeric | Used by gates |
| `source` | text | `ocr_text`, `native_text`, `vision`, `combined` |

Unique `(extraction_run_id, field_name)`.

### 4.11 `validation_checks`

Same purpose as before, plus evidence columns:

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | |
| `submission_id` | uuid FK | |
| `attempt` | int | |
| `check_code` | text | |
| `category` | text | `mandatory`, `format`, `document`, `extraction`, `cross_check`, `duplicate` |
| `status` | text | |
| `severity` | text | `info`, `pending`, `reject` |
| `field_name` | text nullable | |
| `source_a` | text nullable | |
| `source_b` | text nullable | |
| `value_a` | text nullable | Original left value |
| `value_b` | text nullable | Original right value |
| `normalized_a` | text nullable | |
| `normalized_b` | text nullable | |
| `match_result` | text nullable | `exact`, `minor_variation`, `uncertain`, `mismatch` |
| `message` | text | |
| `created_at` | timestamptz | |

Unique `(submission_id, attempt, check_code)`.

### 4.12 `audit_events`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | |
| `vendor_id` | uuid FK | |
| `submission_id` | uuid FK nullable | |
| `event_type` | text | |
| `actor_type` | text | `vendor`, `system`, `admin`, `worker` |
| `actor_id` | uuid nullable | |
| `payload` | jsonb | Masked identifiers only; no full PAN or account number |
| `dedupe_key` | text unique nullable | e.g. `{submission_id}:{attempt}:decision_made` |
| `created_at` | timestamptz | |

Event types include the previous list plus:

- `upload_failed`
- `job_queued`
- `job_claimed`
- `job_retry`
- `job_recovered`
- `ocr_completed`
- `vision_verified`
- `sensitive_unmasked`

Database-level immutability, **mandatory**:

```sql
CREATE OR REPLACE FUNCTION forbid_audit_mutation()
RETURNS trigger AS $$
BEGIN
  RAISE EXCEPTION 'audit_events is append-only';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER audit_events_no_update
  BEFORE UPDATE OR DELETE ON audit_events
  FOR EACH ROW EXECUTE FUNCTION forbid_audit_mutation();
```

On Postgres versions that require `EXECUTE PROCEDURE`, use that syntax in the migration.

Audit payload rules, **mandatory**:

- Never store a full PAN, GSTIN, CIN, or bank account number in `payload`.
- Store masked values such as `ABCDE****F` or last four digits.
- When duplicate evidence must be retained, store `pan_hash`, `gstin_hash`, `cin_hash`, or `account_hash` as HMAC-SHA256 keyed with `AUDIT_HASH_KEY`.
- `sensitive_unmasked` records that an admin revealed a value; it does not store the revealed value.

### 4.13 `idempotency_keys`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | |
| `user_id` | uuid FK | |
| `key` | text | Client-supplied |
| `route` | text | e.g. `POST /api/vendor/submissions` |
| `request_hash` | text | Hash of form + file hashes |
| `response_code` | int | |
| `response_body` | jsonb | |
| `created_at` | timestamptz | |

Unique `(user_id, route, key)`.

### 4.14 Foreign-key creation order and migrations

**Mandatory.** Apply numbered SQL files in order:

1. `001_extensions.sql` — `pgcrypto`
2. `002_users.sql` — `vendor_id` without FK yet
3. `003_vendors.sql` — without `current_submission_id` FK; then add `users.vendor_id` FK
4. `004_submissions.sql` — FK to `vendors` and `users`
5. `005_vendors_current_submission_fk.sql`
6. `006_vendor_master.sql` — FKs to `vendors` and `submissions`
7. `007_documents.sql`
8. `008_processing_jobs.sql`
9. `009_extraction_runs.sql`
10. `010_extraction_pages.sql`
11. `011_extraction_fields.sql`
12. `012_validation_checks.sql`
13. `013_audit_events.sql` plus immutability trigger
14. `014_idempotency_keys.sql`
15. `015_indexes.sql`

Do not create `vendor_master` before `submissions`. Do not add `vendors.current_submission_id` until `submissions` exists.

Link `users.vendor_id` after both tables exist, in `003` or a later alter.

### 4.15 Concurrent submissions and approval transactions

**Submit transaction, mandatory:**

1. Insert or lock the vendor row.
2. Reject if latest submission is `uploading`, `queued`, or `processing`.
3. Insert submission `version = latest + 1` with unique `(vendor_id, version)`.
4. Commit, then upload files outside the long transaction.

**Complete-upload transaction:**

1. Insert document rows.
2. Set submission `queued`.
3. Insert job.
4. Update vendor current status.
5. Write audit events.

**Decision transaction, mandatory:**

1. `SELECT` submission and vendor `FOR UPDATE`.
2. If this attempt already has a terminal decision, do not write another decision or `decision_made` event.
3. Re-check PAN, GSTIN, and CIN against `vendor_master`.
4. If approving, insert `vendor_master`. Unique indexes on PAN, GSTIN, and CIN are the last line of defence.
5. Set submission status, decision, explanation, and vendor current status.
6. Insert `decision_made` with dedupe key `{submission_id}:{attempt}:decision_made`.
7. Commit.

If a PAN, GSTIN, or CIN unique index fails, roll back the master insert and reject the submission as a duplicate. A matching bank account does not fail this transaction; it remains a review signal.

**Stuck upload protection and cleanup:**

- A submission may remain `uploading` for at most 10 minutes.
- A sweeper in the worker marks older `uploading` rows as `upload_failed`.
- On `upload_failed`, delete only Storage objects under `vendor-docs/{vendor_id}/{submission_id}/`.
- Never delete objects for any other `submission_id`, including previous immutable versions or completed submissions.
- Do not delete the failed submission row, form snapshot, or audit events.
- `upload_failed` does not enqueue extraction.
- The vendor retries through resubmit, which creates a new version and a new storage prefix; the failed snapshot remains.

### 4.16 Other SQL notes

- Store PAN, GSTIN, CIN, and IFSC in uppercase.
- Keep account numbers as text.
- Index `submissions(status, submitted_at)`, `processing_jobs(status, available_at)`, `audit_events(submission_id, created_at)`.

---

## 5. Backend folder structure, worker, and API endpoints

### 5.1 Repository layout

```text
Vendor_onboarding_AI/
  ARCHITECTURE.md
  problem statement.md
  README.md
  backend/
    Dockerfile
    app/
      main.py
      worker.py
      config.py
      db.py
      security.py
      deps.py
      rate_limit.py
      api/
        auth.py
        vendor.py
        admin.py
        health.py
      schemas/
        auth.py
        submission.py
        extraction.py
        review.py
        errors.py
      services/
        storage.py
        jobs.py
        pipeline.py
        extraction.py
        pdf_text.py
        pdf_render.py
        ocr.py
        image_prep.py
        explanations.py
        audit.py
        vendors.py
        idempotency.py
      validation/
        engine.py
        formats.py
        names.py
        banking.py
        cross_checks.py
        duplicates.py
        decision.py
      seed/
        seed_demo.py
    migrations/
    tests/
      fixtures/regression/
      test_formats.py
      test_names.py
      test_banking.py
      test_decision.py
      test_duplicates.py
      test_ocr_routing.py
      test_extraction_schema.py
      test_jobs.py
      test_api_idempotency.py
      test_isolation.py
    requirements.txt
    .env.example
    .env.development.example
    .env.demo.example
  frontend/
    ...
  demo-docs/
    happy-path/
    edge-bank-name/
    edge-duplicate/
    edge-tax-mismatch/
    edge-unreadable/
    incomplete-then-fix/
    regression/
```

### 5.2 Backend modules

| Module | Responsibility |
|---|---|
| `api/*` | HTTP routes, auth, rate limits, structured errors |
| `app/worker.py` | Poll jobs, recover stale locks, run pipeline |
| `services/jobs.py` | Enqueue, claim, retry, timeout, idempotent completion |
| `services/pdf_text.py` | PyMuPDF per-page native text |
| `services/pdf_render.py` | pypdfium2 page rendering and rotation |
| `services/ocr.py` | Tesseract OCR and word confidence |
| `services/extraction.py` | Page routing, Groq interpretation, vision verification, evidence scoring |
| `services/idempotency.py` | Replay protection for submit and resubmit |
| `validation/names.py` | Normalization and match bands |
| `validation/banking.py` | Account/IFSC format and masked-account compare |
| `validation/decision.py` | Deterministic outcome |
| `services/audit.py` | Append-only writes |

### 5.3 API conventions

- Base path: `/api`
- Auth header: `Authorization: Bearer <jwt>`
- Submit/resubmit require `Idempotency-Key`
- Errors:

```json
{
  "error": {
    "code": "UPLOAD_INCOMPLETE",
    "message": "One or more documents failed to store.",
    "details": {}
  }
}
```

- Pagination: `page`, `page_size`, default `page_size=20`, max `50`
- File upload: `multipart/form-data`

### 5.4 Endpoints

#### Health

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/api/health` | No | DB ping, Tesseract availability, storage ping |
| GET | `/api/health/worker` | No | Last worker heartbeat age; demo ops only |

#### Auth

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/api/auth/login` | No | Email + password → JWT; throttled |
| POST | `/api/auth/logout` | Yes | Client discards token; server records audit if useful |
| GET | `/api/auth/me` | Yes | Current user |

JWT: HS256, 60-minute expiry, claims `sub`, `role`, `vendor_id`, `exp`, `jti`. For the MVP, store the token in `sessionStorage`, not `localStorage`. Refresh tokens are **recommended if time permits**. Server-side denylist of `jti` is a **future production enhancement**.

`sessionStorage` XSS implication, **mandatory to document**: any script that can run on the frontend origin can read `sessionStorage` and steal the JWT. The MVP accepts this for a seeded demo, with a 60-minute expiry and no token logging. The preferred production approach is an HttpOnly, Secure, SameSite cookie so JavaScript cannot read the token. Cookie auth is a **future production enhancement**.

Login throttle, **mandatory**: 5 failed attempts lock the account for 15 minutes.

#### Vendor

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/api/vendor/submissions` | vendor | Create submission; idempotent |
| GET | `/api/vendor/submissions/current` | vendor | Latest submission, stage, document results, correction fields |
| GET | `/api/vendor/submissions` | vendor | History, paginated |
| GET | `/api/vendor/submissions/{id}` | vendor | One owned submission |
| POST | `/api/vendor/submissions/{id}/resubmit` | vendor | New version; only if latest is `pending` or `upload_failed`; idempotent |
| GET | `/api/vendor/documents/{id}/url` | vendor | Signed URL after ownership check |

`POST` response `202` includes `submission_id`, `status`, `version`, `processing_stage`.

Repeating the same `Idempotency-Key` with the same payload returns the original response. The same key with a different payload returns `409`.

#### Admin

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/api/admin/submissions` | admin | Paginated queue; filter by status |
| GET | `/api/admin/submissions/{id}` | admin | Full case with masked sensitive fields by default |
| GET | `/api/admin/submissions/{id}/audit` | admin | Paginated audit events |
| POST | `/api/admin/submissions/{id}/review` | admin | Approve, keep pending, or reject, with note |
| POST | `/api/admin/submissions/{id}/reprocess` | admin | Enqueue a new attempt if status is `failed` or stuck |
| POST | `/api/admin/submissions/{id}/reveal` | admin | Reveal masked account number; writes `sensitive_unmasked` |
| GET | `/api/admin/vendors` | admin | Paginated vendor list |
| GET | `/api/admin/documents/{id}/url` | admin | Signed URL after admin role check |

Admin reprocess rules, **mandatory**:

- Allowed only for `failed`, or `queued`/`processing` older than the job timeout.
- Cancels any stale active job, increments `current_attempt`, inserts a new job.
- Does not delete prior extraction or check rows.
- Writes `reprocess_requested`.
- Idempotent if a new attempt is already queued.

Admin override rules are defined in section 8.11. Confirmed PAN, GSTIN, or CIN duplicates and unreadable mandatory documents cannot be overridden.

### 5.5 Transaction boundaries

| Action | Transaction |
|---|---|
| Create submission row | Yes, short |
| Upload files to Storage | No DB transaction; compensate with `upload_failed` and submission-scoped file cleanup |
| Mark queued + insert job | Yes |
| Worker claim | Yes, `FOR UPDATE SKIP LOCKED` |
| Write extraction evidence | Yes, per document; unique keys make retries idempotent |
| Write checks + decision + master insert + `decision_made` | Yes, one decision transaction |
| Admin review | Yes, including master insert on approved override |

### 5.6 Rate limiting

**Mandatory for MVP**, in-process:

| Route | Limit |
|---|---|
| `POST /api/auth/login` | 10 / minute / IP, plus account lockout |
| Vendor submit/resubmit | 10 / hour / user |
| Admin review/reprocess | 30 / hour / user |
| Signed URL | 60 / hour / user |

A shared Redis limiter is a **future production enhancement**.

---

## 6. Frontend pages, components, and routing

### 6.1 Routing

Unchanged paths:

| Path | Role | Page |
|---|---|---|
| `/login` | public | Login |
| `/vendor/submit` | vendor | First submission form |
| `/vendor/status` | vendor | Status, stage, document results, corrections |
| `/vendor/resubmit` | vendor | Correct and resubmit |
| `/vendor/history` | vendor | Prior versions |
| `/admin/queue` | admin | Paginated queue |
| `/admin/submissions/:id` | admin | Case review |
| `/admin/vendors` | admin | Vendor list |

### 6.2 Page behaviour

**Vendor submit**  
Show per-file upload progress. Disable submit until four files are chosen. After `202`, go to status.

**Vendor status**  
Show status badge, processing stage, and per-document extraction status. If pending or `upload_failed`, list exact correction fields and documents and show **Correct and resubmit**. Mask account number to last four digits. Poll every 2 seconds while status is `uploading`, `queued`, or `processing`.

**Vendor resubmit**  
Prefill text fields. Highlight fields listed in `correction_fields`. File inputs are required again.

**Admin queue**  
Paginated. Columns: vendor name, masked PAN, status, stage, version, submitted at, review flag.

**Admin case**  
Evidence panels:

1. Form snapshot, with masked account number and a reveal action  
2. Documents with preview and page count  
3. Per document: OCR quality, extraction quality, page references, raw vs normalized fields  
4. Check results with original values, normalized values, and match result  

Then decision, vendor message, review form, reprocess button, and audit timeline.

### 6.3 Shared components

Keep the previous components and add:

- `UploadProgressList`
- `ProcessingStage`
- `DocumentExtractionCard`
- `CorrectionFieldList`
- `EvidenceCompareTable` with original, normalized, and match result
- `MaskedValue`

### 6.4 Frontend priority

| Feature | Priority |
|---|---|
| Submit, status, resubmit, admin case, audit | Mandatory for MVP |
| Upload progress, stage, document-level results, correction fields | Mandatory for MVP |
| Masking by default | Mandatory for MVP |
| Original vs normalized compare table | Mandatory for MVP |
| Admin vendors page | Recommended if time permits |
| Animated progress polish | Recommended if time permits |

---

## 7. Document extraction and OCR pipeline

### 7.1 Goal

For each uploaded document, produce stored evidence:

- extraction method
- per-page OCR or native text
- page references
- OCR quality, separate from Groq interpretation quality
- field values with evidence snippets
- combined confidence
- overall extraction status

The validation engine consumes structured fields and evidence flags. It does not consume raw model prose, and it does not trust Groq confidence alone.

### 7.2 Accepted files

| Rule | Value |
|---|---|
| Types | PDF, JPEG, PNG |
| Signature check | `%PDF`, JPEG `FF D8 FF`, PNG `89 50 4E 47` |
| Max size | 5 MB per file |
| PDF pages processed | First 3 pages **mandatory**; pages 4–5 recommended if time permits |
| Image pixels | Max 20 megapixels after decode |
| Render DPI | 200, configurable |
| Slots | Exactly four |

A PDF with more pages than the cap is processed up to the cap. If required identifiers are still missing, the document is `low_confidence` and the case is Pending.

### 7.3 Per-document pipeline

```text
upload to Supabase Storage
  → verify signature and resource limits
  → if PDF:
        for each relevant page:
          PyMuPDF native text
          if page text sufficient → method native_pdf
          else pypdfium2 render → optional rotate → Tesseract
        combine page texts with page markers
  → if JPG or PNG:
        Tesseract, with rotation retry if confidence is low
  → store extraction_pages
  → Groq structured interpretation of combined extracted text
  → Groq vision verification when required
  → Pydantic validate JSON
  → score each field from text evidence, format validity, OCR quality, and Groq agreement
  → persist extraction_runs and extraction_fields
  → confidence and evidence gate
```

### 7.4 Native PDF text

PyMuPDF reads each processed page.

A page’s native text is sufficient when:

- non-whitespace character count ≥ 80, and
- the page contains an expected identifier pattern or a document heading, or later pages can still supply the identifier.

If a page is insufficient, that page is rendered with `pypdfium2` and OCRed. A document may therefore be `hybrid`: some pages native, some OCR.

### 7.5 Tesseract OCR

Tesseract is **mandatory**. Use it for scanned PDF pages and every JPG/PNG.

Settings:

- language `eng`
- default `psm 6`; retry `psm 4` if fewer than 40 characters
- `image_to_data` for word confidence
- ignore words with confidence `< 0`
- page OCR confidence = mean of remaining word confidences, scaled to 0–1

If OCR confidence is low, retry rotation at 90, then 180, then 270, stopping at the first acceptable result. Store `rotation_applied`. This is **mandatory** for the rotated-document regression case. Each rotation OCR call uses the 20s per-page timeout and counts toward the per-page attempt cap in section 9.2.

Image preparation: RGB decode, grayscale for Tesseract, long edge at least 1200 px when the source is smaller, colour render reserved for Groq vision.

### 7.6 Groq interpretation and vision verification

Send combined extracted text to Groq for classification and structured JSON.

Use Groq vision as **additional visual verification**, not as the only reader, when any of these are true:

- any processed page used Tesseract
- a required identifier is absent from stored text
- OCR mean confidence `< 0.75`
- text-only classification confidence `< 0.70`
- text-only required fields are missing

Vision verification asks the model to confirm document type and whether each required identifier is visible. Store `vision_supported` on each field.

If text and vision disagree on an identifier, combined confidence is capped at `0.60` and the field is `needs_review`.

### 7.7 Confidence is not model-only

**Mandatory.** Combined field confidence is the minimum of:

- text quality: `0.95` for sufficient native text, otherwise page OCR confidence
- `0.90` if the normalized identifier appears in stored text, else `0.50` unless vision_supported is true
- `0.90` if format/checksum is valid, else `0.40` when a value is present but invalid
- Groq field confidence, treated as advisory and never used alone

A Groq confidence of `0.99` cannot rescue a field that is absent from OCR/native text and unsupported by vision.

### 7.8 Extraction schema

Groq still returns the previous JSON shape. Pydantic validates it. Persistence then writes page and field evidence tables.

Required fields by slot are unchanged:

| Slot | Required fields |
|---|---|
| `pan_card` | legal name, PAN |
| `gst_certificate` | legal name, GSTIN; PAN if visible |
| `incorporation_certificate` | legal name, CIN |
| `bank_proof` | account holder, account number or masked account, IFSC |

### 7.9 Confidence and evidence gates

| Condition | Extraction status | Downstream effect |
|---|---|---|
| Tesseract missing | `failed` | Job fails closed; never Approve |
| All processed pages empty | `failed` | Pending; `DOCUMENT_UNREADABLE` |
| OCR confidence < 0.45 and vision does not recover identifiers | `low_confidence` | Pending; manual review |
| Groq/Pydantic failure after retry | `failed` | Pending; `EXTRACTION_FAILED` |
| Combined overall confidence < 0.55 | `low_confidence` | Pending |
| Type mismatch | `low_confidence` | Pending; `DOCUMENT_TYPE_MISMATCH` |
| Required field missing, unsupported, or combined confidence < 0.70 | `low_confidence` | Pending |
| All required fields present, evidenced, and confident | `success` | Continue to deterministic checks |

### 7.10 Prompt rules

The prompt must tell the model to classify the document, use extracted text as the primary source, use the image only for verification when attached, copy identifiers exactly, return null when unreadable, avoid deriving PAN from GSTIN, and ignore the vendor form. The form is never sent to the extractor.

### 7.11 Demo reliability mode

Keep `EXTRACTION_MODE=live|fixture`. Fixture mode remains a demo fallback. Admin UI must show which mode produced the fields.

### 7.12 OCR failure handling

| Failure | Handling |
|---|---|
| Tesseract binary or `eng` data missing | Health check fails; worker refuses OCR jobs |
| PDF cannot be opened | Document `failed`; Pending |
| Page render fails | Retry once; then page `failed` |
| PDF render | 10s per page; retry once; then page `failed` |
| OCR timeout 20s per page | Counts as one OCR attempt |
| Low-resolution image | Upscale once; if still weak, `low_confidence` |
| Rotated page | Rotation retry within the per-page attempt cap; store angle |
| Per-document timeout | Stop remaining work on that document; mark it `failed`; continue other documents; case cannot Approve |
| Multi-page PDF exceeds cap | Process cap; Pending if identifiers missing |

### 7.13 Tesseract installation

#### Local Windows development

1. Install Tesseract 5.x 64-bit with `winget install --id tesseract-ocr.tesseract -e` or the official Windows installer.
2. Install to `C:\Program Files\Tesseract-OCR`.
3. Confirm `tessdata\eng.traineddata`.
4. Add the install folder to `PATH` and open a new terminal.
5. Verify `tesseract --version` and `tesseract --list-langs` includes `eng`.
6. Set in backend `.env`:

```text
TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
TESSDATA_PREFIX=C:\Program Files\Tesseract-OCR\tessdata
```

7. Apply `TESSERACT_CMD` to `pytesseract.pytesseract.tesseract_cmd` at startup.

#### Render deployment

Render native Python cannot install Tesseract. Deploy API and worker as Docker services from the same image.

The image must install `tesseract-ocr` and `tesseract-ocr-eng`, run `tesseract --list-langs` at build time, install Python requirements including `pymupdf`, `pypdfium2`, and `pytesseract`, and start either Uvicorn or the worker.

---

## 8. Validation engine and decision-making rules

### 8.1 Engine principles

- Pure Python, no network calls
- Same input always produces the same checks
- Groq output is an input fact, not a decision
- Every check has a stable `check_code`
- Checks store original values, normalized values, and match result
- Rejection requires confident evidence
- Uncertain OCR mismatches become `needs_review`
- IFSC and account format checks are not bank verification

### 8.2 Check order

1. Mandatory form fields
2. Mandatory documents present
3. Extraction quality, OCR readability, and document type
4. Format checks: PAN, GSTIN, CIN, IFSC, phone, account number
5. GSTIN checksum
6. PAN consistency, including PAN embedded in GSTIN
7. CIN consistency
8. Legal name cross-checks
9. Bank holder name check
10. Bank account and IFSC consistency, including masked accounts
11. Address consistency, soft check
12. Duplicate detection against `vendor_master` and in-flight submissions

### 8.3 Format rules

**PAN**

- Regex: `^[A-Z]{5}[0-9]{4}[A-Z]$`
- Fourth character must be `C` for a private limited company

**GSTIN**

- 15 characters
- Regex: `^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$`
- First two digits: Indian state code `01`–`38`, plus `97` for other territory if needed
- Characters 3–12 must be a valid PAN
- Checksum: GSTIN check-digit algorithm over the first 14 characters
- Embedded PAN must equal form PAN and PAN-card PAN

**CIN**

- 21 characters
- Regex: `^[LU][0-9]{5}[A-Z]{2}[0-9]{4}[A-Z]{3}[0-9]{6}$`
- Must match form and incorporation certificate after uppercase trim

**IFSC**

- Regex: `^[A-Z]{4}0[A-Z0-9]{6}$`

**Phone**

- 10 digits, optional `+91` prefix stripped before check

**Bank account number**

- Full account numbers: digits only after removing spaces, length 9 to 18
- Masked account numbers: contain `X`, `*`, or `•`, with at least 4 visible trailing digits

Passing IFSC or account-format checks means the values are well-formed. It does **not** mean the bank account exists, is active, or belongs to the vendor.

Invalid format is Pending.

### 8.4 Name normalization and match bands

Normalize before compare:

1. Uppercase
2. Replace `&` with `AND`
3. Remove punctuation
4. Collapse whitespace
5. Map `PRIVATE LIMITED`, `PVT LIMITED`, `PVT LTD`, `PVT. LTD.`, and `PRIVATE LTD` to `PRIVATE LIMITED`

Then compare:

| Band | Rule | Outcome if both sources confident |
|---|---|---|
| Exact | Normalized strings equal | Pass |
| Accepted suffix variation | Equal after suffix map | Pass, `NAME_VARIATION_ACCEPTED` |
| Minor spelling variation | Similarity ≥ 0.92 and token overlap high, not a different distinctive token | `needs_review` if 0.92–0.96; pass only if ≥ 0.96 and same distinctive tokens |
| Uncertain | Similarity ≥ 0.80 and < 0.92, or either source not confident | Pending, manual review |
| Genuine legal-entity mismatch | Similarity < 0.80 and distinctive tokens differ | Reject only with confident evidence; otherwise Pending |

Use `difflib.SequenceMatcher` plus token comparison. Distinctive tokens exclude legal suffixes and stopwords such as `THE` and `AND`.

Example: `Northstar Components Private Limited` vs `Northstar Components Pvt Ltd` is an accepted suffix variation. `Northstar Components` vs `Northstar Logistics` is a genuine mismatch if extraction is confident.

### 8.5 Evidence required before rejection

A reject-severity cross-check may fire only when:

- both source documents have extraction status `success`
- both compared fields have combined confidence ≥ 0.80
- identifier fields are `ocr_supported` or `vision_supported`
- the match band is a genuine mismatch, not uncertain OCR

If names or identifiers disagree but OCR is weak, emit `needs_review` and Pending. This is how the engine avoids rejecting a vendor because Tesseract misread a character.

### 8.6 Masked bank account numbers

If bank proof shows a masked account:

- compare last four digits with the form account number
- if last four match, check status is `needs_review`, severity Pending, code `BANK_ACCOUNT_MASKED_MATCH`
- if last four differ and OCR is confident, Pending with `BANK_ACCOUNT_FORM_VS_PROOF`
- never write a masked number into `vendor_master`
- duplicate detection uses the form’s full account number, not the mask

Auto-approval requires a full, unmasked account number on the bank proof that matches the form.

### 8.7 Cross-check matrix

The previous matrix remains, with these additions:

| Check code | Notes |
|---|---|
| `BANK_ACCOUNT_MASKED_MATCH` | Last-four match on masked proof; Pending review |
| `BANK_FORMAT_ONLY` | Informational pass that format is valid; not verification |
| `IFSC_FORMAT_ONLY` | Informational pass that format is valid; not verification |

Reject-severity identifier mismatches still apply when evidence requirements in 8.5 are met.

### 8.8 Duplicate detection

Compare against `vendor_master` and other vendors’ in-flight submissions, excluding the same `vendor_id`.

| Signal | Result |
|---|---|
| Same PAN, GSTIN, or CIN as a `vendor_master` row | Rejected, `DUPLICATE_CONFIRMED` |
| Same PAN, GSTIN, or CIN as an in-flight submission | Pending, `DUPLICATE_IN_PROGRESS` |
| Same full bank account as another vendor master or in-flight submission | Pending, `DUPLICATE_BANK_ACCOUNT_REVIEW`, `needs_human_review` |
| Normalized legal name similarity ≥ 0.92, no strong-key match | Pending, `DUPLICATE_POSSIBLE` |
| No match | Pass |

A shared bank account is a review signal unless an admin explicitly confirms it is prohibited and rejects the case. PAN, GSTIN, and CIN unique indexes remain the final protection if two approvals race.

### 8.9 Decision priority

1. Any confident reject-severity fail → **Rejected**
2. Else any `needs_review` or pending-severity fail → **Pending**
3. Else every required check passed, including unmasked matching bank account → **Approved**
4. Else **Pending**

Approved also writes `vendor_master` in the same transaction.

### 8.10 Outcome rules

**Approved** requires the previous clean-sweep conditions, plus:

- no extraction run in `low_confidence` or `failed`
- bank proof account number is unmasked and matches the form
- evidence requirements satisfied for every identifier used in matching

**Pending** includes the previous correctable cases, plus uncertain OCR mismatches, masked account last-four matches, shared bank-account review, and manual-review name bands.

**Rejected** is reserved for confident hard identity failures and confirmed PAN, GSTIN, or CIN duplicates.

### 8.11 Human review and admin overrides

`needs_human_review=true` for near-match names, possible name-only duplicates, shared bank accounts, masked account matches, and medium-confidence extraction.

Admin review actions remain `approve`, `pending`, and `reject`, each with a required note.

**Checks an admin may override to approve**

- `NAME_*` near-match or minor spelling `needs_review`
- `NAME_BANK_VS_LEGAL` near-match
- `DUPLICATE_POSSIBLE`
- `DUPLICATE_BANK_ACCOUNT_REVIEW`
- `ADDRESS_FORM_VS_GST` soft mismatch
- medium-confidence extraction that still produced evidenced values and is not unreadable

**Checks an admin cannot override**

- `DUPLICATE_CONFIRMED` on PAN, GSTIN, or CIN
- `DOCUMENT_UNREADABLE`
- `DOCUMENT_TYPE_MISMATCH`
- `EXTRACTION_FAILED`
- missing mandatory fields or documents
- PAN, GSTIN, CIN, or IFSC format or checksum failures
- confident `GSTIN_EMBEDDED_PAN_MATCH`, `PAN_FORM_VS_CARD`, `GSTIN_FORM_VS_CERT`, or `CIN_FORM_VS_CERT` failures
- `BANK_ACCOUNT_MASKED_MATCH` or any masked-only bank proof

Admin may always keep a case pending or reject it with a note, including a shared-bank-account review. Admin may not approve a confirmed duplicate or an unreadable mandatory document.

**Approved override writes, in one transaction**

1. Re-check non-overridable failures and PAN/GSTIN/CIN uniqueness.
2. Insert `vendor_master` from the submission snapshot.
3. Set submission `status=approved`, `decision=approved`, `decision_source=admin`.
4. Update vendor current status.
5. Write `admin_reviewed` and `decision_made` with masked identifiers only.
6. If a PAN, GSTIN, or CIN unique index fails, roll back and leave the case rejected as a duplicate.

### 8.12 Explanation content

Vendor message rules:

- Approved: short confirmation, no action required
- Pending: numbered list of what to fix or upload
- Rejected: reason, conflicting values, and that onboarding cannot continue on this packet
- `upload_failed`: ask the vendor to upload the four documents again

`correction_fields` must list exact items, for example:

```json
[
  { "field": "gst_certificate", "reason": "Document unreadable", "action": "Upload a clear GST certificate" },
  { "field": "pan", "reason": "Form PAN does not match PAN card", "action": "Correct PAN or upload the matching PAN card" }
]
```

---

## 9. AI integration, jobs, and error handling

### 9.1 Where AI is used

| Use | Input | Output |
|---|---|---|
| Text interpretation | Combined page text | Structured JSON |
| Vision verification | Page image + candidate identifiers | Type and visibility confirmation |
| Explanation phrasing | Decision + failed checks | Optional rewrite of template text |

AI is not used for OCR, format validation, checksum, duplicate keys, or final status.

### 9.2 Job worker

**Mandatory.** `python -m app.worker`:

1. Recover jobs `running` with `locked_at` older than `JOB_TIMEOUT_SECONDS`: set back to `queued` if attempts remain, else `failed`.
2. Claim one job with `FOR UPDATE SKIP LOCKED`.
3. Run the pipeline idempotently using the recovery rules in 9.2.2.
4. On retryable error, increment attempts, set `available_at` with backoff, return job to `queued`.
5. On success, mark `succeeded`.
6. Write heartbeat every loop.

Simultaneous processing of the same submission is prevented by the active-job unique index and row locks.

#### 9.2.1 Timeouts

Per-page and per-call limits:

| Limit | Value |
|---|---|
| PDF render | 10s per page, one retry |
| OCR | 20s per attempt |
| OCR attempts per page | Max 5: initial `psm 6`, one `psm 4`/timeout retry, up to 3 rotation retries |
| Groq text interpretation | 30s, one retry |
| Groq vision verification | 45s for up to 3 page images in one request, one retry |
| Groq explanation | 30s, one retry |

Worst-case per scanned PDF page:

- render 10s + one render retry 10s = 20s
- 5 OCR attempts × 20s = 100s
- page worst case = 120s

Worst-case per document, 3 pages:

- 3 × 120s = 360s page work
- Groq text 30s + retry 30s = 60s
- Groq vision 45s + retry 45s = 90s
- persistence buffer 10s
- document worst case = 520s

Set **`DOCUMENT_TIMEOUT_SECONDS=540`**. If a document exceeds this, mark that document `failed` and continue the other documents.

Worst-case job, four documents:

- 4 × 540s = 2160s
- validation and decision 20s
- explanation 30s + retry 30s = 60s
- job buffer 60s
- job worst case = 2300s

Set **`JOB_TIMEOUT_SECONDS=2400`**. This is greater than four document timeouts plus decision and explanation retries. Stale-lock recovery uses the same 2400s job timeout. Demo packets should be short and clear; the worst-case budget exists so retries cannot be killed by a timeout that ignores the retry policy.

#### 9.2.2 Crash recovery and idempotency

| Crash point | Recovery |
|---|---|
| During extraction, before evidence commit | Retry the document. No committed evidence exists yet |
| After some documents are persisted | Skip documents that already have `extraction_runs` for this attempt; process only missing documents |
| During evidence persistence | Unique `(document_id, attempt)`, `(extraction_run_id, page_number)`, and `(extraction_run_id, field_name)` prevent duplicate evidence |
| After checks, before decision | Recompute checks only if this attempt has no decision; unique `(submission_id, attempt, check_code)` prevents duplicate checks |
| After decision commit, before job `succeeded` | If submission already has a decision for this attempt, mark the job `succeeded` and do not write another decision |
| During audit write | `dedupe_key` prevents duplicate `decision_made`, `ocr_completed`, and similar events |

Retries must not create duplicate evidence, conflicting decisions, or duplicate audit events. The final decision, optional `vendor_master` insert, and `decision_made` audit event commit in one transaction.

### 9.3 Groq and pipeline errors

| Failure | Handling |
|---|---|
| Groq timeout | Retry once within the call limits in 9.2.1, then mark that document `failed` |
| HTTP 429 | Retry once after a short backoff, then fail that document |
| Invalid JSON or Pydantic mismatch | Retry once, then fail that document |
| Worker crash | Stale lock recovery and 9.2.2 idempotency |
| Partial document failure | Continue other documents; Pending |
| Document timeout | Mark that document `failed`; continue; never Approve |
| Explanation failure | Template text |
| Whole job timeout | Submission `failed`, admin reprocess |

### 9.4 Fail-closed behaviour

- No extraction → no approval
- OCR failure on a required scan/image → no approval
- Low combined confidence → no approval
- Groq outage → Pending or `failed`, never Approved
- Unique PAN, GSTIN, or CIN master conflict → Rejected duplicate
- Decision exception → `failed`

### 9.5 Logging

Log submission id, job id, document type, page number, extraction method, OCR confidence, combined confidence, latency, and error class. Never log JWTs, passwords, Groq keys, full account numbers, or full OCR dumps.

---

## 10. Vendor resubmission and audit trail

### 10.1 Resubmission model

Unchanged immutable-version model:

```text
Vendor: Northstar Components
  Submission v1  status=pending
  Submission v2  status=approved  previous_submission_id = v1
```

Resubmit from `pending` or `upload_failed`. New version, new files, new job, pipeline from scratch. Unique `(vendor_id, version)` prevents duplicate version numbers under concurrent resubmit. `upload_failed` retries do not reuse the failed file set; the vendor uploads all four documents again.

### 10.2 Audit trail

Minimum pending-then-approved trail now includes `job_queued`, `job_claimed`, `ocr_completed`, and `extraction_completed` for each version. Admin timeline remains the review surface. Audit rows cannot be updated or deleted. Payloads use masked identifiers or keyed hashes, never full PAN or account numbers.

### 10.3 Immutability rules

- Do not update `form_payload` or stored files
- Do not delete extraction evidence
- Reprocess creates a new attempt
- Approval writes `vendor_master` once
- Vendor current status is a pointer

---

## 11. Authentication and security

### 11.1 Authentication and session handling

- bcrypt passwords
- JWT access token, 60 minutes
- MVP client storage: `sessionStorage`
- `/api/auth/me` revalidates role from the database, not only from token claims
- Login throttling and account lockout
- Logout clears client token

`sessionStorage` is readable by any XSS on the frontend origin. That risk is accepted only for the seeded MVP. Production should move the JWT into an HttpOnly, Secure, SameSite cookie. Refresh tokens: recommended if time permits. MFA and cookie auth: future.

### 11.2 Authorization and ownership

- Vendor reads only own submissions and documents
- Signed URL issue checks document → submission → vendor ownership
- Admin role required for queue, review, reprocess, reveal
- Storage bucket private
- Service role backend-only

### 11.3 File security and parsing limits

- Magic-byte signature validation, not only extension or declared MIME
- 5 MB limit
- PDF page-processing cap
- Image megapixel cap
- Per-page OCR timeout, per-document timeout, and overall job timeout
- Generated storage paths
- Signed URLs, 5 minutes

### 11.4 Sensitive data

- Mask account numbers and, in list views, PAN to last four by default
- Admin reveal is audited
- Logs redact identifiers
- Vendor messages may show the vendor’s own submitted values, still masking account numbers to last four

### 11.5 Encryption, retention, and access control

**Mandatory for MVP documentation and basic practice:**

- TLS in transit via Vercel, Render, and Supabase
- Supabase encryption at rest as provided by the platform
- Private bucket and role checks
- Secrets in environment variables

**Recommended if time permits:** documented 30-day demo retention and manual deletion script.

**Future production enhancement:** customer-managed keys, formal retention/deletion SLAs, field-level encryption, virus scanning, MFA, WAF.

### 11.6 Audit immutability

Application code only inserts audit rows. The database trigger rejects update and delete.

---

## 12. Deployment architecture

### 12.1 Target topology

```text
Browser
  → Vercel (React)
      → Render Docker web service (FastAPI)
          → Supabase Postgres
          → Supabase Storage
      → Render Docker worker (same image, worker command)
          → Tesseract + PyMuPDF + pypdfium2
          → Groq API
          → Supabase Postgres / Storage
```

If a second Render service is too costly or slow to set up, the API container may start both Uvicorn and the worker. That co-located mode is **mandatory fallback**. A separate worker service is **recommended if time permits**.

### 12.2 Environments

| Environment | Frontend | API / worker | Config file |
|---|---|---|---|
| Development | `localhost:5173` | local API + local worker | `.env.development` |
| Demo | Vercel URL | Render Docker | `.env.demo` / Render env vars |

Do not reuse development JWT secrets in demo. Reset seed data before the live demo.

### 12.3 Environment variables

Backend/worker:

```text
APP_ENV=development|demo
JWT_SECRET=
DATABASE_URL=
SUPABASE_URL=
SUPABASE_SERVICE_ROLE_KEY=
SUPABASE_STORAGE_BUCKET=vendor-docs
GROQ_API_KEY=
GROQ_MODEL=qwen/qwen3.8-27b
EXTRACTION_MODE=live
TESSERACT_CMD=
TESSDATA_PREFIX=
PDF_PAGE_CAP=3
OCR_PAGE_TIMEOUT_SECONDS=20
DOCUMENT_TIMEOUT_SECONDS=540
JOB_TIMEOUT_SECONDS=2400
AUDIT_HASH_KEY=
CORS_ORIGINS=
WORKER_ID=
```

Frontend:

```text
VITE_API_BASE_URL=
```

### 12.4 File storage rule

Workers download from Supabase Storage to a temporary directory, process, then delete the temp files. Originals remain in the bucket. Render local disk is never the document store.

### 12.5 Deploy checklist and smoke tests

1. Apply migrations in order
2. Seed users and Apex `vendor_master`
3. Build Docker image; confirm `tesseract --list-langs` includes `eng`
4. Deploy API and worker
5. Smoke tests:
   - `GET /api/health` returns DB, storage, and Tesseract `ok`
   - worker heartbeat is fresh
   - login as vendor and admin
   - upload one digital PDF packet and one image/scanned packet
   - submission moves `queued` → `processing` → terminal status
   - admin can open signed URL preview
   - vendor A cannot fetch vendor B document URL
6. Rehearse the four edge cases

### 12.6 Runtime notes

- Wake Render services before the demo
- Keep sample files small
- Fixture extraction remains a stage fallback
- Missing Tesseract is a failed deploy

---

## 13. Four edge-case implementation approaches

Existing edge cases remain. Extraction now uses multi-page evidence, but expected outcomes do not change.

### 13.1 Edge case 1 — Bank-name variation

Form and certificates: `Northstar Components Private Limited`. Bank proof: `Northstar Components Pvt Ltd`.

Normalization maps both to the same legal name. Outcome **Approved** if all other checks pass, including an unmasked matching account number. Explanation records the accepted suffix variation. Admin compare table shows original and normalized values.

### 13.2 Edge case 2 — Duplicate vendor

Seeded `vendor_master` for Apex. New submission uses `Apex Industrial Supplies Pvt. Ltd.` and the same PAN/GSTIN.

Strong-key match on PAN or GSTIN against `vendor_master` → **Rejected**. Unique indexes prevent a second master row if two PAN, GSTIN, or CIN duplicates are approved concurrently. Audit payload includes matched vendor id and a masked PAN or `pan_hash`, never the full PAN.

### 13.3 Edge case 3 — Valid-format but mismatched tax identity

GSTIN format and checksum pass. Embedded PAN does not match form PAN. Outcome **Rejected** only if GST extraction is confident and evidenced. If GST OCR is weak, the case is Pending rather than Rejected. Demo files for this case must be clear enough to reject.

### 13.4 Edge case 4 — Unreadable or wrong document

Blurred GST certificate or PAN card in the GST slot.

OCR and vision fail to produce confident GST fields, or classification mismatches the slot. Outcome **Pending**, GST cross-checks skipped, vendor asked to resubmit. Approval from form values alone must not happen. After a clear resubmission, version 2 may be Approved.

### 13.5 Additional packets

- Happy path with at least one digital PDF and one image
- Incomplete then fix: Pending → resubmit → Approved
- Regression set in `demo-docs/regression/` and `backend/tests/fixtures/regression/`

---

## 14. Three-day development roadmap

### Day 1 — Foundation

**Goal:** schema, auth, storage, jobs, and deterministic rules exist before OCR quality work.

- Repo structure, env examples, ordered migrations, private bucket
- Windows Tesseract install and health check
- Login, JWT, throttle, role guards, ownership checks
- Idempotent intake, signature validation, Storage upload, `uploading`/`queued` states, and submission-scoped upload cleanup
- `processing_jobs` enqueue and worker claim/recover loop, even if pipeline is stubbed
- Vendor master vs submission snapshot; unique PAN/GSTIN/CIN; shared-account review
- Validation, names, banking masks, duplicates, decision tests
- Audit insert, masked payloads, dedupe keys, and immutability trigger
- Seed data

**Day 1 exit:** a submission can be stored, a job can be claimed once, fixtures can drive decisions for all four edge cases, and audit rows cannot be mutated.

### Day 2 — OCR and extraction

**Goal:** real documents become evidenced structured fields.

- PyMuPDF per-page native text
- pypdfium2 rendering
- Tesseract OCR, rotation retry, page evidence
- Per-page, per-document, and job timeouts from section 9.2.1
- Multi-page cap
- Groq text interpretation and vision verification
- Combined confidence, not model-only
- Pydantic validation and fail-closed gates
- Regression fixtures for PAN, GSTIN, CIN, IFSC
- OCR failure, low-resolution, rotated, and multi-page tests

**Day 2 exit:** digital PDF, scanned PDF, and image samples extract identifiers with stored page evidence; unreadable files cannot Approve.

### Day 3 — Product integration and deployment reliability

**Goal:** portals, deploy, smoke tests, rehearsal.

- Vendor progress, stage, document results, correction fields, masking
- Admin paginated queue and evidence compare view
- Resubmit, reprocess, review
- Docker image with Tesseract
- Render API + worker, Vercel frontend
- Separate demo env vars
- Smoke tests and isolation checks
- Edge-case rehearsal twice
- Fixture fallback ready

**Day 3 exit:** the demo script runs on the deployed app.

### Demo script

1. Admin shows seeded Apex master vendor.
2. Happy-path Northstar packet → Approved, evidence, audit.
3. Bank-name variation → Approved, normalized match shown.
4. Apex duplicate → Rejected.
5. Valid GSTIN with wrong embedded PAN → Rejected.
6. Unreadable GST certificate → Pending, correction fields, resubmit, Approved.
7. Admin walks OCR quality, extraction quality, original vs normalized values, and audit timeline.

### Cut order if time slips

Keep: migrations, master/snapshot split, jobs/worker, Tesseract hybrid OCR, decision tests, vendor loop, admin evidence, four edge cases, Docker deploy.

Cut first: explanation rewrite, separate worker service, admin vendors page, pages 4–5, refresh tokens, visual polish, scenario B of edge case 4.

---

## 15. Testing strategy and major technical risks

### 15.1 Test layers

**Unit, mandatory**

- Format, checksum, embedded PAN
- Name bands and suffix variants
- Masked account last-four compare
- Duplicate strong-key vs name-only
- Decision priority and evidence-before-reject
- Native-text sufficiency and OCR routing
- Pydantic extraction schema
- Combined confidence cannot be Groq-only
- Job claim idempotency helpers

**OCR tests, mandatory**

- Digital PDF uses native text
- Scanned PDF uses Tesseract
- JPG/PNG uses Tesseract
- Multi-page PDF reads identifiers not present on page 1
- Low-resolution image
- Rotated image
- OCR binary missing fails closed

**AI tests, mandatory**

- Fixture Groq JSON accepted/rejected by Pydantic
- Vision disagreement caps confidence
- Live Groq smoke test on one sample, skipped in CI if no key

**Integration, mandatory**

- Submit → queue → worker → decision
- Idempotent replay
- Upload failure does not enqueue
- Reprocess creates attempt 2 and keeps attempt 1 evidence
- Interrupted running job is recovered
- Concurrent duplicate approvals: one master row
- Vendor isolation

**End-to-end, mandatory**

- Happy path, pending resubmit, four edge cases
- Deployed smoke tests

### 15.2 Regression dataset

**Mandatory:** 20 documents. **Recommended:** 30.

Include:

- PAN, GST, incorporation, and bank samples
- digital PDFs, scanned PDFs, JPG, PNG
- multi-page PDF with identifier on page 2
- low-resolution and rotated images
- unreadable blur
- wrong document type
- masked cheque
- at least 5 PAN, 5 GSTIN, 5 CIN, and 5 IFSC extraction targets

Report exact-match accuracy independently for each identifier on clear documents:

| Identifier | Metric | Demo gate |
|---|---|---|
| PAN | exact normalized match / labelled PAN count | ≥ 90% |
| GSTIN | exact normalized match / labelled GSTIN count | ≥ 90% |
| CIN | exact normalized match / labelled CIN count | ≥ 90% |
| IFSC | exact normalized match / labelled IFSC count | ≥ 90% |

Do not use a single aggregate score as the only result. A miss on any one identifier is reported separately. Failures on clear documents for any identifier block the demo until fixed or fixtured.

### 15.3 Major technical risks

| Risk | Mitigation |
|---|---|
| Tesseract missing locally or on Render | Day-1 install; Docker image; health check |
| Multi-page OCR too slow | Page cap 3; 540s document timeout; 2400s job timeout; small demo files |
| Identifier on page 2 missed | Multi-page mandatory test |
| Groq-only confidence | Combined evidence scoring |
| OCR mismatch causing false reject | Evidence-before-reject; Pending on uncertainty |
| Concurrent duplicate approval | Transactions + unique PAN/GSTIN/CIN master indexes |
| Stuck `uploading` or `processing` | Sweeper, job timeout, reprocess |
| Background task loss | DB jobs + worker recovery |
| Ephemeral disk | Supabase Storage only |
| Cross-vendor file access | Ownership checks on signed URLs |
| Audit tampering | DB trigger |
| Render cold start | Wake services; smoke health |

### 15.4 Definition of done

On the deployed app:

- Vendor can submit and receive Approved, Pending, or Rejected with reasons and correction fields
- Digital PDFs, scanned PDFs, images, and a multi-page sample all extract with stored evidence
- Uncertain extraction cannot Approve
- Confident tax-identity mismatch and confirmed duplicate Reject
- Pending or `upload_failed` resubmit preserves prior versions
- Admin can inspect OCR quality, extraction quality, original vs normalized values, and audit history
- Jobs survive API restart
- Four edge cases match section 13
- Health reports Tesseract available
- Vendor A cannot access vendor B documents

---

## 16. Consistency check

The following were aligned in this revision:

- Architecture flow, API statuses, and UI polling all include `uploading`, `queued`, and `processing`
- `upload_failed` never enqueues a job; retry uses resubmit and a new version
- Page cap is 3 in extraction, out-of-scope, env vars, and tests; page-1-only language is removed
- `pypdfium2` renders; PyMuPDF extracts native text; Tesseract OCRs
- Decisions remain deterministic; Groq is interpretation and verification only
- Duplicate detection reads `vendor_master`; approval writes `vendor_master`
- Worker, not `BackgroundTasks`, runs the pipeline
- Per-page OCR timeout is 20s; document timeout is 540s; job timeout is 2400s in worker, env, and risks
- `vendor_master` uniqueness applies to PAN, GSTIN, and CIN; shared bank accounts go to review
- Audit payloads mask identifiers and never store full PAN or account numbers
- Decision writes and `decision_made` are transactional and idempotent
- Admin overrides cannot approve confirmed duplicates or unreadable mandatory documents
- `upload_failed` cleanup deletes only that submission’s storage prefix
- Regression accuracy is reported separately for PAN, GSTIN, CIN, and IFSC
- Reprocess increments attempt and preserves evidence
- Masked accounts cannot enter `vendor_master` and cannot auto-approve
- IFSC/account format checks are labelled non-verification
- Render deploy uses Docker because of Tesseract
- Roadmap order is foundation, OCR/extraction, product integration, deployment reliability
- Four edge cases and both portals remain

---

## 17. Blueprint summary

Build a thin React client, a FastAPI intake API, a Postgres-backed worker, Supabase for records and files, and a Python rules engine for every decision. PyMuPDF reads digital PDF text. `pypdfium2` renders pages. Tesseract OCRs scans and images. Groq interprets text and visually verifies when needed. Combined evidence, not model confidence alone, gates extraction. Approved identities live in `vendor_master`; every submission remains an immutable snapshot. Jobs are durable, idempotent, and recoverable. Fail closed when documents cannot be trusted. Use the four edge cases and the regression dataset as acceptance tests.

This remains a three-day MVP, not a production KYC platform.
