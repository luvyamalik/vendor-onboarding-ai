-- 010_extraction_pages.sql

CREATE TABLE extraction_pages (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    extraction_run_id uuid NOT NULL REFERENCES extraction_runs (id),
    page_number integer NOT NULL,
    extraction_method text NOT NULL,
    raw_text text,
    ocr_mean_confidence numeric,
    rotation_applied integer NOT NULL DEFAULT 0,
    render_dpi integer,
    char_count integer NOT NULL DEFAULT 0,
    status text NOT NULL,
    CONSTRAINT extraction_pages_run_page_unique UNIQUE (extraction_run_id, page_number),
    CONSTRAINT extraction_pages_page_number_check CHECK (page_number >= 1),
    CONSTRAINT extraction_pages_method_check CHECK (
        extraction_method IN ('native_pdf', 'tesseract')
    ),
    CONSTRAINT extraction_pages_rotation_check CHECK (rotation_applied IN (0, 90, 180, 270)),
    CONSTRAINT extraction_pages_status_check CHECK (
        status IN ('success', 'low_confidence', 'failed')
    ),
    CONSTRAINT extraction_pages_ocr_confidence_check CHECK (
        ocr_mean_confidence IS NULL
        OR (ocr_mean_confidence >= 0 AND ocr_mean_confidence <= 1)
    ),
    CONSTRAINT extraction_pages_char_count_check CHECK (char_count >= 0)
);
