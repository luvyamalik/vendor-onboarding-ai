import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ApiError } from '../../api/client'
import type { AdminVendorResponse } from '../../api/types'
import { AdminPageHeader, StateCard } from '../../components/layout/AdminLayout'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { formatDateTime, maskAccountDisplay } from '../../lib/format'
import { listAdminVendors } from '../../services/admin'

export function AdminVendorsPage() {
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const [data, setData] = useState<AdminVendorResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    setLoading(true)
    listAdminVendors(page, 20, search.trim() || undefined)
      .then((payload) => {
        setData(payload)
        setError(null)
      })
      .catch((err: unknown) => {
        setData(null)
        setError(err instanceof ApiError ? err.message : 'Unable to load vendors.')
      })
      .finally(() => setLoading(false))
  }, [page, search])

  const totalPages = Math.max(1, Math.ceil((data?.total ?? 0) / 20))

  return (
    <div>
      <AdminPageHeader
        title="Vendor master"
        description="Approved identities and current vendor lifecycle status. Sensitive identifiers remain masked."
      />
      <Card className="mb-4">
        <input
          className="h-10 w-full rounded-[6px] border border-outline-variant px-3 text-[14px] outline-none focus:border-primary"
          placeholder="Search by legal name, masked PAN, or vendor ID..."
          value={search}
          onChange={(event) => {
            setSearch(event.target.value)
            setPage(1)
          }}
        />
      </Card>
      {loading ? <StateCard>Loading vendors…</StateCard> : null}
      {error ? <StateCard>{error}</StateCard> : null}
      {!loading && !error && data && data.items.length === 0 ? <StateCard>No vendors match this search.</StateCard> : null}
      {data && data.items.length > 0 ? (
        <Card className="overflow-hidden p-0">
          <div className="overflow-x-auto">
            <table className="min-w-full text-left text-[13px]">
              <thead className="bg-surface-low text-secondary">
                <tr>
                  <th className="px-4 py-3 font-medium">Legal name</th>
                  <th className="px-4 py-3 font-medium">Masked PAN</th>
                  <th className="px-4 py-3 font-medium">Account</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium">Approved</th>
                  <th className="px-4 py-3 font-medium">Action</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((item) => (
                  <tr key={item.vendor_id} className="border-t border-outline-variant">
                    <td className="px-4 py-3">{item.legal_name ?? 'Not approved'}</td>
                    <td className="px-4 py-3 font-mono">{item.pan ?? '—'}</td>
                    <td className="px-4 py-3 font-mono">{item.bank_account_number ? maskAccountDisplay(item.bank_account_number) : '—'}</td>
                    <td className="px-4 py-3">{item.current_status ?? '—'}</td>
                    <td className="px-4 py-3">{item.approved_at ? formatDateTime(item.approved_at) : '—'}</td>
                    <td className="px-4 py-3">
                      {item.current_submission_id ? (
                        <Link className="font-medium text-primary" to={`/admin/submissions/${item.current_submission_id}`}>
                          Open case
                        </Link>
                      ) : (
                        '—'
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex items-center justify-between border-t border-outline-variant px-4 py-3">
            <p className="text-[13px] text-secondary">
              Page {data.page} of {totalPages} ({data.total} vendors)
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
