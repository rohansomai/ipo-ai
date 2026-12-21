import { useState } from 'react'
import AnalysisWait from './AnalysisWait.jsx'
import { ErrorBox, Icon, Skeleton } from './ui.jsx'
import { useApi } from '../lib/api.js'
import { hrefIpo } from '../lib/router.js'

const TONE = { Good: 'good', Watch: 'warn', Concern: 'bad', Critical: 'bad', 'Not readable': 'mute', 'Not applicable': 'mute' }
const TAB = { Financials: 'financials', Valuation: 'financials', Peers: 'peers', Risks: 'risks', Governance: 'health', Demand: 'technicals', Technicals: 'technicals', News: 'news' }
const HEAD_TONE = { 'Apply (long term)': 'good', 'Apply (listing only)': 'warn', Wait: 'warn', Avoid: 'bad', 'Cannot judge': 'mute' }

function ItemLine({ symbol, e }) {
  return (
    <li>
      <span className={'dot-s ' + (TONE[e.status] === 'good' ? 'good' : TONE[e.status] === 'warn' ? 'warn' : TONE[e.status] === 'bad' ? 'bad' : 'none')} />
      <span className="rp-name">
        <a href={hrefIpo(symbol, TAB[e.section])}><b>{e.name}</b></a>
        {e.value && <span className="rp-val"> {e.value}</span>}
        <small>{e.section}{e.source ? ` · ${e.source}` : ''}{e.rule ? ` · rule: ${e.rule}` : ''}{e.note ? ` · ${e.note}` : ''}</small>
      </span>
    </li>
  )
}

function Chips({ sections, symbol }) {
  return (
    <div className="rp-chips" role="list" aria-label="Section report cards">
      {sections.map((s) => (
        <a key={s.name} role="listitem" href={hrefIpo(symbol, TAB[s.name])} className={'rp-chip ' + (TONE[s.status] || 'mute')}>
          <b>{s.name}</b>
          <span>{s.status || 'Not readable'}</span>
          <small>{s.line}</small>
          <small>{s.coverage}% readable</small>
        </a>
      ))}
    </div>
  )
}

export function VerdictBlock({ v, note }) {
  if (!v) return note ? <p className="fine">{note}</p> : null
  return (
    <div className={'verdict ' + (HEAD_TONE[v.headline] || 'mute')}>
      <div className="vd-top">
        <div><small>Rule-based verdict</small><h3>{v.headline}</h3></div>
        <div className="vd-views">
          <span><small>Long-term view</small><b>{v.long_term.view}</b></span>
          <span><small>Listing view</small><b>{v.listing.view}</b></span>
          <span><small>Confidence</small><b>{v.confidence}</b></span>
        </div>
      </div>
      <p>{v.long_term.why} {v.listing.why}</p>
      {v.drivers.length > 0 && (
        <details className="how" open>
          <summary>The flags that drove it ({v.drivers.length})</summary>
          <ul className="plain">{v.drivers.map((d, k) => <li key={k}><b>{d.section}:</b> {d.name}{d.value ? ` (${d.value})` : ''} <em>{d.status}</em></li>)}</ul>
        </details>
      )}
      {v.what_would_change_it.length > 0 && (
        <details className="how"><summary>What would change it</summary><ul className="plain">{v.what_would_change_it.map((c, k) => <li key={k}>{c}</li>)}</ul></details>
      )}
      {v.own_rules && (
        <div className={'vd-own ' + (v.own_rules.agrees ? 'agree' : 'differ')}>
          <small>Your own thresholds (Settings): {v.own_rules.agrees ? 'agree' : 'differ'}</small>
          <p><b>{v.own_rules.label}.</b> {v.own_rules.note}</p>
          {v.own_rules.fired.length > 0 && (
            <details className="how"><summary>Rules that fired</summary><ul className="plain">{v.own_rules.fired.map((f, k) => <li key={k}>{f}</li>)}</ul></details>
          )}
        </div>
      )}
      <details className="how"><summary>The rules</summary><ul className="plain">{v.table.map((t, k) => <li key={k}>{t}</li>)}</ul></details>
      <p className="fine">{v.label} Every cut-off is our own rule of thumb.</p>
    </div>
  )
}

