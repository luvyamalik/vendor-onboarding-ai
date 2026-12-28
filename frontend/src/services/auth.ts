import { apiRequest, clearStoredToken, setStoredToken } from '../api/client'
import type { LoginResponse, LogoutResponse, UserPublic } from '../api/types'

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
