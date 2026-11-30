import { useEffect, useState } from 'react'
import { api, download } from '../api'
import { useAuth } from '../auth'
import { Card, Modal, Field, ErrorBox, PageHeader, StatusBadge, Spinner, Empty, Pager, Tabs, inr2, day, today, useLoad, C } from '../ui'

const METHODS = ['UPI', 'Card', 'Cash', 'NetBanking', 'Cheque', 'Wallet']
const blank = (accs) => ({ type: 'expense', accountId: accs[0]?._id || '', category: '', amount: '', description: '', date: today(), payment: { method: 'UPI', reference: '' } })

export default function Transactions() {
  const { user } = useAuth()
  const canTeam = user.role !== 'member'
  const [scope, setScope] = useState('me')
  const [f, setF] = useState({ type: '', category: '', accountId: '', dateFrom: '', dateTo: '', q: '', minAmount: '', maxAmount: '', sortBy: 'date', order: 'desc' })
  const [page, setPage] = useState(1)
  const [form, setForm] = useState(null)
  const [err, setErr] = useState('')
  const meta = useLoad(async () => ({ cats: await api('/categories').catch(() => null), accs: await api('/accounts') }))
  const params = { ...f, scope, page, limit: 15 }
  const list = useLoad(() => api('/transactions', { params }), [JSON.stringify(params)])

  const cats = meta.data?.cats || []
  const accs = (meta.data?.accs || []).filter((a) => a.status === 'active')
  const setFilter = (k) => (e) => { setPage(1); setF({ ...f, [k]: e.target.value }) }

  const save = async (e) => {
    e.preventDefault(); setErr('')
    try {
      const body = { ...form, amount: Number(form.amount) }
      if (form._id) await api(`/transactions/${form._id}`, { method: 'PUT', body: { accountId: body.accountId, category: body.category, amount: body.amount, description: body.description, date: body.date, payment: body.payment } })
      else await api('/transactions', { method: 'POST', body })
      setForm(null); list.reload(); meta.reload()
    } catch (x) { setErr(x.message) }
  }
  const reverse = async (t) => {
    if (!confirm('Reverse this transaction? Balances and budgets will be restored.')) return
    try { await api(`/transactions/${t._id}`, { method: 'DELETE' }); list.reload() } catch (x) { alert(x.message) }
  }
  const catOptions = cats.filter((c) => c.type === form?.type)

  return (
    <>
      <PageHeader title="Transactions" subtitle="Income, expenses and transfers with filtering, search and export">
        <button className="btn-ghost" onClick={() => download('/transactions/export', { ...f, scope }, 'transactions.csv')}>⬇ Export CSV</button>
        <button className="btn-primary" disabled={!accs.length} onClick={() => { setErr(''); setForm(blank(accs)) }}>+ Add transaction</button>
      </PageHeader>
      {canTeam && <Tabs value={scope} onChange={(v) => { setScope(v); setPage(1) }} tabs={[['me', 'My transactions'], ['team', 'Team (read-only)']]} />}
      <Card className="mb-4">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <input className="input" placeholder="Search description..." value={f.q} onChange={setFilter('q')} />
          <select className="input" value={f.type} onChange={setFilter('type')}><option value="">All types</option><option>income</option><option>expense</option><option>transfer</option></select>
          <select className="input" value={f.category} onChange={setFilter('category')}><option value="">All categories</option>{cats.map((c) => <option key={c._id}>{c.name}</option>)}</select>
          {scope === 'me' && <select className="input" value={f.accountId} onChange={setFilter('accountId')}><option value="">All accounts</option>{(meta.data?.accs || []).map((a) => <option key={a._id} value={a._id}>{a.accountName}</option>)}</select>}
          <input type="date" className="input" value={f.dateFrom} onChange={setFilter('dateFrom')} title="From" />
          <input type="date" className="input" value={f.dateTo} onChange={setFilter('dateTo')} title="To" />
          <input type="number" className="input" placeholder="Min amount" value={f.minAmount} onChange={setFilter('minAmount')} />
          <input type="number" className="input" placeholder="Max amount" value={f.maxAmount} onChange={setFilter('maxAmount')} />
          <select className="input" value={f.sortBy + ':' + f.order} onChange={(e) => { const [a, b] = e.target.value.split(':'); setF({ ...f, sortBy: a, order: b }) }}>
            <option value="date:desc">Newest first</option><option value="date:asc">Oldest first</option><option value="amount:desc">Highest amount</option><option value="amount:asc">Lowest amount</option>
          </select>
        </div>
      </Card>
      <Card>
        {list.loading && !list.data ? <Spinner /> : !list.data?.items.length ? <Empty text="No transactions match these filters" /> : (
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead><tr><th className="th">Date</th>{scope === 'team' && <th className="th">User</th>}<th className="th">Description</th><th className="th">Category</th><th className="th">Method</th><th className="th text-right">Amount</th><th className="th">Status</th>{scope === 'me' && <th className="th" />}</tr></thead>
              <tbody>{list.data.items.map((t) => (
                <tr key={t._id} className="border-t border-white/5 hover:bg-white/5">
                  <td className="td whitespace-nowrap">{day(t.date)}</td>
                  {scope === 'team' && <td className="td">{t.userName}</td>}
                  <td className="td">{t.description || '-'}</td><td className="td">{t.category}</td><td className="td text-slate-400">{t.payment?.method}</td>
                  <td className="td text-right font-semibold" style={{ color: t.type === 'income' || t.direction === 'credit' ? C.emerald : t.type === 'transfer' ? C.sky : C.rose }}>{t.type === 'income' || t.direction === 'credit' ? '+' : '-'}{inr2(t.amount)}</td>
                  <td className="td"><StatusBadge status={t.status} /></td>
                  {scope === 'me' && <td className="td whitespace-nowrap text-right">
                    {t.status === 'completed' && t.type !== 'transfer' && <>
                      <button className="btn-ghost btn-sm mr-1" onClick={() => { setErr(''); setForm({ ...t, date: day(t.date) }) }}>Edit</button>
                      <button className="btn-danger btn-sm" onClick={() => reverse(t)}>Reverse</button></>}
                  </td>}
                </tr>))}</tbody>
            </table>
          </div>
        )}
        <div className="mt-2 flex items-center justify-between text-xs text-slate-500"><span>{list.data?.total ?? 0} transactions</span></div>
        <Pager page={page} pages={list.data?.pages || 1} onChange={setPage} />
      </Card>
      {form && (
        <Modal title={form._id ? 'Edit transaction' : 'Add transaction'} onClose={() => setForm(null)}>
          <ErrorBox msg={err} />
          <form onSubmit={save}>
            {!form._id && <Field label="Type"><select className="input" value={form.type} onChange={(e) => setForm({ ...form, type: e.target.value, category: '' })}><option>expense</option><option>income</option></select></Field>}
            <Field label="Account"><select className="input" value={form.accountId} onChange={(e) => setForm({ ...form, accountId: e.target.value })}>{accs.map((a) => <option key={a._id} value={a._id}>{a.accountName}</option>)}</select></Field>
            <Field label="Category"><select className="input" required value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}><option value="">Select...</option>{catOptions.map((c) => <option key={c._id}>{c.name}</option>)}</select></Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Amount (₹)"><input type="number" step="0.01" min="0.01" required className="input" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} /></Field>
              <Field label="Date"><input type="date" max={today()} required className="input" value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} /></Field>
            </div>
            <Field label="Description"><input className="input" maxLength={200} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Payment method"><select className="input" value={form.payment?.method} onChange={(e) => setForm({ ...form, payment: { ...form.payment, method: e.target.value } })}>{METHODS.map((m) => <option key={m}>{m}</option>)}</select></Field>
              <Field label="Reference"><input className="input" value={form.payment?.reference || ''} onChange={(e) => setForm({ ...form, payment: { ...form.payment, reference: e.target.value } })} /></Field>
            </div>
            <button className="btn-primary w-full">Save</button>
          </form>
        </Modal>
      )}
    </>
  )
}
