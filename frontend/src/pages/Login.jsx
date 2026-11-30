import { useState } from 'react'
import { useAuth } from '../auth'
import { api } from '../api'
import { Glass, Field, ErrorBox, OkBox } from '../ui'

const DEMO = [['Super Admin', 'superadmin@fintrack.com'], ['Admin', 'admin1@fintrack.com'], ['Manager', 'manager1@fintrack.com'], ['Supervisor', 'supervisor1@fintrack.com'], ['Member', 'member1@fintrack.com']]

export default function Login() {
  const { login } = useAuth()
  const [mode, setMode] = useState('login') // login | register | forgot
  const [f, setF] = useState({ email: '', password: '', name: '', token: '' })
  const [err, setErr] = useState('')
  const [ok, setOk] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })

  const submit = async (e) => {
    e.preventDefault(); setErr(''); setOk(''); setBusy(true)
    try {
      if (mode === 'login') await login(f.email, f.password)
      else if (mode === 'register') {
        await api('/auth/register', { method: 'POST', body: { name: f.name, email: f.email, password: f.password } })
        await login(f.email, f.password)
      } else if (!f.token) {
        const r = await api('/auth/password-reset/request', { method: 'POST', body: { email: f.email } })
        setOk(r.devToken ? 'Reset token generated (demo mode, no email server). It was filled in below.' : r.message)
        if (r.devToken) setF({ ...f, token: r.devToken })
      } else {
        const r = await api('/auth/password-reset/confirm', { method: 'POST', body: { token: f.token, newPassword: f.password } })
        setOk(r.message); setMode('login'); setF({ ...f, token: '', password: '' })
      }
    } catch (x) { setErr(x.message) } finally { setBusy(false) }
  }

  return (
    <div className="grid min-h-screen place-items-center p-4">
      <div className="grid w-full max-w-4xl gap-6 md:grid-cols-2">
        <div className="flex flex-col justify-center px-2">
          <div className="mb-5 grid h-14 w-14 place-items-center rounded-2xl text-3xl font-black text-slate-950" style={{ backgroundImage: 'linear-gradient(135deg,#22d3ee,#a78bfa)', boxShadow: '0 0 40px rgba(34,211,238,.55)' }}>F</div>
          <h1 className="text-4xl font-bold text-white glow-text">FinTrack</h1>
          <p className="mt-2 text-slate-300">Hierarchical finance management on MongoDB. Multi-user, role-based, transaction-driven and analytics-focused.</p>
          <div className="mt-6">
            <p className="label">Demo logins (password: Password@123)</p>
            <div className="flex flex-wrap gap-2">
              {DEMO.map(([r, e]) => (
                <button key={e} type="button" className="btn-ghost btn-sm" onClick={() => { setMode('login'); setF({ ...f, email: e, password: 'Password@123' }) }}>{r}</button>
              ))}
            </div>
          </div>
        </div>
        <Glass className="p-7">
          <h2 className="mb-5 text-xl font-semibold text-white">{mode === 'login' ? 'Sign in' : mode === 'register' ? 'Create member account' : 'Reset password'}</h2>
          <ErrorBox msg={err} /><OkBox msg={ok} />
          <form onSubmit={submit}>
            {mode === 'register' && <Field label="Full name"><input className="input" value={f.name} onChange={set('name')} required minLength={2} /></Field>}
            <Field label="Email"><input type="email" className="input" value={f.email} onChange={set('email')} required /></Field>
            {mode === 'forgot' && f.token && <Field label="Reset token"><input className="input" value={f.token} onChange={set('token')} /></Field>}
            {(mode !== 'forgot' || f.token) && <Field label={mode === 'forgot' ? 'New password' : 'Password'}><input type="password" className="input" value={f.password} onChange={set('password')} required minLength={8} /></Field>}
            <button className="btn-primary mt-2 w-full" disabled={busy}>{busy ? 'Please wait...' : mode === 'login' ? 'Sign in' : mode === 'register' ? 'Register' : f.token ? 'Set new password' : 'Get reset token'}</button>
          </form>
          <div className="mt-4 flex justify-between text-xs text-cyan-300">
            <button onClick={() => { setMode(mode === 'login' ? 'register' : 'login'); setErr(''); setOk('') }}>{mode === 'login' ? 'Create an account' : 'Back to sign in'}</button>
            {mode === 'login' && <button onClick={() => { setMode('forgot'); setErr(''); setOk('') }}>Forgot password?</button>}
          </div>
        </Glass>
      </div>
    </div>
  )
}
