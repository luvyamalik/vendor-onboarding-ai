import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ApiError } from '../../api/client'
import type { AdminAuditItem, AdminSubmissionDetail } from '../../api/types'
import { EyeIcon } from '../../components/icons'
import { AdminPageHeader, StateCard } from '../../components/layout/AdminLayout'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { formatDateTime, maskAccountDisplay } from '../../lib/format'
import { getAdminSubmission, getAdminSubmissionAudit, revealAdminFields } from '../../services/admin'
import { useAuth } from '../../auth/AuthContext'

const REASONS = [
  'Verify beneficiary name & account continuity',
  'Investigate a validation mismatch',
  'Confirm duplicate-account evidence',
  'Compliance audit request',
]

export function AdminRevealPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { user } = useAuth()
  const [submission, setSubmission] = useState<AdminSubmissionDetail | null>(null)
  const [audit, setAudit] = useState<AdminAuditItem[]>([])
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [reason, setReason] = useState(REASONS[0])
  const [revealed, setRevealed] = useState<{ account_number?: string; pan?: string } | null>(null)
  const [secondsLeft, setSecondsLeft] = useState(0)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!id) return
    Promise.all([getAdminSubmission(id), getAdminSubmissionAudit(id)])
      .then(([detail, timeline]) => {
        setSubmission(detail)
        setAudit(timeline.items.filter((item) => item.event_type === 'sensitive_unmasked'))
        setError(null)
      })
      .catch((err: unknown) => {
        setError(err instanceof ApiError ? err.message : 'Unable to load sensitive-field controls.')
      })
      .finally(() => setLoading(false))
  }, [id])

  useEffect(() => {
    if (!revealed || secondsLeft <= 0) {
      if (secondsLeft <= 0) setRevealed(null)
      return
    }
    const timer = window.setTimeout(() => setSecondsLeft((value) => value - 1), 1000)
    return () => window.clearTimeout(timer)
  }, [revealed, secondsLeft])

  async function onReveal(event: FormEvent) {
    event.preventDefault()
    if (!id || !reason.trim()) {
      setError('A reveal reason is required.')
      return
    }
    setBusy(true)
    try {
      const result = await revealAdminFields(id, reason.trim())
      setRevealed(result.fields)
      setSecondsLeft(result.expires_in)
      const timeline = await getAdminSubmissionAudit(id)
      setAudit(timeline.items.filter((item) => item.event_type === 'sensitive_unmasked'))
      setError(null)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to reveal sensitive fields.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      <AdminPageHeader
        title="Sensitive field access control"
        description="Full bank account numbers and PAN identifiers are masked by default. Revealing them requires a documented compliance justification and automatically re-masks after 60 seconds."
      />
      {loading ? <StateCard>Loading masked fields…</StateCard> : null}
      {error ? <StateCard>{error}</StateCard> : null}
      {submission ? (
        <div className="space-y-6">
          <Card>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="text-[20px]">{submission.submitted_legal_name}</h2>
                <p className="font-mono text-[12px] text-secondary">
                  Submission {submission.display_id} · v{submission.version}
                </p>
              </div>
              <span className="rounded-full bg-surface-low px-3 py-1 text-[12px]">{revealed ? `Revealed · ${secondsLeft}s` : 'Masked'}</span>
            </div>
            <div className="mt-6 grid gap-4 md:grid-cols-2">
              <div className="rounded-[10px] bg-surface-low p-4">
                <p className="text-[12px] text-secondary">Bank Account Number ({submission.form_snapshot.ifsc})</p>
                <p className="mt-2 font-mono text-[18px]">
                  {revealed?.account_number ?? maskAccountDisplay(submission.submitted_account_number)}
                </p>
              </div>
              <div className="rounded-[10px] bg-surface-low p-4">
                <p className="text-[12px] text-secondary">Company PAN</p>
                <p className="mt-2 font-mono text-[18px]">{revealed?.pan ?? submission.submitted_pan}</p>
              </div>
            </div>
            <div className="mt-4 rounded-[10px] bg-warning-container p-4 text-[13px] text-on-warning-container">
              This reveal event, your admin ID ({user?.email}), timestamp, and reason will be permanently recorded in the immutable Audit History.
            </div>
            <form className="mt-4 space-y-4" onSubmit={(event) => void onReveal(event)}>
              <label className="block text-[13px] font-medium">
                Reason for access (Required)
                <select
                  className="mt-2 h-10 w-full rounded-[6px] border border-outline-variant bg-surface-lowest px-3 text-[14px]"
                  value={reason}
                  onChange={(event) => setReason(event.target.value)}
                  required
                >
                  {REASONS.map((item) => (
                    <option key={item} value={item}>
                      {item}
                    </option>
                  ))}
                </select>
              </label>
              <div className="flex flex-wrap justify-end gap-2">
                <Button type="button" variant="secondary" onClick={() => navigate(`/admin/submissions/${submission.id}`)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={busy}>
                  <EyeIcon />
                  Reveal sensitive fields (60s)
                </Button>
              </div>
            </form>
          </Card>

          <Card>
            <h2 className="text-[16px]">Recent sensitive-access audit log</h2>
            {audit.length === 0 ? (
              <p className="mt-3 text-[13px] text-secondary">No sensitive-field reveals are recorded for this submission.</p>
            ) : (
              <ul className="mt-3 space-y-3">
                {audit.map((item) => (
                  <li key={item.id} className="flex flex-col gap-1 sm:flex-row sm:justify-between">
                    <p className="text-[13px]">
                      Admin viewed masked fields for {submission.display_id}
                      {typeof item.payload.reason === 'string' ? ` · ${item.payload.reason}` : ''}
                    </p>
                    <p className="font-mono text-[12px] text-secondary">{formatDateTime(item.created_at)}</p>
                  </li>
                ))}
              </ul>
            )}
            <p className="mt-4 text-[13px]">
              <Link className="font-medium text-primary" to="/admin/audit">
                Open full audit history
              </Link>
            </p>
          </Card>
        </div>
      ) : null}
    </div>
  )
}
