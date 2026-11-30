import { useState } from 'react'
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Cell } from 'recharts'
import { api } from '../api'
import { useAuth } from '../auth'
import { Card, Modal, Field, ErrorBox, OkBox, PageHeader, StatusBadge, Spinner, Empty, Tabs, ChartTip, AXIS, PALETTE, inr, inr2, day, when, today, useLoad, Badge, C } from '../ui'

const HIST_COLOR = { submitted: C.sky, escalated: C.amber, approved: C.emerald, rejected: C.rose }
const CATS = ['Business Meals', 'Travel', 'Office Supplies', 'Education', 'Shopping', 'Healthcare', 'Food', 'Transport']

function History({ r }) {
  return (
    <div className="mt-2 space-y-1 rounded-xl bg-black/25 p-3 text-xs">
      {r.history.map((h, i) => (
        <div key={i} className="flex items-center gap-2"><Badge color={HIST_COLOR[h.action] || '#94a3b8'}>{h.action}</Badge><span className="text-slate-400">{when(h.at)}</span><span className="text-slate-300">{h.note}</span></div>
      ))}
    </div>
  )
}

export default function Approvals() {
  const { user } = useAuth()
  const can = { submit: user.permissions.includes('approval:submit'), review: user.permissions.includes('approval:review'), monitor: user.permissions.includes('approval:monitor') }
  const tabs = [...(can.submit ? [['mine', 'My requests']] : []), ...(can.review ? [['assigned', 'To review']] : []), ...(can.monitor ? [['team', 'Team activity']] : [])]
  const [tab, setTab] = useState(tabs[0][0])
  const [status, setStatus] = useState('')
  const list = useLoad(() => api('/approvals', { params: { scope: tab, status } }), [tab, status])
  const stats = useLoad(() => (can.monitor ? api('/approvals/activity', { params: { scope: user.role === 'super_admin' ? 'global' : 'team' } }) : Promise.resolve([])), [])
  const meta = useLoad(async () => ({ accs: await api('/accounts') }))
  const [open, setOpen] = useState(null)
  const [form, setForm] = useState(null)
  const [dec, setDec] = useState(null)
  const [err, setErr] = useState('')
  const [ok, setOk] = useState('')
  const accs = (meta.data?.accs || []).filter((a) => a.status === 'active')

  const submit = async (e) => {
    e.preventDefault(); setErr('')
    try {
      const r = await api('/approvals', { method: 'POST', body: { ...form, amount: Number(form.amount) } })
      setForm(null); setOk(`Request sent to ${r.assignedRole}${r.history.length > 2 ? ' (auto-escalated because the amount is above lower approval limits)' : ''}.`); list.reload()
    } catch (x) { setErr(x.message) }
  }
  const decide = async (e) => {
    e.preventDefault(); setErr('')
    try {
      const r = await api(`/approvals/${dec.r._id}/${dec.kind}`, { method: 'POST', body: { note: dec.note } })
      setDec(null); setOk(r.result === 'escalated' ? 'Amount exceeds your limit: request escalated to the next level.' : `Request ${r.result}.`); list.reload(); stats.reload(); meta.reload()
    } catch (x) { setErr(x.message) }
  }

  return (
    <>
      <PageHeader title="Approvals" subtitle={`Expense request workflow · your approval limit: ${user.approvalLimit === null ? 'no limit' : user.approvalLimit ? inr(user.approvalLimit) : 'none'}`}>
        {can.submit && <button className="btn-primary" disabled={!accs.length} onClick={() => { setErr(''); setForm({ accountId: accs[0]?._id, category: 'Business Meals', amount: '', reason: '', date: today() }) }}>+ New request</button>}
      </PageHeader>
      <OkBox msg={ok} /><ErrorBox msg={!form && !dec && err} />
      <Tabs tabs={tabs} value={tab} onChange={(t) => { setTab(t); setOpen(null) }} />
      {tab === 'team' && stats.data?.length > 0 && (
        <Card title="Approval history events (from $unwind on embedded history)" className="mb-4">
          <ResponsiveContainer width="100%" height={150}>
            <BarChart data={stats.data}><CartesianGrid stroke={AXIS.stroke} vertical={false} /><XAxis dataKey="action" tick={AXIS.tick} axisLine={false} tickLine={false} /><YAxis tick={AXIS.tick} axisLine={false} tickLine={false} />
              <Tooltip content={<ChartTip money={false} />} /><Bar dataKey="count" name="Events" radius={[6, 6, 0, 0]}>{stats.data.map((_, i) => <Cell key={i} fill={PALETTE[i % PALETTE.length]} />)}</Bar></BarChart>
          </ResponsiveContainer>
        </Card>)}
      <div className="mb-3">
        <select className="input w-auto" value={status} onChange={(e) => setStatus(e.target.value)}><option value="">All statuses</option><option>pending</option><option>approved</option><option>rejected</option></select>
      </div>
      <Card>
        {list.loading && !list.data ? <Spinner /> : !list.data?.items.length ? <Empty text="No requests" /> : (
          <div className="overflow-x-auto"><table className="w-full">
            <thead><tr><th className="th">Date</th><th className="th">Submitted by</th><th className="th">Category</th><th className="th">Reason</th><th className="th text-right">Amount</th><th className="th">Assigned to</th><th className="th">Status</th><th className="th" /></tr></thead>
            <tbody>{list.data.items.map((r) => (
              <>
                <tr key={r._id} className="border-t border-white/5 hover:bg-white/5">
                  <td className="td whitespace-nowrap">{day(r.createdAt)}</td><td className="td">{r.submittedByName}</td><td className="td">{r.category}</td><td className="td text-slate-300">{r.reason}</td>
                  <td className="td text-right font-semibold text-amber-300">{inr2(r.amount)}</td><td className="td">{r.assignedToName} <span className="text-xs capitalize text-slate-500">({r.assignedRole})</span></td><td className="td"><StatusBadge status={r.status} /></td>
                  <td className="td whitespace-nowrap text-right">
                    <button className="btn-ghost btn-sm mr-1" onClick={() => setOpen(open === r._id ? null : r._id)}>History</button>
                    {tab === 'assigned' && r.status === 'pending' && <>
                      <button className="btn-primary btn-sm mr-1" onClick={() => { setErr(''); setDec({ r, kind: 'approve', note: '' }) }}>Approve</button>
                      <button className="btn-danger btn-sm" onClick={() => { setErr(''); setDec({ r, kind: 'reject', note: '' }) }}>Reject</button></>}
                  </td>
                </tr>
                {open === r._id && <tr key={r._id + 'h'}><td colSpan={8} className="px-3 pb-3"><History r={r} /></td></tr>}
              </>))}</tbody></table></div>)}
      </Card>
      {form && (
        <Modal title="Submit expense request" onClose={() => setForm(null)}>
          <ErrorBox msg={err} />
          <form onSubmit={submit}>
            <Field label="Pay from account"><select className="input" value={form.accountId} onChange={(e) => setForm({ ...form, accountId: e.target.value })}>{accs.map((a) => <option key={a._id} value={a._id}>{a.accountName} ({inr(a.balance)})</option>)}</select></Field>
            <Field label="Category"><select className="input" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>{CATS.map((c) => <option key={c}>{c}</option>)}</select></Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Amount (₹)"><input type="number" min="1" required className="input" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} /></Field>
              <Field label="Date"><input type="date" max={today()} required className="input" value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} /></Field>
            </div>
            <Field label="Reason"><input className="input" required minLength={3} value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} /></Field>
            <p className="mb-3 text-xs text-slate-400">Limits: Supervisor up to ₹5,000 · Manager up to ₹25,000 · Admin up to ₹1,00,000 · above that the Super Admin. Larger amounts are escalated automatically.</p>
            <button className="btn-primary w-full">Submit request</button>
          </form>
        </Modal>)}
      {dec && (
        <Modal title={`${dec.kind === 'approve' ? 'Approve' : 'Reject'} ${inr2(dec.r.amount)} request`} onClose={() => setDec(null)}>
          <ErrorBox msg={err} />
          <p className="mb-3 text-sm text-slate-300">{dec.r.submittedByName} · {dec.r.category} · {dec.r.reason}</p>
          <form onSubmit={decide}>
            <Field label="Note (optional)"><input className="input" value={dec.note} onChange={(e) => setDec({ ...dec, note: e.target.value })} /></Field>
            <button className={dec.kind === 'approve' ? 'btn-primary w-full' : 'btn-danger w-full'}>{dec.kind === 'approve' ? 'Confirm approval' : 'Confirm rejection'}</button>
          </form>
        </Modal>)}
    </>
  )
}
