// Talks to the Trenchemon server. Login is Privy (access token) or, in local dev, a dev wallet.
let getToken = async () => null
let devWallet = null

export function setAuth(tokenFn, dev) {
  getToken = tokenFn
  devWallet = dev
}

async function headers() {
  const h = { 'content-type': 'application/json' }
  const t = await getToken()
  if (t) h.authorization = `Bearer ${t}`
  if (devWallet) h['x-dev-wallet'] = devWallet
  return h
}

export async function api(path, body) {
  const res = await fetch(`/api${path}`, {
    method: body === undefined ? 'GET' : 'POST',
    headers: await headers(),
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(data.error || data.detail || `request failed (${res.status})`)
  return data
}

// The login goes in the first message, not the URL, so tokens never land in server logs.
export async function socketUrl() {
  const proto = location.protocol === 'https:' ? 'wss' : 'ws'
  const t = await getToken()
  return { url: `${proto}://${location.host}/ws`, auth: JSON.stringify(t ? { type: 'auth', token: t } : { type: 'auth', dev: devWallet || '' }) }
}

export const fmt = (n) => {
  if (n === null || n === undefined) return 'no data'
  const a = Math.abs(n)
  if (a >= 1e12) return (n / 1e12).toFixed(1) + 'T'
  if (a >= 1e9) return (n / 1e9).toFixed(1) + 'B'
  if (a >= 1e6) return (n / 1e6).toFixed(1) + 'M'
  if (a >= 1e3) return (n / 1e3).toFixed(1) + 'K'
  if (a >= 1) return n.toFixed(a >= 100 ? 0 : 2)
  return n.toPrecision(2)
}

const PCT = new Set(['pump24', 'pump7', 'rekt', 'comeback'])
export function rawLabel(stat, v) {
  if (v === null || v === undefined) return 'no data'
  if (PCT.has(stat)) return `${v > 0 && stat !== 'rekt' ? '+' : ''}${fmt(stat === 'rekt' ? -v : v)}%`
  if (stat === 'age') return `${Math.round(v)} days`
  if (stat === 'size' || stat === 'volume' || stat === 'price') return `$${fmt(v)}`
  return Math.abs(v) < 1000 ? String(Math.round(v)) : fmt(v) // counts: fame, supply, holders
}
