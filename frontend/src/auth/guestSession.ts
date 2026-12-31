export const GUEST_EMAIL_PREFIX = 'guest.'
export const GUEST_EMAIL_SUFFIX = '@demo.guest'

export type SessionUser = {
  email: string
  role: 'vendor' | 'admin'
}

export function isGuestEmail(email: string | null | undefined): boolean {
  const value = (email ?? '').trim().toLowerCase()
  if (!value.startsWith(GUEST_EMAIL_PREFIX) || !value.endsWith(GUEST_EMAIL_SUFFIX)) {
    return false
  }
  const token = value.slice(GUEST_EMAIL_PREFIX.length, value.length - GUEST_EMAIL_SUFFIX.length)
  return token.length === 32 && /^[0-9a-f]+$/.test(token)
}

export function isGuestUser(user: SessionUser | null | undefined): boolean {
  return Boolean(user && user.role === 'vendor' && isGuestEmail(user.email))
}

export function canAccessAdminPortal(user: SessionUser | null | undefined): boolean {
  return Boolean(user && (user.role === 'admin' || isGuestUser(user)))
}

export function canAccessVendorPortal(user: SessionUser | null | undefined): boolean {
  return Boolean(user && user.role === 'vendor')
}

export function homePathForUser(user: SessionUser): string {
  if (user.role === 'admin') {
    return '/admin/dashboard'
  }
  if (isGuestUser(user)) {
    return '/vendor/submit'
  }
  return '/vendor/status'
}

export function loginRedirectPath(user: SessionUser | null): string | null {
  if (!user) {
    return null
  }
  if (user.role === 'admin') {
    return '/admin/dashboard'
  }
  if (isGuestUser(user)) {
    return null
  }
  return '/vendor/status'
}

export function guestLogoutStartsNewSession(user: SessionUser | null): boolean {
  return isGuestUser(user)
}

export const DEMO_SAMPLE_DOCUMENTS_MESSAGE =
  'This is a public reviewer demo. Upload sample documents only. Do not submit real identity, tax, or bank records.'

export const DEMO_REVIEWER_ADMIN_MESSAGE =
  'Reviewer admin access is limited to submissions created in this guest session. Production vendor records and unrestricted administrative operations stay hidden.'
