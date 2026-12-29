import { apiRequest } from '../api/client'
import type {
  AdminAuditResponse,
  AdminDashboard,
  AdminQueueResponse,
  AdminSubmissionDetail,
  AdminVendorResponse,
  RevealResponse,
  SignedUrlResponse,
} from '../api/types'

export async function getAdminDashboard(): Promise<AdminDashboard> {
  return apiRequest<AdminDashboard>('/api/admin/dashboard')
}

export async function listAdminSubmissions(params: {
  page?: number
  pageSize?: number
  status?: string
  search?: string
  needsHumanReview?: boolean
  sort?: string
}): Promise<AdminQueueResponse> {
  const query = new URLSearchParams({
    page: String(params.page ?? 1),
    page_size: String(params.pageSize ?? 6),
    sort: params.sort ?? 'newest',
  })
  if (params.status) {
    query.set('status', params.status)
  }
  if (params.search) {
    query.set('search', params.search)
  }
  if (params.needsHumanReview !== undefined) {
    query.set('needs_human_review', String(params.needsHumanReview))
  }
  return apiRequest<AdminQueueResponse>(`/api/admin/submissions?${query.toString()}`)
}

export async function getAdminSubmission(submissionId: string): Promise<AdminSubmissionDetail> {
  return apiRequest<AdminSubmissionDetail>(`/api/admin/submissions/${submissionId}`)
}

export async function getAdminSubmissionAudit(submissionId: string, page = 1, pageSize = 50): Promise<AdminAuditResponse> {
  const query = new URLSearchParams({ page: String(page), page_size: String(pageSize) })
  return apiRequest<AdminAuditResponse>(`/api/admin/submissions/${submissionId}/audit?${query.toString()}`)
}

export async function listAdminAudit(params: {
  page?: number
  pageSize?: number
  eventType?: string
  search?: string
}): Promise<AdminAuditResponse> {
  const query = new URLSearchParams({
    page: String(params.page ?? 1),
    page_size: String(params.pageSize ?? 20),
  })
  if (params.eventType) {
    query.set('event_type', params.eventType)
  }
  if (params.search) {
    query.set('search', params.search)
  }
  return apiRequest<AdminAuditResponse>(`/api/admin/audit?${query.toString()}`)
}

export async function reviewAdminSubmission(
  submissionId: string,
  action: 'approve' | 'pending' | 'reject',
  note: string,
): Promise<AdminSubmissionDetail> {
  return apiRequest<AdminSubmissionDetail>(`/api/admin/submissions/${submissionId}/review`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action, note }),
  })
}

export async function revealAdminFields(submissionId: string, reason: string): Promise<RevealResponse> {
  return apiRequest<RevealResponse>(`/api/admin/submissions/${submissionId}/reveal`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ reason, fields: ['account_number', 'pan'] }),
  })
}

export async function reprocessAdminSubmission(submissionId: string): Promise<{ status: string; attempt: number }> {
  return apiRequest(`/api/admin/submissions/${submissionId}/reprocess`, { method: 'POST' })
}

export async function getAdminDocumentUrl(documentId: string): Promise<SignedUrlResponse> {
  return apiRequest<SignedUrlResponse>(`/api/admin/documents/${documentId}/url`)
}

export async function listAdminVendors(page = 1, pageSize = 20, search?: string): Promise<AdminVendorResponse> {
  const query = new URLSearchParams({ page: String(page), page_size: String(pageSize) })
  if (search) {
    query.set('search', search)
  }
  return apiRequest<AdminVendorResponse>(`/api/admin/vendors?${query.toString()}`)
}
