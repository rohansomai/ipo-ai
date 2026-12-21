// Tiny stale-while-revalidate data layer. Every screen reads from one cache, so going back to a page or
// opening an IPO you already hovered is instant, and the data quietly refreshes in the background.
import { useEffect, useState } from 'react'

const cache = new Map() // url -> { data, t }
const inflight = new Map()
const listeners = new Map() // url -> Set(fn)

export function fetchJson(url, { force = false, maxAge = 30000 } = {}) {
  const hit = cache.get(url)
  if (hit && !force && Date.now() - hit.t < maxAge) return Promise.resolve(hit.data)
  if (inflight.has(url)) return inflight.get(url)
  const p = fetch(url)
    .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`Server said ${r.status}`))))
    .then((data) => {
      cache.set(url, { data, t: Date.now() })
      listeners.get(url)?.forEach((f) => f())
      return data
    })
    .finally(() => inflight.delete(url))
  inflight.set(url, p)
  return p
}

// Re-reads every cached answer for one issue (used when its analysis has just finished, so pages fill in at once).
export function refreshPrefix(prefix) {
  for (const url of [...cache.keys()]) if (url.startsWith(prefix)) fetchJson(url, { force: true }).catch(() => {})
}

export const prefetch = (url) => { fetchJson(url).catch(() => {}) }
export const peek = (url) => cache.get(url)?.data ?? null

export function useApi(url, { interval = 0, enabled = true } = {}) {
  const [, rerender] = useState(0)
  const [error, setError] = useState(null)
  useEffect(() => {
    if (!url || !enabled) return undefined
    let live = true
    const bump = () => live && rerender((n) => n + 1)
    if (!listeners.has(url)) listeners.set(url, new Set())
    listeners.get(url).add(bump)
    const load = () =>
      fetchJson(url, { maxAge: interval ? interval / 2 : 30000 })
        .then(() => live && setError(null))
        .catch((e) => live && setError(e))
    load()
    const t = interval ? setInterval(load, interval) : 0
    return () => { live = false; listeners.get(url)?.delete(bump); if (t) clearInterval(t) }
  }, [url, interval, enabled])
  const hit = url ? cache.get(url) : null
  return {
    data: hit ? hit.data : null,
    loading: !hit && !error,
    error: hit ? null : error,
    retry: () => { setError(null); fetchJson(url, { force: true }).catch(setError) },
  }
}

export async function postJson(url, body) {
  const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  if (!r.ok) {
    let msg = `Server said ${r.status}`
    try { msg = (await r.json()).detail || msg } catch { /* keep default */ }
    throw new Error(msg)
  }
  return r.json()
}
