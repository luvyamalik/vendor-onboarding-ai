import type { SubmissionFileField, SubmissionFiles } from '../api/types'

export const MAX_UPLOAD_BYTES = 5 * 1024 * 1024

export type FileUploadState = 'idle' | 'selected' | 'uploading' | 'completed' | 'failed'

export type FileUploadProgress = {
  percent: number
  state: FileUploadState
}

export function validateUploadFile(file: File): string | null {
  const name = file.name.toLowerCase()
  const allowed = name.endsWith('.pdf') || name.endsWith('.png') || name.endsWith('.jpg') || name.endsWith('.jpeg')
  if (!allowed) {
    return 'Use a PDF, PNG, or JPG file.'
  }
  if (file.size > MAX_UPLOAD_BYTES) {
    return 'Each file must be 5 MB or smaller.'
  }
  return null
}

export function allocateFileProgress(
  files: Partial<SubmissionFiles>,
  loaded: number,
  total: number,
  failed = false,
): Record<SubmissionFileField, FileUploadProgress> {
  const order: SubmissionFileField[] = ['pan_card', 'gst_certificate', 'incorporation_certificate', 'bank_proof']
  const sizes = order.map((field) => files[field]?.size ?? 0)
  const fileBytes = sizes.reduce((sum, size) => sum + size, 0)
  const overhead = Math.max(0, total - fileBytes)
  let remaining = Math.max(0, loaded - overhead)
  const result = {} as Record<SubmissionFileField, FileUploadProgress>

  order.forEach((field, index) => {
    const size = sizes[index]
    if (!files[field] || size <= 0) {
      result[field] = { percent: 0, state: 'idle' }
      return
    }
    const sent = Math.min(size, remaining)
    remaining = Math.max(0, remaining - size)
    const percent = Math.min(100, Math.round((sent / size) * 100))
    if (failed) {
      result[field] = { percent, state: 'failed' }
      return
    }
    result[field] = {
      percent,
      state: percent >= 100 ? 'completed' : 'uploading',
    }
  })

  return result
}
