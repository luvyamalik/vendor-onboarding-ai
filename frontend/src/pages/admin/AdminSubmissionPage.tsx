import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ApiError } from '../../api/client'
import type { AdminAuditItem, AdminDocument, AdminSubmissionDetail } from '../../api/types'
import { AdminPageHeader, StateCard } from '../../components/layout/AdminLayout'
import { StatusBadge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import {
  docTypeLabel,
  fieldLabel,
  formatConfidence,
  formatDateTime,
  maskAccountDisplay,
} from '../../lib/format'
import {
  getAdminDocumentUrl,
  getAdminSubmission,
  getAdminSubmissionAudit,
  reprocessAdminSubmission,
  reviewAdminSubmission,
} from '../../services/admin'

export function AdminSubmissionPage() {
  const { id } = useParams()
  const [submission, setSubmission] = useState<AdminSubmissionDetail | null>(null)
  const [audit, setAudit] = useState<AdminAuditItem[]>([])
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [note, setNote] = useState('')
  const [actionError, setActionError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [preview, setPreview] = useState<{ url: string; mime: string; title: string } | null>(null)

  async function load() {
    if (!id) return
    setLoading(true)
    try {
      const [detail, timeline] = await Promise.all([getAdminSubmission(id), getAdminSubmissionAudit(id)])
      setSubmission(detail)
      setAudit(timeline.items)
      setError(null)
    } catch (err) {
      setSubmission(null)
      setError(err instanceof ApiError ? err.message : 'Unable to load this submission.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void load()
  }, [id])

  const extractionRows = useMemo(() => {
    if (!submission) return []
    return submission.documents.flatMap((document) =>
      document.extracted_fields.map((field) => ({
        key: `${document.id}-${field.field_name}`,
        field: `${docTypeLabel(document.doc_type)} · ${fieldLabel(field.field_name)}`,
        original: field.raw_value || '—',
        normalized: field.normalized_value || '—',
        confidence: field.combined_confidence,
        valid: field.format_valid,
      })),
    )
  }, [submission])

  const blockingChecks = submission?.validation_checks.filter((check) => check.status === 'fail' || check.status === 'needs_review') ?? []
  const passedChecks = submission?.validation_checks.filter((check) => check.status === 'pass') ?? []

  async function openPreview(document: AdminDocument) {
    try {
      const signed = await getAdminDocumentUrl(document.id)
      setPreview({ url: signed.url, mime: document.mime_type, title: document.original_filename })
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : 'Unable to open the document preview.')
    }
  }

  async function submitReview(action: 'approve' | 'pending' | 'reject') {
    if (!id) return
    if (!note.trim()) {
      setActionError('Reviewer note is required.')
      return
    }
    setBusy(true)
    setActionError(null)
    try {
      const updated = await reviewAdminSubmission(id, action, note.trim())
      setSubmission(updated)
      const timeline = await getAdminSubmissionAudit(id)
      setAudit(timeline.items)
      setNote('')
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : 'Unable to record the review decision.')
    } finally {
      setBusy(false)
    }
  }

  async function reprocess() {
    if (!id) return
    setBusy(true)
    setActionError(null)
    try {
      await reprocessAdminSubmission(id)
      await load()
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : 'Unable to reprocess this submission.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      <AdminPageHeader
        title={submission?.submitted_legal_name ?? 'Submission review'}
        description="Inspect extracted evidence, validation results, and the immutable audit timeline before issuing a decision."
        aside={
          submission ? (
            <Link to={`/admin/submissions/${submission.id}/reveal`}>
              <Button type="button" variant="secondary">
                Reveal sensitive data
              </Button>
            </Link>
          ) : null
        }
      />

      {loading ? <StateCard>Loading submission evidence…</StateCard> : null}
      {error ? <StateCard>{error}</StateCard> : null}

      {submission ? (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center gap-3">
            <StatusBadge status={submission.status} />
            {submission.needs_human_review ? (
              <span className="rounded-full bg-error-container px-2.5 py-1 text-[12px] text-on-error-container">Human review required</span>
            ) : null}
            <p className="font-mono text-[12px] text-secondary">
              ID: {submission.display_id} · Version: v{submission.version} · Submitted: {formatDateTime(submission.submitted_at)}
            </p>
            {submission.can_reprocess ? (
              <Button type="button" variant="secondary" className="ml-auto" disabled={busy} onClick={() => void reprocess()}>
                Jump to reprocess
              </Button>
            ) : null}
          </div>

          <Card>
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-[16px]">A. Company information</h2>
              <Link className="text-[13px] font-medium text-primary" to={`/admin/submissions/${submission.id}/reveal`}>
                Request sensitive field reveal
              </Link>
            </div>
            <div className="grid gap-4 md:grid-cols-3">
              <Info label="Legal company name" value={submission.form_snapshot.legal_name} />
              <Info label="PAN (Masked)" value={submission.submitted_pan} mono />
              <Info label="GSTIN" value={submission.submitted_gstin} mono />
              <Info label="CIN" value={submission.submitted_cin} mono />
              <Info label="Registered address" value={submission.form_snapshot.registered_address} />
              <Info label="Contact details" value={`${submission.form_snapshot.contact_name ?? ''} · ${submission.form_snapshot.email ?? ''}`} />
              <Info label="Bank account holder" value={submission.form_snapshot.account_holder_name} />
              <Info label="IFSC" value={submission.form_snapshot.ifsc} mono />
              <Info label="Bank account (Masked)" value={maskAccountDisplay(submission.submitted_account_number)} mono />
            </div>
          </Card>

          <Card>
            <h2 className="mb-4 text-[16px]">B. Document review</h2>
            {submission.documents.length === 0 ? (
              <p className="text-[13px] text-secondary">No stored documents are available for this submission.</p>
            ) : (
              <div className="grid gap-4 md:grid-cols-2">
                {submission.documents.map((document) => (
                  <div
                    key={document.id}
                    className={`rounded-[10px] border p-4 ${document.doc_type === 'bank_proof' && submission.needs_human_review ? 'border-primary' : 'border-outline-variant'}`}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <p className="font-medium">{docTypeLabel(document.doc_type)}</p>
                        <p className="font-mono text-[12px] text-secondary">{document.original_filename}</p>
                      </div>
                      <span className="rounded-full bg-surface-low px-2 py-1 text-[12px]">{document.extraction_status}</span>
                    </div>
                    <p className="mt-3 text-[13px] text-secondary">
                      Detected type: {document.detected_doc_type ?? '—'} · Confidence {formatConfidence(document.overall_confidence)}
                    </p>
                    <p className="text-[13px] text-secondary">
                      Method: {document.extraction_method ?? '—'} · OCR {formatConfidence(document.ocr_mean_confidence)} · Mode {document.extraction_mode ?? '—'}
                    </p>
                    <Button type="button" variant="secondary" className="mt-3 h-8 px-3 text-[12px]" onClick={() => void openPreview(document)}>
                      Preview document
                    </Button>
                  </div>
                ))}
              </div>
            )}
            {preview ? (
              <div className="mt-4 rounded-[10px] border border-outline-variant p-4">
                <div className="mb-3 flex items-center justify-between">
                  <p className="text-[13px] font-medium">{preview.title}</p>
                  <button type="button" className="text-[13px] text-secondary" onClick={() => setPreview(null)}>
                    Close preview
                  </button>
                </div>
                {preview.mime.startsWith('image/') ? (
                  <img src={preview.url} alt={preview.title} className="max-h-[420px] w-full object-contain" />
                ) : (
                  <iframe title={preview.title} src={preview.url} className="h-[420px] w-full rounded-[6px] border border-outline-variant" />
                )}
              </div>
            ) : null}
          </Card>

          <Card className="overflow-hidden p-0">
            <div className="flex items-center justify-between px-6 py-4">
              <h2 className="text-[16px]">C. Extraction results</h2>
              <p className="text-[12px] text-secondary">Sensitive values masked by default</p>
            </div>
            {extractionRows.length === 0 ? (
              <p className="px-6 pb-6 text-[13px] text-secondary">Extraction results are not available yet.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="min-w-full text-left text-[13px]">
                  <thead className="bg-surface-low text-secondary">
                    <tr>
                      <th className="px-6 py-2 font-medium">Field</th>
                      <th className="px-6 py-2 font-medium">Original value</th>
                      <th className="px-6 py-2 font-medium">Normalized value</th>
                      <th className="px-6 py-2 font-medium">Confidence</th>
                      <th className="px-6 py-2 font-medium">Validation</th>
                    </tr>
                  </thead>
                  <tbody>
                    {extractionRows.map((row) => (
                      <tr key={row.key} className="border-t border-outline-variant">
                        <td className="px-6 py-3">{row.field}</td>
                        <td className="px-6 py-3 font-mono">{row.original}</td>
                        <td className="px-6 py-3 font-mono">{row.normalized}</td>
                        <td className="px-6 py-3">{formatConfidence(row.confidence)}</td>
                        <td className="px-6 py-3">{row.valid === false ? 'Format invalid' : row.valid ? 'Format valid' : '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>

          <div className="grid gap-4 xl:grid-cols-[1.4fr_0.8fr]">
            <Card>
              <h2 className="mb-4 text-[16px]">D. Validation results</h2>
              {submission.validation_checks.length === 0 ? (
                <p className="text-[13px] text-secondary">Validation checks have not been stored for this attempt.</p>
              ) : (
                <div className="space-y-3">
                  {blockingChecks.map((check) => (
                    <div
                      key={check.check_code}
                      className={`rounded-[10px] p-3 ${check.status === 'fail' && check.severity === 'reject' ? 'bg-error-container' : 'bg-warning-container'}`}
                    >
                      <p className="text-[13px] font-medium">{check.check_code}</p>
                      <p className="mt-1 text-[13px]">{check.message}</p>
                      <p className="mt-1 font-mono text-[12px]">
                        Original: {check.value_a ?? '—'} vs {check.value_b ?? '—'}
                      </p>
                      <p className="mt-1 font-mono text-[12px]">
                        Normalized: {check.normalized_a ?? '—'} vs {check.normalized_b ?? '—'} · {check.match_result ?? check.status}
                      </p>
                    </div>
                  ))}
                  {passedChecks.slice(0, 6).map((check) => (
                    <div key={check.check_code} className="rounded-[10px] bg-surface-low p-3">
                      <p className="text-[13px] font-medium">{check.check_code}</p>
                      <p className="mt-1 text-[13px] text-secondary">{check.message}</p>
                      <p className="mt-1 font-mono text-[12px] text-secondary">
                        Original: {check.value_a ?? '—'} vs {check.value_b ?? '—'}
                      </p>
                      <p className="mt-1 font-mono text-[12px] text-secondary">
                        Normalized: {check.normalized_a ?? '—'} vs {check.normalized_b ?? '—'}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </Card>
            <Card>
              <h2 className="text-[16px]">E. Decision information</h2>
              <p className="mt-3 text-[13px] text-secondary">Automated decision</p>
              <p className="mt-1 text-[14px]">{submission.explanation ?? 'No decision explanation is available yet.'}</p>
              <p className="mt-3 text-[13px] text-secondary">Vendor message</p>
              <p className="mt-1 whitespace-pre-wrap text-[14px]">{submission.vendor_message ?? '—'}</p>
              <p className="mt-3 text-[13px] text-secondary">
                Source: {submission.decision_source ?? '—'} · Attempt {submission.current_attempt}
              </p>
            </Card>
          </div>

          <Card>
            <div className="mb-3 flex items-center justify-between gap-3">
              <h2 className="text-[16px]">F. Admin review panel</h2>
              {submission.approval_blocked ? (
                <span className="rounded-full bg-error-container px-2 py-1 text-[12px] text-on-error-container">
                  Approval locked if non-overridable failures remain
                </span>
              ) : null}
            </div>
            {submission.approval_blockers.length > 0 ? (
              <ul className="mb-3 list-disc space-y-1 pl-5 text-[13px] text-on-error-container">
                {submission.approval_blockers.map((item) => (
                  <li key={item.check_code}>{item.message}</li>
                ))}
              </ul>
            ) : null}
            {submission.review_allowed ? (
              <>
                <label className="block text-[13px] font-medium" htmlFor="review-note">
                  Reviewer note (Required)
                </label>
                <textarea
                  id="review-note"
                  className="mt-2 min-h-24 w-full rounded-[6px] border border-outline-variant p-3 text-[14px] outline-none focus:border-primary"
                  placeholder="Document findings, correction request, or rejection reason..."
                  value={note}
                  onChange={(event) => setNote(event.target.value)}
                />
                {actionError ? <p className="mt-2 text-[13px] text-error">{actionError}</p> : null}
                <div className="mt-4 flex flex-wrap justify-end gap-2">
                  <Button type="button" variant="secondary" disabled={busy || submission.approval_blocked || !note.trim()} onClick={() => void submitReview('approve')}>
                    Approve
                  </Button>
                  <Button type="button" variant="secondary" disabled={busy || !note.trim()} onClick={() => void submitReview('pending')}>
                    Request corrections
                  </Button>
                  <Button type="button" className="bg-error hover:bg-error" disabled={busy || !note.trim()} onClick={() => void submitReview('reject')}>
                    Reject submission
                  </Button>
                </div>
              </>
            ) : (
              <p className="text-[13px] text-secondary">
                Review actions are available after a pending or rejected decision. Current status: {submission.status}.
              </p>
            )}
          </Card>

          <Card>
            <h2 className="mb-4 text-[16px]">G. Audit timeline</h2>
            {audit.length === 0 ? (
              <p className="text-[13px] text-secondary">No audit events are recorded for this submission.</p>
            ) : (
              <ol className="space-y-3">
                {audit.map((event) => (
                  <li key={event.id} className="flex flex-col gap-1 border-l-2 border-outline-variant pl-4 sm:flex-row sm:justify-between">
                    <p className="text-[13px]">
                      <span className="font-medium">{event.event_type}</span>
                      <span className="text-secondary"> — {event.actor_type}</span>
                    </p>
                    <p className="font-mono text-[12px] text-secondary">{formatDateTime(event.created_at)}</p>
                  </li>
                ))}
              </ol>
            )}
          </Card>
        </div>
      ) : null}
    </div>
  )
}

function Info({ label, value, mono = false }: { label: string; value?: string; mono?: boolean }) {
  return (
    <div>
      <p className="text-[12px] text-secondary">{label}</p>
      <p className={`mt-1 text-[14px] ${mono ? 'font-mono' : ''}`}>{value || '—'}</p>
    </div>
  )
}
