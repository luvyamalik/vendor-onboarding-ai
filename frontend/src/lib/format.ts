const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

export function formatDateTime(value: string | null | undefined): string {
  if (!value) {
    return '—'
  }
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) {
    return value
  }
  const day = String(date.getDate()).padStart(2, '0')
  const month = MONTHS[date.getMonth()]
  const year = date.getFullYear()
  const hours = String(date.getHours()).padStart(2, '0')
  const minutes = String(date.getMinutes()).padStart(2, '0')
  return `${day} ${month} ${year}, ${hours}:${minutes}`
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) {
    return `${bytes} B`
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`
  }
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export function maskAccountDisplay(value: string | null | undefined): string {
  if (!value) {
    return '—'
  }
  const digits = value.replace(/\D/g, '')
  const lastFour = digits.slice(-4) || value.slice(-4)
  return `•••• •••• ${lastFour}`
}

export function initialsFromEmail(email: string): string {
  const local = email.split('@')[0] ?? email
  const parts = local.split(/[._-]/).filter(Boolean)
  if (parts.length >= 2) {
    return `${parts[0][0] ?? ''}${parts[1][0] ?? ''}`.toUpperCase()
  }
  return local.slice(0, 2).toUpperCase()
}

export function statusLabel(status: string): string {
  const labels: Record<string, string> = {
    uploading: 'Uploading',
    upload_failed: 'Upload failed',
    queued: 'Queued',
    processing: 'Processing',
    approved: 'Approved',
    pending: 'Pending',
    rejected: 'Rejected',
    failed: 'Failed',
  }
  return labels[status] ?? status
}

export function stageLabel(stage: string): string {
  const labels: Record<string, string> = {
    queued: 'Queued',
    extracting: 'Extracting',
    interpreting: 'Interpreting',
    validating: 'Validating',
    deciding: 'Deciding',
    completed: 'Completed',
  }
  return labels[stage] ?? stage
}

export function docTypeLabel(docType: string): string {
  const labels: Record<string, string> = {
    pan_card: 'PAN card',
    gst_certificate: 'GST certificate',
    incorporation_certificate: 'Certificate of incorporation',
    bank_proof: 'Bank proof',
  }
  return labels[docType] ?? docType
}

export function extractionStatusLabel(status: string | null | undefined): string {
  const labels: Record<string, string> = {
    unavailable: 'Extraction unavailable',
    success: 'Extraction completed',
    low_confidence: 'Extraction completed with low confidence',
    failed: 'Extraction failed',
  }
  return labels[status ?? 'unavailable'] ?? status ?? 'Extraction unavailable'
}

export function fieldLabel(fieldName: string): string {
  const labels: Record<string, string> = {
    legal_name: 'Legal name',
    pan: 'PAN',
    gstin: 'GSTIN',
    cin: 'CIN',
    account_holder: 'Account holder',
    account_number: 'Account number',
    ifsc: 'IFSC',
  }
  return labels[fieldName] ?? fieldName
}

export function formatConfidence(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return '—'
  }
  return `${Math.round(value * 100)}%`
}
