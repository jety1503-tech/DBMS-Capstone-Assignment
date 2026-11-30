import { useEffect, useState } from 'react'
import { ROLE_COLOR, ROLE_LABEL } from './auth'

export const inr = (n) => '₹' + Number(n || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })
export const inr2 = (n) => '₹' + Number(n || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
export const day = (s) => (s ? String(s).slice(0, 10) : '-')
export const when = (s) => (s ? new Date(s).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' }) : '-')
export const today = () => new Date().toISOString().slice(0, 10)

// Bright, high-contrast palette for charts on charcoal
export const C = { cyan: '#22d3ee', violet: '#a78bfa', emerald: '#34d399', amber: '#fbbf24', rose: '#fb7185', sky: '#38bdf8', pink: '#f472b6', lime: '#a3e635' }
export const PALETTE = [C.cyan, C.violet, C.emerald, C.amber, C.rose, C.sky, C.pink, C.lime]
export const AXIS = { stroke: 'rgba(255,255,255,.08)', tick: { fill: '#94a3b8', fontSize: 11 } }

export function Glass({ className = '', children, ...p }) {
  return <div className={`glass ${className}`} {...p}>{children}</div>
}

export function Card({ title, action, children, className = '' }) {
  return (
    <Glass className={`p-5 ${className}`}>
      {(title || action) && (
        <div className="mb-4 flex items-center justify-between gap-3">
          <h3 className="text-sm font-semibold tracking-wide text-slate-200">{title}</h3>
          {action}
        </div>
      )}
      {children}
    </Glass>
  )
}

export function Stat({ label, value, sub, color = C.cyan }) {
  return (
    <Glass className="relative overflow-hidden p-5">
      <div className="absolute -right-6 -top-6 h-24 w-24 rounded-full opacity-30 blur-2xl" style={{ background: color }} />
      <p className="text-xs font-medium uppercase tracking-wider text-slate-400">{label}</p>
      <p className="mt-2 text-2xl font-bold text-white" style={{ textShadow: `0 0 20px ${color}66` }}>{value}</p>
      {sub && <p className="mt-1 text-xs text-slate-400">{sub}</p>}
    </Glass>
  )
}

export function Badge({ children, color = '#94a3b8' }) {
  return (
    <span className="inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold capitalize"
      style={{ color, background: color + '22', border: `1px solid ${color}55` }}>{children}</span>
  )
}
export const RoleBadge = ({ role }) => <Badge color={ROLE_COLOR[role]}>{ROLE_LABEL[role] || role}</Badge>
const STATUS_COLOR = { completed: C.emerald, approved: C.emerald, active: C.emerald, ok: C.emerald, pending: C.amber, warning: C.amber,
  rejected: C.rose, exceeded: C.rose, inactive: C.rose, reversed: '#94a3b8' }
export const StatusBadge = ({ status }) => <Badge color={STATUS_COLOR[status] || '#94a3b8'}>{status}</Badge>

export function Modal({ title, onClose, children, wide }) {
  useEffect(() => {
    const h = (e) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', h)
    return () => window.removeEventListener('keydown', h)
  }, [onClose])
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-sm" onMouseDown={onClose}>
      <div className={`glass-strong max-h-[90vh] w-full overflow-y-auto p-6 ${wide ? 'max-w-3xl' : 'max-w-md'}`} onMouseDown={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold text-white">{title}</h2>
          <button onClick={onClose} className="text-slate-400 hover:text-white">✕</button>
        </div>
        {children}
      </div>
    </div>
  )
}

export function Field({ label, children }) {
  return <div className="mb-3"><label className="label">{label}</label>{children}</div>
}

export function Progress({ value, state }) {
  const color = state === 'exceeded' ? C.rose : state === 'warning' ? C.amber : C.emerald
  return (
    <div className="h-2.5 w-full overflow-hidden rounded-full bg-white/10">
      <div className="h-full rounded-full" style={{ width: `${Math.min(100, value)}%`, background: color, boxShadow: `0 0 12px ${color}` }} />
    </div>
  )
}

export function Spinner() {
  return <div className="flex justify-center p-10"><div className="h-8 w-8 animate-spin rounded-full border-2 border-cyan-400 border-t-transparent" /></div>
}
export const Empty = ({ text = 'Nothing here yet' }) => <p className="py-8 text-center text-sm text-slate-500">{text}</p>
export const ErrorBox = ({ msg }) => msg ? <div className="mb-3 rounded-xl border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-sm text-rose-200">{msg}</div> : null
export const OkBox = ({ msg }) => msg ? <div className="mb-3 rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-sm text-emerald-200">{msg}</div> : null

export function Tabs({ tabs, value, onChange }) {
  return (
    <div className="mb-5 inline-flex gap-1 rounded-xl border border-white/10 bg-white/5 p-1">
      {tabs.map(([k, label]) => (
        <button key={k} onClick={() => onChange(k)}
          className={`rounded-lg px-4 py-1.5 text-sm font-medium transition ${value === k ? 'text-slate-950' : 'text-slate-300 hover:bg-white/10'}`}
          style={value === k ? { backgroundImage: 'linear-gradient(135deg,#22d3ee,#a78bfa)' } : {}}>{label}</button>
      ))}
    </div>
  )
}

export function PageHeader({ title, subtitle, children }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold text-white glow-text">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-slate-400">{subtitle}</p>}
      </div>
      <div className="flex flex-wrap items-center gap-2">{children}</div>
    </div>
  )
}

export function ChartTip({ active, payload, label, money = true }) {
  if (!active || !payload?.length) return null
  return (
    <div className="glass-strong px-3 py-2 text-xs">
      {label && <p className="mb-1 font-semibold text-white">{label}</p>}
      {payload.map((p, i) => (
        <p key={i} style={{ color: p.color || p.payload?.fill }}>{p.name}: {money ? inr(p.value) : p.value}</p>
      ))}
    </div>
  )
}

// small hook: load data on mount / when deps change
export function useLoad(fn, deps = []) {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const reload = () => {
    setLoading(true)
    return fn().then((d) => { setData(d); setError('') }).catch((e) => setError(e.message)).finally(() => setLoading(false))
  }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { reload() }, deps)
  return { data, error, loading, reload, setData }
}

export function Pager({ page, pages, onChange }) {
  if (pages <= 1) return null
  return (
    <div className="mt-4 flex items-center justify-end gap-2 text-sm text-slate-400">
      <button className="btn-ghost btn-sm" disabled={page <= 1} onClick={() => onChange(page - 1)}>Prev</button>
      <span>Page {page} of {pages}</span>
      <button className="btn-ghost btn-sm" disabled={page >= pages} onClick={() => onChange(page + 1)}>Next</button>
    </div>
  )
}
