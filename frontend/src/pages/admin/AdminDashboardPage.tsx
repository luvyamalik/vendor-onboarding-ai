import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ApiError } from '../../api/client'
import type { AdminDashboard } from '../../api/types'
import { AdminPageHeader, StateCard } from '../../components/layout/AdminLayout'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { formatDateTime } from '../../lib/format'
import { getAdminDashboard } from '../../services/admin'

export function AdminDashboardPage() {
  const [data, setData] = useState<AdminDashboard | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    getAdminDashboard()
      .then((payload) => {
        setData(payload)
        setError(null)
      })
      .catch((err: unknown) => {
        setData(null)
        setError(err instanceof ApiError ? err.message : 'Unable to load the operations overview.')
      })
      .finally(() => setLoading(false))
  }, [])

  const maxVolume = Math.max(1, ...(data?.volume_last_7_days.map((item) => item.count) ?? [1]))
  const distributionTotal = data?.status_distribution.total || 0

  return (
    <div>
      <AdminPageHeader
        title="Operations overview"
        description="Live compliance throughput, pending human reviews, and automated verification health."
      />

      {loading ? <StateCard>Loading operations overview…</StateCard> : null}
      {error ? <StateCard>{error}</StateCard> : null}
      {!loading && !error && data && data.total_submissions === 0 ? (
        <StateCard>No submissions have been recorded yet.</StateCard>
      ) : null}

      {data ? (
        <div className="space-y-6">
          <div>
            <div className="mb-3 flex items-center justify-between">
              <p className="text-[12px] font-semibold tracking-[0.3px] text-secondary">BUSINESS METRICS</p>
              <p className="text-[12px] text-secondary">All-time</p>
            </div>
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              <MetricCard label="Total Vendors" value={data.total_vendors} hint={`+${data.vendors_this_month} this month`} hintClass="text-success" />
              <MetricCard label="Total Submissions" value={data.total_submissions} hint={`${data.avg_submissions_per_vendor} avg / vendor`} />
              <MetricCard label="Approved" value={data.approved} hint={`${data.approval_rate}% approval rate`} hintClass="text-success" />
            </div>
          </div>

          <div>
            <div className="mb-3 flex items-center justify-between">
              <p className="text-[12px] font-semibold tracking-[0.3px] text-secondary">OPERATIONAL METRICS</p>
              <p className="text-[12px] text-secondary">Active queue</p>
            </div>
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              <Link to="/admin/queue?filter=needs_human_review" className="block rounded-[10px] border-2 border-warning bg-surface-lowest p-5">
                <p className="text-[13px] text-secondary">Pending Reviews</p>
                <p className="mt-2 font-heading text-[28px]">{data.pending_reviews}</p>
                <p className="mt-2 text-[13px] font-medium text-primary">Review queue →</p>
              </Link>
              <MetricCard label="Rejected" value={data.rejected} hint={`${data.rejected_pct}% of total`} />
              <MetricCard
                label="Processing / Failed"
                value={data.processing_failed}
                hint={`${data.failed_ocr} failed OCR checks`}
                hintClass="text-error"
              />
            </div>
          </div>

          <div className="grid gap-4 xl:grid-cols-[1.4fr_0.8fr]">
            <Card>
              <div className="mb-4 flex items-center justify-between">
                <div>
                  <h2 className="text-[16px]">Submission volume overview</h2>
                  <p className="text-[13px] text-secondary">Daily incoming packages over the past 7 days</p>
                </div>
                <p className="text-[13px] text-secondary">{data.volume_total} total</p>
              </div>
              {data.volume_total === 0 ? (
                <p className="text-[13px] text-secondary">No submissions were received in the last 7 days.</p>
              ) : (
                <div className="flex h-40 items-end gap-3">
                  {data.volume_last_7_days.map((item, index) => (
                    <div key={item.date} className="flex flex-1 flex-col items-center gap-2">
                      <div
                        className={`w-full rounded-t-[4px] ${index === data.volume_last_7_days.length - 1 ? 'bg-info' : 'bg-primary'}`}
                        style={{ height: `${Math.max(8, (item.count / maxVolume) * 120)}px` }}
                        title={`${item.date}: ${item.count}`}
                      />
                      <span className="font-mono text-[12px] text-secondary">{item.label}</span>
                    </div>
                  ))}
                </div>
              )}
            </Card>

            <Card>
              <h2 className="text-[16px]">Status distribution</h2>
              <p className="text-[13px] text-secondary">Share of {distributionTotal} total submissions</p>
              <div className="mt-4 flex h-3 overflow-hidden rounded-full bg-surface-low">
                <BarShare value={data.status_distribution.approved} total={distributionTotal} className="bg-success" />
                <BarShare value={data.status_distribution.rejected} total={distributionTotal} className="bg-error" />
                <BarShare value={data.status_distribution.processing_failed} total={distributionTotal} className="bg-info" />
                <BarShare value={data.status_distribution.pending_reviews} total={distributionTotal} className="bg-warning" />
              </div>
              <ul className="mt-4 space-y-2 text-[13px]">
                <Legend color="bg-success" label="Approved" value={data.approved} total={distributionTotal} />
                <Legend color="bg-error" label="Rejected" value={data.rejected} total={distributionTotal} />
                <Legend color="bg-info" label="Processing / Failed" value={data.processing_failed} total={distributionTotal} />
                <Legend color="bg-warning" label="Pending Review" value={data.pending_reviews} total={distributionTotal} />
              </ul>
            </Card>
          </div>

          <div className="grid gap-4 xl:grid-cols-[1.4fr_0.8fr]">
            <Card className="overflow-hidden p-0">
              <div className="flex items-center justify-between px-6 py-4">
                <h2 className="text-[16px]">
                  Pending reviews requiring attention
                  {data.pending_reviews > 0 ? (
                    <span className="ml-2 rounded-full bg-warning-container px-2 py-0.5 text-[12px] text-on-warning-container">
                      {data.pending_reviews}
                    </span>
                  ) : null}
                </h2>
                <Link to="/admin/queue?filter=needs_human_review" className="text-[13px] font-medium text-primary">
                  View all →
                </Link>
              </div>
              {data.pending_review_items.length === 0 ? (
                <p className="px-6 pb-6 text-[13px] text-secondary">No pending human reviews.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="min-w-full text-left text-[13px]">
                    <thead className="bg-surface-low text-secondary">
                      <tr>
                        <th className="px-6 py-2 font-medium">Vendor</th>
                        <th className="px-6 py-2 font-medium">Flagged reason</th>
                        <th className="px-6 py-2 font-medium">Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.pending_review_items.map((item) => (
                        <tr key={item.id} className="border-t border-outline-variant">
                          <td className="px-6 py-3">
                            <p className="font-medium">{item.submitted_legal_name}</p>
                            <p className="font-mono text-[12px] text-secondary">
                              {item.display_id} · v{item.version}
                            </p>
                          </td>
                          <td className="px-6 py-3 text-on-surface-variant">{item.flagged_reason}</td>
                          <td className="px-6 py-3">
                            <Link to={`/admin/submissions/${item.id}`}>
                              <Button type="button" className="h-8 px-3 text-[12px]">
                                Review
                              </Button>
                            </Link>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>

            <Card>
              <div className="mb-4 flex items-center justify-between">
                <h2 className="text-[16px]">Operational alerts</h2>
                {data.failed > 0 ? (
                  <span className="rounded-full bg-error-container px-2 py-0.5 text-[12px] text-on-error-container">
                    {data.failed} failed
                  </span>
                ) : null}
              </div>
              {data.alerts.length === 0 ? (
                <p className="text-[13px] text-secondary">No operational alerts.</p>
              ) : (
                <div className="space-y-3">
                  {data.alerts.map((alert) => (
                    <Link
                      key={`${alert.submission_id}-${alert.title}`}
                      to={`/admin/submissions/${alert.submission_id}`}
                      className={`block rounded-[10px] p-3 ${
                        alert.kind === 'error'
                          ? 'bg-error-container text-on-error-container'
                          : alert.kind === 'warning'
                            ? 'bg-warning-container text-on-warning-container'
                            : 'bg-surface-low text-on-surface'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <p className="text-[13px] font-medium">{alert.title}</p>
                        <p className="font-mono text-[12px]">{formatDateTime(alert.at)}</p>
                      </div>
                      <p className="mt-1 text-[13px]">{alert.detail}</p>
                    </Link>
                  ))}
                </div>
              )}
            </Card>
          </div>
        </div>
      ) : null}
    </div>
  )
}

function MetricCard({
  label,
  value,
  hint,
  hintClass = 'text-secondary',
}: {
  label: string
  value: number
  hint: string
  hintClass?: string
}) {
  return (
    <Card>
      <p className="text-[13px] text-secondary">{label}</p>
      <p className="mt-2 font-heading text-[28px] tabular-nums">{value.toLocaleString()}</p>
      <p className={`mt-2 text-[13px] ${hintClass}`}>{hint}</p>
    </Card>
  )
}

function BarShare({ value, total, className }: { value: number; total: number; className: string }) {
  if (!total || !value) return null
  return <span className={className} style={{ width: `${(value / total) * 100}%` }} />
}

function Legend({ color, label, value, total }: { color: string; label: string; value: number; total: number }) {
  const pct = total ? ((value / total) * 100).toFixed(1) : '0.0'
  return (
    <li className="flex items-center justify-between gap-3">
      <span className="flex items-center gap-2">
        <span className={`h-2 w-2 rounded-full ${color}`} />
        {label}
      </span>
      <span className="tabular-nums text-secondary">
        {value.toLocaleString()} ({pct}%)
      </span>
    </li>
  )
}
