import { useEffect, useId, useRef } from 'react'
import { STATUS, hue, initials, timing } from '../lib/util.js'

const PATHS = {
  star: 'M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1 5.9L12 16.9 6.8 19.7l1-5.9L3.5 9.7l5.9-.8L12 3.5z',
  search: 'M11 4a7 7 0 105 11.9l4 4 1.4-1.4-4-4A7 7 0 0011 4z',
  sun: 'M12 7a5 5 0 100 10 5 5 0 000-10zM12 1v3M12 20v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M1 12h3M20 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1',
  moon: 'M20 14.5A8.5 8.5 0 019.5 4 8.5 8.5 0 1020 14.5z',
  calendar: 'M7 2v3M17 2v3M3.5 8h17M5 4.5h14a1.5 1.5 0 011.5 1.5v13A1.5 1.5 0 0119 20.5H5A1.5 1.5 0 013.5 19V6A1.5 1.5 0 015 4.5z',
  share: 'M4 12v7a1 1 0 001 1h14a1 1 0 001-1v-7M16 6l-4-4-4 4M12 2v14',
  arrow: 'M5 12h14M13 6l6 6-6 6',
  back: 'M19 12H5M11 6l-6 6 6 6',
  check: 'M4.5 12.5l5 5 10-11',
  x: 'M6 6l12 12M18 6L6 18',
  bell: 'M6 9a6 6 0 1112 0c0 6 2.5 7.5 2.5 7.5h-17S6 15 6 9zM10 20a2 2 0 004 0',
  shield: 'M12 3l8 3v6c0 4.5-3.2 8-8 9-4.8-1-8-4.5-8-9V6l8-3zM8.5 12l2.5 2.5 4.5-5',
  chart: 'M4 20V4M4 20h16M8 16v-4M12 16V8M16 16v-6',
  users: 'M9 11a3.5 3.5 0 100-7 3.5 3.5 0 000 7zM2.5 20c0-3.3 2.7-6 6.5-6s6.5 2.7 6.5 6M16 4.5a3.5 3.5 0 010 6.6M18 14.3c2 .7 3.5 2.6 3.5 5.7',
  file: 'M7 3h7l5 5v12a1 1 0 01-1 1H7a1 1 0 01-1-1V4a1 1 0 011-1zM14 3v5h5M9 13h6M9 17h6',
  chevron: 'M6 9l6 6 6-6',
  refresh: 'M20 11a8 8 0 00-14.3-4.5L4 8.5M4 4v4.5h4.5M4 13a8 8 0 0014.3 4.5L20 15.5M20 20v-4.5h-4.5',
  more: 'M5 10.5a1.5 1.5 0 100 3 1.5 1.5 0 000-3zM12 10.5a1.5 1.5 0 100 3 1.5 1.5 0 000-3zM19 10.5a1.5 1.5 0 100 3 1.5 1.5 0 000-3z',
  bolt: 'M13 2L4.5 13.5H11L10 22l8.5-11.5H12L13 2z',
  lock: 'M6 11V8a6 6 0 1112 0v3M5 11h14v10H5V11z',
  external: 'M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 01-1 1H5a1 1 0 01-1-1V7a1 1 0 011-1h5',
  target: 'M12 3a9 9 0 100 18 9 9 0 000-18zM12 8a4 4 0 100 8 4 4 0 000-8zM12 11.5a.5.5 0 100 1',
  eye: 'M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12zM12 9a3 3 0 100 6 3 3 0 000-6z',
}

export function Icon({ name, size = 18, fill = false, className = '' }) {
  return (
    <svg className={'ico ' + className} width={size} height={size} viewBox="0 0 24 24" aria-hidden="true"
      fill={fill ? 'currentColor' : 'none'} stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d={PATHS[name]} />
    </svg>
  )
}

export function Logo({ size = 28 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="9" fill="var(--brand)" />
      <path d="M7 21l5.5-6 4 3.5L25 9" fill="none" stroke="var(--brand-ink)" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="25" cy="9" r="2.2" fill="var(--brand-ink)" />
    </svg>
  )
}

// Accessible tooltip: opens on hover and on keyboard focus.
export function Tip({ text, children, plain = false }) {
  const id = useId()
  if (!text) return <>{children}</>
  return (
    <span className="tip" tabIndex={0} aria-describedby={id}>
      {children}
      {!plain && <span className="tip-i" aria-hidden="true">?</span>}
      <span role="tooltip" id={id} className="tip-pop">{text}</span>
    </span>
  )
}

export function Avatar({ name, size = 44 }) {
  const h = hue(name)
  return (
    <span className="avatar" style={{ width: size, height: size, fontSize: size * 0.36, '--h': h }} aria-hidden="true">
      {initials(name)}
    </span>
  )
}

export function StatusPill({ ipo, withTiming = false }) {
  const s = STATUS[ipo.status]
  const t = timing(ipo)
  return (
    <span className="pills">
      <span className={'pill ' + s.tone}>
        {ipo.status === 'open' && <i className="live-dot" />}
        {s.label}
      </span>
      {withTiming && <span className={'pill-t' + (t.urgent ? ' urgent' : '')}>{t.text}</span>}
    </span>
  )
}

export function Segmented({ options, value, onChange, label }) {
  return (
    <div className="seg" role="tablist" aria-label={label}>
      {options.map((o) => (
        <button key={o.id} role="tab" aria-selected={value === o.id} className={value === o.id ? 'on' : ''} onClick={() => onChange(o.id)}>
          {o.label}
          {o.count != null && <span className="seg-n">{o.count}</span>}
        </button>
      ))}
    </div>
  )
}

export function Skeleton({ h = 16, w = '100%', r = 8, style }) {
  return <span className="skel" style={{ height: h, width: w, borderRadius: r, ...style }} />
}

export function Modal({ onClose, children, label }) {
  const ref = useRef(null)
  useEffect(() => {
    const prev = document.activeElement
    const onKey = (e) => e.key === 'Escape' && onClose()
    document.addEventListener('keydown', onKey)
    document.body.style.overflow = 'hidden';
    (ref.current?.querySelector('input') || ref.current?.querySelector('button'))?.focus()
    return () => { document.removeEventListener('keydown', onKey); document.body.style.overflow = ''; prev?.focus?.() }
  }, [onClose])
  return (
    <div className="scrim" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal" role="dialog" aria-modal="true" aria-label={label} ref={ref}>
        <button className="icon-btn modal-x" onClick={onClose} aria-label="Close"><Icon name="x" /></button>
        {children}
      </div>
    </div>
  )
}

export function Empty({ title, body, action }) {
  return (
    <div className="empty">
      <div className="empty-art" aria-hidden="true"><Icon name="chart" size={28} /></div>
      <h3>{title}</h3>
      {body && <p>{body}</p>}
      {action}
    </div>
  )
}

export function ErrorBox({ message, onRetry }) {
  return (
    <div className="errbox" role="alert">
      <b>We couldn’t load this.</b>
      <span>{message || 'Check your connection; we’ll keep trying.'}</span>
      {onRetry && <button className="btn sm" onClick={onRetry}>Try again</button>}
    </div>
  )
}
