import type { InputHTMLAttributes, ReactNode } from 'react'

type FieldProps = InputHTMLAttributes<HTMLInputElement> & {
  label: string
  icon?: ReactNode
  aside?: ReactNode
  hint?: string
  invalid?: boolean
}

export function Field({ label, icon, aside, hint, invalid = false, className = '', id, ...props }: FieldProps) {
  const fieldId = id ?? props.name
  return (
    <label className="block" htmlFor={fieldId}>
      <span className="mb-1.5 flex items-center justify-between gap-3">
        <span className="text-[14px] font-medium text-on-surface">{label}</span>
        {aside}
      </span>
      <span className="relative block">
        {icon ? <span className="pointer-events-none absolute inset-y-0 left-3 flex items-center text-outline">{icon}</span> : null}
        <input
          id={fieldId}
          className={`h-10 w-full rounded-[6px] border bg-surface-lowest px-3 text-[14px] text-on-surface outline-none transition-colors duration-120 ease-out placeholder:text-outline focus:border-primary ${
            invalid ? 'border-warning' : 'border-outline-variant'
          } ${icon ? 'pl-9' : ''} ${className}`}
          {...props}
        />
      </span>
      {hint ? <span className={`mt-1.5 block text-[12px] ${invalid ? 'text-warning' : 'text-secondary'}`}>{hint}</span> : null}
    </label>
  )
}
