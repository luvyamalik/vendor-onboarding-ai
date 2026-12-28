# Phase 6 test results

**Date:** 2026-12-28
**Python:** 3.13.3
**Phase 5 commit at start:** `61581b14dc86946010462e68fbe95694c14acade`
**Tesseract:** v5.5.6 with `eng`, process `TESSERACT_CMD=C:\Program Files\tesseract.exe`

These tests use synthetic packets and isolated Postgres rows. They do not call Groq. Live OCR tests used Tesseract. This run is not live Groq verification.

## Automated suite

```text
$env:PYTHONPATH = "backend"
$env:TESSERACT_CMD = "C:\Program Files\tesseract.exe"
$env:TESSDATA_PREFIX = "C:\Program Files\tessdata"
python -m unittest backend.tests.test_foundation backend.tests.test_auth backend.tests.test_upload backend.tests.test_extraction backend.tests.test_validation -v
```

Latest result: **OK**. 126 tests ran in 196.544s. 0 failures. 0 skipped.

| Suite | Tests | Result |
|---|---|---|
| Phase 2 foundation | 8 | PASS |
| Phase 3 auth | 16 | PASS |
| Phase 4 upload | 13 | PASS |
| Phase 5 extraction | 36 | PASS |
| Phase 6 validation | 53 | PASS |

Phase 6 tests alone: 53 ran in 66.146s, OK.

Warning: `StarletteDeprecationWarning` that `httpx` with `starlette.testclient` is deprecated in favour of `httpx2`.

The four live OCR tests ran and passed: scanned PDF, JPG/PNG, low-resolution, and rotated document.

## Phase 6 coverage

| Case | Result |
|---|---|
| Valid vendor submission | PASS. Approved |
| Missing mandatory document | PASS. Pending |
| Missing required extracted field | PASS. Pending |
| Invalid PAN | PASS. Pending |
| Invalid GSTIN checksum | PASS. Pending |
| Known valid/invalid GSTIN checksums | PASS |
| GSTIN/PAN mismatch, confident | PASS. Rejected |
| GSTIN/PAN mismatch, weak GST evidence | PASS. Pending |
| Legal-name mismatch | PASS. Rejected |
| Invalid CIN | PASS. Pending |
| Invalid IFSC | PASS. Pending |
| Bank account-holder mismatch | PASS. Rejected |
| Missing bank extraction and mismatching form holder | PASS. Pending, resubmission still allowed |
| Failed bank extraction and mismatching holder | PASS. Pending |
| Low-confidence bank extraction and mismatching holder | PASS. Pending |
| Successful matching bank extraction | PASS. Approved |
| Duplicate PAN / GSTIN / CIN | PASS. Rejected |
| Shared bank account | PASS. Pending, not Rejected |
| In-flight PAN with embedded whitespace | PASS. Detected, stored value unchanged |
| In-flight GSTIN with lowercase characters | PASS. Detected by mock cursor, stored value unchanged |
| In-flight CIN with whitespace | PASS. Detected, stored value unchanged |
| Same-vendor resubmission exclusion | PASS. Own in-flight row ignored |
| Different-vendor in-flight duplicate | PASS. `DUPLICATE_IN_PROGRESS` |
| Low-confidence extraction | PASS. Cannot Approve |
| Required field confidence 0.69 | PASS. Pending |
| Required field confidence 0.70 | PASS. Approved |
| Required field with no supporting evidence | PASS. Pending |
| Successful run with unsupported required field | PASS. Pending |
| Optional GST PAN with low confidence | PASS. Pending |
| Conditional GST PAN required when visible | PASS. Pending |
| Extraction failure | PASS. Cannot Approve |
| Masked last-four match | PASS. Pending review |
| Masked last-four mismatch | PASS. Pending |
| Multiple simultaneous failures | PASS. Rejected beats Pending |
| Suffix variation `Pvt Ltd` | PASS. Approved, `NAME_VARIATION_ACCEPTED` |
| GST PAN not visible | PASS. Approved when other checks pass |
| Decision does not require Groq | PASS |
| Happy-path fixture | PASS. Approved |
| Edge case 1 bank-name variation fixture | PASS. Approved |
| Edge case 2 Apex duplicate fixture | PASS. Rejected |
| Edge case 3 GSTIN/PAN mismatch fixture | PASS. Rejected |
| Edge case 4 unreadable GST fixture | PASS. Pending |
| Persistence, audit, and repeat validation | PASS. Approved, one `decision_made` event, `vendor_master` written |
| Isolation from demo vendor | PASS. Demo queued submission remained `queued` |
| Live Apex duplicate persistence | PASS. Rejected; Apex master unchanged |
| Apex duplicate audit | PASS. `matched_vendor_id` stored; full PAN absent; `needs_human_review` false |
| Concurrent duplicate PAN / GSTIN / CIN | PASS. One Approved, one Rejected, `DUPLICATE_CONFIRMED`, no partial master |
| Spaced snapshot PAN | PASS. Snapshot unchanged; master stored canonical PAN |
| Format constraint failure | PASS. No master row; decision left unset |

## Failed or skipped tests

None in the final regression run.

## Leftover rows

Persistence tests inserted isolated dummy vendors, users, submissions, documents, extraction evidence, validation checks, audit events, and approved `vendor_master` rows. Immutable rows were not deleted. The Apex master row and the demo queued submission were not modified.

## Conclusion

The audit corrections, focused regression tests, four live OCR tests, and Phase 2–6 suite passed. Phase 6 remains uncommitted pending review.
