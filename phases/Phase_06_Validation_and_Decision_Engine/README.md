# Phase 06 — Validation and Decision Engine

**Status:** Completed

Deterministic validation and decision code lives in the central `backend/` directory. This folder holds Phase 6 documentation and recorded results.

Do not start Phase 7 until it is explicitly assigned.

## What was implemented

- Pure Python validation modules: `formats.py`, `names.py`, `banking.py`, `cross_checks.py`, `duplicates.py`, `decision.py`, `engine.py`, and `persistence.py`
- Format checks for PAN, GSTIN, GSTIN checksum, CIN, IFSC, phone, and account number
- Legal-name normalization and architecture match bands, including accepted suffix variation
- Cross-document identifier, embedded-PAN, legal-name, bank-holder, account, IFSC, and address checks
- Duplicate detection against `vendor_master` and other vendors' in-flight submissions
- Deterministic Approved / Pending / Rejected decisions with template explanations and `correction_fields`
- Persistence of `validation_checks`, submission decisions, optional `vendor_master` insert, and masked `decision_made` audit events

Groq is not called by the validation or decision functions. The Phase 7 worker was not implemented. No new FastAPI endpoints were added. Phase 5 extraction modules were not modified.

IFSC and account-format checks confirm that values are well-formed. They do not verify that a bank account exists, is active, or belongs to the vendor.

## Decision behaviour

1. Any confident reject-severity fail → **Rejected**
2. Else any `needs_review` or pending-severity fail → **Pending**
3. Else every required check passed, including an unmasked matching bank account → **Approved**
4. Else **Pending**

Examples from the executed tests:

- Clean Northstar packet with unmasked matching account → Approved
- `Northstar Components Private Limited` vs bank `Northstar Components Pvt Ltd` → Approved, `NAME_VARIATION_ACCEPTED`
- Invalid PAN, GSTIN checksum, CIN, or IFSC → Pending
- Confident GSTIN embedded-PAN mismatch → Rejected
- Weak GST evidence with the same mismatch → Pending
- Masked last-four match → Pending, `BANK_ACCOUNT_MASKED_MATCH`
- Duplicate PAN, GSTIN, or CIN against `vendor_master` → Rejected, `DUPLICATE_CONFIRMED`
- Shared full bank account → Pending, `DUPLICATE_BANK_ACCOUNT_REVIEW`
- Unreadable GST certificate → Pending, GST cross-checks skipped
- Missing evidence or low-confidence extraction cannot Approve
- Missing, failed, or low-confidence bank extraction cannot Reject a name mismatch
- Required field confidence `0.69` or unsupported evidence → Pending
- Required field confidence `0.70` can Approve when every other check passes

Invalid format or checksum stays Pending. Identifier cross-checks are skipped when the form identifier itself fails format or checksum, so a malformed form value is not treated as a confident identity rejection.

A reject-severity name comparison requires successful extraction of the compared document. Form account-holder values are not used as a substitute for missing bank-proof evidence. Pending packets remain eligible for resubmission.

`needs_human_review` is set only for near-match names, possible name-only duplicates, shared bank accounts, masked-account matches, and medium-confidence extraction. Rejected decisions return an empty `correction_fields` list because resubmission is allowed only from Pending or `upload_failed`.

## Persistence

Existing tables were reused. No migration was added.

- Submission and vendor rows are locked before validation and decision writes
- `validation_checks` unique `(submission_id, attempt, check_code)` with `ON CONFLICT DO NOTHING`
- Submission snapshot columns remain immutable
- Approved decisions insert `vendor_master` from normalized snapshot identifiers
- PAN, GSTIN, and CIN are re-checked against `vendor_master` inside the decision transaction
- Unique PAN/GSTIN/CIN conflicts reject the packet as `DUPLICATE_CONFIRMED` and leave no partial master row
- A database format-constraint failure rolls back and leaves the submission undecided
- Repeat validation of an already decided submission does not rewrite the decision or create a second `decision_made` event
- Audit payloads store masked identifiers, `pan_hash`, and `matched_vendor_id` when a duplicate signal is present

In-flight PAN, GSTIN, and CIN comparisons normalize both the current form value and the stored submission value. Same-vendor resubmissions remain excluded. Original stored identifiers are not rewritten.

`persist_validation()` is callable from tests. Worker orchestration remains Phase 7.

## Architecture interpretations

- Architecture section 8.7 says the previous cross-check matrix remains, but the current `ARCHITECTURE.md` does not list that full original matrix. Named architecture codes were implemented, and additional stable codes were derived from the same naming pattern: `FORM_*_PRESENT`, `DOCUMENT_*_PRESENT`, format codes, `EXTRACTION_LOW_CONFIDENCE`, `PAN_CARD_VS_GST`, `NAME_FORM_VS_*`, and `IFSC_FORM_VS_PROOF`.
- Phase 5 extraction has no dedicated address field. `ADDRESS_FORM_VS_GST` is a soft check against GST `raw_text`. A miss is `needs_review`, not Rejected.
- "Token overlap high" is implemented as distinctive-token Jaccard similarity ≥ 0.80.
- Approval requires each present extracted field to have combined confidence ≥ 0.70 and OCR or vision support, matching architecture sections 7.9 and 8.10.
- Admin override APIs remain a later phase. The engine records `needs_human_review` for the architecture review cases.

## Known limitations

- Validation is not yet invoked by a background worker.
- No vendor or admin validation endpoints were added.
- Address comparison depends on GST certificate text because extraction does not store a structured address.
- Isolated dummy vendors, submissions, checks, and audit rows from tests remain because documents and audit events are immutable.
- The demo queued submission `7c039864-246a-4e42-b2b4-4c564bd481fa` was not used.
- Concurrent unique-index tests hide in-flight PAN/GSTIN/CIN matches so both packets can reach approval; without that control, two processing submissions with the same identifier correctly become Pending as `DUPLICATE_IN_PROGRESS`.
- Lowercase in-flight GSTIN comparison is tested with a mock cursor because `submissions` requires uppercase stored identifiers.

## How to re-run tests

```text
$env:PYTHONPATH = "backend"
$env:TESSERACT_CMD = "C:\Program Files\tesseract.exe"
$env:TESSDATA_PREFIX = "C:\Program Files\tessdata"
python -m unittest backend.tests.test_foundation backend.tests.test_auth backend.tests.test_upload backend.tests.test_extraction backend.tests.test_validation -v
```
