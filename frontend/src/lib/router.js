import { useEffect, useState } from 'react'

export function parse() {
  const [a, b, c] = location.hash.replace(/^#\/?/, '').split('/')
  if (a === 'ipo' && b) return { page: 'ipo', symbol: decodeURIComponent(b).toUpperCase(), tab: c || 'overview' }
  if (a === 'watchlist') return { page: 'watchlist' }
  if (a === 'pipeline') return { page: 'pipeline', symbol: b ? decodeURIComponent(b).toUpperCase() : null }
  if (a === 'settings') return { page: 'settings' }
  if (a === 'history') return { page: 'history' }
  if (a === 'plan') return { page: 'plan' }
  if (a === 'applications') return { page: 'applications' }
  if (a === 'browse') return { page: 'home', tab: b || 'open' }
  return { page: 'home', tab: null }
}

export function useRoute() {
  const [route, setRoute] = useState(parse)
  useEffect(() => {
    const on = () => setRoute(parse())
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  return route
}

export const go = (path) => { location.hash = '#' + path }
export const hrefIpo = (symbol, tab) => `#/ipo/${symbol}${tab && tab !== 'overview' ? '/' + tab : ''}`
