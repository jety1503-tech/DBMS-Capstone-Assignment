import { useState } from 'react'
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend } from 'recharts'
import { api } from '../api'
import { Card, Modal, Field, ErrorBox, PageHeader, Spinner, Empty, Progress, StatusBadge, ChartTip, AXIS, C, inr, day, useLoad } from '../ui'

const now = new Date()
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

export default function Budgets() {
  const [month, setMonth] = useState(now.getMonth() + 1)
  const [year, setYear] = useState(now.getFullYear())
  const { data, loading, reload } = useLoad(async () => ({
    budgets: await api('/budgets', { params: { month, year } }), compare: await api('/budgets/compare', { params: { month, year } }),
    goals: await api('/goals'), cats: await api('/categories'),
  }), [month, year])
  const [bf, setBf] = useState(null)
  const [gf, setGf] = useState(null)
  const [contrib, setContrib] = useState(null)
  const [err, setErr] = useState('')

  const saveBudget = async (e) => {
    e.preventDefault(); setErr('')
    try {
      if (bf._id) await api(`/budgets/${bf._id}`, { method: 'PUT', body: { monthlyLimit: Number(bf.monthlyLimit) } })
      else await api('/budgets', { method: 'POST', body: { category: bf.category, monthlyLimit: Number(bf.monthlyLimit), month, year } })
      setBf(null); reload()
    } catch (x) { setErr(x.message) }
  }
  const saveGoal = async (e) => {
    e.preventDefault(); setErr('')
    try { await api('/goals', { method: 'POST', body: { name: gf.name, targetAmount: Number(gf.targetAmount), deadline: gf.deadline || null } }); setGf(null); reload() }
    catch (x) { setErr(x.message) }
  }
  const addMoney = async (e) => {
    e.preventDefault(); setErr('')
    try { await api(`/goals/${contrib.goal._id}/contribute`, { method: 'POST', body: { amount: Number(contrib.amount) } }); setContrib(null); reload() }
    catch (x) { setErr(x.message) }
  }

  return (
    <>
      <PageHeader title="Budgets & Savings Goals" subtitle="Category limits, utilization alerts, planned vs actual spending">
        <select className="input w-auto" value={month} onChange={(e) => setMonth(+e.target.value)}>{MONTHS.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}</select>
        <input type="number" className="input w-24" value={year} onChange={(e) => setYear(+e.target.value)} />
        <button className="btn-primary" onClick={() => { setErr(''); setBf({ category: '', monthlyLimit: '' }) }}>+ Budget</button>
      </PageHeader>
      {loading || !data ? <Spinner /> : (
        <div className="space-y-5">
          <div className="grid gap-5 lg:grid-cols-2">
            <Card title={`Budget utilization · ${MONTHS[month - 1]} ${year}`}>
              {!data.budgets.length ? <Empty text="No budgets for this month" /> : (
                <div className="space-y-4">{data.budgets.map((b) => (
                  <div key={b._id}>
                    <div className="mb-1 flex items-center justify-between text-sm">
                      <span className="font-medium text-slate-100">{b.category} <StatusBadge status={b.state} /></span>
                      <span className="text-xs text-slate-400">{inr(b.spent)} / {inr(b.monthlyLimit)} · {b.utilization}%
                        <button className="ml-2 text-cyan-300" onClick={() => { setErr(''); setBf(b) }}>edit</button>
                        <button className="ml-2 text-rose-300" onClick={() => confirm('Delete budget?') && api(`/budgets/${b._id}`, { method: 'DELETE' }).then(reload)}>delete</button></span>
                    </div>
                    <Progress value={b.utilization} state={b.state} />
                    {b.state !== 'ok' && <p className="mt-1 text-xs text-amber-300">{b.state === 'exceeded' ? `Over budget by ${inr(-b.remaining)}` : `Only ${inr(b.remaining)} left`}</p>}
                  </div>))}</div>)}
            </Card>
            <Card title="Planned vs actual">
              {!data.compare.length ? <Empty /> : (
                <ResponsiveContainer width="100%" height={Math.max(260, data.compare.length * 28)}>
                  <BarChart data={data.compare} layout="vertical" margin={{ left: 30 }}>
                    <CartesianGrid stroke={AXIS.stroke} horizontal={false} />
                    <XAxis type="number" tick={AXIS.tick} axisLine={false} tickLine={false} />
                    <YAxis type="category" dataKey="category" tick={{ ...AXIS.tick, fill: '#cbd5e1' }} width={100} axisLine={false} tickLine={false} />
                    <Tooltip content={<ChartTip />} /><Legend />
                    <Bar dataKey="planned" name="Planned" fill={C.cyan} radius={[0, 4, 4, 0]} />
                    <Bar dataKey="actual" name="Actual" fill={C.amber} radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>)}
            </Card>
          </div>
          <Card title="Savings goals" action={<button className="btn-primary btn-sm" onClick={() => { setErr(''); setGf({ name: '', targetAmount: '', deadline: '' }) }}>+ Goal</button>}>
            {!data.goals.length ? <Empty text="No goals yet" /> : (
              <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{data.goals.map((g) => (
                <div key={g._id} className="rounded-xl border border-white/10 bg-white/5 p-4">
                  <div className="flex items-start justify-between"><p className="font-semibold text-white">{g.name}</p><StatusBadge status={g.status} /></div>
                  <p className="mt-1 text-xs text-slate-400">Deadline: {day(g.deadline)}</p>
                  <p className="mt-3 text-sm text-slate-300">{inr(g.savedAmount)} <span className="text-slate-500">of {inr(g.targetAmount)}</span></p>
                  <div className="mt-2"><Progress value={g.progress} state="ok" /></div>
                  <div className="mt-3 flex items-center justify-between"><span className="text-xs text-emerald-300">{g.progress}%</span>
                    <span><button className="btn-ghost btn-sm mr-1" onClick={() => { setErr(''); setContrib({ goal: g, amount: '' }) }}>+ Add money</button>
                      <button className="btn-danger btn-sm" onClick={() => confirm('Delete goal?') && api(`/goals/${g._id}`, { method: 'DELETE' }).then(reload)}>✕</button></span></div>
                </div>))}</div>)}
          </Card>
        </div>
      )}
      {bf && (
        <Modal title={bf._id ? `Edit ${bf.category} budget` : 'New monthly budget'} onClose={() => setBf(null)}>
          <ErrorBox msg={err} />
          <form onSubmit={saveBudget}>
            {!bf._id && <Field label="Category"><select className="input" required value={bf.category} onChange={(e) => setBf({ ...bf, category: e.target.value })}><option value="">Select...</option>{data.cats.filter((c) => c.type === 'expense').map((c) => <option key={c._id}>{c.name}</option>)}</select></Field>}
            <Field label={`Monthly limit (₹) for ${MONTHS[month - 1]} ${year}`}><input type="number" min="1" required className="input" value={bf.monthlyLimit} onChange={(e) => setBf({ ...bf, monthlyLimit: e.target.value })} /></Field>
            <button className="btn-primary w-full">Save budget</button>
          </form>
        </Modal>)}
      {gf && (
        <Modal title="New savings goal" onClose={() => setGf(null)}>
          <ErrorBox msg={err} />
          <form onSubmit={saveGoal}>
            <Field label="Goal name"><input className="input" required minLength={2} value={gf.name} onChange={(e) => setGf({ ...gf, name: e.target.value })} /></Field>
            <Field label="Target (₹)"><input type="number" min="1" required className="input" value={gf.targetAmount} onChange={(e) => setGf({ ...gf, targetAmount: e.target.value })} /></Field>
            <Field label="Deadline"><input type="date" className="input" value={gf.deadline} onChange={(e) => setGf({ ...gf, deadline: e.target.value })} /></Field>
            <button className="btn-primary w-full">Create goal</button>
          </form>
        </Modal>)}
      {contrib && (
        <Modal title={`Add to ${contrib.goal.name}`} onClose={() => setContrib(null)}>
          <ErrorBox msg={err} />
          <form onSubmit={addMoney}>
            <Field label="Amount (₹)"><input type="number" min="1" required className="input" value={contrib.amount} onChange={(e) => setContrib({ ...contrib, amount: e.target.value })} /></Field>
            <button className="btn-primary w-full">Add</button>
          </form>
        </Modal>)}
    </>
  )
}
