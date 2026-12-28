import { Navigate, Outlet } from 'react-router-dom'
import { useAuth } from './AuthContext'

export function ProtectedRoute() {
  const { user, loading } = useAuth()

  if (loading) {
    return <p className="p-8 text-[14px] text-secondary">Checking session…</p>
  }

  if (!user) {
    return <Navigate to="/login" replace />
  }

  if (user.role !== 'vendor') {
    return <p className="p-8 text-[14px]">Vendor access is required.</p>
  }

  return <Outlet />
}
