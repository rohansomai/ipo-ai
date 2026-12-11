// Your own money data (budget, demat account names and free funds, applications). Kept only in this browser's
// localStorage: it is never sent anywhere except the budget and account names you press "Make my plan" with.
import { useSyncExternalStore } from 'react'

function box(key, initial) {
  let value
  try { value = JSON.parse(localStorage.getItem(key)) } catch { value = null }
  if (value == null) value = initial
  const subs = new Set()
  return {
    get: () => value,
    set(v) {
      value = typeof v === 'function' ? v(value) : v
      try { localStorage.setItem(key, JSON.stringify(value)) } catch { /* private mode */ }
      subs.forEach((f) => f())
    },
    subscribe: (f) => { subs.add(f); return () => subs.delete(f) },
  }
}

const profileBox = box('ipoai.profile', {
  budget: 50000, style: 'safer',
  accounts: [{ name: 'Me', funds: 50000, shareholder_of: '', employee_of: '' }],
})
const appsBox = box('ipoai.apps', [])

export const useProfile = () => useSyncExternalStore(profileBox.subscribe, profileBox.get)
export const setProfile = (p) => profileBox.set(p)
export const useApps = () => useSyncExternalStore(appsBox.subscribe, appsBox.get)
export const addApp = (a) => appsBox.set((l) => [...l, { id: Date.now() + Math.random(), status: 'applied', ...a }])
export const updateApp = (id, patch) => appsBox.set((l) => l.map((a) => (a.id === id ? { ...a, ...patch } : a)))
export const removeApp = (id) => appsBox.set((l) => l.filter((a) => a.id !== id))
