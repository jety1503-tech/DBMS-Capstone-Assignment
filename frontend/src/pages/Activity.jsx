import { useState } from 'react'
import { api } from '../api'
import { Card, PageHeader, Tabs, Spinner, Empty, Pager, Badge, useLoad, when, C } from '../ui'

const TYPE_COLOR = { approval: C.violet, budget_alert: C.amber, transaction: C.cyan, info: C.sky }

export default function Activity() {
  const [tab, setTab] = useState('notif')
  const [action, setAction] = useState('')
  const [page, setPage] = useState(1)
  const n = useLoad(() => api('/notifications', { params: { limit: 50 } }))
  const a = useLoad(() => api('/audit', { params: { action, page, limit: 20 } }), [action, page])

  return (
    <>
      <PageHeader title="Notifications & Audit" subtitle="Approval alerts, budget warnings, login history and modification history">
        {tab === 'notif' && <button className="btn-ghost" onClick={() => api('/notifications/read-all', { method: 'POST' }).then(n.reload)}>Mark all read</button>}
      </PageHeader>
      <Tabs value={tab} onChange={setTab} tabs={[['notif', 'Notifications'], ['audit', 'Audit log']]} />
      {tab === 'notif' ? (
        <Card>{n.loading ? <Spinner /> : !n.data.items.length ? <Empty text="No notifications" /> : (
          <div className="divide-y divide-white/5">{n.data.items.map((x) => (
            <div key={x._id} className={`flex items-start justify-between gap-3 py-3 ${x.read ? 'opacity-60' : ''}`}>
              <div><p className="font-medium text-white">{x.title} <Badge color={TYPE_COLOR[x.type] || '#94a3b8'}>{x.type}</Badge></p><p className="text-sm text-slate-400">{x.message}</p><p className="text-xs text-slate-500">{when(x.createdAt)}</p></div>
              {!x.read && <button className="btn-ghost btn-sm" onClick={() => api(`/notifications/${x._id}/read`, { method: 'PATCH' }).then(n.reload)}>Mark read</button>}
            </div>))}</div>)}</Card>
      ) : (
        <Card>
          <div className="mb-4"><select className="input w-auto" value={action} onChange={(e) => { setPage(1); setAction(e.target.value) }}><option value="">All actions</option>{(a.data?.actions || []).map((x) => <option key={x}>{x}</option>)}</select></div>
          {a.loading && !a.data ? <Spinner /> : !a.data?.items.length ? <Empty /> : (
            <div className="overflow-x-auto"><table className="w-full">
              <thead><tr><th className="th">Time</th><th className="th">Actor</th><th className="th">Action</th><th className="th">Target</th><th className="th">Details</th><th className="th">IP</th></tr></thead>
              <tbody>{a.data.items.map((l) => (
                <tr key={l._id} className="border-t border-white/5 hover:bg-white/5">
                  <td className="td whitespace-nowrap text-xs text-slate-400">{when(l.createdAt)}</td><td className="td">{l.actorName || '-'}</td>
                  <td className="td"><Badge color={l.action.includes('FAIL') || l.action.includes('FORBIDDEN') || l.action.includes('REJECT') ? C.rose : l.action.startsWith('LOGIN') ? C.sky : C.cyan}>{l.action}</Badge></td>
                  <td className="td text-xs text-slate-400">{l.targetType} {l.targetId}</td><td className="td max-w-xs truncate text-xs text-slate-500" title={JSON.stringify(l.details)}>{JSON.stringify(l.details)}</td><td className="td text-xs text-slate-500">{l.ip}</td>
                </tr>))}</tbody></table></div>)}
          <Pager page={page} pages={Math.max(1, Math.ceil((a.data?.total || 0) / 20))} onChange={setPage} />
        </Card>
      )}
    </>
  )
}
