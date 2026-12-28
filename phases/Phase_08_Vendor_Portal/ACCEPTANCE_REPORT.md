# Phase 8 Vendor Portal Acceptance Report

**Test date:** 2026-12-29  
**Environment:** Local development. `APP_ENV=development`. API `http://127.0.0.1:8000`. Vendor portal `http://localhost:5173`. Database host `db.vobhdrkxjsuufhzojnlw.supabase.co`, database `postgres`. Extraction mode `live`.  
**Result:** The mandatory browser loop passed against the real API and an allowlisted worker. Phase 8 closure then implemented the approved extraction-read, owner-only prefill, approved-vendor blocking, and failed-upload retry checks.

Sensitive values are omitted. Identifiers below are submission IDs, job IDs, and masked vendor references only.

## Safety and isolation

The shared development database already contained 13 queued jobs before Phase 8 processing:

| Class | Count | Notes |
|---|---|---|
| Protected legitimate queued submissions | 2 | Demo submission `7c039864-246a-4e42-b2b4-4c564bd481fa` and second live vendor submission `fbcd01cf-55e7-496a-99e7-640e433f8c05` |
| Earlier Phase 4 synthetic leftovers | 11 | `@test.local` packets from 2026-12-28 |

An unrestricted worker would have claimed the protected demo job first. The general-purpose worker was not started.

Isolation used the existing worker allowlist: `Worker(submission_ids=[...])`. Before each processing run:

1. A random allowlist claimed nothing.
2. The Phase 8 allowlist matched only the designated test job.
3. The 13 original queued jobs remained `queued`.

The worker CLI still has no allowlist flag. Isolation was achieved by running the existing `Worker` class with an explicit submission allowlist. The original acceptance run made no backend API contract changes. The subsequent Phase 8 closure extended vendor read contracts for extraction results and owner-only resubmission prefill.

Heartbeat was stale before the run because no long-running worker process was active. The last recorded writer was `phase7-health`. `/api/health` reported database, Tesseract, and storage as ok.

## Test vendor

- Vendor ID: `88888888-8888-4888-8888-888888888888`
- Login: `pha***@test.local`
- The active demo vendor and demo submission were not reused.

## Jobs processed

Three Phase 8 jobs were processed. No other queued job was claimed.

| Packet | Submission ID | Job ID | Version | Decision |
|---|---|---|---|---|
| Test A | `ad6127f8-f8b6-4192-814c-450014b93e12` | `9cea5fb6-923c-4d00-9b4e-c4cdc6de0414` | 1 | `approved` |
| Test B pending case | `6324d000-69d0-4d77-a778-097742b98071` | `9301c7b7-710c-444b-b64e-2969d289cb88` | 2 | `pending` |
| Test B resubmit | `f43a9221-1e75-4cd4-b1aa-afcf333956c8` | `5560852b-f2f3-4a02-a64f-c31a74d1d4f2` | 3 | `rejected` |

After those three runs, queued count returned to 13 and both protected submissions remained `queued`.

The later automated regression suite left 11 additional Phase 4 synthetic queued jobs. Those leftovers were not cancelled. The original 13 queued jobs were still `queued` after that suite.

## API endpoints exercised

- `POST /api/auth/login`
- `GET /api/auth/me`
- `POST /api/vendor/submissions`
- `GET /api/vendor/submissions/current`
- `GET /api/vendor/submissions/{id}`
- `POST /api/vendor/submissions/{id}/resubmit`
- `GET /api/admin/documents/{id}/url`
- `GET /api/health`
- `GET /api/health/worker`

## Test A — Submit to decision

**Result: PASS**

1. Logged in as the dedicated Phase 8 vendor.
2. Submitted a complete packet with four PDF documents.
3. Observed real XMLHttpRequest upload progress: submit disabled, `Uploading 0%`, then per-file `Upload complete 100%`.
4. Status page showed submission `ad6127f8-f8b6-4192-814c-450014b93e12`, stage Queued, from the live API.
5. Database persistence: version 1, four documents, one queued job.
6. Allowlisted worker claimed job `9cea5fb6-923c-4d00-9b4e-c4cdc6de0414` and finished in 24063 ms with decision `approved`.
7. `/vendor/status` then showed Approved and the API vendor message `Your vendor onboarding packet was approved. No action is required.`
8. Browser values matched `GET /api/vendor/submissions/current`. Masked PAN, GSTIN, CIN, and account number were displayed. No placeholder status was used.

