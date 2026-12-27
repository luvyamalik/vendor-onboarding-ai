-- 011_extraction_fields.sql

CREATE TABLE extraction_fields (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    extraction_run_id uuid NOT NULL REFERENCES extraction_runs (id),
    field_name text NOT NULL,
    raw_value text,
    normalized_value text,
    page_number integer,
    evidence_snippet text,
    ocr_supported boolean NOT NULL DEFAULT false,
    vision_supported boolean,
    format_valid boolean,
    groq_confidence numeric,
    combined_confidence numeric NOT NULL,
    source text NOT NULL,
    CONSTRAINT extraction_fields_run_field_unique UNIQUE (extraction_run_id, field_name),
    CONSTRAINT extraction_fields_page_number_check CHECK (page_number IS NULL OR page_number >= 1),
    CONSTRAINT extraction_fields_source_check CHECK (
        source IN ('ocr_text', 'native_text', 'vision', 'combined')
    ),
    CONSTRAINT extraction_fields_groq_confidence_check CHECK (
        groq_confidence IS NULL
        OR (groq_confidence >= 0 AND groq_confidence <= 1)
    ),
    CONSTRAINT extraction_fields_combined_confidence_check CHECK (
        combined_confidence >= 0 AND combined_confidence <= 1
    )
);
