-- 009_extraction_runs.sql
-- One extraction run per document per processing attempt.

CREATE TABLE extraction_runs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    submission_id uuid NOT NULL REFERENCES submissions (id),
    document_id uuid NOT NULL REFERENCES documents (id),
    attempt integer NOT NULL,
    extraction_method text NOT NULL,
    ocr_mean_confidence numeric,
    text_char_count integer NOT NULL DEFAULT 0,
    pages_processed integer NOT NULL DEFAULT 0,
    used_vision_verification boolean NOT NULL DEFAULT false,
    detected_doc_type text,
    doc_type_confidence numeric,
    overall_confidence numeric,
    raw_text text,
    groq_response jsonb,
    status text NOT NULL,
    error_message text,
    model_name text,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT extraction_runs_document_attempt_unique UNIQUE (document_id, attempt),
    CONSTRAINT extraction_runs_attempt_check CHECK (attempt >= 1),
    CONSTRAINT extraction_runs_method_check CHECK (
        extraction_method IN ('native_pdf', 'tesseract', 'hybrid', 'failed')
    ),
    CONSTRAINT extraction_runs_status_check CHECK (
        status IN ('success', 'low_confidence', 'failed')
    ),
    CONSTRAINT extraction_runs_ocr_confidence_check CHECK (
        ocr_mean_confidence IS NULL
        OR (ocr_mean_confidence >= 0 AND ocr_mean_confidence <= 1)
    ),
    CONSTRAINT extraction_runs_doc_type_confidence_check CHECK (
        doc_type_confidence IS NULL
        OR (doc_type_confidence >= 0 AND doc_type_confidence <= 1)
    ),
    CONSTRAINT extraction_runs_overall_confidence_check CHECK (
        overall_confidence IS NULL
        OR (overall_confidence >= 0 AND overall_confidence <= 1)
    ),
    CONSTRAINT extraction_runs_counts_check CHECK (
        text_char_count >= 0 AND pages_processed >= 0
    )
);