Evidence: `evidence/test-a-queued.png`, `evidence/test-a-approved.png`

## Test B — Pending correction and resubmit

**Result: PASS**

Test A was approved, so it could not be resubmitted. A second packet from the same dedicated vendor used a distinct identity and an unreadable GST certificate. Processing was not forced in the database.

1. Version 2 submission `6324d000-69d0-4d77-a778-097742b98071` was queued, then processed by the allowlisted worker.
2. Backend decision: `pending`, with five real `correction_fields`.
3. Status page displayed Pending, the vendor correction message, and the five correction items. The corrections nav badge showed 5.
4. Resubmit page prefilled legal name from `submitted_legal_name`. Masked identifiers were not reconstructed. Unavailable fields were labelled as unavailable from the current API.
5. Full correction values and four replacement documents, including a readable GST certificate, were submitted.
6. Resubmit was accepted from `pending` and created version 3 submission `f43a9221-1e75-4cd4-b1aa-afcf333956c8` with `previous_submission_id` pointing at version 2.
7. Allowlisted worker processed job `5560852b-f2f3-4a02-a64f-c31a74d1d4f2`.
8. Final API and browser status: `rejected`. Message: `Onboarding cannot continue on this packet. Confirmed duplicate PAN against an approved vendor.`

The rejected v3 decision is the live pipeline result. Version 1 had already inserted this vendor into write-once `vendor_master`, whose primary key is `vendor_id`. A later packet from the same vendor cannot insert a second master row. The unique-conflict path recorded `DUPLICATE_CONFIRMED`. Current form identifiers did not match another vendor's master PAN, GSTIN, or CIN.

The mandatory loop still completed: submit → decision → pending correction → resubmit → processed decision, with the browser matching the API.

Evidence: `evidence/test-b-queued.png`, `evidence/test-b-pending.png`, `evidence/test-b-resubmit-queued.png`, `evidence/test-b-resubmit-rejected.png`

## Test C — Authorization

| Check | Result | Observed |
|---|---|---|
| Vendor cannot access admin pages | PASS | `/admin` rendered `Page not found.` |
| Vendor cannot call admin APIs | PASS | Vendor token on `GET /api/admin/documents/{id}/url` returned 403 |
| Vendor cannot access another vendor's submission | PASS | `GET /api/vendor/submissions/7c039864-246a-4e42-b2b4-4c564bd481fa` returned 403 |
| Invalid JWT rejected | PASS | Invalid token on current submission returned 401; portal redirected to `/login` |
| Expired JWT rejected | PASS | Expired token returned 401 with `TOKEN_EXPIRED` |
| Account and identifier masking | PASS | Status page and current API returned masked PAN, GSTIN, CIN, and account number |

Evidence: `evidence/test-c-admin-route.png`, `evidence/test-c-invalid-jwt.png`

## Upload progress

**Result: PASS for real progress, completed state, duplicate-submit lock, and 5 MB rejection.**

- Progress comes from `XMLHttpRequest.upload.onprogress`, not timers.
- Submit and resubmit both showed uploading state and disabled a second submit.
- Per-file completed state reached 100%.
- A file larger than 5 MB was rejected in the browser with `Each file must be 5 MB or smaller.`
- Failed-upload retry UI is implemented. Isolated retry verification is recorded in the Phase 8 closure section below.

Form screenshots that contained unmasked identifiers were not stored in this report.

## Automated tests

- Frontend `npm run build`: PASS. 45 modules, JS 307.25 kB.
- Backend Phase 2–7 suite at original acceptance: 152 ran, OK, 0 failed. Closure regression: 158 ran, OK, 0 failed.

## Criteria

### Passed and evidenced

- Vendor login and protected vendor routes
- Real submit against the live API
- Per-file upload progress from actual upload bytes
- 5 MB client limit
- Status polling and live decision display
- Pending correction fields from the backend
- Resubmit from `pending`
- Worker processing of the designated Phase 8 jobs only
- Masking
- Authorization checks listed above
- No placeholder status values

