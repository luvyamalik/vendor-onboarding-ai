# Phase 5 test results

**Date:** 2026-12-28
**Python:** 3.13.3

These layers are separate. Mocked and fixture results are not live OCR or live Groq verification.

## Prerequisites checked

| Check | Result |
|---|---|
| Phase 4 commit | `1ffe8cde43667fd0792b42191a7a6a854a177ca3` |
| Tesseract binary | Installed. `tesseract v5.5.6.20261219` at `C:\Program Files\tesseract.exe` |
| English `eng` data | Present. `tesseract --list-langs` lists `eng` and `osd` |
| `GROQ_API_KEY` | Set. Value was not printed |
| `GROQ_MODEL` | `qwen/qwen3.8-27b` |
| `EXTRACTION_MODE` | `live` |
| Groq client | `httpx==0.28.1` against the OpenAI-compatible Groq HTTP API. The Groq SDK was not installed or used |
| `/api/health` | HTTP 200. `database=ok`, `storage=ok`, `tesseract=ok`, `tesseract_eng=ok` |

## Automated suite

```text
$env:PYTHONPATH = "backend"
python -m unittest backend.tests.test_foundation backend.tests.test_auth backend.tests.test_upload backend.tests.test_extraction
```

Latest result after pre-commit corrections: **OK**. 73 tests ran in 152.553s. 0 failures. 0 skipped.

The earlier 63-test run remains historical evidence from live Groq verification.

| Suite | Result |
|---|---|
| Phase 2 foundation | PASS. Health returned HTTP 200 with Tesseract and `eng` ok |
| Phase 3 auth | PASS |
| Phase 4 upload | PASS |
| Phase 5 extraction | PASS, including live Tesseract OCR tests and the new GST, timeout, and model tests |

Warnings observed:

- Starlette `TestClient` warns that `httpx` is deprecated in favour of `httpx2`
- SlowAPI logs the expected login rate-limit warning during the auth rate-limit test

## Mocked and fixture Phase 5 tests

These tests do not call live Groq.

| Case | Layer | Result |
|---|---|---|
| Digital PDF native text extraction | PyMuPDF + fixture interpretation | PASS |
| Scanned PDF OCR routing | Mocked Tesseract | PASS |
| JPG and PNG OCR routing | Mocked Tesseract | PASS |
| Multi-page PDF identifier on page 2 | PyMuPDF + fixture interpretation | PASS |
| Low-resolution upscale | Local image prep | PASS |
| Rotated document rotation recorded | Mocked OCR | PASS |
| Missing Tesseract failure | Patched availability | PASS |
| Malformed Groq JSON rejection | Mocked HTTP | PASS. Retry once, then reject |
| Groq timeout and retry | Mocked HTTP timeout | PASS. Two attempts |
| HTTP 429 retry | Mocked HTTP 429 | PASS. Two attempts, then fail closed |
| Invalid API key | Mocked HTTP 401 | PASS. Fail closed |
| Schema mismatch | Mocked incomplete JSON | PASS. Retry once, then reject |
| Nested Groq classification fields | Normalizer + Pydantic | PASS. `PAN Card` maps to `pan_card` |
| Missing required fields | Fake live client | PASS. Status is not `success` |
| Vision verification conditions | Unit + mocked live client | PASS |
| Text/vision disagreement | Mocked live client | PASS. Confidence `0.60`, status `low_confidence` |
| Combined confidence calculation | Unit | PASS. Groq `0.99` cannot rescue missing evidence |
| Extraction evidence persistence | Fixture mode + live Postgres | PASS |
| Unreadable document fail closed | Mocked empty OCR | PASS. Status `failed` |
| GST visible PAN extracted | Mocked live interpretation | PASS. Status `success` |
| GST visible PAN missing | Mocked live interpretation | PASS. Status `low_confidence`, PAN `needs_review` |
| GST PAN genuinely absent | Mocked live interpretation | PASS. Status `success` |
| GST unreadable PAN | Mocked live interpretation | PASS. Status `low_confidence` |
| GSTIN/PAN mismatch | Mocked live interpretation | PASS. PAN was not rewritten from GSTIN |
| Document timeout during page extraction | Mocked slow page extract | PASS. Status `failed`, `DOCUMENT_TIMEOUT` |
| Document timeout during Groq interpretation | Mocked slow interpret | PASS. Status `failed`, `DOCUMENT_TIMEOUT` |
| Document timeout during vision | Mocked slow vision | PASS. Status `failed`, `DOCUMENT_TIMEOUT` |
| Groq HTTP timeout capped to remaining deadline | Mocked HTTP | PASS. Captured timeout `<= 0.2` and `< 30` |
| Unsupported `GROQ_MODEL` | Settings validation | PASS. Rejected with `GROQ_MODEL must be qwen/qwen3.8-27b.` |

