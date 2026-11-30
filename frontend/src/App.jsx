import { NavLink, Navigate, Route, Routes, useNavigate } from 'react-router-dom'
import { useEffect, useState } from 'react'
import { useAuth, ROLE_LABEL } from './auth'
import { api } from './api'
import { Spinner, RoleBadge, when } from './ui'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import Accounts from './pages/Accounts'
import Transactions from './pages/Transactions'
import Budgets from './pages/Budgets'
import Approvals from './pages/Approvals'
import Users from './pages/Users'
import Analytics from './pages/Analytics'
import Activity from './pages/Activity'
import Database from './pages/Database'

const NAV = [
  ['/', 'Dashboard', '◈', () => true],
  ['/accounts', 'Accounts', '▣', () => true],
  ['/transactions', 'Transactions', '⇄', () => true],
  ['/budgets', 'Budgets & Goals', '◔', () => true],
  ['/approvals', 'Approvals', '✔', () => true],
  ['/analytics', 'Analytics', '▤', () => true],
  ['/users', 'Users & Hierarchy', '☷', (u) => u.role !== 'member'],
  ['/activity', 'Notifications & Audit', '☰', () => true],
  ['/database', 'Database Tools', '⛁', (u) => ['super_admin', 'admin'].includes(u.role)],
]

function Bell() {
  const [data, setData] = useState({ items: [], unreadCount: 0 })
  const [open, setOpen] = useState(false)
  const nav = useNavigate()
  const load = () => api('/notifications', { params: { limit: 6 } }).then(setData).catch(() => {})
  useEffect(() => { load(); const t = setInterval(load, 20000); return () => clearInterval(t) }, [])
  return (
    <div className="relative">
      <button className="btn-ghost relative" onClick={() => { setOpen(!open); load() }}>
        🔔{data.unreadCount > 0 && <span className="absolute -right-1 -top-1 rounded-full bg-rose-500 px-1.5 text-[10px] font-bold text-white shadow-[0_0_10px_#fb7185]">{data.unreadCount}</span>}
      </button>
      {open && (
        <div className="glass-strong absolute right-0 z-40 mt-2 w-80 p-3">
          <div className="mb-2 flex items-center justify-between text-xs text-slate-400">
            <span>Recent notifications</span>
            <button className="text-cyan-300 hover:underline" onClick={() => api('/notifications/read-all', { method: 'POST' }).then(load)}>Mark all read</button>
          </div>
          {data.items.length === 0 && <p className="py-4 text-center text-sm text-slate-500">No notifications</p>}
          {data.items.map((n) => (
            <div key={n._id} className={`mb-1 rounded-lg p-2 text-sm ${n.read ? 'opacity-60' : 'bg-white/5'}`}>
              <p className="font-medium text-white">{n.title}</p>
              <p className="text-xs text-slate-400">{n.message}</p>
              <p className="mt-0.5 text-[10px] text-slate-500">{when(n.createdAt)}</p>
            </div>
          ))}
          <button className="btn-ghost btn-sm mt-2 w-full" onClick={() => { setOpen(false); nav('/activity') }}>View all</button>
        </div>
      )}
    </div>
  )
}

function Shell({ children }) {
  const { user, logout } = useAuth()
  const [menu, setMenu] = useState(false)
  return (
    <div className="flex min-h-screen">
      <aside className={`glass fixed inset-y-3 left-3 z-30 w-60 flex-col p-4 md:flex ${menu ? 'flex' : 'hidden'}`}>
        <div className="mb-6 flex items-center gap-2 px-2">
          <div className="grid h-9 w-9 place-items-center rounded-xl text-lg font-black text-slate-950" style={{ backgroundImage: 'linear-gradient(135deg,#22d3ee,#a78bfa)', boxShadow: '0 0 20px rgba(34,211,238,.5)' }}>F</div>
          <div><p className="font-bold leading-none text-white">FinTrack</p><p className="text-[10px] uppercase tracking-widest text-slate-400">Finance Hierarchy</p></div>
        </div>
        <nav className="flex-1 space-y-1 overflow-y-auto">
          {NAV.filter((n) => n[3](user)).map(([to, label, icon]) => (
            <NavLink key={to} to={to} end={to === '/'} onClick={() => setMenu(false)}
              className={({ isActive }) => `flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition ${isActive ? 'bg-cyan-400/15 text-cyan-200 shadow-[inset_0_0_0_1px_rgba(34,211,238,.35),0_0_18px_rgba(34,211,238,.18)]' : 'text-slate-300 hover:bg-white/8'}`}>
              <span className="w-5 text-center">{icon}</span>{label}
            </NavLink>
          ))}
        </nav>
        <div className="mt-3 rounded-xl border border-white/10 bg-white/5 p-3">
          <p className="truncate text-sm font-semibold text-white">{user.name}</p>
          <p className="mb-2 truncate text-xs text-slate-400">{user.email}</p>
          <div className="flex items-center justify-between"><RoleBadge role={user.role} /><button className="text-xs text-rose-300 hover:underline" onClick={logout}>Logout</button></div>
        </div>
      </aside>
      <div className="flex-1 md:pl-64">
        <header className="sticky top-0 z-20 flex items-center justify-between px-4 py-3 md:px-8">
          <button className="btn-ghost md:hidden" onClick={() => setMenu(!menu)}>☰</button>
          <p className="hidden text-sm text-slate-400 md:block">{ROLE_LABEL[user.role]} · Level {user.level}</p>
          <Bell />
        </header>
        <main className="px-4 pb-10 md:px-8">{children}</main>
      </div>
    </div>
  )
}

export default function App() {
  const { user, loading } = useAuth()
  if (loading) return <Spinner />
  return (
    <Routes>
      <Route path="/login" element={user ? <Navigate to="/" /> : <Login />} />
      {user ? (
        <Route path="*" element={
          <Shell>
            <Routes>
              <Route path="/" element={<Dashboard />} />
              <Route path="/accounts" element={<Accounts />} />
              <Route path="/transactions" element={<Transactions />} />
              <Route path="/budgets" element={<Budgets />} />
              <Route path="/approvals" element={<Approvals />} />
              <Route path="/analytics" element={<Analytics />} />
              <Route path="/users" element={user.role === 'member' ? <Navigate to="/" /> : <Users />} />
              <Route path="/activity" element={<Activity />} />
              <Route path="/database" element={['super_admin', 'admin'].includes(user.role) ? <Database /> : <Navigate to="/" />} />
              <Route path="*" element={<Navigate to="/" />} />
            </Routes>
          </Shell>} />
      ) : (
        <Route path="*" element={<Navigate to="/login" />} />
      )}
    </Routes>
  )
}