### Failed

- None of the executed mandatory loop checks failed.

### Not run

- `POST /api/admin/submissions/{id}/reprocess` as a vendor. The GET admin document URL check was used instead.

### Explicitly waived MVP deviations

These deviations were later closed by the approved Phase 8 contract changes recorded below.

## Phase 8 closure — 2026-12-29

Product owner approved four closure decisions. Implementation stayed inside Phase 8. Phase 9 was not started. Protected submissions were not modified. The unrestricted worker was not started.

### Decision 1 — Vendor extraction results

Vendor document reads now include:

- `extraction_status`
- `detected_doc_type`
- `extraction_method`
- `overall_confidence`
- extracted field names and masked values
- field confidence
- `format_valid`

Ownership checks are unchanged. While processing has not produced a run, `extraction_status` is `unavailable`. Responses omit `raw_text`, `groq_response`, evidence snippets, prompts, storage paths, and admin-only fields. PAN, GSTIN, CIN, and account numbers in extracted fields are masked.

The status page now shows loading, unavailable, error, and completed extraction states from the API.

Automated coverage: `test_vendor_extraction_read_masks_fields_and_hides_internal_payloads`. Browser check on the existing Phase 8 vendor status page showed `Extraction completed`, detected type, method, overall confidence, and masked extracted account values.

### Decision 2 — Resubmission prefill

`GET /api/vendor/submissions/current` and `GET /api/vendor/submissions/{id}` now return an owner-only `form_prefill` object. History omits `form_prefill` and unmasked `form_payload`. Prefill includes the previous company fields. `account_number` is returned empty so the vendor must re-enter the complete account number. Status and history continue to show the masked account. Correction highlighting is unchanged.

Automated coverage: `test_owner_prefill_is_omitted_from_history_and_keeps_account_masked`.

### Decision 3 — Approved-vendor follow-up

Once `vendor_master` exists for a vendor, `POST /api/vendor/submissions` and resubmit return `409` with code `VENDOR_ALREADY_APPROVED`. Existing master rows and historical submissions are not modified.

`persist_unique_conflict()` no longer records a same-vendor primary-key conflict as `DUPLICATE_CONFIRMED` for PAN. Other-vendor PAN/GSTIN/CIN duplicates still reject as confirmed duplicates.

Automated coverage:

- `test_approved_vendor_cannot_submit_or_resubmit`
- `test_same_vendor_unique_conflict_is_not_recorded_as_pan_duplicate`
- `test_other_vendor_unique_conflict_still_records_duplicate`

### Decision 4 — Failed-upload retry

Dedicated vendor `99999999-9999-4999-8999-999999999999` was created. Existing vendors and protected submissions were not used.

1. A controlled storage failure on `gst_certificate` returned `UPLOAD_INCOMPLETE`.
2. Version 1 submission `208f5a0a-88d0-491a-a17e-9db66d87eae2` became `upload_failed` with no documents and no job.
3. Retry through resubmit created version 2 submission `0db232c6-993e-43c7-a70a-d79642f490e8`.
4. Version 2 reached `queued` with four documents stored in private Supabase Storage and one processing job.
5. Version 1 remained `upload_failed`. No duplicate document rows or jobs were created.
6. The version 2 job was left queued and was not processed.

Protected submissions `7c039864-246a-4e42-b2b4-4c564bd481fa` and `fbcd01cf-55e7-496a-99e7-640e433f8c05` remained `queued`.

### Closure verification

- Frontend `npm run build`: PASS. 45 modules, JS 308.61 kB.
- Backend Phase 2–7 suite: 158 ran, OK, 0 failed.
- Browser status page showed API-driven completed extraction results with masked identifiers.

## Remaining limitations

- `sessionStorage` JWT storage remains an MVP XSS limitation.
- Worker CLI still cannot take an allowlist; isolated runs must construct `Worker(submission_ids=...)`.
- Automated tests continue to leave synthetic queued jobs unless a later cleanup is explicitly authorized.
- Phase 9 was not started.
