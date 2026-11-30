import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, PieChart, Pie, Cell, Legend, AreaChart, Area } from 'recharts'
import { api } from '../api'
import { useAuth, ROLE_LABEL, ROLE_COLOR } from '../auth'
import { Card, Stat, inr, day, useLoad, Spinner, Empty, Progress, ChartTip, AXIS, C, PALETTE, PageHeader, StatusBadge, RoleBadge, Tabs } from '../ui'

const TITLE = {
  super_admin: ['Super Admin Dashboard', 'Platform-wide activity, departments and security'],
  admin: ['Admin Dashboard', 'Department expenditure, teams and approvals'],
  manager: ['Manager Dashboard', 'Team expenditure, budget utilization and pending approvals'],
  supervisor: ['Supervisor Dashboard', 'Your members, approvals and team spending'],
  member: ['My Dashboard', 'Balances, income, expenses, budgets and savings goals'],
}

function Monthly({ data }) {
  return (
    <ResponsiveContainer width="100%" height={260}>
      <AreaChart data={data}>
        <defs>
          <linearGradient id="gi" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={C.emerald} stopOpacity={0.6} /><stop offset="100%" stopColor={C.emerald} stopOpacity={0} /></linearGradient>
          <linearGradient id="ge" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={C.rose} stopOpacity={0.6} /><stop offset="100%" stopColor={C.rose} stopOpacity={0} /></linearGradient>
        </defs>
        <CartesianGrid stroke={AXIS.stroke} vertical={false} />
        <XAxis dataKey="month" tick={AXIS.tick} axisLine={false} tickLine={false} />
        <YAxis tick={AXIS.tick} axisLine={false} tickLine={false} tickFormatter={(v) => (v >= 1000 ? v / 1000 + 'k' : v)} />
        <Tooltip content={<ChartTip />} />
        <Legend />
        <Area type="monotone" dataKey="income" name="Income" stroke={C.emerald} fill="url(#gi)" strokeWidth={2.5} style={{ filter: `drop-shadow(0 0 6px ${C.emerald})` }} />
        <Area type="monotone" dataKey="expense" name="Expenses" stroke={C.rose} fill="url(#ge)" strokeWidth={2.5} style={{ filter: `drop-shadow(0 0 6px ${C.rose})` }} />
      </AreaChart>
    </ResponsiveContainer>
  )
}

function Donut({ data }) {
  if (!data?.length) return <Empty text="No expenses yet" />
  return (
    <ResponsiveContainer width="100%" height={260}>
      <PieChart>
        <Pie data={data} dataKey="totalSpent" nameKey="category" innerRadius={55} outerRadius={90} paddingAngle={3} stroke="none">
          {data.map((_, i) => <Cell key={i} fill={PALETTE[i % PALETTE.length]} style={{ filter: `drop-shadow(0 0 5px ${PALETTE[i % PALETTE.length]}88)` }} />)}
        </Pie>
        <Tooltip content={<ChartTip />} />
        <Legend wrapperStyle={{ fontSize: 11 }} />
      </PieChart>
    </ResponsiveContainer>
  )
}

function Budgets({ rows }) {
  if (!rows?.length) return <Empty text="No budgets for this month. Create one in Budgets & Goals." />
  return <div className="space-y-3">{rows.slice(0, 5).map((b) => (
    <div key={b._id || b.category}>
      <div className="mb-1 flex justify-between text-xs"><span className="text-slate-200">{b.category}{b.userName ? ` · ${b.userName}` : ''}</span><span className="text-slate-400">{inr(b.spent)} / {inr(b.monthlyLimit)} ({Math.round(b.utilization)}%)</span></div>
      <Progress value={b.utilization} state={b.utilization >= 100 ? 'exceeded' : b.utilization >= 80 ? 'warning' : 'ok'} />
    </div>))}</div>
}

function Goals({ rows }) {
  if (!rows?.length) return <Empty text="No savings goals yet" />
  return <div className="space-y-3">{rows.slice(0, 4).map((g) => (
    <div key={g._id}>
      <div className="mb-1 flex justify-between text-xs"><span className="text-slate-200">{g.name}</span><span className="text-slate-400">{inr(g.savedAmount)} / {inr(g.targetAmount)}</span></div>
      <Progress value={g.progress} state="ok" />
    </div>))}</div>
}

