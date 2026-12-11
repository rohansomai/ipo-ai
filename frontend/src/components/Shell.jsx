import { useEffect, useMemo, useRef, useState } from 'react'
import { fetchJson, useApi } from '../lib/api.js'
import { go, hrefIpo } from '../lib/router.js'
import { cycleTheme, setPalette, toast, usePalette, useToast, useWatchlist } from '../lib/store.js'
import { BRAND, STATUS, ago, priceBand, timing } from '../lib/util.js'
import { Avatar, Icon, Logo } from './ui.jsx'

export function LiveStatus() {
  const { data: h } = useApi('/api/health', { interval: 60000 })
  const [busy, setBusy] = useState(false)
  if (!h) return null
  const cal = h.collectors.calendar
  const stale = h.calendar_stale
  const local = ['localhost', '127.0.0.1', '[::1]'].includes(location.hostname)
  const refresh = () => {
    setBusy(true)
    fetch('/api/refresh', { method: 'POST' })
      .then(() => new Promise((r) => setTimeout(r, 15000)))
      .then(() => { fetchJson('/api/health', { force: true }); fetchJson('/api/ipos?tab=all', { force: true }) })
      .finally(() => setBusy(false))
  }
  const text = stale ? `Data may be stale · updated ${ago(cal.age_minutes)}` : `Live · updated ${ago(cal.age_minutes)}`
  const Tag = local ? 'button' : 'span'
  return (
    <Tag className={'live' + (stale ? ' stale' : '')} onClick={local ? refresh : undefined} title={local ? 'Click to refresh now' : 'Data from NSE'}>
      <i className="live-dot" />
      <span>{busy ? 'Refreshing…' : text}</span>
    </Tag>
  )
}

export function TopBar({ route }) {
  const watch = useWatchlist()
  const [scrolled, setScrolled] = useState(false)
  useEffect(() => {
    const on = () => setScrolled(window.scrollY > 8)
    on()
    window.addEventListener('scroll', on, { passive: true })
    return () => window.removeEventListener('scroll', on)
  }, [])
  const link = (page, href, label, extra) => (
    <a href={href} className={'nav-link' + (route.page === page ? ' on' : '')} aria-current={route.page === page ? 'page' : undefined}>
      {label}{extra}
    </a>
  )
  return (
    <header className={'topbar' + (scrolled ? ' scrolled' : '')}>
      <div className="wrap topbar-in">
        <a href="#/" className="brand" aria-label={`${BRAND} home`}>
          <Logo /> <span>{BRAND}</span>
        </a>
        <nav className="nav" aria-label="Main">
          {link('home', '#/', 'Discover')}
          {link('watchlist', '#/watchlist', 'Watchlist', watch.length > 0 && <span className="nav-n">{watch.length}</span>)}
          {link('plan', '#/plan', 'Plan my money')}
          {link('applications', '#/applications', 'My applications')}
          {link('history', '#/history', 'Past IPOs')}
        </nav>
        <div className="topbar-r">
          <LiveStatus />
          <button className="search-btn" onClick={() => setPalette(true)} aria-label="Search IPOs">
            <Icon name="search" size={16} /> <span>Search</span> <kbd>Ctrl K</kbd>
          </button>
          <button className="icon-btn" onClick={cycleTheme} aria-label="Toggle dark mode">
            <Icon name="moon" className="show-light" /><Icon name="sun" className="show-dark" />
          </button>
        </div>
      </div>
    </header>
  )
}

export function BottomNav({ route }) {
  const watch = useWatchlist()
  const items = [
    ['home', '#/', 'Discover', 'chart'], ['watchlist', '#/watchlist', 'Watchlist', 'star'], ['plan', '#/plan', 'Plan', 'target'],
    ['applications', '#/applications', 'Applied', 'file'], ['history', '#/history', 'Past IPOs', 'calendar'],
  ]
  return (
    <nav className="bottomnav" aria-label="Main">
      {items.map(([page, href, label, icon]) => (
        <a key={page} href={href} className={route.page === page || (page === 'home' && route.page === 'ipo') ? 'on' : ''} aria-current={route.page === page ? 'page' : undefined}>
          <span className="bn-ico"><Icon name={icon} size={22} />{page === 'watchlist' && watch.length > 0 && <span className="nav-n">{watch.length}</span>}</span>
          <span>{label}</span>
        </a>
      ))}
    </nav>
  )
}

