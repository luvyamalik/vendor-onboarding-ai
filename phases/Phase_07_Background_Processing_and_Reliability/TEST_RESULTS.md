# Phase 7 test results

**Date:** 2026-12-29
**Python:** 3.13.3
**Phase 6 commit at start:** `0be224a`
**Tesseract:** v5.5.6 with `eng`, process `TESSERACT_CMD=C:\Program Files\tesseract.exe`

Automated Phase 7 tests use isolated synthetic Postgres rows, MemoryStorage, and a mocked extractor. The worker pipeline persists through the real extraction and validation services. They are not live Groq verification.

The stale-worker tests use live PostgreSQL row locks. Mocked extractor results are not treated as proof of live Groq extraction.

## Automated suite

```text
$env:PYTHONPATH = "backend"
$env:TESSERACT_CMD = "C:\Program Files\tesseract.exe"
$env:TESSDATA_PREFIX = "C:\Program Files\tessdata"
python -m unittest backend.tests.test_foundation backend.tests.test_auth backend.tests.test_upload backend.tests.test_extraction backend.tests.test_validation backend.tests.test_worker -v
```

Latest result after the stale-worker fencing correction: **OK**. 152 tests ran in 616.993s. 0 failures. 0 skipped.

| Suite | Tests | Result |
|---|---|---|
| Phase 2 foundation | 8 | PASS |
| Phase 3 auth | 16 | PASS |
| Phase 4 upload | 13 | PASS |
| Phase 5 extraction | 36 | PASS |
| Phase 6 validation | 53 | PASS |
| Phase 7 worker | 26 | PASS |

Warning: `StarletteDeprecationWarning` that `httpx` with `starlette.testclient` is deprecated in favour of `httpx2`.

The four live OCR tests ran and passed.

## Phase 7 coverage

| Case | Result |
|---|---|
| Successful end-to-end processing | PASS. Isolated queued job reached Approved |
| Multiple queued jobs | PASS |
| Two workers competing for the same job | PASS. One claim succeeded |
| Worker crash after job claim | PASS. Stale lock recovered to queued |
| Stale-job recovery | PASS. Exhausted attempts marked failed |
| Database connection interruption | PASS. Job requeued |
| Supabase Storage download failure | PASS. Job requeued |
| Groq temporary failure and retry | PASS. Retry then Approved |
| Groq permanent failure | PASS. Pending, job succeeded |
| Unreadable document | PASS. Pending, not technical failure |
| Low-confidence extraction | PASS. Pending |
| Validation rejection | PASS. Rejected, no master row |
| Validation pending | PASS |
| Validation approval | PASS |
| Duplicate processing prevention | PASS |
| Idempotent repeated execution | PASS. No duplicate evidence, checks, master, or decision audit |
| Worker shutdown during idle polling | PASS |
| Worker shutdown during processing | PASS. Job requeued |
| Already-decided submission | PASS. Existing decision kept |
| Missing document or invalid job | PASS. Job and submission failed |
| Worker health endpoint | PASS |
| Admin reprocess | PASS. New attempt queued; second call idempotent |
| Stale worker A after B reclaim | PASS. A extraction, OCR audit, validation, and completion raised `LostOwnershipError`. B finalized Approved |
| Expired lease before reclaim | PASS. A could not persist or complete |
| Stale retry | PASS. A did not requeue or change attempts |
| Migration runner recognises 016 | PASS. 016 applied, pending none |

Concurrency and fencing tests used live Postgres row locks. Demo queued submission `7c039864-246a-4e42-b2b4-4c564bd481fa` remained `queued`. Apex master data was not modified.

After this suite, Phase 7 jobs created during the fencing regression had 0 rows in `queued` or `running`. Historical synthetic leftovers from earlier Phase 7 runs remain.

## Live versus mocked integration

- Mocked: Phase 7 automated suite. Extractor was injected. Persistence, claiming, recovery, fencing, and validation used the live database.
- Live isolated run from the earlier Phase 7 implementation: one new synthetic queued submission was processed by the real worker, live `extract_document()`, live Groq model `qwen/qwen3.8-27b`, private Supabase Storage download, and Phase 6 validation. The stored decision was **Pending** because `NAME_BANK_VS_LEGAL` needed review. That live run was not repeated during the fencing correction.
- The existing demo queued submission was not processed.

## Database

Migration `016_worker_heartbeats.sql` remains applied. The runner now discovers numbered migrations, records history in `schema_migrations`, and skipped 001-016 on the live database. Historical migrations 001-015 were not edited. Existing jobs and records were preserved.
