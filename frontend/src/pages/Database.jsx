import { useState } from 'react'
import { api } from '../api'
import { Card, PageHeader, Spinner, Empty, ErrorBox, Badge, useLoad, C } from '../ui'

function Cell({ s }) {
  return <div className="text-xs"><p className="font-semibold" style={{ color: s.stages.includes('COLLSCAN') ? C.rose : C.emerald }}>{s.stages}</p>
    <p className="text-slate-300">docs examined: <b>{s.docsExamined}</b> · keys: {s.keysExamined} · returned: {s.nReturned} · {s.timeMs} ms</p></div>
}

export default function Database() {
  const cols = useLoad(() => api('/optimization/collections'))
  const idx = useLoad(() => api('/optimization/indexes'))
  const [cmp, setCmp] = useState(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const run = async () => { setBusy(true); setErr(''); try { setCmp(await api('/optimization/compare', { method: 'POST' })) } catch (x) { setErr(x.message) } finally { setBusy(false) } }

  return (
    <>
      <PageHeader title="Database Tools" subtitle="Collections, indexes and explain('executionStats') comparisons">
        <button className="btn-primary" disabled={busy} onClick={run}>{busy ? 'Running...' : '▶ Run index comparison'}</button>
      </PageHeader>
      <ErrorBox msg={err} />
      {cmp && (
        <Card title={`Query performance: without index (collection scan) vs with index · ${cmp.documentsInTransactions} transactions`} className="mb-5">
          <table className="w-full"><thead><tr><th className="th">Query</th><th className="th">Without index</th><th className="th">With index</th></tr></thead>
            <tbody>{cmp.results.map((r) => <tr key={r.query} className="border-t border-white/5 align-top"><td className="td">{r.query}</td>{r.error ? <td className="td text-rose-300" colSpan={2}>{r.error}</td> : <><td className="td"><Cell s={r.withoutIndex} /></td><td className="td"><Cell s={r.withIndex} /></td></>}</tr>)}</tbody></table>
          <p className="mt-3 text-xs text-slate-500">Without index uses hint({'{'}$natural: 1{'}'}) to force a full collection scan. Load more data with <code>python seed.py --bulk 50000</code> to see time differences too.</p>
        </Card>)}
      <div className="grid gap-5 lg:grid-cols-3">
        <Card title="Collections">{cols.loading ? <Spinner /> : <table className="w-full">{cols.data.collections.map((c) => <tr key={c.collection} className="border-t border-white/5"><td className="td">{c.collection}</td><td className="td text-right font-semibold text-cyan-300">{c.documents}</td></tr>)}
          <tr className="border-t border-white/20"><td className="td font-semibold">Total</td><td className="td text-right font-bold text-white">{cols.data.total}</td></tr></table>}</Card>
        <Card title="Indexes" className="lg:col-span-2">{idx.loading ? <Spinner /> : !idx.data ? <Empty /> : (
          <div className="space-y-3">{Object.entries(idx.data).filter(([, v]) => v.length > 1).map(([name, list]) => (
            <div key={name}><p className="text-sm font-semibold text-white">{name}</p>
              <div className="mt-1 flex flex-wrap gap-2">{list.map((i) => <span key={i.name} title={JSON.stringify(i.key)}><Badge color={i.unique ? C.amber : i.ttl !== null && i.ttl !== undefined ? C.pink : C.cyan}>{i.name}{i.unique ? ' · unique' : ''}{i.ttl !== null && i.ttl !== undefined ? ' · TTL' : ''}</Badge></span>)}</div></div>))}</div>)}</Card>
      </div>
    </>
  )
}
