import { createContext, useContext, useEffect, useState, useCallback } from 'react'
import { api } from './api'

const Ctx = createContext(null)
export const useAuth = () => useContext(Ctx)

export const ROLES = ['super_admin', 'admin', 'manager', 'supervisor', 'member']
export const ROLE_LABEL = { super_admin: 'Super Admin', admin: 'Admin', manager: 'Manager', supervisor: 'Supervisor', member: 'Member' }
export const ROLE_COLOR = { super_admin: '#fb7185', admin: '#fbbf24', manager: '#a78bfa', supervisor: '#22d3ee', member: '#34d399' }

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(!!localStorage.getItem('token'))

  const refresh = useCallback(async () => {
    try { setUser(await api('/auth/me')) } catch { setUser(null); localStorage.removeItem('token') } finally { setLoading(false) }
  }, [])
  useEffect(() => { if (localStorage.getItem('token')) refresh() }, [refresh])

  const login = async (email, password) => {
    const d = await api('/auth/login', { method: 'POST', body: { email, password } })
    localStorage.setItem('token', d.token)
    setUser(d.user)
  }
  const logout = async () => {
    try { await api('/auth/logout', { method: 'POST' }) } catch { /* ignore */ }
    localStorage.removeItem('token')
    setUser(null)
  }
  return <Ctx.Provider value={{ user, loading, login, logout, refresh }}>{children}</Ctx.Provider>
}