export function ReportBlock({ symbol }) {
  const { data: r, error, retry } = useApi(`/api/ipos/${symbol}/report`, { interval: 120000 })
  const [openAll, setOpenAll] = useState(false)
  if (error && !r) return <ErrorBox onRetry={retry} />
  if (!r) return <Skeleton h={240} />
  const L = r.lists
  return (
    <>
      <AnalysisWait symbol={symbol} />
      <VerdictBlock v={r.verdict} note={r.verdict_note} />
      <Chips sections={r.sections} symbol={symbol} />
      <div className="rp-lists">
        <section className="rp-col bad">
          <h3><Icon name="shield" size={16} /> What looks wrong <span>{L.wrong.length}</span></h3>
          {L.wrong.length ? <ul>{L.wrong.map((e, k) => <ItemLine key={k} symbol={symbol} e={e} />)}</ul> : <p className="muted">No Concern or Critical flags.</p>}
        </section>
        <section className="rp-col warn">
          <h3>What needs a look <span>{L.look.length}</span></h3>
          {L.look.length ? <ul>{(openAll ? L.look : L.look.slice(0, 6)).map((e, k) => <ItemLine key={k} symbol={symbol} e={e} />)}</ul> : <p className="muted">Nothing on watch.</p>}
          {L.look.length > 6 && <button className="btn sm" onClick={() => setOpenAll(!openAll)}>{openAll ? 'Show fewer' : `Show all ${L.look.length}`}</button>}
        </section>
        <section className="rp-col good">
          <h3>What looks right <span>{L.right_total}</span></h3>
          {L.right.length ? <ul>{L.right.map((e, k) => <ItemLine key={k} symbol={symbol} e={e} />)}</ul> : <p className="muted">Nothing readable as good yet.</p>}
        </section>
      </div>
      <p className="fine">{r.note} Flags come from rules we wrote, not from a standard. Each section links to its evidence.</p>
    </>
  )
}

function Lockins({ rows }) {
  if (!rows?.length) return null
  return (
    <>
      <h3 className="rk-sub">When held-back shares can reach the market</h3>
      <div className="tscroll"><table className="tbl">
        <thead><tr><th>Who</th><th>Date</th><th>Rule</th></tr></thead>
        <tbody>{rows.map((x) => <tr key={x.what}><td>{x.what}</td><td>{new Date(x.date).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })}<small>{x.passed ? 'passed' : `in ${x.days_away} days`}</small></td><td>{x.rule}</td></tr>)}</tbody>
      </table></div>
      <p className="fine">{rows[0].note} Dates count from an estimated allotment date until the registrar confirms it.</p>
    </>
  )
}

function PriceChart({ series, issue }) {
  if (series.length < 2) return <p className="muted">The chart needs at least two trading days.</p>
  const W = 600, H = 200, L = 44, R = 10, T = 10, B = 24
  const vals = series.map((s) => s.close).concat(issue ? [issue] : [])
  const lo = Math.min(...vals) * 0.98, hi = Math.max(...vals) * 1.02
  const px = (k) => L + (k / (series.length - 1)) * (W - L - R)
  const py = (v) => T + (1 - (v - lo) / (hi - lo || 1)) * (H - T - B)
  return (
    <figure className="fchart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Closing price since listing">
        {[lo, (lo + hi) / 2, hi].map((v) => <g key={v}><line x1={L} x2={W - R} y1={py(v)} y2={py(v)} stroke="var(--line)" /><text x={L - 6} y={py(v) + 4} textAnchor="end" fontSize="11" fill="var(--muted)">₹{v.toFixed(0)}</text></g>)}
        {issue && <><line x1={L} x2={W - R} y1={py(issue)} y2={py(issue)} stroke="var(--ink)" strokeDasharray="4 3" /><text x={W - R} y={py(issue) - 4} textAnchor="end" fontSize="11" fill="var(--ink)">issue ₹{issue}</text></>}
        <polyline fill="none" stroke="var(--brand)" strokeWidth="2.2" strokeLinejoin="round" points={series.map((s, k) => `${px(k).toFixed(1)},${py(s.close).toFixed(1)}`).join(' ')} />
        <text x={L} y={H - 6} fontSize="11" fill="var(--muted)">{series[0].day}</text>
        <text x={W - R} y={H - 6} fontSize="11" fill="var(--muted)" textAnchor="end">{series[series.length - 1].day}</text>
      </svg>
    </figure>
  )
}

