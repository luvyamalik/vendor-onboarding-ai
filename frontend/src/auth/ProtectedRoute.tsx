import { Navigate, Outlet } from 'react-router-dom'
import { useAuth } from './AuthContext'
import { canAccessAdminPortal } from './guestSession'

export function ProtectedRoute() {
  const { user, loading } = useAuth()

  if (loading) {
    return <p className="p-8 text-[14px] text-secondary">Checking session…</p>
  }

  if (!user) {
    return <Navigate to="/login" replace />
  }

  return <Outlet />
}

export function VendorRoute() {
  const { user, loading } = useAuth()

  if (loading) {
    return <p className="p-8 text-[14px] text-secondary">Checking session…</p>
  }

  if (!user) {
    return <Navigate to="/login" replace />
  }

  if (user.role !== 'vendor') {
    return <Navigate to="/admin/dashboard" replace />
  }

  return <Outlet />
}

export function AdminRoute() {
  const { user, loading } = useAuth()

  if (loading) {
    return <p className="p-8 text-[14px] text-secondary">Checking session…</p>
  }

  if (!user) {
    return <Navigate to="/login" replace />
  }

  if (!canAccessAdminPortal(user)) {
    return (
      <div className="p-8">
        <p className="text-[16px] font-medium">Admin access is required.</p>
        <p className="mt-2 text-[14px] text-secondary">This account cannot open compliance review pages.</p>
      </div>
    )
  }

  return <Outlet />
}
