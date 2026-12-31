import { useState, type FormEvent } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { ApiError } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { loginRedirectPath } from '../auth/guestSession'
import { EyeIcon, LockIcon, LogoMark, MailIcon } from '../components/icons'
import { Button } from '../components/ui/Button'
import { Field } from '../components/ui/Field'

export function LoginPage() {
  const { user, login } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  const redirectTo = loginRedirectPath(user)
  if (redirectTo) {
    return <Navigate to={redirectTo} replace />
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSubmitting(true)
    setError(null)
    try {
      const current = await login(email, password)
      navigate(current.role === 'admin' ? '/admin/dashboard' : '/vendor/status', { replace: true })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Login failed.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="flex min-h-screen flex-col bg-surface">
      <header className="flex h-16 items-center justify-center gap-2">
        <LogoMark />
        <span className="font-heading text-[16px]">VeriCorp</span>
        <span className="text-[13px] text-secondary">Vendor and admin portal</span>
      </header>

      <main className="flex flex-1 items-center justify-center px-4 py-10">
        <section className="w-full max-w-[420px] rounded-[10px] border border-outline-variant bg-surface-lowest p-8 shadow-sm">
          <h1 className="text-[24px] leading-8 tracking-[-0.25px]">Sign in to VeriCorp</h1>
          <p className="mt-2 text-[14px] text-on-surface-variant">
            Vendors submit documents and track verification. Compliance officers review evidence and issue decisions.
          </p>

          <div className="mt-6 mb-5">
  <Link
    to="/"
    className="flex w-full min-h-[60px] items-center justify-center rounded-xl bg-primary px-6 py-4 text-lg font-bold text-white shadow-md hover:opacity-90 transition"
  >
    Try Live Demo →
  </Link>
  <p className="mt-2 text-center text-xs text-on-surface-variant">
    Explore both vendor and admin portals in one guest session.
  </p>
</div>

<form className="mt-6 space-y-4" onSubmit={onSubmit}>
            <Field
              label="Work email"
              name="email"
              type="email"
              autoComplete="username"
              icon={<MailIcon />}
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              required
            />
            <label className="block" htmlFor="password">
              <span className="mb-1.5 block text-[14px] font-medium">Password</span>
              <span className="relative block">
                <span className="pointer-events-none absolute inset-y-0 left-3 flex items-center text-outline">
                  <LockIcon />
                </span>
                <input
                  id="password"
                  name="password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  className="h-10 w-full rounded-[6px] border border-outline-variant bg-surface-lowest px-9 text-[14px] outline-none focus:border-primary"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  required
                />
                <button
                  type="button"
                  className="absolute inset-y-0 right-3 flex items-center text-outline"
                  onClick={() => setShowPassword((value) => !value)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                >
                  <EyeIcon />
                </button>
              </span>
            </label>
            {error ? (
              <p className="rounded-[6px] bg-error-container px-3 py-2 text-[13px] text-on-error-container" role="alert">
                {error}
              </p>
            ) : null}
            <Button type="submit" className="w-full" disabled={submitting}>
              {submitting ? 'Signing in…' : 'Sign in to portal'}
            </Button>
          </form>

          <p className="mt-6 border-t border-outline-variant pt-4 text-[13px] text-on-surface-variant">
            Use the credentials issued for your vendor or compliance account.
          </p>
        </section>
      </main>

      <footer className="flex items-center justify-between px-6 py-4 text-[12px] text-secondary">
        <span>VeriCorp vendor onboarding</span>
        <span>Session token stored in this browser tab</span>
      </footer>
    </div>
  )
}
