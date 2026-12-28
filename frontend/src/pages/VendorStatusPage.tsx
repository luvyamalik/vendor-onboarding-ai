import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ApiError } from '../api/client'
import type { DocumentMeta, SubmissionDetail } from '../api/types'
import { PageHeader } from '../components/layout/VendorLayout'
import { StatusBadge } from '../components/ui/Badge'
import { Card } from '../components/ui/Card'
import { parseCorrectionFields } from '../lib/corrections'
import {
  docTypeLabel,
  extractionStatusLabel,
  fieldLabel,
  formatBytes,
  formatConfidence,
  formatDateTime,
  maskAccountDisplay,
  stageLabel,
} from '../lib/format'
import { getCurrentSubmission, getDocumentUrl, getSubmission } from '../services/submissions'

const ACTIVE = new Set(['uploading', 'queued', 'processing'])
const STAGES = ['queued', 'extracting', 'interpreting', 'validating', 'deciding', 'completed']

export function VendorStatusPage() {
  const [params] = useSearchParams()
  const requestedId = params.get('id')
  const [submission, setSubmission] = useState<SubmissionDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError(null)
    setSubmission(null)

    async function load() {
      try {
        const payload = requestedId ? await getSubmission(requestedId) : await getCurrentSubmission()
        if (!cancelled) {
          setSubmission(payload)
          setError(null)
          setLoading(false)
        }
        return payload
      } catch (err) {
        if (!cancelled) {
          setSubmission(null)
          setError(err instanceof ApiError ? err.message : 'Unable to load submission status.')
          setLoading(false)
        }
        return null
      }
    }

    async function poll() {
      const payload = await load()
      if (!cancelled && payload && ACTIVE.has(payload.status)) {
        timer = window.setTimeout(() => {
          void poll()
        }, 2000)
      }
    }

    let timer: number | undefined
    void poll()

    return () => {
      cancelled = true
      if (timer) {
        window.clearTimeout(timer)
      }
    }
  }, [requestedId])

  const corrections = parseCorrectionFields(submission?.correction_fields ?? [])
  const stageIndex = submission ? Math.max(0, STAGES.indexOf(submission.processing_stage)) : 0

  return (
    <div>
      <PageHeader
        title="Submission status"
        description="Verification progress and submitted entity data for your active submission."
        aside={
          submission ? (
            <p className="break-all font-mono text-[12px] text-secondary">
              {submission.id} · v{submission.version}
            </p>
          ) : null
        }
      />

      {loading && !submission && !error ? (
        <Card>
          <p className="text-[14px] text-on-surface-variant">Loading submission status…</p>
        </Card>
      ) : null}

      {error ? (
        <Card>
          <p className="text-[14px] text-on-error-container">{error}</p>
          <p className="mt-3 text-[13px]">
            <Link className="font-medium text-primary" to="/vendor/submit">
              Start a document submission
            </Link>
          </p>
        </Card>
      ) : null}

      {submission ? (
        <div className="space-y-6">
          <Card>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-[16px]">{ACTIVE.has(submission.status) ? 'Documents being processed' : 'Current decision'}</h2>
                <p className="mt-1 text-[13px] text-on-surface-variant">
                  Stage: {stageLabel(submission.processing_stage)}
                </p>
              </div>
              <StatusBadge status={submission.status} />
            </div>
            <div className="mt-4 grid gap-4 lg:grid-cols-2">
              <div>
                <p className="text-[12px] font-medium text-secondary">Current status explanation</p>
                <p className="mt-1 text-[14px]">{submission.vendor_message ?? 'No vendor message is available yet.'}</p>
              </div>
              <div className="rounded-[10px] bg-surface-low p-4">
                <p className="text-[12px] font-medium text-secondary">Next steps</p>
                <p className="mt-1 text-[14px]">
                  {submission.status === 'pending' || submission.status === 'upload_failed'
                    ? 'Review the correction items and resubmit the required details and documents.'
                    : ACTIVE.has(submission.status)
                      ? 'No action is required from you right now. This page refreshes while verification is in progress.'
                      : 'No further vendor action is required for this submission.'}
                </p>
              </div>
            </div>
          </Card>

          <div className="grid gap-4 lg:grid-cols-[1.4fr_0.8fr]">
            <Card>
              <div className="mb-4 flex items-center justify-between">
                <h2 className="text-[16px]">Processing timeline</h2>
                <p className="text-[12px] text-secondary">
                  Step {Math.min(stageIndex + 1, STAGES.length)} of {STAGES.length}
                </p>
              </div>
              <ol className="space-y-4">
                {STAGES.map((stage, index) => {
                  const done = index < stageIndex || submission.processing_stage === 'completed'
                  const current = stage === submission.processing_stage
                  return (
                    <li key={stage} className="flex gap-3">
                      <span
                        className={`mt-0.5 inline-flex h-6 w-6 items-center justify-center rounded-full text-[12px] ${
                          done ? 'bg-success-container text-on-success-container' : current ? 'bg-info-container text-on-info-container' : 'bg-surface-low text-secondary'
                        }`}
                      >
                        {index + 1}
                      </span>
                      <div>
                        <p className="text-[14px] font-medium">{stageLabel(stage)}</p>
                        <p className="text-[13px] text-on-surface-variant">
                          {current ? 'Current processing stage' : done ? 'Completed' : 'Waiting'}
                        </p>
                      </div>
                    </li>
                  )
                })}
              </ol>
            </Card>

            <Card>
              <h2 className="mb-4 text-[16px]">Submission details</h2>
              <dl className="space-y-3 text-[13px]">
                <Detail label="Submission ID" value={submission.id} mono />
                <Detail label="Package version" value={`v${submission.version}`} />
                <Detail label="Legal name" value={submission.submitted_legal_name} />
                <Detail label="PAN" value={submission.submitted_pan} mono />
                <Detail label="GSTIN" value={submission.submitted_gstin} mono />
                <Detail label="CIN" value={submission.submitted_cin} mono />
                <Detail label="Bank account" value={maskAccountDisplay(submission.submitted_account_number)} mono />
              </dl>
            </Card>
          </div>

          {corrections.length > 0 ? (
            <Card>
              <h2 className="mb-3 text-[16px]">Correction items</h2>
              <ul className="space-y-3">
                {corrections.map((item) => (
                  <li key={`${item.field}-${item.reason}`} className="rounded-[10px] bg-warning-container px-4 py-3">
                    <p className="text-[13px] font-medium text-on-warning-container">{item.field}</p>
                    <p className="text-[13px] text-on-warning-container">{item.reason}</p>
                    <p className="text-[13px] text-on-warning-container">{item.action}</p>
                  </li>
                ))}
              </ul>
              <p className="mt-4">
                <Link className="text-[14px] font-medium text-primary" to="/vendor/resubmit">
                  Resubmit corrected details
                </Link>
              </p>
            </Card>
          ) : null}

          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-[16px]">Uploaded documents</h2>
              <p className="text-[12px] text-secondary">{submission.documents.length} documents attached</p>
            </div>
            {submission.documents.length === 0 ? (
              <Card>
                <p className="text-[13px] text-on-surface-variant">No documents are attached to this submission.</p>
              </Card>
            ) : (
              submission.documents.map((document) => (
                <DocumentExtractionCard key={document.id} document={document} />
              ))
            )}
          </div>
        </div>
      ) : null}
    </div>
  )
}

