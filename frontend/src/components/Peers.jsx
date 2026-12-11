import { ErrorBox, Skeleton } from './ui.jsx'
import { useApi } from '../lib/api.js'

const num = (x, d = 1) => (x == null ? '—' : x.toLocaleString('en-IN', { maximumFractionDigits: d }))
const pct = (x) => (x == null ? '—' : `${x > 0 ? '+' : ''}${x}%`)
const mult = (x) => (x == null ? '—' : `${x}x`)

// each row: label, how to read this issue's value and a peer's value, how to print it, and what "highest" means for the reader
const GROUPS = [
  ['Size', [
    ['Revenue (₹ crore)', (i) => i.revenue_cr, (p) => p.revenue_cr, (x) => num(x, 0), 'biggest'],
  ]],
  ['Quality', [
    ['Return on net worth (%)', (i) => i.ronw, (p) => p.ronw, (x) => num(x), 'highest'],
    ['Earnings per share (₹)', (i) => i.eps, (p) => p.eps, (x) => num(x, 2), null],
  ]],
  ['Value', [
    ['P/E on the prospectus basis', (i) => i.pe, (p) => p.pe, (x) => mult(x), 'most expensive'],
    ['Price to book', (i) => i.pb, (p) => p.pb, (x) => mult(x), 'most expensive'],
    ['Price printed in the prospectus (₹)', () => null, (p) => p.price, (x) => num(x, 2), null],
    ['Live price (₹)', () => null, (p) => p.live_price, (x) => num(x, 2), null],
    ['P/E at the live price', (i) => i.pe, (p) => p.live_pe, (x) => mult(x), 'most expensive'],
  ]],
  ['How the stock has been trading', [
    ['Last 1 month', () => null, (p) => p.ret_1m, pct, 'best'],
    ['Last 3 months', () => null, (p) => p.ret_3m, pct, 'best'],
    ['Volume against usual', () => null, (p) => p.vol_ratio, mult, 'busiest'],
  ]],
]

const ORD = ['', 'first', 'second', 'third', 'fourth', 'fifth', 'sixth']

function place(mine, others) {
  const vals = others.filter((x) => x != null)
  if (mine == null || !vals.length) return null
  return { rank: 1 + vals.filter((x) => x > mine).length, of: vals.length + 1 }
}

function Dots({ p }) {
  return (
    <span className="rankdots" aria-label={`${ORD[p.rank]} of ${p.of}`} title={`${ORD[p.rank]} of ${p.of}`}>
      {Array.from({ length: p.of }, (_, k) => <i key={k} className={k + 1 === p.rank ? 'on' : ''} />)}
    </span>
  )
}

export function PeersBlock({ symbol }) {
  const { data: f, error, retry } = useApi(`/api/ipos/${symbol}/financials`)
  if (error && !f) return <ErrorBox onRetry={retry} />
  if (!f) return <Skeleton h={220} />
  const t = f.valuation?.peer_table
  if (!f.available || !t || t.status !== 'ok') {
    // say why: a hidden valuation (no price band, a share count that does not fit, ...) is not the same as "no peers named"
    const v = f.valuation
    const why = !f.available ? f.reason
      : v && v.available === false ? `The peer comparison needs our value ratios, and they are hidden: ${v.reason}`
      : 'The prospectus names no listed peers we could read, so there is nothing to compare yet. We do not pick peers for the company.'
    return <p className="muted">{why}</p>
  }
  const cols = t.peers
  return (
    <div className="peers-page">
      <ul className="peer-sum">{t.summary.map((s, k) => <li key={k}>{s}</li>)}</ul>
      <div className="tscroll">
        <table className="tbl fin peers-grid">
          <thead>
            <tr>
              <th />
              <th className="me num"><b>This IPO</b><small className="muted">at top of band</small></th>
              {cols.map((p) => (
                <th key={p.name} className="num">{p.name.replace(/ (Limited|Ltd)\.?$/i, '')}
                  <small className="muted">company's peer{p.live_symbol ? ` · ${p.live_symbol.replace('.NS', '')}` : ''}</small></th>
              ))}
              <th className="num">Peer median</th>
              <th>Where this IPO stands</th>
            </tr>
          </thead>
          <tbody>
            {GROUPS.map(([group, rows]) => {
              const shown = rows.filter(([, , get]) => cols.some((p) => get(p) != null))
              if (!shown.length) return null
              return [
                <tr key={group} className="grp"><td colSpan={cols.length + 4}>{group}</td></tr>,
                ...shown.map(([label, mine, theirs, fmt, hi]) => {
                  const m = mine(t.issue)
                  const pl = hi ? place(m, cols.map(theirs)) : null
                  return (
                    <tr key={label}>
                      <td>{label}</td>
                      <td className="me num">{m == null ? '—' : fmt(m)}</td>
                      {cols.map((p) => <td key={p.name} className="num">{theirs(p) == null ? '—' : fmt(theirs(p))}</td>)}
                      <td className="num">{(() => { const v = cols.map(theirs).filter((x) => x != null).sort((a, b) => a - b); if (!v.length) return '—'; const h = v.length >> 1; return fmt(Math.round((v.length % 2 ? v[h] : (v[h - 1] + v[h]) / 2) * 100) / 100) })()}</td>
                      <td>{pl ? <><Dots p={pl} /> <span className="muted">{ORD[pl.rank]} of {pl.of}, {hi} first</span></> : <span className="muted">—</span>}</td>
                    </tr>
                  )
                }),
              ]
            })}
          </tbody>
        </table>
      </div>
      <p className="fine">
        Printed figures are from the prospectus{t.price_date ? `, with prices on ${t.price_date}` : ''} (page {t.page}). {t.live_count > 0
          ? `Live prices are delayed quotes from Yahoo Finance for ${t.live_count} of ${t.shown} peers, as of ${new Date(t.live_at).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' })}.` : 'No live quotes yet.'} A dash
        means the figure is not printed or not available. All peers here were chosen by the company; we have not added our own picks. This page compares; it does not say buy or avoid.
      </p>
    </div>
  )
}
