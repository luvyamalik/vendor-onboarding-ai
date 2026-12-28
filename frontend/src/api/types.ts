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
