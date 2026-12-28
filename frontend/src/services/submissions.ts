import { apiRequest, apiUpload, type UploadProgressEvent } from '../api/client'
import {
  SUBMISSION_FILE_FIELDS,
  SUBMISSION_FORM_FIELDS,
  type SignedUrlResponse,
  type SubmissionAccepted,
  type SubmissionDetail,
  type SubmissionFiles,
  type SubmissionFormValues,
  type SubmissionHistory,
} from '../api/types'

function buildPacket(form: SubmissionFormValues, files: SubmissionFiles): FormData {
  const body = new FormData()
  for (const field of SUBMISSION_FORM_FIELDS) {
    body.append(field, form[field])
  }
  for (const field of SUBMISSION_FILE_FIELDS) {
    body.append(field, files[field])
  }
  return body
}

export async function createSubmission(
  form: SubmissionFormValues,
  files: SubmissionFiles,
  idempotencyKey: string,
  onProgress?: (event: UploadProgressEvent) => void,
): Promise<SubmissionAccepted> {
  return apiUpload<SubmissionAccepted>('/api/vendor/submissions', buildPacket(form, files), {
    headers: { 'Idempotency-Key': idempotencyKey },
    onProgress,
  })
}

export async function resubmitSubmission(
  submissionId: string,
  form: SubmissionFormValues,
  files: SubmissionFiles,
  idempotencyKey: string,
  onProgress?: (event: UploadProgressEvent) => void,
): Promise<SubmissionAccepted> {
  return apiUpload<SubmissionAccepted>(`/api/vendor/submissions/${submissionId}/resubmit`, buildPacket(form, files), {
    headers: { 'Idempotency-Key': idempotencyKey },
    onProgress,
  })
}

export async function getCurrentSubmission(): Promise<SubmissionDetail> {
  return apiRequest<SubmissionDetail>('/api/vendor/submissions/current')
}

export async function getSubmission(submissionId: string): Promise<SubmissionDetail> {
  return apiRequest<SubmissionDetail>(`/api/vendor/submissions/${submissionId}`)
}

export async function listSubmissions(page = 1, pageSize = 20): Promise<SubmissionHistory> {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  })
  return apiRequest<SubmissionHistory>(`/api/vendor/submissions?${params.toString()}`)
}

export async function getDocumentUrl(documentId: string): Promise<SignedUrlResponse> {
  return apiRequest<SignedUrlResponse>(`/api/vendor/documents/${documentId}/url`)
}
