import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ApiError } from '../api/client'
import type { SubmissionHistory } from '../api/types'
import { PageHeader } from '../components/layout/VendorLayout'
import { StatusBadge } from '../components/ui/Badge'
import { Card } from '../components/ui/Card'
import { formatDateTime } from '../lib/format'
import { listSubmissions } from '../services/submissions'

const FILTERS = ['all', 'approved', 'processing', 'pending', 'rejected'] as const

export function VendorHistoryPage() {
  const [history, setHistory] = useState<SubmissionHistory | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>('all')

  useEffect(() => {
    listSubmissions()
      .then((payload) => {
        setHistory(payload)
        setError(null)
      })
      .catch((err: unknown) => {
        setHistory(null)
        setError(err instanceof ApiError ? err.message : 'Unable to load submission history.')
      })
  }, [])

  const items = useMemo(() => {
    if (!history) {
      return []
    }
    if (filter === 'all') {
      return history.items
    }
    if (filter === 'processing') {
      return history.items.filter((item) => ['uploading', 'queued', 'processing'].includes(item.status))
    }
    return history.items.filter((item) => item.status === filter)
  }, [filter, history])

  return (
    <div>
      <PageHeader
        title="Submission history"
        description="Complete record of verification packages submitted by this vendor account."
        aside={history ? <p className="text-[13px] text-secondary">Showing {items.length} submissions</p> : null}
      />

      <div className="mb-4 flex flex-wrap gap-2">
        {FILTERS.map((item) => (
          <button
            key={item}
            type="button"
            onClick={() => setFilter(item)}
            className={`rounded-full px-3 py-1.5 text-[13px] font-medium transition-colors duration-120 ease-out ${
              filter === item ? 'bg-primary text-on-primary' : 'border border-outline-variant bg-surface-lowest text-on-surface'
            }`}
          >
            {item === 'all' ? `All (${history?.total ?? 0})` : item[0].toUpperCase() + item.slice(1)}
          </button>
        ))}
      </div>

      {error ? (
        <Card>
          <p>{error}</p>
        </Card>
      ) : null}

      {history ? (
        <>
          <div className="space-y-3 md:hidden">
            {items.length === 0 ? (
              <Card>
                <p className="text-[13px] text-on-surface-variant">No submissions match this filter.</p>
              </Card>
            ) : (
              items.map((item) => (
                <Card key={item.id}>
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="font-medium">v{item.version}</p>
                      <p className="break-all font-mono text-[12px] text-secondary">{item.id}</p>
                    </div>
                    <StatusBadge status={item.status} />
                  </div>
                  <p className="mt-3 text-[14px]">{item.submitted_legal_name}</p>
                  <p className="mt-1 text-[12px] text-secondary">
                    {item.documents[0] ? formatDateTime(item.documents[0].uploaded_at) : 'No documents'}
                  </p>
                  <Link
                    className="mt-4 inline-flex rounded-[6px] border border-outline-variant px-3 py-1.5 text-[13px] font-medium"
                    to={`/vendor/status?id=${item.id}`}
                  >
                    View submission
                  </Link>
                </Card>
              ))
            )}
          </div>

          <Card className="hidden overflow-x-auto p-0 md:block">
            <table className="min-w-full text-left text-[13px]">
              <thead className="border-b border-outline-variant bg-surface-low text-[12px] text-secondary">
                <tr>
                  <th className="px-6 py-3 font-medium">Submission version</th>
                  <th className="px-6 py-3 font-medium">Legal name</th>
                  <th className="px-6 py-3 font-medium">Status</th>
                  <th className="px-6 py-3 font-medium">Action</th>
                </tr>
              </thead>
              <tbody>
                {items.length === 0 ? (
                  <tr>
                    <td className="px-6 py-6 text-[13px] text-on-surface-variant" colSpan={4}>
                      No submissions match this filter.
                    </td>
                  </tr>
                ) : (
                  items.map((item) => (
                    <tr key={item.id} className="border-b border-outline-variant last:border-0">
                      <td className="px-6 py-3">
                        <p className="font-medium">v{item.version}</p>
                        <p className="font-mono text-[12px] text-secondary">{item.id}</p>
                      </td>
                      <td className="px-6 py-3">
                        <p>{item.submitted_legal_name}</p>
                        <p className="text-[12px] text-secondary">
                          {item.documents[0] ? formatDateTime(item.documents[0].uploaded_at) : 'No documents'}
                        </p>
                      </td>
                      <td className="px-6 py-3">
                        <StatusBadge status={item.status} />
                      </td>
                      <td className="px-6 py-3">
                        <Link className="rounded-[6px] border border-outline-variant px-3 py-1.5 text-[13px] font-medium" to={`/vendor/status?id=${item.id}`}>
                          View submission
                        </Link>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </Card>
        </>
      ) : null}
    </div>
  )
}
