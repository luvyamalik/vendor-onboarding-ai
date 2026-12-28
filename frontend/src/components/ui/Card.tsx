import type { ReactNode } from 'react'

export function Card({
  children,
  className = '',
}: {
  children: ReactNode
  className?: string
}) {
  return (
    <section className={`rounded-[10px] border border-outline-variant bg-surface-lowest p-6 ${className}`}>
      {children}
    </section>
  )
}
