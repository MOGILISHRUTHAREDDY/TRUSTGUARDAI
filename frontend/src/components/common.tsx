import { FolderOpen, ShieldCheck, TriangleAlert, type LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'

export function Brand() {
  return <span className="brand"><span className="brand-mark"><ShieldCheck size={21} strokeWidth={2.2} /></span><span>TruthLens <b>AI</b></span></span>
}

export function Heading({ kicker, title, description, action }: { kicker?: string; title: string; description?: string; action?: ReactNode }) {
  return <header className="page-heading">
    <div>{kicker && <p className="kicker">{kicker}</p>}<h1>{title}</h1>{description && <p>{description}</p>}</div>
    {action}
  </header>
}

export function Status({ children, tone = 'neutral' }: { children: ReactNode; tone?: string }) {
  return <span className={'status status-' + tone}><span className="status-dot" aria-hidden="true" />{children}</span>
}

export function Empty({ icon: Icon = FolderOpen, title, description, action }: { icon?: LucideIcon; title: string; description: string; action?: ReactNode }) {
  return <div className="empty-state"><span className="tool-icon purple"><Icon size={20} /></span><h3>{title}</h3><p>{description}</p>{action}</div>
}

export function ErrorNotice({ message }: { message: string }) {
  return <div className="error-notice" role="alert"><TriangleAlert size={17} aria-hidden="true" />{message}</div>
}

export function Skeleton() {
  return <div className="skeleton-wrap" role="status" aria-label="Loading"><div className="skeleton" /><div className="skeleton" /><div className="skeleton" /></div>
}

export function percent(value: number | null | undefined, digits = 0) {
  return typeof value === 'number' && Number.isFinite(value) ? (value * 100).toFixed(digits) + '%' : '—'
}

export function humanize(value: string) {
  const words = value.replaceAll('_', ' ').replaceAll('-', ' ')
  return words.charAt(0).toUpperCase() + words.slice(1)
}

export function dateTime(value: string) {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? 'Date unavailable' : new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(date)
}
