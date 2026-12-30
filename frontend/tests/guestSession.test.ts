import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { describe, it } from 'node:test'
import { fileURLToPath } from 'node:url'
import {
  DEMO_SAMPLE_DOCUMENTS_MESSAGE,
  guestLogoutStartsNewSession,
  homePathForUser,
  isGuestEmail,
  isGuestUser,
  loginRedirectPath,
} from '../src/auth/guestSession.ts'

const SRC_DIR = join(dirname(fileURLToPath(import.meta.url)), '..', 'src')

function readSrc(relativePath: string): string {
  return readFileSync(join(SRC_DIR, relativePath), 'utf8')
}

describe('guest session helpers', () => {
  it('identifies guest emails used for cleanup', () => {
    assert.equal(isGuestEmail('guest.0123456789abcdef0123456789abcdef@demo.guest'), true)
    assert.equal(isGuestEmail('vendor@demo.local'), false)
    assert.equal(isGuestEmail('admin@demo.local'), false)
    assert.equal(isGuestEmail('guest.not-a-uuid@demo.guest'), false)
  })

  it('sends new guest sessions to document submission', () => {
    const guest = {
      email: 'guest.0123456789abcdef0123456789abcdef@demo.guest',
      role: 'vendor' as const,
    }
    assert.equal(isGuestUser(guest), true)
    assert.equal(homePathForUser(guest), '/vendor/submit')
    assert.equal(guestLogoutStartsNewSession(guest), true)
    assert.equal(loginRedirectPath(guest), null)
  })

  it('keeps the normal vendor and admin home paths', () => {
    assert.equal(homePathForUser({ email: 'vendor@demo.local', role: 'vendor' }), '/vendor/status')
    assert.equal(homePathForUser({ email: 'admin@demo.local', role: 'admin' }), '/admin/dashboard')
    assert.equal(loginRedirectPath({ email: 'vendor@demo.local', role: 'vendor' }), '/vendor/status')
    assert.equal(loginRedirectPath({ email: 'admin@demo.local', role: 'admin' }), '/admin/dashboard')
    assert.equal(guestLogoutStartsNewSession({ email: 'vendor@demo.local', role: 'vendor' }), false)
  })
})

describe('guest session frontend wiring', () => {
  it('opens / as a guest demo entry instead of the login page', () => {
    const app = readSrc('App.tsx')
    assert.match(app, /DemoEntryPage/)
    assert.doesNotMatch(app, /path="\/" element=\{<Navigate to="\/login"/)
    assert.match(app, /path="\/login"/)
    assert.match(app, /AdminRoute/)
  })

  it('creates or restores a guest session from authentication initialization', () => {
    const auth = readSrc('auth/AuthContext.tsx')
    const entry = readSrc('pages/DemoEntryPage.tsx')
    const services = readSrc('services/auth.ts')
    assert.match(auth, /startGuestSession/)
    assert.match(auth, /getCurrentUser/)
    assert.match(entry, /startGuestSession/)
    assert.match(services, /\/api\/auth\/demo-session/)
    assert.match(services, /role !== 'vendor'/)
  })

  it('keeps admin routes on the login page and shows sample-document messaging', () => {
    const routes = readSrc('auth/ProtectedRoute.tsx')
    const layout = readSrc('components/layout/VendorLayout.tsx')
    assert.match(routes, /Navigate to="\/login"/)
    assert.match(routes, /Admin access is required/)
    assert.match(layout, /DEMO_SAMPLE_DOCUMENTS_MESSAGE/)
    assert.match(layout, /restartGuestSession/)
    assert.equal(DEMO_SAMPLE_DOCUMENTS_MESSAGE.includes('sample documents only'), true)
  })
})
