import { apiRequest, clearStoredToken, setStoredToken } from '../api/client'
import type { LoginResponse, LogoutResponse, UserPublic } from '../api/types'
import { isGuestEmail } from '../auth/guestSession'

export async function login(email: string, password: string): Promise<LoginResponse> {
  const result = await apiRequest<LoginResponse>('/api/auth/login', {
    method: 'POST',
    auth: false,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  })
  setStoredToken(result.access_token)
  return result
}

export async function createDemoSession(): Promise<LoginResponse> {
  const result = await apiRequest<LoginResponse>('/api/auth/demo-session', {
    method: 'POST',
    auth: false,
  })
  if (result.user.role !== 'vendor' || !isGuestEmail(result.user.email) || !result.user.vendor_id) {
    clearStoredToken()
    throw new Error('Demo session did not return a guest vendor.')
  }
  setStoredToken(result.access_token)
  return result
}

export async function logout(): Promise<LogoutResponse> {
  try {
    return await apiRequest<LogoutResponse>('/api/auth/logout', { method: 'POST' })
  } finally {
    clearStoredToken()
  }
}

export async function getCurrentUser(): Promise<UserPublic> {
  return apiRequest<UserPublic>('/api/auth/me')
}
