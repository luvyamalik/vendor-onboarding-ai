import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { ApiError, clearStoredToken, getStoredToken } from '../api/client'
import type { UserPublic } from '../api/types'
import {
  createDemoSession,
  getCurrentUser,
  login as loginRequest,
  logout as logoutRequest,
} from '../services/auth'

type AuthContextValue = {
  user: UserPublic | null
  loading: boolean
  login: (email: string, password: string) => Promise<UserPublic>
  logout: () => Promise<void>
  startGuestSession: () => Promise<UserPublic>
  restartGuestSession: () => Promise<UserPublic>
}

const AuthContext = createContext<AuthContextValue | null>(null)

let guestSessionInFlight: Promise<UserPublic> | null = null

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserPublic | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const token = getStoredToken()
    if (!token) {
      setLoading(false)
      return
    }

    getCurrentUser()
      .then((current) => setUser(current))
      .catch(() => {
        clearStoredToken()
        setUser(null)
      })
      .finally(() => setLoading(false))
  }, [])

  const login = useCallback(async (email: string, password: string) => {
    const result = await loginRequest(email, password)
    setUser(result.user)
    return result.user
  }, [])

  const logout = useCallback(async () => {
    try {
      await logoutRequest()
    } catch (error) {
      if (!(error instanceof ApiError)) {
        clearStoredToken()
      }
    } finally {
      setUser(null)
    }
  }, [])

  const startGuestSession = useCallback(async () => {
    if (guestSessionInFlight) {
      const current = await guestSessionInFlight
      setUser(current)
      return current
    }

    guestSessionInFlight = (async () => {
      const existing = getStoredToken()
      if (existing) {
        try {
          return await getCurrentUser()
        } catch {
          clearStoredToken()
        }
      }
      const result = await createDemoSession()
      return result.user
    })()

    setLoading(true)
    try {
      const current = await guestSessionInFlight
      setUser(current)
      return current
    } finally {
      guestSessionInFlight = null
      setLoading(false)
    }
  }, [])

  const restartGuestSession = useCallback(async () => {
    setLoading(true)
    try {
      try {
        await logoutRequest()
      } catch (error) {
        if (!(error instanceof ApiError)) {
          clearStoredToken()
        }
      }
      clearStoredToken()
      setUser(null)
      const result = await createDemoSession()
      setUser(result.user)
      return result.user
    } finally {
      setLoading(false)
    }
  }, [])

  const value = useMemo(
    () => ({ user, loading, login, logout, startGuestSession, restartGuestSession }),
    [user, loading, login, logout, startGuestSession, restartGuestSession],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext)
  if (!value) {
    throw new Error('useAuth must be used within AuthProvider.')
  }
  return value
}