function Recent({ rows }) {
  if (!rows?.length) return <Empty />
  return <div className="divide-y divide-white/5">{rows.map((t) => (
    <div key={t._id} className="flex items-center justify-between py-2 text-sm">
      <div><p className="text-slate-100">{t.description || t.category}</p><p className="text-xs text-slate-500">{day(t.date)} · {t.category}</p></div>
      <span className={t.type === 'income' ? 'font-semibold text-emerald-300' : t.type === 'expense' ? 'font-semibold text-rose-300' : 'text-sky-300'}>{t.type === 'income' ? '+' : t.type === 'expense' ? '-' : '↔'}{inr(t.amount)}</span>
    </div>))}</div>
}

function Pending({ rows }) {
  if (!rows?.length) return <Empty text="No requests waiting for you" />
  return <div className="divide-y divide-white/5">{rows.slice(0, 5).map((r) => (
    <div key={r._id} className="flex items-center justify-between py-2 text-sm">
      <div><p className="text-slate-100">{r.submittedByName} · {r.category}</p><p className="text-xs text-slate-500">{r.reason}</p></div>
      <span className="font-semibold text-amber-300">{inr(r.amount)}</span>
    </div>))}<Link to="/approvals" className="btn-primary btn-sm mt-3 w-full">Review requests</Link></div>
}

function Ranking({ rows }) {
  if (!rows?.length) return <Empty />
  return (
    <ResponsiveContainer width="100%" height={Math.max(180, rows.length * 34)}>
      <BarChart data={rows} layout="vertical" margin={{ left: 20 }}>
        <CartesianGrid stroke={AXIS.stroke} horizontal={false} />
        <XAxis type="number" tick={AXIS.tick} axisLine={false} tickLine={false} tickFormatter={(v) => v / 1000 + 'k'} />
        <YAxis type="category" dataKey="name" tick={{ ...AXIS.tick, fill: '#cbd5e1' }} width={110} axisLine={false} tickLine={false} />
        <Tooltip content={<ChartTip />} />
        <Bar dataKey="totalSpent" name="Spent" fill={C.violet} radius={[0, 6, 6, 0]} style={{ filter: `drop-shadow(0 0 6px ${C.violet}99)` }} />
      </BarChart>
    </ResponsiveContainer>
  )
}

