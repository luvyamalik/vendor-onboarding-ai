import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ApiError } from '../../api/client'
import type { AdminQueueResponse } from '../../api/types'
import { SearchIcon } from '../../components/icons'
import { AdminPageHeader, StateCard } from '../../components/layout/AdminLayout'
import { StatusBadge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { formatDateTime, stageLabel } from '../../lib/format'
import { listAdminSubmissions } from '../../services/admin'

const FILTERS = [
  { id: 'all', label: 'All' },
  { id: 'pending', label: 'Pending' },
  { id: 'needs_human_review', label: 'Needs Human Review' },
  { id: 'processing', label: 'Processing' },
  { id: 'approved', label: 'Approved' },
  { id: 'rejected', label: 'Rejected' },
  { id: 'failed', label: 'Failed' },
] as const

export function AdminQueuePage() {
  const [params, setParams] = useSearchParams()
  const filter = params.get('filter') ?? 'all'
  const [searchInput, setSearchInput] = useState(params.get('q') ?? '')
  const [search, setSearch] = useState(params.get('q') ?? '')
  const [sort, setSort] = useState<'newest' | 'oldest'>('newest')
  const [page, setPage] = useState(1)
  const [data, setData] = useState<AdminQueueResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const timer = window.setTimeout(() => setSearch(searchInput.trim()), 250)
    return () => window.clearTimeout(timer)
  }, [searchInput])

  useEffect(() => {
    setLoading(true)
    listAdminSubmissions({
      page,
      pageSize: 6,
      search: search || undefined,
      sort,
      status: filter === 'all' || filter === 'needs_human_review' ? undefined : filter,
      needsHumanReview: filter === 'needs_human_review' ? true : undefined,
    })
      .then((payload) => {
        setData(payload)
        setError(null)
      })
      .catch((err: unknown) => {
        setData(null)
        setError(err instanceof ApiError ? err.message : 'Unable to load the submission queue.')
      })
      .finally(() => setLoading(false))
  }, [filter, page, search, sort])

  const totalPages = useMemo(() => Math.max(1, Math.ceil((data?.total ?? 0) / 6)), [data])

  function setFilter(next: string) {
    const nextParams = new URLSearchParams(params)
    if (next === 'all') nextParams.delete('filter')
    else nextParams.set('filter', next)
    setParams(nextParams)
    setPage(1)
  }

  return (
    <div>
      <AdminPageHeader
        title="Submission review queue"
        description="Inspect vendor onboarding packages, triage human-review flags, and issue compliance decisions."
        aside={data ? <p className="text-[13px] text-secondary">Showing {data.items.length} of {data.total} submissions</p> : null}
      />

      <Card className="mb-4">
        <div className="flex flex-col gap-3 lg:flex-row">
          <label className="relative block flex-1">
            <span className="pointer-events-none absolute inset-y-0 left-3 flex items-center text-outline">
              <SearchIcon />
            </span>
            <input
              className="h-10 w-full rounded-[6px] border border-outline-variant bg-surface-lowest pl-9 pr-3 text-[14px] outline-none focus:border-primary"
              placeholder="Search by vendor name, submission ID, or masked PAN..."
              value={searchInput}
              onChange={(event) => {
                setSearchInput(event.target.value)
                setPage(1)
              }}
            />
          </label>
          <select
            className="h-10 rounded-[6px] border border-outline-variant bg-surface-lowest px-3 text-[14px]"
            value={sort}
            onChange={(event) => setSort(event.target.value as 'newest' | 'oldest')}
          >
            <option value="newest">Date: Newest first</option>
            <option value="oldest">Date: Oldest first</option>
          </select>
        </div>
        <div className="mt-4 flex flex-wrap gap-2">
          {FILTERS.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setFilter(item.id)}
              className={`rounded-full px-3 py-1.5 text-[13px] font-medium ${
                filter === item.id ? 'bg-primary text-on-primary' : 'border border-outline-variant bg-surface-lowest'
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>
      </Card>

      {loading ? <StateCard>Loading submission queue…</StateCard> : null}
      {error ? <StateCard>{error}</StateCard> : null}
      {!loading && !error && data && data.items.length === 0 ? <StateCard>No submissions match this filter.</StateCard> : null}

      {data && data.items.length > 0 ? (
        <Card className="overflow-hidden p-0">
          <div className="hidden overflow-x-auto md:block">
            <table className="min-w-full text-left text-[13px]">
              <thead className="bg-surface-low text-secondary">
                <tr>
                  <th className="px-4 py-3 font-medium">Vendor / Company Name</th>
                  <th className="px-4 py-3 font-medium">Masked PAN</th>
                  <th className="px-4 py-3 font-medium">Submission ID</th>
                  <th className="px-4 py-3 font-medium">Ver.</th>
                  <th className="px-4 py-3 font-medium">Submission Date</th>
                  <th className="px-4 py-3 font-medium">Current Status</th>
                  <th className="px-4 py-3 font-medium">Processing Stage</th>
                  <th className="px-4 py-3 font-medium">Human Review</th>
                  <th className="px-4 py-3 font-medium">Action</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((item) => (
                  <tr key={item.id} className="border-t border-outline-variant">
                    <td className="px-4 py-3 font-medium">{item.submitted_legal_name}</td>
                    <td className="px-4 py-3 font-mono">{item.submitted_pan}</td>
                    <td className="px-4 py-3 font-mono">{item.display_id}</td>
                    <td className="px-4 py-3">v{item.version}</td>
                    <td className="px-4 py-3">{formatDateTime(item.submitted_at)}</td>
                    <td className="px-4 py-3">
                      <StatusBadge status={item.status} />
                    </td>
                    <td className="px-4 py-3">{stageLabel(item.processing_stage)}</td>
                    <td className="px-4 py-3">
                      {item.needs_human_review ? (
                        <span className="rounded-full bg-warning-container px-2 py-1 text-[12px] text-on-warning-container">Required</span>
                      ) : (
                        'No'
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <Link to={`/admin/submissions/${item.id}`}>
                        <Button type="button" variant={item.needs_human_review ? 'primary' : 'secondary'} className="h-8 px-3 text-[12px]">
                          {actionLabel(item.status, item.needs_human_review)}
                        </Button>
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="space-y-3 p-4 md:hidden">
            {data.items.map((item) => (
              <div key={item.id} className="rounded-[10px] border border-outline-variant p-4">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <p className="font-medium">{item.submitted_legal_name}</p>
                    <p className="font-mono text-[12px] text-secondary">{item.display_id}</p>
                  </div>
                  <StatusBadge status={item.status} />
                </div>
                <p className="mt-2 font-mono text-[12px]">{item.submitted_pan}</p>
                <Link to={`/admin/submissions/${item.id}`} className="mt-3 inline-block">
                  <Button type="button" className="h-8 px-3 text-[12px]">
                    {actionLabel(item.status, item.needs_human_review)}
                  </Button>
                </Link>
              </div>
            ))}
          </div>

          <div className="flex flex-col gap-3 border-t border-outline-variant px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-[13px] text-secondary">
              Page {data.page} of {totalPages} ({data.total} total cases)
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

function actionLabel(status: string, needsReview: boolean): string {
  if (needsReview && (status === 'pending' || status === 'rejected')) return 'Review'
  if (status === 'failed') return 'Inspect'
  if (status === 'processing' || status === 'queued') return 'Open'
  return 'View'
}