## Live Tesseract results

| Case | Result |
|---|---|
| Scanned PDF OCR | PASS. Method `tesseract` |
| JPG and PNG OCR | PASS |
| Low-resolution document OCR | PASS |
| Rotated document OCR | PASS |
| Live PNG PAN OCR | PASS. OCR mean confidence `0.95`, 175 characters |

## Live Groq text extraction results

Live extraction used `extract_document()` in `EXTRACTION_MODE=live`. Isolated API calls were not treated as end-to-end success.

The first live attempt reached Groq with HTTP 200, but Pydantic rejected the payload because the model returned `document_type` and `classification_confidence` as objects. The prompt was tightened and a normalizer was added. Rapid follow-up calls then received HTTP 429; 429 backoff was increased. After those corrections, live extraction succeeded.

| Sample | Method | Status | Required fields matched | Vision |
|---|---|---|---|---|
| Synthetic PAN PDF | `native_pdf` | `success` | legal name and PAN | Not required |
| Synthetic GST PDF | `native_pdf` | `success` | legal name and GSTIN | Not required |
| Synthetic incorporation PDF | `native_pdf` | `success` | legal name and CIN | Not required |
| Synthetic bank PDF | `native_pdf` | `success` | holder, account number, IFSC | Not required |
| Synthetic PAN PDF with PAN omitted | `native_pdf` | `low_confidence` | PAN remained null | Triggered because PAN was missing from text |

Authentication succeeded. The configured model responded. Returned interpretation JSON passed Pydantic after normalization. Combined confidence on successful clear samples was `0.9`. Mode was `live` and `model_name` was `qwen/qwen3.8-27b`.

## Live Groq vision results

| Sample | Result |
|---|---|
| Synthetic PAN PNG | PASS. Tesseract OCR ran, architecture section 7.6 required vision, live vision verification ran, `vision_supported=true` for legal name and PAN, status `success`, confidence `0.9` |
| Digital PDFs with identifiers present in native text | Vision was correctly skipped |
| Text/vision disagreement | Not induced on a live sample. Mocked disagreement still caps confidence at `0.60` and marks `needs_review` |

## Database persistence

Isolated live records were inserted. Existing queued submissions were not used. The demo queued submission remained `queued`.

Successful live persistence stored:

- 4 digital PDF runs: `native_pdf`, `success`, confidence `0.9`, mode `live`, model `qwen/qwen3.8-27b`
- 1 PNG run: `tesseract`, `success`, OCR confidence `0.95`, vision used, confidence `0.9`
- Page rows with method, page number, character count, and OCR quality
- Field rows with normalized dummy values, evidence snippets, and combined confidence `0.9`

Earlier failed live attempts were also persisted as `failed` with page evidence and no field rows. Those immutable document rows were left in place.

## Leftover rows

Live verification and automated tests inserted isolated dummy vendors, users, submissions, documents, and extraction evidence. Document rows are immutable and were not deleted. Demo users and the queued vendor submission were not modified.

## Pre-commit corrections

These correction tests used synthetic documents and mocked or fixture interpretation. They are not a new live Groq verification.

Live Tesseract remained available after the corrections: `tesseract --list-langs` included `eng`, and `ping_tesseract()` / `ping_tesseract_eng()` returned `ok`.

## Conclusion

Mocked tests, live Tesseract OCR, live Groq text extraction, and live Groq vision verification succeeded. The pre-commit corrections passed in the 73-test regression suite. Phase 5 acceptance criteria are met.
