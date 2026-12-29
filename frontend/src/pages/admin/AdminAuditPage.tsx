import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ApiError } from '../../api/client'
import type { AdminAuditResponse } from '../../api/types'
import { AdminPageHeader, StateCard } from '../../components/layout/AdminLayout'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { formatDateTime } from '../../lib/format'
import { listAdminAudit } from '../../services/admin'

export function AdminAuditPage() {
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const [data, setData] = useState<AdminAuditResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    setLoading(true)
    listAdminAudit({ page, pageSize: 20, search: search.trim() || undefined })
      .then((payload) => {
        setData(payload)
        setError(null)
      })
      .catch((err: unknown) => {
        setData(null)
        setError(err instanceof ApiError ? err.message : 'Unable to load audit history.')
      })
      .finally(() => setLoading(false))
  }, [page, search])

  const totalPages = Math.max(1, Math.ceil((data?.total ?? 0) / 20))

  return (
    <div>
      <AdminPageHeader
        title="Audit history"
        description="Append-only record of submissions, reviews, reveals, and processing events. Identifiers stay masked."
      />
      <Card className="mb-4">
        <input
          className="h-10 w-full rounded-[6px] border border-outline-variant px-3 text-[14px] outline-none focus:border-primary"
          placeholder="Search by event type, submission ID, or masked payload..."
          value={search}
          onChange={(event) => {
            setSearch(event.target.value)
            setPage(1)
          }}
        />
      </Card>
      {loading ? <StateCard>Loading audit history…</StateCard> : null}
      {error ? <StateCard>{error}</StateCard> : null}
      {!loading && !error && data && data.items.length === 0 ? <StateCard>No audit events match this search.</StateCard> : null}
      {data && data.items.length > 0 ? (
        <Card className="overflow-hidden p-0">
          <div className="overflow-x-auto">
            <table className="min-w-full text-left text-[13px]">
              <thead className="bg-surface-low text-secondary">
                <tr>
                  <th className="px-4 py-3 font-medium">Time</th>
                  <th className="px-4 py-3 font-medium">Event</th>
                  <th className="px-4 py-3 font-medium">Actor</th>
                  <th className="px-4 py-3 font-medium">Submission</th>
                  <th className="px-4 py-3 font-medium">Payload</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((item) => (
                  <tr key={item.id} className="border-t border-outline-variant align-top">
                    <td className="px-4 py-3 font-mono text-[12px]">{formatDateTime(item.created_at)}</td>
                    <td className="px-4 py-3 font-medium">{item.event_type}</td>
                    <td className="px-4 py-3">{item.actor_type}</td>
                    <td className="px-4 py-3">
                      {item.submission_id ? (
                        <Link className="font-mono text-primary" to={`/admin/submissions/${item.submission_id}`}>
                          {item.display_id}
                        </Link>
                      ) : (
                        '—'
                      )}
                    </td>
                    <td className="px-4 py-3 font-mono text-[12px] text-secondary">{JSON.stringify(item.payload)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex items-center justify-between border-t border-outline-variant px-4 py-3">
            <p className="text-[13px] text-secondary">
              Page {data.page} of {totalPages} ({data.total} events)
            </p>
            <div className="flex gap-2">
              <Button type="button" variant="secondary" className="h-8 px-3 text-[12px]" disabled={page <= 1} onClick={() => setPage((value) => value - 1)}>
                Previous
              </Button>
              <Button type="button" variant="secondary" className="h-8 px-3 text-[12px]" disabled={page >= totalPages} onClick={() => setPage((value) => value + 1)}>
                Next
              </Button>
            </div>
          </div>
        </Card>
      ) : null}
    </div>
  )
}