function Detail({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="flex items-start justify-between gap-4">
      <dt className="text-secondary">{label}</dt>
      <dd className={`text-right ${mono ? 'font-mono' : ''}`}>{value}</dd>
    </div>
  )
}

function extractionTone(status: string): string {
  if (status === 'failed') {
    return 'text-on-error-container'
  }
  if (status === 'unavailable') {
    return 'text-secondary'
  }
  if (status === 'low_confidence') {
    return 'text-on-warning-container'
  }
  return 'text-on-success-container'
}

function DocumentExtractionCard({ document }: { document: DocumentMeta }) {
  const status = document.extraction_status || 'unavailable'
  const completed = status === 'success' || status === 'low_confidence'
  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-[14px] font-medium">{docTypeLabel(document.doc_type)}</p>
          <p className="mt-1 break-all text-[13px]">{document.original_filename}</p>
          <p className="mt-1 font-mono text-[12px] text-secondary">
            {formatBytes(document.file_size_bytes)} · {document.page_count} pages · {formatDateTime(document.uploaded_at)}
          </p>
        </div>
        <p className={`text-[13px] font-medium ${extractionTone(status)}`}>{extractionStatusLabel(status)}</p>
      </div>

      {status === 'unavailable' ? (
        <p className="mt-3 text-[13px] text-on-surface-variant">
          Extraction results are not available yet. This file is stored, and processing has not produced a result.
        </p>
      ) : null}

      {status === 'failed' ? (
        <p className="mt-3 text-[13px] text-on-error-container">
          Extraction failed for this document. No extracted field values are available.
        </p>
      ) : null}

      {completed || status === 'failed' ? (
        <dl className="mt-4 grid gap-2 text-[13px] md:grid-cols-3">
          <div>
            <dt className="text-secondary">Detected type</dt>
            <dd>{document.detected_doc_type ? docTypeLabel(document.detected_doc_type) : '—'}</dd>
          </div>
          <div>
            <dt className="text-secondary">Method</dt>
            <dd className="font-mono">{document.extraction_method ?? '—'}</dd>
          </div>
          <div>
            <dt className="text-secondary">Overall confidence</dt>
            <dd className="font-mono">{formatConfidence(document.overall_confidence)}</dd>
          </div>
        </dl>
      ) : null}

      {completed && document.extracted_fields.length > 0 ? (
        <div className="mt-4 overflow-x-auto">
          <table className="min-w-full text-left text-[13px]">
            <thead className="border-y border-outline-variant bg-surface-low text-[12px] text-secondary">
              <tr>
                <th className="px-3 py-2 font-medium">Field</th>
                <th className="px-3 py-2 font-medium">Value</th>
                <th className="px-3 py-2 font-medium">Confidence</th>
                <th className="px-3 py-2 font-medium">Format</th>
              </tr>
            </thead>
            <tbody>
              {document.extracted_fields.map((field) => (
                <tr key={field.field_name} className="border-b border-outline-variant last:border-0">
                  <td className="px-3 py-2">{fieldLabel(field.field_name)}</td>
                  <td className="px-3 py-2 font-mono">{field.value ?? '—'}</td>
                  <td className="px-3 py-2 font-mono">{formatConfidence(field.confidence)}</td>
                  <td className="px-3 py-2">
                    {field.format_valid === null ? '—' : field.format_valid ? 'Valid' : 'Invalid'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      <button
        type="button"
        className="mt-3 text-[13px] font-medium text-primary"
        onClick={() => {
          void getDocumentUrl(document.id).then((payload) => {
            window.open(payload.url, '_blank', 'noopener,noreferrer')
          })
        }}
      >
        View document
      </button>
    </Card>
  )
}
