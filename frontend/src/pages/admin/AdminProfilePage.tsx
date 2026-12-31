import { Link } from 'react-router-dom'
import { useAuth } from '../../auth/AuthContext'
import { isGuestUser } from '../../auth/guestSession'
import { AdminPageHeader } from '../../components/layout/AdminLayout'
import { Card } from '../../components/ui/Card'

export function AdminProfilePage() {
  const { user } = useAuth()
  const guest = isGuestUser(user)

  return (
    <div>
      <AdminPageHeader
        title="Profile / Settings"
        description="Signed-in compliance account details. Session tokens stay in this browser tab."
      />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <h2 className="text-[16px]">Account</h2>
          <dl className="mt-4 space-y-3 text-[14px]">
            <div>
              <dt className="text-[12px] text-secondary">Email</dt>
              <dd>{user?.email}</dd>
            </div>
            <div>
              <dt className="text-[12px] text-secondary">Role</dt>
              <dd>{guest ? 'Demo reviewer · Vendor and admin portals' : 'Admin · Compliance officer'}</dd>
            </div>
            <div>
              <dt className="text-[12px] text-secondary">User ID</dt>
              <dd className="font-mono text-[13px]">{user?.id}</dd>
            </div>
          </dl>
        </Card>
        {guest ? (
          <Card>
            <h2 className="text-[16px]">Reviewer scope</h2>
            <p className="mt-2 text-[14px] text-on-surface-variant">
              This guest session can review only the submissions created in the vendor portal. Switch portals from the header without signing in again.
            </p>
          </Card>
        ) : (
          <Card>
            <h2 className="text-[16px]">Approved vendor master</h2>
            <p className="mt-2 text-[14px] text-on-surface-variant">
              Review approved identities with masked PAN, GSTIN, CIN, and account numbers.
            </p>
            <Link className="mt-4 inline-block text-[14px] font-medium text-primary" to="/admin/vendors">
              Open vendor master list
            </Link>
          </Card>
        )}
      </div>
    </div>
  )
}
