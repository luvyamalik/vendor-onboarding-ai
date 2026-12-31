import { useEffect, useState, type ReactNode } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { ApiError } from '../../api/client'
import { useAuth } from '../../auth/AuthContext'
import {
  DEMO_SAMPLE_DOCUMENTS_MESSAGE,
  guestLogoutStartsNewSession,
  isGuestUser,
} from '../../auth/guestSession'
import { initialsFromEmail } from '../../lib/format'
import { getCurrentSubmission } from '../../services/submissions'
import { CountBadge } from '../ui/Badge'
import { LogoMark } from '../icons'
import { PortalSwitch } from './PortalSwitch'

const NAV = [
  { to: '/vendor/submit', label: 'Document submission' },
  { to: '/vendor/status', label: 'Submission status' },
  { to: '/vendor/resubmit', label: 'Corrections' },
  { to: '/vendor/history', label: 'Submission history' },
]

export function VendorLayout() {
  const { user, logout, restartGuestSession } = useAuth()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [legalName, setLegalName] = useState<string | null>(null)
  const [correctionCount, setCorrectionCount] = useState(0)
  const guest = isGuestUser(user)

  async function onSignOut() {
    if (guestLogoutStartsNewSession(user)) {
      await restartGuestSession()
      navigate('/vendor/submit', { replace: true })
      return
    }
    await logout()
    navigate('/login', { replace: true })
  }

  useEffect(() => {
    getCurrentSubmission()
      .then((submission) => {
        setLegalName(submission.submitted_legal_name)
        setCorrectionCount(Array.isArray(submission.correction_fields) ? submission.correction_fields.length : 0)
      })
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.status === 404) {
          setLegalName(null)
          setCorrectionCount(0)
        }
      })
  }, [user?.id])

  const nav = (
    <nav className="flex flex-1 flex-col gap-1 px-3 py-4">
      {NAV.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          onClick={() => setOpen(false)}
          className={({ isActive }) =>
            `flex items-center rounded-[6px] px-3 py-2 text-[14px] font-medium transition-colors duration-120 ease-out ${
              isActive ? 'bg-secondary-container text-on-secondary-container' : 'text-on-surface-variant hover:bg-surface-low'
            }`
          }
        >
          {item.label}
          {item.to === '/vendor/resubmit' ? <CountBadge value={correctionCount} /> : null}
        </NavLink>
      ))}
    </nav>
  )

  return (
    <div className="min-h-screen bg-surface-low">
      <aside className="fixed inset-y-0 left-0 z-20 hidden w-60 flex-col border-r border-outline-variant bg-surface-lowest lg:flex">
        <Brand />
        {guest ? (
          <div className="border-b border-outline-variant px-3 py-3">
            <PortalSwitch current="vendor" />
          </div>
        ) : null}
        {nav}
        <SidebarFooter guest={guest} onSignOut={() => void onSignOut()} />
      </aside>

      {open ? (
        <div className="fixed inset-0 z-30 lg:hidden">
          <button className="absolute inset-0 bg-black/30" aria-label="Close menu" onClick={() => setOpen(false)} />
          <aside className="relative flex h-full w-60 flex-col bg-surface-lowest">
            <Brand />
            {nav}
            <SidebarFooter guest={guest} onSignOut={() => void onSignOut()} />
          </aside>
        </div>
      ) : null}

      <div className="lg:pl-60">
        <header className="flex min-h-16 flex-wrap items-center justify-between gap-3 border-b border-outline-variant bg-surface-lowest px-4 py-2 lg:px-8">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              className="shrink-0 rounded-[6px] border border-outline-variant px-2 py-1 text-[13px] lg:hidden"
              onClick={() => setOpen(true)}
            >
              Menu
            </button>
            <div className="min-w-0">
              <p className="truncate font-heading text-[16px] text-on-surface">{legalName ?? 'Vendor portal'}</p>
              <p className="truncate font-mono text-[12px] text-secondary">{user?.email}</p>
            </div>
          </div>
          <div className="flex min-w-0 flex-wrap items-center justify-end gap-3">
            {guest ? <PortalSwitch current="vendor" /> : null}
            <div className="hidden text-right sm:block">
              <p className="text-[13px] font-medium text-on-surface">{user?.email}</p>
              <p className="text-[12px] text-secondary">{guest ? 'Demo reviewer' : 'Vendor'}</p>
            </div>
            <span className="inline-flex h-9 w-9 items-center justify-center rounded-full bg-primary text-[12px] font-semibold text-on-primary">
              {initialsFromEmail(user?.email ?? 'VP')}
            </span>
          </div>
        </header>
        <main className="mx-auto min-w-0 max-w-6xl px-4 py-6 lg:px-8 lg:py-8">
          {guest ? (
            <p className="mb-4 rounded-[8px] border border-outline-variant bg-surface-lowest px-4 py-3 text-[13px] text-on-surface">
              {DEMO_SAMPLE_DOCUMENTS_MESSAGE}
            </p>
          ) : null}
          <Outlet />
        </main>
      </div>
    </div>
  )
}

function Brand() {
  return (
    <div className="flex h-16 items-center gap-2 border-b border-outline-variant px-4">
      <LogoMark />
      <div>
        <p className="font-heading text-[15px] leading-5">VeriCorp</p>
        <p className="text-[12px] text-secondary">Vendor portal</p>
      </div>
    </div>
  )
}

function SidebarFooter({ guest, onSignOut }: { guest: boolean; onSignOut: () => void }) {
  return (
    <div className="border-t border-outline-variant p-4">
      <p className="text-[12px] text-secondary">Need help with a submission?</p>
      <p className="mt-1 text-[12px] text-on-surface">Use the corrections page after a pending decision.</p>
      <button type="button" className="mt-4 text-[13px] font-medium text-secondary hover:text-on-surface" onClick={onSignOut}>
        {guest ? 'Start new demo session' : 'Sign out'}
      </button>
    </div>
  )
}

export function PageHeader({
  title,
  description,
  aside,
}: {
  title: string
  description: string
  aside?: ReactNode
}) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="text-[24px] leading-8 tracking-[-0.25px] text-on-surface">{title}</h1>
        <p className="mt-1 max-w-2xl break-words text-[14px] text-on-surface-variant">{description}</p>
      </div>
      {aside}
    </div>
  )
}
