import { statusLabel } from '../../lib/format'

const STATUS_STYLES: Record<string, string> = {
  approved: 'bg-success-container text-on-success-container',
  pending: 'bg-warning-container text-on-warning-container',
  rejected: 'bg-error-container text-on-error-container',
  failed: 'bg-error-container text-on-error-container',
  upload_failed: 'bg-error-container text-on-error-container',
  processing: 'bg-info-container text-on-info-container',
  queued: 'bg-info-container text-on-info-container',
  uploading: 'bg-info-container text-on-info-container',
}

export function StatusBadge({ status }: { status: string }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[12px] font-medium ${STATUS_STYLES[status] ?? 'bg-surface-low text-on-surface-variant'}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current" />
      {statusLabel(status)}
    </span>
  )
}

export function CountBadge({ value }: { value: number }) {
  if (value <= 0) {
    return null
  }
  return (
    <span className="ml-auto inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-warning-container px-1.5 text-[12px] font-semibold text-on-warning-container">
      {value}
    </span>
  )
}
