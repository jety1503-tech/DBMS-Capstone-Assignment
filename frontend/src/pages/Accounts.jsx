import { useState } from 'react'
import { api } from '../api'
import { Card, Stat, Modal, Field, ErrorBox, OkBox, PageHeader, StatusBadge, Spinner, Empty, inr2, inr, day, useLoad, C, Badge } from '../ui'

const ICON = { bank: '🏦', wallet: '👛', cash: '💵', investment: '📈' }
const EMPTY = { accountName: '', accountType: 'bank', balance: 0 }

export default function Accounts() {
  const { data, loading, reload } = useLoad(async () => ({ accounts: await api('/accounts'), summary: await api('/accounts/summary') }))
  const [form, setForm] = useState(null)       // create / edit
  const [xfer, setXfer] = useState(null)
  const [hist, setHist] = useState(null)
  const [err, setErr] = useState('')
  const [ok, setOk] = useState('')
  const active = data?.accounts.filter((a) => a.status === 'active') || []

  const save = async (e) => {
    e.preventDefault(); setErr('')
    try {
      if (form._id) await api(`/accounts/${form._id}`, { method: 'PUT', body: { accountName: form.accountName, accountType: form.accountType } })
      else await api('/accounts', { method: 'POST', body: { ...form, balance: Number(form.balance) } })
      setForm(null); reload()
    } catch (x) { setErr(x.message) }
  }
  const doTransfer = async (e) => {
    e.preventDefault(); setErr('')
    try {
      await api('/accounts/transfer', { method: 'POST', body: { ...xfer, amount: Number(xfer.amount) } })
      setXfer(null); setOk('Transfer completed atomically (both accounts updated together).'); reload()
    } catch (x) { setErr(x.message) }
  }
  const act = async (a, kind) => {
    setErr(''); setOk('')
    try { await (kind === 'off' ? api(`/accounts/${a._id}`, { method: 'DELETE' }) : api(`/accounts/${a._id}/activate`, { method: 'PATCH' })); reload() }
    catch (x) { setErr(x.message) }
  }
  const openHist = async (a) => setHist({ acc: a, rows: await api(`/accounts/${a._id}/history`) })

  return (
    <>
      <PageHeader title="Accounts" subtitle="Bank accounts, wallets, cash and investments">
        <button className="btn-ghost" disabled={active.length < 2} onClick={() => { setErr(''); setXfer({ fromAccountId: active[0]._id, toAccountId: active[1]._id, amount: '', note: '' }) }}>⇄ Transfer funds</button>
        <button className="btn-primary" onClick={() => { setErr(''); setForm({ ...EMPTY }) }}>+ New account</button>
      </PageHeader>
      <ErrorBox msg={!form && !xfer && err} /><OkBox msg={ok} />
      {loading || !data ? <Spinner /> : (
        <>
          <div className="mb-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Stat label="Total assets" value={inr(data.summary.totalAssets)} color={C.cyan} sub={`${active.length} active accounts`} />
            {data.summary.byType.slice(0, 3).map((t) => <Stat key={t.type} label={t.type} value={inr(t.total)} color={C.violet} sub={`${t.count} account(s)`} />)}
          </div>
          {!data.accounts.length && <Empty text="No accounts yet. Create your first account." />}
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {data.accounts.map((a) => (
              <Card key={a._id} className={a.status === 'inactive' ? 'opacity-60' : ''}>
                <div className="flex items-start justify-between">
                  <div><p className="text-2xl">{ICON[a.accountType]}</p><p className="mt-1 font-semibold text-white">{a.accountName}</p><Badge color={C.sky}>{a.accountType}</Badge></div>
                  <StatusBadge status={a.status} />
                </div>
                <p className="mt-4 text-2xl font-bold text-white">{inr2(a.balance)}</p>
                <div className="mt-4 flex flex-wrap gap-2">
                  <button className="btn-ghost btn-sm" onClick={() => openHist(a)}>History</button>
                  <button className="btn-ghost btn-sm" onClick={() => { setErr(''); setForm(a) }}>Edit</button>
                  {a.status === 'active' ? <button className="btn-danger btn-sm" onClick={() => act(a, 'off')}>Deactivate</button> : <button className="btn-ghost btn-sm" onClick={() => act(a, 'on')}>Activate</button>}
                </div>
              </Card>
            ))}
          </div>
        </>
      )}
      {form && (
        <Modal title={form._id ? 'Edit account' : 'New account'} onClose={() => setForm(null)}>
          <ErrorBox msg={err} />
          <form onSubmit={save}>
            <Field label="Account name"><input className="input" required minLength={2} value={form.accountName} onChange={(e) => setForm({ ...form, accountName: e.target.value })} /></Field>
            <Field label="Type"><select className="input" value={form.accountType} onChange={(e) => setForm({ ...form, accountType: e.target.value })}>{Object.keys(ICON).map((t) => <option key={t}>{t}</option>)}</select></Field>
            {!form._id && <Field label="Opening balance (₹)"><input type="number" min="0" step="0.01" className="input" value={form.balance} onChange={(e) => setForm({ ...form, balance: e.target.value })} /></Field>}
            <button className="btn-primary w-full">Save</button>
          </form>
        </Modal>
      )}
      {xfer && (
        <Modal title="Transfer funds" onClose={() => setXfer(null)}>
          <ErrorBox msg={err} />
          <form onSubmit={doTransfer}>
            <Field label="From"><select className="input" value={xfer.fromAccountId} onChange={(e) => setXfer({ ...xfer, fromAccountId: e.target.value })}>{active.map((a) => <option key={a._id} value={a._id}>{a.accountName} ({inr(a.balance)})</option>)}</select></Field>
            <Field label="To"><select className="input" value={xfer.toAccountId} onChange={(e) => setXfer({ ...xfer, toAccountId: e.target.value })}>{active.map((a) => <option key={a._id} value={a._id}>{a.accountName} ({inr(a.balance)})</option>)}</select></Field>
            <Field label="Amount (₹)"><input type="number" min="1" step="0.01" required className="input" value={xfer.amount} onChange={(e) => setXfer({ ...xfer, amount: e.target.value })} /></Field>
            <Field label="Note"><input className="input" value={xfer.note} onChange={(e) => setXfer({ ...xfer, note: e.target.value })} /></Field>
            <button className="btn-primary w-full">Transfer</button>
          </form>
        </Modal>
      )}
      {hist && (
        <Modal title={`History · ${hist.acc.accountName}`} onClose={() => setHist(null)} wide>
          {!hist.rows.length ? <Empty /> : (
            <table className="w-full"><thead><tr><th className="th">Date</th><th className="th">Description</th><th className="th">Type</th><th className="th text-right">Amount</th><th className="th">Status</th></tr></thead>
              <tbody>{hist.rows.map((t) => (
                <tr key={t._id} className="border-t border-white/5"><td className="td">{day(t.date)}</td><td className="td">{t.description}</td><td className="td capitalize">{t.type}{t.direction ? ` (${t.direction})` : ''}</td>
                  <td className={`td text-right font-semibold ${t.type === 'income' || t.direction === 'credit' ? 'text-emerald-300' : 'text-rose-300'}`}>{inr2(t.amount)}</td><td className="td"><StatusBadge status={t.status} /></td></tr>))}</tbody></table>
          )}
        </Modal>
      )}
    </>
  )
}
