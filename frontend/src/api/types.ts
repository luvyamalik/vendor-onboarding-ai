export type UserRole = 'vendor' | 'admin'

export type UserPublic = {
  id: string
  email: string
  role: UserRole
  vendor_id: string | null
}

export type LoginResponse = {
  access_token: string
  token_type: 'bearer'
  expires_in: number
  user: UserPublic
}

export type LogoutResponse = {
  ok: boolean
}

export type ApiErrorBody = {
  error: {
    code: string
    message: string
    details: Record<string, unknown>
  }
}

export type ExtractedFieldSummary = {
  field_name: string
  value: string | null
  confidence: number | null
  format_valid: boolean | null
}

export type DocumentMeta = {
  id: string
  doc_type: string
  original_filename: string
  mime_type: string
  detected_signature: string
  file_size_bytes: number
  page_count: number
  uploaded_at: string
  extraction_status: string
  detected_doc_type: string | null
  extraction_method: string | null
  overall_confidence: number | null
  extracted_fields: ExtractedFieldSummary[]
}

export type FormPrefill = {
  legal_name: string
  cin: string
  pan: string
  gstin: string
  registered_address: string
  contact_name: string
  email: string
  phone: string
  account_holder_name: string
  account_number: string
  ifsc: string
}

export type SubmissionDetail = {
  id: string
  vendor_id: string
  version: number
  status: string
  processing_stage: string
  submitted_legal_name: string
  submitted_pan: string
  submitted_gstin: string
  submitted_cin: string
  submitted_account_number: string
  correction_fields: unknown[]
  vendor_message: string | null
  documents: DocumentMeta[]
  form_prefill?: FormPrefill
}

export type SubmissionHistory = {
  page: number
  page_size: number
  total: number
  items: SubmissionDetail[]
}

export type SubmissionAccepted = {
  submission_id: string
  status: string
  version: number
  processing_stage: string
}

export type SignedUrlResponse = {
  url: string
  expires_in: number
}

export type HealthResponse = {
  status: string
  database: string
  tesseract: string
  tesseract_eng: string
  storage: string
}

export const SUBMISSION_FORM_FIELDS = [
  'legal_name',
  'cin',
  'pan',
  'gstin',
  'registered_address',
  'contact_name',
  'email',
  'phone',
  'account_holder_name',
  'account_number',
  'ifsc',
] as const

export const SUBMISSION_FILE_FIELDS = [
  'pan_card',
  'gst_certificate',
  'incorporation_certificate',
  'bank_proof',
] as const

export type SubmissionFormField = (typeof SUBMISSION_FORM_FIELDS)[number]
export type SubmissionFileField = (typeof SUBMISSION_FILE_FIELDS)[number]

export type SubmissionFormValues = Record<SubmissionFormField, string>
export type SubmissionFiles = Record<SubmissionFileField, File>

export type AdminQueueItem = {
  id: string
  display_id: string
  vendor_id: string
  submitted_legal_name: string
  submitted_pan: string
  version: number
  status: string
  processing_stage: string
  needs_human_review: boolean
  submitted_at: string
  decision: string | null
  decision_source: string | null
  explanation: string | null
}

export type AdminQueueResponse = {
  page: number
  page_size: number
  total: number
  review_count: number
  items: AdminQueueItem[]
}

export type AdminExtractedField = {
  field_name: string
  raw_value: string | null
  normalized_value: string | null
  page_number: number | null
  evidence_snippet: string | null
  ocr_supported: boolean
  vision_supported: boolean | null
  format_valid: boolean | null
  combined_confidence: number | null
  source: string
}

export type AdminDocument = {
  id: string
  doc_type: string
  original_filename: string
  mime_type: string
  detected_signature: string
  file_size_bytes: number
  page_count: number
  uploaded_at: string
  extraction_status: string
  detected_doc_type: string | null
  extraction_method: string | null
  overall_confidence: number | null
  ocr_mean_confidence: number | null
  pages_processed: number
  used_vision_verification: boolean
  extraction_mode: string | null
  error_message: string | null
  extracted_fields: AdminExtractedField[]
  pages: Array<{
    page_number: number
    extraction_method: string
    ocr_mean_confidence: number | null
    rotation_applied: number
    char_count: number
    status: string
  }>
}

export type AdminCheck = {
  check_code: string
  category: string
  status: string
  severity: string
  field_name: string | null
  source_a: string | null
  source_b: string | null
  value_a: string | null
  value_b: string | null
  normalized_a: string | null
  normalized_b: string | null
  match_result: string | null
  message: string
  created_at: string
}

export type AdminSubmissionDetail = {
  id: string
  display_id: string
  vendor_id: string
  version: number
  previous_submission_id: string | null
  status: string
  processing_stage: string
  current_attempt: number
  submitted_legal_name: string
  submitted_pan: string
  submitted_gstin: string
  submitted_cin: string
  submitted_account_number: string
  form_snapshot: Record<string, string>
  decision: string | null
  decision_source: string | null
  needs_human_review: boolean
  explanation: string | null
  vendor_message: string | null
  correction_fields: unknown[]
  submitted_at: string
  decided_at: string | null
  processing_error: string | null
  documents: AdminDocument[]
  validation_checks: AdminCheck[]
  approval_blocked: boolean
  approval_blockers: Array<{ check_code: string; message: string }>
  review_allowed: boolean
  can_reprocess: boolean
  masked: boolean
}

export type AdminAuditItem = {
  id: string
  vendor_id: string
  submission_id: string | null
  display_id: string | null
  event_type: string
  actor_type: string
  actor_id: string | null
  payload: Record<string, unknown>
  created_at: string
}

export type AdminAuditResponse = {
  page: number
  page_size: number
  total: number
  items: AdminAuditItem[]
}

export type AdminDashboard = {
  total_vendors: number
  vendors_this_month: number
  total_submissions: number
  avg_submissions_per_vendor: number
  approved: number
  approval_rate: number
  pending_reviews: number
  rejected: number
  rejected_pct: number
  processing_failed: number
  failed: number
  failed_ocr: number
  queue_count: number
  volume_last_7_days: Array<{ date: string; label: string; count: number }>
  volume_total: number
  status_distribution: {
    approved: number
    rejected: number
    processing_failed: number
    pending_reviews: number
    total: number
  }
  pending_review_items: Array<{
    id: string
    display_id: string
    submitted_legal_name: string
    version: number
    flagged_reason: string
    submitted_at: string
  }>
  alerts: Array<{
    kind: string
    title: string
    detail: string
    at: string | null
    submission_id: string
  }>
}

export type AdminVendorItem = {
  vendor_id: string
  current_status: string | null
  current_submission_id: string | null
  legal_name: string | null
  pan: string | null
  gstin: string | null
  cin: string | null
  bank_account_number: string | null
  ifsc: string | null
  approved_at: string | null
  approved_by: string | null
  source_submission_id: string | null
  approved: boolean
}

export type AdminVendorResponse = {
  page: number
  page_size: number
  total: number
  items: AdminVendorItem[]
}

export type RevealResponse = {
  submission_id: string
  fields: {
    account_number?: string
    pan?: string
  }
  expires_in: number
  reason: string
}