function Teams({ rows }) {
  if (!rows?.length) return <Empty />
  return (
    <ResponsiveContainer width="100%" height={240}>
      <BarChart data={rows}>
        <CartesianGrid stroke={AXIS.stroke} vertical={false} />
        <XAxis dataKey="name" tick={AXIS.tick} axisLine={false} tickLine={false} />
        <YAxis tick={AXIS.tick} axisLine={false} tickLine={false} tickFormatter={(v) => v / 1000 + 'k'} />
        <Tooltip content={<ChartTip />} /><Legend />
        <Bar dataKey="income" name="Income" fill={C.emerald} radius={[6, 6, 0, 0]} />
        <Bar dataKey="expense" name="Expenses" fill={C.rose} radius={[6, 6, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  )
}

function Roles({ rows }) {
  if (!rows?.length) return <Empty />
  return (
    <ResponsiveContainer width="100%" height={240}>
      <PieChart>
        <Pie data={rows} dataKey="count" nameKey="role" outerRadius={85} stroke="none" label={(e) => e.count}>
          {rows.map((r) => <Cell key={r.role} fill={ROLE_COLOR[r.role]} />)}
        </Pie>
        <Tooltip content={<ChartTip money={false} />} /><Legend formatter={(v) => ROLE_LABEL[v]} wrapperStyle={{ fontSize: 11 }} />
      </PieChart>
    </ResponsiveContainer>
  )
}

export default function Dashboard() {
  const { user } = useAuth()
  const role = user.role
  const isMember = role === 'member'
  const [scope, setScope] = useState(isMember ? 'me' : role === 'super_admin' ? 'global' : 'team')
  const teamScope = scope !== 'me'
  const [title, sub] = TITLE[role]

  const { data: d, loading, error } = useLoad(async () => {
    const p = { scope }
    const [summary, monthly, cats] = await Promise.all([
      api('/analytics/summary', { params: p }), api('/analytics/monthly', { params: { ...p, months: 8 } }),
      api('/analytics/categories', { params: { ...p, limit: 6 } }),
    ])
    const out = { summary, monthly, cats }
    const jobs = []
    if (!teamScope) {
      jobs.push(api('/budgets').then((v) => (out.budgets = v)), api('/goals').then((v) => (out.goals = v)),
        api('/transactions', { params: { limit: 6 } }).then((v) => (out.recent = v.items)))
    } else {
      jobs.push(api('/analytics/users', { params: { scope, limit: 6 } }).then((v) => (out.ranking = v)),
        api('/analytics/budget-utilization', { params: { scope, limit: 5 } }).then((v) => (out.budgets = v)),
        api('/analytics/teams').then((v) => (out.teams = v)),
        api('/analytics/approval-stats', { params: { scope } }).then((v) => (out.apStats = v)))
      if (role !== 'super_admin') jobs.push(api('/approvals', { params: { scope: 'assigned', status: 'pending' } }).then((v) => (out.pending = v.items)))
      if (role === 'super_admin' || role === 'admin') jobs.push(api('/analytics/role-distribution').then((v) => (out.roles = v)))
      if (role === 'super_admin') jobs.push(api('/audit', { params: { limit: 6 } }).then((v) => (out.audit = v.items)))
    }
    await Promise.all(jobs)
    return out
  }, [scope])

  const s = d?.summary
  return (
    <>
      <PageHeader title={title} subtitle={sub}>
        {!isMember && <Tabs value={scope} onChange={setScope} tabs={[[role === 'super_admin' ? 'global' : 'team', role === 'super_admin' ? 'Platform' : 'Team'], ['me', 'My finances']]} />}
      </PageHeader>
      {error && <p className="text-rose-300">{error}</p>}
      {loading || !d ? <Spinner /> : (
        <div className="space-y-5">
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Stat label={teamScope ? 'Total assets' : 'Account balance'} value={inr(s.totalAssets)} color={C.cyan} sub={teamScope ? `${s.users} users in scope` : 'Across active accounts'} />
            <Stat label="Total income" value={inr(s.totalIncome)} color={C.emerald} sub={`${s.transactionCount} completed transactions`} />
            <Stat label="Total expenses" value={inr(s.totalExpense)} color={C.rose} sub={s.highestCategory ? `Highest: ${s.highestCategory.category} (${inr(s.highestCategory.totalSpent)})` : ''} />
            <Stat label="Net savings" value={inr(s.netSavings)} color={s.netSavings >= 0 ? C.violet : C.amber} sub={`${s.pendingApprovals} pending approvals`} />
          </div>
          <div className="grid gap-5 lg:grid-cols-3">
            <Card title="Income vs expenses (monthly)" className="lg:col-span-2"><Monthly data={d.monthly} /></Card>
            <Card title="Spending by category"><Donut data={d.cats} /></Card>
          </div>
          {!teamScope ? (
            <div className="grid gap-5 lg:grid-cols-3">
              <Card title="Monthly budget" action={<Link to="/budgets" className="text-xs text-cyan-300">Manage</Link>}><Budgets rows={d.budgets} /></Card>
              <Card title="Savings goals" action={<Link to="/budgets" className="text-xs text-cyan-300">Manage</Link>}><Goals rows={d.goals} /></Card>
              <Card title="Recent transactions" action={<Link to="/transactions" className="text-xs text-cyan-300">All</Link>}><Recent rows={d.recent} /></Card>
            </div>
          ) : (
            <>
              <div className="grid gap-5 lg:grid-cols-3">
                <Card title="Top spenders"><Ranking rows={d.ranking} /></Card>
                <Card title={role === 'supervisor' ? 'Teams below you' : 'Team comparison'} className="lg:col-span-2"><Teams rows={d.teams} /></Card>
              </div>
              <div className="grid gap-5 lg:grid-cols-3">
                {d.pending && <Card title="Waiting for your approval"><Pending rows={d.pending} /></Card>}
                <Card title="Budget utilization (highest first)"><Budgets rows={d.budgets} /></Card>
                {d.roles && <Card title="Users by role"><Roles rows={d.roles} /></Card>}
                {d.apStats && <Card title="Approval activity">
                  <div className="space-y-2">{d.apStats.map((a) => <div key={a.status} className="flex items-center justify-between"><StatusBadge status={a.status} /><span className="text-sm text-slate-300">{a.count} requests · {inr(a.amount)}</span></div>)}{!d.apStats.length && <Empty />}</div>
                </Card>}
                {d.audit && <Card title="Latest audit events" action={<Link to="/activity" className="text-xs text-cyan-300">All</Link>}>
                  <div className="divide-y divide-white/5">{d.audit.map((a) => <div key={a._id} className="py-1.5 text-xs"><span className="font-semibold text-cyan-300">{a.action}</span> <span className="text-slate-400">by {a.actorName || 'unknown'}</span></div>)}</div>
                </Card>}
              </div>
            </>
          )}
        </div>
      )}
    </>
  )
}