export function Footer() {
  return (
    <footer className="footer">
      <div className="wrap foot-in">
        <div className="foot-brand">
          <a href="#/" className="brand"><Logo size={24} /> <span>{BRAND}</span></a>
          <p>Every Indian mainboard IPO in plain English: financials, valuation, live demand, allotment chances and a prospectus health check.</p>
        </div>
        <div className="foot-cols">
          <div><b>Explore</b><a href="#/">Discover IPOs</a><a href="#/watchlist">Watchlist</a><a href="#/history">Past IPOs and listings</a></div>
          <div><b>Your money</b><a href="#/plan">Plan my money</a><a href="#/applications">My applications</a><a href="#/settings">Signal settings</a></div>
          <div><b>Data</b><span>Source: NSE public data</span><span>Prospectus figures quote their page</span><span>No grey-market premium, by design</span></div>
        </div>
      </div>
      <div className="wrap foot-legal">
        Information only. {BRAND} is not a SEBI-registered investment adviser or research analyst and does not tell you to apply or avoid any IPO.
        Allotment chances are estimates from public bidding totals. A listing gain is never guaranteed. Past listings do not predict future ones.
      </div>
    </footer>
  )
}

export function Toaster() {
  const t = useToast()
  return (
    <div className="toaster" aria-live="polite">
      {t && <div key={t.id} className="toast"><Icon name="check" size={16} /> {t.message}</div>}
    </div>
  )
}

export function CommandPalette() {
  const open = usePalette()
  const { data } = useApi('/api/ipos?tab=all', { enabled: !!open })
  const [q, setQ] = useState('')
  const [idx, setIdx] = useState(0)
  const list = useRef(null)

  useEffect(() => {
    const on = (e) => {
      const typing = /input|textarea|select/i.test(document.activeElement?.tagName || '')
      if ((e.key === 'k' && (e.ctrlKey || e.metaKey)) || (e.key === '/' && !typing)) { e.preventDefault(); setPalette(true) }
    }
    window.addEventListener('keydown', on)
    return () => window.removeEventListener('keydown', on)
  }, [])
  useEffect(() => { if (open) { setQ(''); setIdx(0) } }, [open])

  const results = useMemo(() => {
    const all = data?.ipos || []
    const needle = q.trim().toLowerCase()
    const order = { open: 0, upcoming: 1, closed: 2, listed: 3 }
    const hits = needle ? all.filter((i) => i.company.toLowerCase().includes(needle) || i.symbol.toLowerCase().includes(needle)) : all
    return [...hits].sort((a, b) => order[a.status] - order[b.status]).slice(0, 8)
  }, [data, q])

  if (!open) return null
  const pick = (i) => { setPalette(false); go(hrefIpo(i.symbol).slice(1)) }
  const onKey = (e) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); setIdx((n) => Math.min(n + 1, results.length - 1)) }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setIdx((n) => Math.max(n - 1, 0)) }
    else if (e.key === 'Enter' && results[idx]) pick(results[idx])
    else if (e.key === 'Escape') setPalette(false)
  }
  return (
    <div className="scrim top" onMouseDown={(e) => e.target === e.currentTarget && setPalette(false)}>
      <div className="palette" role="dialog" aria-modal="true" aria-label="Search IPOs">
        <div className="pal-in">
          <Icon name="search" />
          <input autoFocus placeholder="Search any IPO by name or symbol…" value={q}
            onChange={(e) => { setQ(e.target.value); setIdx(0) }} onKeyDown={onKey} aria-label="Search IPOs" />
          <kbd>Esc</kbd>
        </div>
        <ul className="pal-list" ref={list} role="listbox">
          {!data && <li className="pal-empty">Loading…</li>}
          {data && results.length === 0 && <li className="pal-empty">No IPO matches “{q}”.</li>}
          {results.map((i, k) => (
            <li key={i.symbol} role="option" aria-selected={k === idx} className={k === idx ? 'on' : ''}
              onMouseEnter={() => setIdx(k)} onClick={() => pick(i)}>
              <Avatar name={i.company} size={32} />
              <span className="pal-name"><b>{i.company}</b><small>{i.symbol} · {priceBand(i)}</small></span>
              <span className={'pill ' + STATUS[i.status].tone}>{timing(i).text}</span>
            </li>
          ))}
        </ul>
        <div className="pal-foot"><span><kbd>↑</kbd><kbd>↓</kbd> move</span><span><kbd>↵</kbd> open</span></div>
      </div>
    </div>
  )
}

export { toast }
