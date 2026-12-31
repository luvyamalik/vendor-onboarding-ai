import { NavLink } from 'react-router-dom'

export function PortalSwitch({ current }: { current: 'vendor' | 'admin' }) {
  return (
    <div className="flex shrink-0 rounded-[6px] border border-outline-variant p-0.5" role="group" aria-label="Switch portal">
      <NavLink
        to="/vendor/submit"
        className={`whitespace-nowrap rounded-[4px] px-2.5 py-1 text-[12px] font-medium ${
          current === 'vendor' ? 'bg-secondary-container text-on-secondary-container' : 'text-secondary hover:text-on-surface'
        }`}
      >
        Vendor portal
      </NavLink>
      <NavLink
        to="/admin/queue"
        className={`whitespace-nowrap rounded-[4px] px-2.5 py-1 text-[12px] font-medium ${
          current === 'admin' ? 'bg-secondary-container text-on-secondary-container' : 'text-secondary hover:text-on-surface'
        }`}
      >
        Admin portal
      </NavLink>
    </div>
  )
}
