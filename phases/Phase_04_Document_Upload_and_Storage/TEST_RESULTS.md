# Phase 4 test results

**Date:** 2026-12-27  
**Python:** 3.13.3

## Package compatibility

Verified on Python 3.13.3 before pinning:

| Package | Version | Result |
|---|---|---|
| `python-multipart` | 0.0.37 | Installed and imported |
| `Pillow` | 13.0.0 | Installed and imported |
| `httpx` | 0.28.1 | Already present; used for Storage REST and TestClient |

## Mocked tests, live Postgres tests, and live Storage tests

These three layers are separate.

| Layer | What it proves | Result |
|---|---|---|
| Mocked storage tests | API validation, ownership, idempotency, and cleanup logic against in-memory storage | 13/13 PASS on the earlier Phase 4 run |
| Live Postgres tests | Health DB ping, auth, and document/job metadata writes | PASS |
| Live Supabase Storage tests | Private bucket, real object upload, signed URL download/expiry, public-access denial, live cleanup | PASS |

Mocked tests are not live storage verification.

## Mocked automated suite

```text
$env:PYTHONPATH = "backend"
python -m unittest backend.tests.test_foundation backend.tests.test_auth backend.tests.test_upload -v
```

Earlier result: **PASS**. 37 tests, OK.

Phase 2 foundation tests: 8/8 PASS.  
Phase 3 auth tests: 16/16 PASS.  
Phase 4 upload tests: 13/13 PASS.

Those Phase 4 tests used in-memory storage and live Postgres.

After live storage was configured, Phase 2 and Phase 3 tests were re-run:

```text
$env:PYTHONPATH = "backend"
python -m unittest backend.tests.test_foundation backend.tests.test_auth
```

Result: **24/24 PASS**. Health now reports live storage `ok`.

The mocked upload suite was not re-run during live verification, to avoid inserting more immutable leftover rows.

## Live configuration

No secret values were printed.

| Check | Result |
|---|---|
| `SUPABASE_URL` loaded | Yes |
| Storage key loaded | Yes |
| API host | `vobhdrkxjsuufhzojnlw.supabase.co` |
| Database host | `db.vobhdrkxjsuufhzojnlw.supabase.co` |
| Project match | Yes |
| Bucket name | `vendor-docs` |
| Bucket existed at first live check | No. Bucket list returned 0 buckets. |
| Bucket created for verification | Yes. Private bucket with 5 MB limit and PDF/JPEG/PNG MIME types. |
| `public` | `false` |
| `file_size_limit` | `5242880` |
| `allowed_mime_types` | `application/pdf`, `image/jpeg`, `image/png` |
| `/api/health` | `{"status":"ok","database":"ok","tesseract":"not_checked","storage":"ok"}` |

## Live upload

Seeded account `vendor@demo.local` submitted four dummy files. No real identity documents were used.

| Check | Result |
|---|---|
| Submit HTTP status | 202 |
| Submission ID | `7c039864-246a-4e42-b2b4-4c564bd481fa` |
| Submission status | `queued` |
| Processing stage | `queued` |
| Document rows | 4 |
| Queued job | 1, status `queued` |
| PAN object | `vendor-docs/44444444-4444-4444-8444-444444444444/7c039864-246a-4e42-b2b4-4c564bd481fa/pan_card.pdf` exists |
| GST object | `.../gst_certificate.jpg` exists |
| CIN object | `.../incorporation_certificate.png` exists |
| Bank proof object | `.../bank_proof.pdf` exists |
| Stored SHA-256 matches dummy files | Yes |
| Vendor current response hides `storage_path` and full account number | Yes |

`vendor2@demo.local` also completed a live four-file submit for cross-vendor checks. Submission ID `fbcd01cf-55e7-496a-99e7-640e433f8c05`.

## Live access and security

| Check | Result |
|---|---|
| Vendor signed URL for own document | 200, `expires_in=300` |
| Signed URL host | Project storage host |
| Signed URL is a public bucket path | No |
| Signed URL download | 200, file hash matched |
| Signed URL download after 310 seconds | 400 |
| Vendor fetching vendor2 document URL | 403 |
| Unauthenticated submit | 401 |
| Unauthenticated signed URL | 401 |
| Vendor using admin document URL | 403 |
| Admin signed URL and download | 200, file hash matched |
| Direct public object URL | 400 |
| Unauthenticated private object GET | 400 |

## Live failure handling

A controlled resubmit for `vendor2@demo.local` failed on the GST object after the PAN object had been stored.

| Check | Result |
|---|---|
| Failure response | 500 `UPLOAD_INCOMPLETE` |
| Failed submission status | `upload_failed` |
| Failed submission documents | 0 |
| Failed submission jobs | 0 |
| Objects remaining under failed prefix | 0 |
| Previous vendor2 documents | 4 remained |
| Previous vendor2 storage objects | Still present |
| Vendor A submission and objects | Unchanged |

The first live cleanup attempt used `POST /object/remove/{bucket}`, which returned 400. The fallback `DELETE /object/{bucket}` succeeded. The storage client now uses the DELETE endpoint directly.

Vendor2 version 1 was marked `pending` only to allow the resubmit failure test. It was restored to `queued` afterwards. Vendor2 current status remains `upload_failed` because that is the latest version.

## Database leftovers

No leftover rows were deleted.

| Item | Count |
|---|---|
| Phase 4 mocked-test users `phase4.*@test.local` | 111 |
| Phase 4 mocked-test submissions | 37 |
| Phase 4 mocked-test documents | 132 |
| Mocked-test documents with a live storage object | 0 |
| Mocked-test documents missing a live storage object | 132 |
| Documents with no submission | 0 |
| Jobs with no submission | 0 |
| Live storage objects | 8 |
| Live storage objects with no document row | 0 |

The 132 mocked-test document rows point at paths that were never uploaded to the live bucket. That is expected because those tests used in-memory storage. They are leftover metadata, not live storage orphans.

Live objects now present belong to the seeded vendor submissions from this verification.

## Unresolved issues

- Mocked Phase 4 tests left 111 users, 37 submissions, and 132 documents in Postgres. Documents and audit events are immutable, so those rows were not deleted.
- `vendor@demo.local` now has a queued live submission. `vendor2@demo.local` currently shows `upload_failed` after the controlled failure test.
- Queued jobs are not processed in this phase.
- The periodic uploading sweeper remains a Phase 7 task.
