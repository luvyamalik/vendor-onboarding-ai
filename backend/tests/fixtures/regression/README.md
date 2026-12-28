# Extraction fixtures

These JSON files are **fixture-mode** extraction results. They are not live Groq output.

Each file sets `"extraction_mode": "fixture"`. The extraction pipeline copies that label into `extraction_runs.groq_response` and sets `model_name` to `fixture`.

Use `EXTRACTION_MODE=fixture` only for offline tests and demo fallback. Fixture results must never be reported as live AI extraction.

Dummy identifiers in these files are synthetic:

- Legal name: `Phase Five Testing Private Limited`
- PAN: `AABCT1234C`
- GSTIN: `27AABCT1234C1ZW`
- CIN: `U25190MH2018PTC654321`
- IFSC: `HDFC0001234`

They are not real vendor documents.
