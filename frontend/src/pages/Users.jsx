import { useState } from 'react'
import { api } from '../api'
import { useAuth, ROLE_LABEL, ROLES } from '../auth'
import { Card, Modal, Field, ErrorBox, PageHeader, StatusBadge, RoleBadge, Spinner, Empty, Tabs, Pager, useLoad, when } from '../ui'

const NEXT = { super_admin: 'admin', admin: 'manager', manager: 'supervisor', supervisor: 'member' }

function Node({ n, depth = 0 }) {
  return (
    <div style={{ marginLeft: depth ? 20 : 0 }} className={depth ? 'border-l border-white/10 pl-4' : ''}>
      <div className="my-1 inline-flex items-center gap-2 rounded-xl border border-white/10 bg-white/5 px-3 py-1.5 text-sm">
        <span className="text-white">{n.name}</span><RoleBadge role={n.role} />{n.status === 'inactive' && <StatusBadge status="inactive" />}
        {n.children.length > 0 && <span className="text-xs text-slate-500">{n.children.length}</span>}
      </div>
      {n.children.map((c) => <Node key={c._id} n={c} depth={depth + 1} />)}
    </div>
  )
}

export default function Users() {
  const { user } = useAuth()
  const [tab, setTab] = useState('list')
  const [q, setQ] = useState('')
  const [role, setRole] = useState('')
  const [page, setPage] = useState(1)
  const list = useLoad(() => api('/users', { params: { q, role, page, limit: 15 } }), [q, role, page])
  const tree = useLoad(() => api('/users/tree'), [])
  const [form, setForm] = useState(null)
  const [roleEdit, setRoleEdit] = useState(null)
  const [err, setErr] = useState('')
  const next = NEXT[user.role]
  const refresh = () => { list.reload(); tree.reload() }

  const create = async (e) => {
    e.preventDefault(); setErr('')
    try { await api('/users', { method: 'POST', body: form }); setForm(null); refresh() } catch (x) { setErr(x.message) }
  }
  const toggle = async (u) => {
    try { await api(`/users/${u._id}/status`, { method: 'PATCH', body: { status: u.status === 'active' ? 'inactive' : 'active' } }); refresh() } catch (x) { alert(x.message) }
  }
  const changeRole = async (e) => {
    e.preventDefault(); setErr('')
    try { await api(`/users/${roleEdit.u._id}/role`, { method: 'PATCH', body: { role: roleEdit.role } }); setRoleEdit(null); refresh() } catch (x) { setErr(x.message) }
  }
  const below = ROLES.slice(ROLES.indexOf(user.role) + 1)

  return (
    <>
      <PageHeader title="Users & Hierarchy" subtitle={`You can create ${next ? ROLE_LABEL[next] : 'no'} accounts and manage everyone below you`}>
        {next && <button className="btn-primary" onClick={() => { setErr(''); setForm({ name: '', email: '', password: '', phone: '' }) }}>+ New {ROLE_LABEL[next]}</button>}
      </PageHeader>
      <Tabs value={tab} onChange={setTab} tabs={[['list', 'User list'], ['tree', 'Hierarchy tree']]} />
      {tab === 'tree' ? <Card title="Reporting structure (hierarchyPath)">{tree.loading ? <Spinner /> : tree.data && <Node n={tree.data} />}</Card> : (
        <Card>
          <div className="mb-4 flex flex-wrap gap-3">
            <input className="input max-w-xs" placeholder="Search name or email" value={q} onChange={(e) => { setPage(1); setQ(e.target.value) }} />
            <select className="input w-auto" value={role} onChange={(e) => { setPage(1); setRole(e.target.value) }}><option value="">All roles</option>{below.map((r) => <option key={r} value={r}>{ROLE_LABEL[r]}</option>)}</select>
          </div>
          {list.loading && !list.data ? <Spinner /> : !list.data?.items.length ? <Empty /> : (
            <div className="overflow-x-auto"><table className="w-full">
              <thead><tr><th className="th">Name</th><th className="th">Email</th><th className="th">Role</th><th className="th">Path depth</th><th className="th">Last login</th><th className="th">Status</th><th className="th" /></tr></thead>
              <tbody>{list.data.items.map((u) => (
                <tr key={u._id} className="border-t border-white/5 hover:bg-white/5">
                  <td className="td font-medium text-white">{u.name}</td><td className="td text-slate-400">{u.email}</td><td className="td"><RoleBadge role={u.role} /></td>
                  <td className="td text-slate-400">{u.hierarchyPath.length}</td><td className="td text-xs text-slate-400">{when(u.lastLoginAt)}</td><td className="td"><StatusBadge status={u.status} /></td>
                  <td className="td whitespace-nowrap text-right">
                    <button className="btn-ghost btn-sm mr-1" onClick={() => { setErr(''); setRoleEdit({ u, role: u.role }) }}>Role</button>
                    <button className={u.status === 'active' ? 'btn-danger btn-sm' : 'btn-ghost btn-sm'} onClick={() => toggle(u)}>{u.status === 'active' ? 'Deactivate' : 'Activate'}</button>
                  </td></tr>))}</tbody></table></div>)}
          <Pager page={page} pages={Math.max(1, Math.ceil((list.data?.total || 0) / 15))} onChange={setPage} />
        </Card>
      )}
      {form && (
        <Modal title={`Create ${ROLE_LABEL[next]}`} onClose={() => setForm(null)}>
          <ErrorBox msg={err} />
          <form onSubmit={create}>
            <Field label="Full name"><input className="input" required minLength={2} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
            <Field label="Email"><input type="email" className="input" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></Field>
            <Field label="Phone"><input className="input" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} /></Field>
            <Field label="Temporary password"><input type="password" className="input" required minLength={8} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></Field>
            <button className="btn-primary w-full">Create</button>
          </form>
        </Modal>)}
      {roleEdit && (
        <Modal title={`Change role · ${roleEdit.u.name}`} onClose={() => setRoleEdit(null)}>
          <ErrorBox msg={err} />
          <form onSubmit={changeRole}>
            <Field label="New role"><select className="input" value={roleEdit.role} onChange={(e) => setRoleEdit({ ...roleEdit, role: e.target.value })}>{below.map((r) => <option key={r} value={r}>{ROLE_LABEL[r]}</option>)}</select></Field>
            <p className="mb-3 text-xs text-slate-400">The new role must stay below the parent's role and above the user's own subordinates. The backend enforces this.</p>
            <button className="btn-primary w-full">Update role</button>
          </form>
        </Modal>)}
    </>
  )
}
