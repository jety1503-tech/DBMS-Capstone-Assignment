import { useState } from 'react'
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend, PieChart, Pie, Cell, LineChart, Line } from 'recharts'
import { api } from '../api'
import { useAuth } from '../auth'
import { Card, Stat, PageHeader, Tabs, Spinner, Empty, ErrorBox, OkBox, Progress, ChartTip, AXIS, C, PALETTE, inr, day, useLoad, Modal } from '../ui'

export default function Analytics() {
  const { user } = useAuth()
  const isMember = user.role === 'member'
  const sc = user.role === 'super_admin' ? 'global' : 'team'
  const [scope, setScope] = useState(isMember ? 'me' : sc)
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const [view, setView] = useState(null)
  const { data: d, loading } = useLoad(async () => {
    const p = { scope }
    const [summary, monthly, cats, cmp, util, top] = await Promise.all([
      api('/analytics/summary', { params: p }), api('/analytics/monthly', { params: { ...p, months: 12 } }), api('/analytics/categories', { params: { ...p, limit: 5 } }),
      api('/analytics/comparison', { params: p }), api('/analytics/budget-utilization', { params: { ...p, limit: 8 } }), api('/analytics/top-expenses', { params: { ...p, limit: 5 } }),
    ])
    const o = { summary, monthly, cats, cmp, util, top }
    if (scope !== 'me') { o.users = await api('/analytics/users', { params: { scope, limit: 8 } }); o.teams = await api('/analytics/teams') }
    return o
  }, [scope])
  const reports = useLoad(() => api('/reports'))

  const save = async () => {
    setErr(''); setMsg('')
    try { await api('/reports/generate', { method: 'POST', body: { scope, title: `${scope === 'me' ? 'Personal' : scope === 'team' ? 'Team' : 'Platform'} report ${day(new Date().toISOString())}` } }); setMsg('Report saved to the reports collection.'); reports.reload() }
    catch (x) { setErr(x.message) }
  }
  const s = d?.summary

  return (
    <>
      <PageHeader title="Financial Analytics" subtitle="Every chart below is the result of a MongoDB aggregation pipeline">
        {!isMember && <Tabs value={scope} onChange={setScope} tabs={[[sc, sc === 'global' ? 'Platform' : 'Team'], ['me', 'Personal']]} />}
        <button className="btn-primary" onClick={save}>Save report</button>
      </PageHeader>
      <OkBox msg={msg} /><ErrorBox msg={err} />
      {loading || !d ? <Spinner /> : (
        <div className="space-y-5">
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Stat label="Total income" value={inr(s.totalIncome)} color={C.emerald} />
            <Stat label="Total expenses" value={inr(s.totalExpense)} color={C.rose} />
            <Stat label="Net savings" value={inr(s.netSavings)} color={C.violet} />
            <Stat label="Month vs last month" value={d.cmp.changePercent === null ? 'n/a' : `${d.cmp.changePercent > 0 ? '+' : ''}${d.cmp.changePercent}%`} color={d.cmp.changePercent > 0 ? C.amber : C.cyan} sub={`${inr(d.cmp.current.total)} vs ${inr(d.cmp.previous.total)}`} />
          </div>
          <div className="grid gap-5 lg:grid-cols-2">
            <Card title="Monthly income, expenses and savings">
              <ResponsiveContainer width="100%" height={280}>
                <LineChart data={d.monthly}><CartesianGrid stroke={AXIS.stroke} vertical={false} /><XAxis dataKey="month" tick={AXIS.tick} axisLine={false} tickLine={false} /><YAxis tick={AXIS.tick} axisLine={false} tickLine={false} tickFormatter={(v) => v / 1000 + 'k'} />
                  <Tooltip content={<ChartTip />} /><Legend />
                  {[['income', 'Income', C.emerald], ['expense', 'Expenses', C.rose], ['savings', 'Savings', C.cyan]].map(([k, n, c]) => <Line key={k} type="monotone" dataKey={k} name={n} stroke={c} strokeWidth={2.5} dot={{ r: 3 }} style={{ filter: `drop-shadow(0 0 5px ${c})` }} />)}
                </LineChart>
              </ResponsiveContainer>
            </Card>
            <Card title="Top 5 spending categories ($group, $sort, $limit)">
              {!d.cats.length ? <Empty /> : (
                <ResponsiveContainer width="100%" height={280}>
                  <PieChart><Pie data={d.cats} dataKey="totalSpent" nameKey="category" outerRadius={100} innerRadius={50} stroke="none" label={(e) => `${e.percent}%`}>{d.cats.map((_, i) => <Cell key={i} fill={PALETTE[i]} />)}</Pie><Tooltip content={<ChartTip />} /><Legend /></PieChart>
                </ResponsiveContainer>)}
            </Card>
          </div>
          {d.users && (
            <div className="grid gap-5 lg:grid-cols-2">
              <Card title="User-wise expenditure ($lookup + $unwind)">
                <ResponsiveContainer width="100%" height={Math.max(220, d.users.length * 32)}>
                  <BarChart data={d.users} layout="vertical" margin={{ left: 20 }}><CartesianGrid stroke={AXIS.stroke} horizontal={false} /><XAxis type="number" tick={AXIS.tick} axisLine={false} tickLine={false} tickFormatter={(v) => v / 1000 + 'k'} /><YAxis type="category" dataKey="name" width={110} tick={{ ...AXIS.tick, fill: '#cbd5e1' }} axisLine={false} tickLine={false} /><Tooltip content={<ChartTip />} /><Bar dataKey="totalSpent" name="Spent" fill={C.violet} radius={[0, 6, 6, 0]} /></BarChart>
                </ResponsiveContainer>
              </Card>
              <Card title="Team-wise report">
                {!d.teams.length ? <Empty /> : <table className="w-full"><thead><tr><th className="th">Team head</th><th className="th text-right">Income</th><th className="th text-right">Expenses</th><th className="th text-right">Users</th></tr></thead>
                  <tbody>{d.teams.map((t) => <tr key={t.teamHeadId} className="border-t border-white/5"><td className="td">{t.name}</td><td className="td text-right text-emerald-300">{inr(t.income)}</td><td className="td text-right text-rose-300">{inr(t.expense)}</td><td className="td text-right">{t.activeUsers}</td></tr>)}</tbody></table>}
              </Card>
            </div>)}
          <div className="grid gap-5 lg:grid-cols-2">
            <Card title="Budget utilization">
              {!d.util.length ? <Empty text="No budgets this month" /> : <div className="space-y-3">{d.util.map((b) => (
                <div key={b._id}><div className="mb-1 flex justify-between text-xs"><span>{b.category}{scope !== 'me' && ` · ${b.userName}`}</span><span className="text-slate-400">{Math.round(b.utilization)}%</span></div>
                  <Progress value={b.utilization} state={b.utilization >= 100 ? 'exceeded' : b.utilization >= 80 ? 'warning' : 'ok'} /></div>))}</div>}
            </Card>
            <Card title="Highest expenses (sort + limit + projection)">
              {!d.top.length ? <Empty /> : <div className="divide-y divide-white/5">{d.top.map((t) => <div key={t._id} className="flex justify-between py-2 text-sm"><div><p>{t.description}</p><p className="text-xs text-slate-500">{day(t.date)} · {t.category}</p></div><span className="font-semibold text-rose-300">{inr(t.amount)}</span></div>)}</div>}
            </Card>
          </div>
        </div>
      )}
      <Card title="Saved reports" className="mt-5">
        {!reports.data?.length ? <Empty text="No saved reports yet" /> : <div className="divide-y divide-white/5">{reports.data.map((r) => (
          <div key={r._id} className="flex items-center justify-between py-2 text-sm"><span>{r.title} <span className="text-xs text-slate-500">({r.scope}) {day(r.createdAt)}</span></span>
            <button className="btn-ghost btn-sm" onClick={async () => setView(await api(`/reports/${r._id}`))}>View</button></div>))}</div>}
      </Card>
      {view && <Modal title={view.title} onClose={() => setView(null)} wide>
        <div className="grid grid-cols-2 gap-3 text-sm">
          <p>Income: <b className="text-emerald-300">{inr(view.summary.totalIncome)}</b></p><p>Expenses: <b className="text-rose-300">{inr(view.summary.totalExpense)}</b></p>
          <p>Net savings: <b>{inr(view.summary.netSavings)}</b></p><p>Pending approvals: <b>{view.summary.pendingApprovals}</b></p>
        </div>
        <p className="label mt-4">Top categories</p>{view.topCategories.map((c) => <p key={c.category} className="text-sm">{c.category}: {inr(c.totalSpent)} ({c.percent}%)</p>)}
        {view.topSpenders?.length > 0 && <><p className="label mt-4">Top spenders</p>{view.topSpenders.map((c) => <p key={c.userId} className="text-sm">{c.name}: {inr(c.totalSpent)}</p>)}</>}
      </Modal>}
    </>
  )
}
