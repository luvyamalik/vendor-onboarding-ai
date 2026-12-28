# Phase 05 — OCR and Document Extraction

**Status:** Completed

Hybrid extraction application code lives in the central `backend/` directory. This folder holds Phase 5 documentation and recorded results.

Do not start Phase 6 until it is explicitly assigned.

## What was implemented

- PyMuPDF native PDF text extraction for digital pages
- `pypdfium2` page rendering at 200 DPI, 10-second timeout, one retry
- First three PDF pages only, with page markers in combined text
- Digital pages routed to native text; scanned pages and JPG/PNG routed to Tesseract
- Tesseract `eng`, PSM 6 then PSM 4, `image_to_data` word confidence, rotation retries at 90/180/270
- Image RGB decode, grayscale OCR, long-edge upscale to 1200 px, 20 megapixel cap
- 20-second OCR attempt timeout and 540-second document timeout covering page extraction, Groq interpretation, and vision verification
- Groq interpretation through the OpenAI-compatible chat completions API using `httpx`, model `qwen/qwen3.8-27b`, temperature 0
- `GROQ_MODEL` validated at settings load; unsupported overrides are rejected
- Pydantic validation of Groq JSON, one retry on timeout, HTTP 429, invalid JSON, or schema mismatch
- Normalization when the model returns `document_type` or `classification_confidence` as objects
- Vision verification as an additional check when architecture section 7.6 requires it
- Combined confidence from text quality, identifier evidence, format validity, and advisory Groq confidence
- Text/vision disagreement capped at 0.60 and marked `needs_review`
- Statuses `success`, `low_confidence`, and `failed`; unreadable or missing-Tesseract cases fail closed
- Persistence into existing `extraction_runs`, `extraction_pages`, and `extraction_fields`
- `EXTRACTION_MODE=live|fixture`, with fixture results labelled `fixture`
- `/api/health` reports Tesseract availability and English language status, and still reports database and storage

The Phase 7 worker was not implemented. FastAPI `BackgroundTasks` is not used as a processor. Extraction is callable from tests through `extract_document()`. The Groq SDK is not used.

## Required fields

| Document | Required fields |
|---|---|
| PAN card | Legal name, PAN |
| GST certificate | Legal name, GSTIN; PAN if a standalone PAN or PAN label is visible |
| Incorporation certificate | Legal name, CIN |
| Bank proof | Account holder, account number or masked account, IFSC |

Missing or uncertain required identifiers cannot produce `success`.

For GST certificates, PAN is required only when it is visible in the source document. A PAN embedded only inside GSTIN is not treated as a visible PAN, and PAN is never inferred from GSTIN. If PAN is visible but missing, unreadable, or unsupported, the result is `low_confidence` and the PAN field is marked `needs_review`. If PAN is genuinely absent, the document is not failed merely for that absence.

## Extraction modes

`EXTRACTION_MODE=live` performs Groq interpretation.

`EXTRACTION_MODE=fixture` loads labelled JSON from `backend/tests/fixtures/regression/`. Fixture output sets `model_name` to `fixture` and stores `"extraction_mode": "fixture"` in `extraction_runs.groq_response`. Fixture results are not live AI extraction.

Dummy identifiers used in tests and live verification:

- Legal name: `Phase Five Testing Private Limited`
- PAN: `AABCT1234C`
- GSTIN: `27AABCT1234C1ZW`
- CIN: `U25190MH2018PTC654321`
- IFSC: `HDFC0001234`
- Account number: `123456789012`

These are synthetic values. They are not real vendor documents.

## Tesseract setup

Local Windows development:

1. Install Tesseract 5.x 64-bit.
2. Confirm `tesseract --list-langs` includes `eng`.
3. If Tesseract is not on `PATH`, set `TESSERACT_CMD` and `TESSDATA_PREFIX` in untracked `backend/.env`.

This machine currently runs Tesseract `v5.5.6` from `C:\Program Files\tesseract.exe`, with `eng` data in `C:\Program Files\tessdata`.

## Groq configuration

Set these names in untracked `backend/.env`. Do not commit the key.

```text
GROQ_API_KEY=
GROQ_MODEL=qwen/qwen3.8-27b
EXTRACTION_MODE=live
```

`GROQ_MODEL` must remain `qwen/qwen3.8-27b`. Settings loading rejects any other value. Live extraction uses `httpx` and does not require the Groq SDK.

## Known limitations

- `needs_review` is computed on field evidence. The existing `extraction_fields` table has no `needs_review` column, so disagreement is persisted through the 0.60 confidence cap.
- Extraction mode is stored in `groq_response` and `model_name` because `extraction_runs` has no `extraction_mode` column.
- Live text/vision disagreement was not induced on a synthetic sample. Mocked disagreement handling passed.
- Persistence tests and live verification insert isolated dummy rows. Documents are immutable, so those rows remain.
- Groq can return HTTP 429 if live calls are issued too quickly. The client retries once after backoff, then fails closed.
- GSTIN embedded-PAN consistency is a Phase 6 validation check. Phase 5 copies the extracted GSTIN and PAN values and does not rewrite PAN from GSTIN.
- Production Docker packaging of Tesseract and `eng` remains a Phase 10 task.
- Phase 6 validation and the Phase 7 worker are not started.

## How to re-run tests

```text
$env:PYTHONPATH = "backend"
python -m unittest backend.tests.test_foundation backend.tests.test_auth backend.tests.test_upload backend.tests.test_extraction -v
```

Live OCR tests run when `tesseract --list-langs` includes `eng`. Live Groq verification is a separate manual run of `extract_document()` and is not part of the automated suite.
