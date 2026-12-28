import type { ButtonHTMLAttributes, ReactNode } from 'react'

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'secondary' | 'ghost'
  children: ReactNode
}

export function Button({ variant = 'primary', className = '', children, ...props }: ButtonProps) {
  const styles = {
    primary: 'bg-primary text-on-primary hover:bg-primary-container',
    secondary: 'border border-outline-variant bg-surface-lowest text-on-surface hover:bg-surface-low',
    ghost: 'text-secondary hover:bg-surface-low',
  }[variant]

  return (
    <button
      className={`inline-flex h-10 items-center justify-center gap-2 rounded-[6px] px-4 text-[14px] font-medium transition-colors duration-120 ease-out disabled:cursor-not-allowed disabled:opacity-50 ${styles} ${className}`}
      {...props}
    >
      {children}
    </button>
  )
}
