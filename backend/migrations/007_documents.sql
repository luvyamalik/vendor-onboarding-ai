-- 007_documents.sql
-- One stored document per type per submission. File metadata is immutable.

CREATE TABLE documents (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    submission_id uuid NOT NULL REFERENCES submissions (id),
    doc_type text NOT NULL,
    storage_path text NOT NULL,
    original_filename text NOT NULL,
    mime_type text NOT NULL,
    detected_signature text NOT NULL,
    file_size_bytes integer NOT NULL,
    page_count integer NOT NULL,
    sha256 text NOT NULL,
    uploaded_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT documents_submission_doc_type_unique UNIQUE (submission_id, doc_type),
    CONSTRAINT documents_doc_type_check CHECK (
        doc_type IN (
            'pan_card',
            'gst_certificate',
            'incorporation_certificate',
            'bank_proof'
        )
    ),
    CONSTRAINT documents_signature_check CHECK (detected_signature IN ('pdf', 'jpeg', 'png')),
    CONSTRAINT documents_file_size_check CHECK (file_size_bytes > 0 AND file_size_bytes <= 5242880),
    CONSTRAINT documents_page_count_check CHECK (page_count >= 1),
    CONSTRAINT documents_sha256_check CHECK (sha256 ~ '^[0-9a-f]{64}$')
);

CREATE OR REPLACE FUNCTION forbid_document_mutation()
RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'documents are immutable';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER documents_no_update
    BEFORE UPDATE OR DELETE ON documents
    FOR EACH ROW
    EXECUTE FUNCTION forbid_document_mutation();
