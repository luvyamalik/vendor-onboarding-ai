import { useEffect, useState } from 'react'
import { Navigate } from 'react-router-dom'
import { ApiError } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { homePathForUser } from '../auth/guestSession'

export function DemoEntryPage() {
  const { user, loading, startGuestSession } = useAuth()
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (loading || user) {
      return
    }
    let cancelled = false
    startGuestSession().catch((err: unknown) => {
      if (cancelled) {
        return
      }
      setError(err instanceof ApiError ? err.message : 'The demo session could not be started.')
    })
    return () => {
      cancelled = true
    }
  }, [loading, user, startGuestSession])

  if (user) {
    return <Navigate to={homePathForUser(user)} replace />
  }

  if (error) {
    return (
      <div className="p-8">
        <p className="text-[16px] font-medium">The reviewer demo could not start.</p>
        <p className="mt-2 text-[14px] text-secondary">{error}</p>
      </div>
    )
  }

  return <p className="p-8 text-[14px] text-secondary">Starting reviewer demo session…</p>
}
