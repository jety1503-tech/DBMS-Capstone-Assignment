const BASE = '/api'

export async function api(path, { method = 'GET', body, params, raw } = {}) {
  const token = localStorage.getItem('token')
  const clean = params ? Object.fromEntries(Object.entries(params).filter(([, v]) => v !== undefined && v !== '' && v !== null)) : null
  const qs = clean && Object.keys(clean).length ? '?' + new URLSearchParams(clean) : ''
  const res = await fetch(BASE + path + qs, {
    method,
    headers: { ...(body ? { 'Content-Type': 'application/json' } : {}), ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  })
  if (res.status === 401 && !path.startsWith('/auth/login')) {
    localStorage.removeItem('token')
    if (!window.location.pathname.startsWith('/login')) window.location.href = '/login'
  }
  if (raw) return res
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    const d = data?.detail
    throw new Error(typeof d === 'string' ? d : Array.isArray(d) ? d.map((x) => `${(x.loc || []).slice(-1)[0]}: ${x.msg}`).join(', ') : 'Request failed')
  }
  return data
}

export async function download(path, params, filename) {
  const res = await api(path, { params, raw: true })
  if (!res.ok) throw new Error('Export failed')
  const url = URL.createObjectURL(await res.blob())
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}
