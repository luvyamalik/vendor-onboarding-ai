import { useEffect, useState, type ReactNode } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../../auth/AuthContext'
import {
  DEMO_REVIEWER_ADMIN_MESSAGE,
  guestLogoutStartsNewSession,
  isGuestUser,
} from '../../auth/guestSession'
import { initialsFromEmail } from '../../lib/format'
import { listAdminSubmissions } from '../../services/admin'
import { CountBadge } from '../ui/Badge'
import {
  BellIcon,
  GridIcon,
  HistoryIcon,
  LogoutIcon,
  LogoMark,
  QueueIcon,
  SettingsIcon,
} from '../icons'
import { Button } from '../ui/Button'
import { PortalSwitch } from './PortalSwitch'

const NAV = [
  { to: '/admin/dashboard', label: 'Dashboard', icon: GridIcon },
  { to: '/admin/queue', label: 'Submission Queue', icon: QueueIcon },
  { to: '/admin/audit', label: 'Audit History', icon: HistoryIcon },
  { to: '/admin/profile', label: 'Profile / Settings', icon: SettingsIcon },
]

function pageTitle(pathname: string): string {
  if (pathname.startsWith('/admin/queue')) return 'Submission Queue'
  if (pathname.startsWith('/admin/submissions/') && pathname.endsWith('/reveal')) return 'Sensitive Information Reveal'
  if (pathname.startsWith('/admin/submissions/')) return 'Submission Queue'
  if (pathname.startsWith('/admin/audit')) return 'Audit History'
  if (pathname.startsWith('/admin/profile') || pathname.startsWith('/admin/vendors')) return 'Profile / Settings'
  return 'Dashboard'
}

export function AdminLayout() {
  const { user, logout, restartGuestSession } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [open, setOpen] = useState(false)
  const [reviewCount, setReviewCount] = useState(0)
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
    listAdminSubmissions({ page: 1, pageSize: 1, needsHumanReview: true, status: 'pending' })
      .then((payload) => setReviewCount(payload.review_count || payload.total))
      .catch(() => setReviewCount(0))
  }, [location.pathname])

  const nav = (
    <nav className="flex flex-1 flex-col gap-1 px-3 py-4">
      {NAV.map((item) => {
        const Icon = item.icon
        return (
          <NavLink
            key={item.to}
            to={item.to}
            onClick={() => setOpen(false)}
            className={({ isActive }) =>
              `flex items-center gap-2 rounded-[6px] px-3 py-2 text-[14px] font-medium transition-colors duration-120 ease-out ${
                isActive || (item.to === '/admin/queue' && location.pathname.startsWith('/admin/submissions'))
                  ? 'bg-secondary-container text-on-secondary-container'
                  : 'text-on-surface-variant hover:bg-surface-low'
              }`
            }
          >
            <Icon />
            {item.label}
            {item.to === '/admin/queue' ? <CountBadge value={reviewCount} /> : null}
          </NavLink>
        )
      })}
    </nav>
  )

  return (
    <div className="min-h-screen bg-surface-low">
      <aside className="fixed inset-y-0 left-0 z-20 hidden w-60 flex-col border-r border-outline-variant bg-surface-lowest lg:flex">
        <Brand />
        {guest ? (
          <div className="border-b border-outline-variant px-3 py-3">
            <PortalSwitch current="admin" />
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
            {guest ? null : (
              <>
                <p className="hidden text-[13px] text-secondary sm:block">Admin Portal</p>
                <span className="hidden text-outline sm:inline">/</span>
              </>
            )}
            <p className="truncate font-heading text-[16px] text-on-surface">{pageTitle(location.pathname)}</p>
          </div>
          <div className="flex min-w-0 flex-wrap items-center justify-end gap-3">
            {guest ? <PortalSwitch current="admin" /> : null}
            {guest ? null : (
              <NavLink to="/admin/queue" className="hidden sm:block">
                <Button type="button" className="h-9 px-3 text-[13px]">
                  Open submission queue
                </Button>
              </NavLink>
            )}
            <span className="relative text-secondary">
              <BellIcon />
              {reviewCount > 0 ? <span className="absolute -right-0.5 -top-0.5 h-2 w-2 rounded-full bg-warning" /> : null}
            </span>
            <div className="hidden text-right sm:block">
              <p className="text-[13px] font-medium text-on-surface">{user?.email}</p>
              <p className="text-[12px] text-secondary">{guest ? 'Demo reviewer' : 'Compliance officer'}</p>
            </div>
            <span className="inline-flex h-9 w-9 items-center justify-center rounded-full bg-primary text-[12px] font-semibold text-on-primary">
              {initialsFromEmail(user?.email ?? 'AD')}
            </span>
          </div>
        </header>
        <main className="mx-auto min-w-0 max-w-6xl px-4 py-6 lg:px-8 lg:py-8">
          {guest ? (
            <p className="mb-4 rounded-[8px] border border-outline-variant bg-surface-lowest px-4 py-3 text-[13px] text-on-surface">
              {DEMO_REVIEWER_ADMIN_MESSAGE}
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
        <p className="text-[12px] text-secondary">Admin Portal</p>
      </div>
    </div>
  )
}

function SidebarFooter({ guest, onSignOut }: { guest: boolean; onSignOut: () => void }) {
  return (
    <div className="border-t border-outline-variant p-4">
      <button type="button" className="inline-flex items-center gap-2 text-[13px] font-medium text-secondary hover:text-on-surface" onClick={onSignOut}>
        <LogoutIcon />
        {guest ? 'Start new demo session' : 'Logout'}
      </button>
    </div>
  )
}

export function AdminPageHeader({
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

export function StateCard({ children }: { children: ReactNode }) {
  return (
    <section className="rounded-[10px] border border-outline-variant bg-surface-lowest p-6">
      <div className="text-[14px] text-on-surface-variant">{children}</div>
    </section>
  )
}
