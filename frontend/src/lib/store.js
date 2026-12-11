// Small persisted client state: theme, watchlist, toasts and the search palette. No library needed.
import { useSyncExternalStore } from 'react'

function memory(initial) {
  let value = initial
  const subs = new Set()
  return { get: () => value, set(v) { value = typeof v === 'function' ? v(value) : v; subs.forEach((f) => f()) }, subscribe: (f) => { subs.add(f); return () => subs.delete(f) } }
}
function persisted(key, initial) {
  let start
  try { start = JSON.parse(localStorage.getItem(key)) } catch { start = null }
  const m = memory(start == null ? initial : start)
  const set = m.set
  m.set = (v) => { set(v); try { localStorage.setItem(key, JSON.stringify(m.get())) } catch { /* private mode */ } }
  return m
}
const use = (m) => () => useSyncExternalStore(m.subscribe, m.get)

const watch = persisted('ipoai.watch', [])
export const useWatchlist = use(watch)

export function toggleWatch(symbol) {
  const list = watch.get()
  if (list.includes(symbol)) { watch.set(list.filter((s) => s !== symbol)); return 'removed' }
  watch.set([...list, symbol])
  return 'added'
}

/* ---------- theme ---------- */
const theme = persisted('ipoai.theme', 'system')
export function applyTheme(t) {
  const dark = t === 'dark' || (t === 'system' && matchMedia('(prefers-color-scheme: dark)').matches)
  document.documentElement.dataset.theme = dark ? 'dark' : 'light'
}
export function cycleTheme() {
  const now = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark'
  theme.set(now)
  applyTheme(now)
}
export const initTheme = () => applyTheme(theme.get())

/* ---------- toasts, modals, palette ---------- */
let toastTimer
const toastStore = memory(null)
export const useToast = use(toastStore)
export function toast(message) {
  clearTimeout(toastTimer)
  toastStore.set({ message, id: Date.now() })
  toastTimer = setTimeout(() => toastStore.set(null), 2600)
}

const palette = memory(null)
export const usePalette = use(palette)
export const setPalette = (open) => palette.set(open ? { open: true } : null)