export function PriceBlock({ symbol }) {
  const { data: p, error, retry } = useApi(`/api/ipos/${symbol}/price`)
  if (error && !p) return <ErrorBox onRetry={retry} />
  if (!p) return <Skeleton h={200} />
  const s = p.summary
  const f = (v, suf = '') => (v == null ? <span className="muted">not enough days</span> : `${v}${suf}`)
  return (
    <>
      {!p.available && <p className="muted">{p.reason}</p>}
      {p.available && (
        <>
          <div className="kpis four val">
            <div><b>₹{s.last}</b><span>Latest close<small>{s.as_of}</small></span></div>
            <div><b className={s.vs_issue_pct >= 0 ? 'up' : 'down'}>{s.vs_issue_pct == null ? '—' : `${s.vs_issue_pct > 0 ? '+' : ''}${s.vs_issue_pct}%`}</b><span>Against the issue price<small>₹{p.issue_price}</small></span></div>
            <div><b>{s.rsi14 ?? '—'}</b><span>RSI (14 days)<small>over 70 hot, under 30 cold</small></span></div>
            <div><b>{s.vol_ratio == null ? '—' : `${s.vol_ratio}x`}</b><span>Volume vs usual<small>last 10 days</small></span></div>
          </div>
          <PriceChart series={p.series} issue={p.issue_price} />
          <dl className="terms compact">
            <div><dt>20-day average</dt><dd>{f(s.sma20 && `₹${s.sma20}`)}</dd></div>
            <div><dt>50-day average</dt><dd>{f(s.sma50 && `₹${s.sma50}`)}</dd></div>
            <div><dt>200-day average</dt><dd>{f(s.sma200 && `₹${s.sma200}`)}</dd></div>
            <div><dt>52-week range</dt><dd>₹{s.lo52} to ₹{s.hi52} ({s.from_hi_pct}% from the high)</dd></div>
          </dl>
          {p.returns.length > 0 && <div className="tscroll"><table className="tbl"><thead><tr><th>Trading day</th><th>Close</th><th className="num">Against issue price</th></tr></thead>
            <tbody>{p.returns.map((r) => <tr key={r.day}><td>Day {r.day}<small>{r.date}</small></td><td>₹{r.close}</td><td className={'num ' + (r.vs_issue_pct >= 0 ? 'up' : 'down')}>{r.vs_issue_pct > 0 ? '+' : ''}{r.vs_issue_pct}%</td></tr>)}</tbody></table></div>}
          <p className="fine">{p.note}</p>
        </>
      )}
      <Lockins rows={p.lockins} />
    </>
  )
}

export function NewsBlock({ symbol }) {
  const { data: n, error, retry } = useApi(`/api/ipos/${symbol}/news`)
  const [all, setAll] = useState(false)
  if (error && !n) return <ErrorBox onRetry={retry} />
  if (!n) return <Skeleton h={240} />
  if (!n.available) return <p className="muted">{n.reason}</p>
  const rows = all ? n.items : n.items.slice(0, 12)
  return (
    <>
      {n.flags.length > 0 && (
        <div className="callout warn">
          <b>{n.flags.length} headline{n.flags.length > 1 ? 's' : ''} with a clear warning term.</b> Open each one: a headline can use the word about something else.
          <ul className="plain">{n.flags.map((f) => <li key={f.url}><a href={f.url} target="_blank" rel="noreferrer">{f.title}</a> <em>matched “{f.term}”</em></li>)}</ul>
        </div>
      )}
      <ul className="newslist">
        {rows.map((x) => <li key={x.url}><a href={x.url} target="_blank" rel="noreferrer">{x.title}</a><small>{x.source} · {x.date}</small></li>)}
      </ul>
      {n.items.length > 12 && <button className="btn sm" onClick={() => setAll(!all)}>{all ? 'Show fewer' : `Show all ${n.items.length}`}</button>}
      <p className="fine">{n.note} Collected {new Date(n.fetched_at).toLocaleString('en-IN')} from {n.feed}.</p>
    </>
  )
}

export function SplitBar({ split }) {
  if (!split) return null
  const c = split.company_per_100
  return (
    <div className="split" role="img" aria-label={`Of every 100 rupees raised, ${c} goes to the company and ${100 - c} to selling shareholders`}>
      <p><b>Of every ₹100 you put in</b>, ₹{c} reaches the company and ₹{100 - c} goes to shareholders who sell.</p>
      <div className="split-bar"><i style={{ width: c + '%' }} /><span style={{ width: 100 - c + '%' }} /></div>
      <small>New shares ₹{split.fresh_cr} crore · offer for sale ₹{split.ofs_cr} crore{split.at_cap ? ' · at the top of the price band' : ''}{split.page ? ` · page ${split.page}` : ''}</small>
    </div>
  )
}
