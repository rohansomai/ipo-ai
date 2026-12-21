import { useEffect, useState } from 'react'
import { SubBars, WatchButton } from '../components/IpoCard.jsx'
import { PeersBlock } from '../components/Peers.jsx'
import { RiskSummary, RisksBlock } from '../components/Risks.jsx'
import { NewsBlock, PriceBlock, ReportBlock } from '../components/Report.jsx'
import { FinancialsBlock, TechnicalsBlock, ValuationBlock } from '../components/Financials.jsx'
import { Avatar, Empty, ErrorBox, Icon, Skeleton, StatusPill, Tip } from '../components/ui.jsx'
import { useApi } from '../lib/api.js'
import { GLOSSARY } from '../glossary.js'
import AnalysisWait from '../components/AnalysisWait.jsx'
import GmpCard, { GmpTag } from '../components/Gmp.jsx'
import { go, hrefIpo } from '../lib/router.js'
import { toast, toggleWatch } from '../lib/store.js'
import {
  crore, day, downloadCalendar, inr, istTime, longDay, money, plural, priceBand, range, timing, upi,
} from '../lib/util.js'

const CATEGORIES = {
  qib: { name: 'Institutions (QIB)', tip: GLOSSARY.qib },
  bnii: { name: 'Big NII', long: 'Big NII (above ₹10 lakh)', tip: GLOSSARY.bnii },
  snii: { name: 'Small NII', long: 'Small NII (₹2–10 lakh)', tip: GLOSSARY.snii },
  retail: { name: 'Retail', long: 'Retail (up to ₹2 lakh)', tip: GLOSSARY.retail },
  shareholder: { name: 'Shareholders', long: 'Shareholders of the parent (up to ₹2 lakh)', tip: GLOSSARY.shareholder },
  employee: { name: 'Employees', long: 'Employees (up to ₹5 lakh)', tip: GLOSSARY.employee },
  policyholder: { name: 'Policyholders', long: 'Policyholders' },
  total: { name: 'Total' },
}
const SUB_ORDER = ['qib', 'bnii', 'snii', 'retail', 'shareholder', 'employee', 'policyholder', 'total']
const DOT = { Green: 'good', Amber: 'warn', Red: 'bad' }

/* ---------- timeline ---------- */
function Timeline({ i }) {
  const t = i.timetable
  const today = new Date().toISOString().slice(0, 10)
  const steps = [
    { k: 'Bidding opens', d: i.open_date, sub: 'Apply through your broker app using UPI' },
    { k: 'Bidding closes', d: i.close_date, sub: i.upi_cutoff ? `UPI approval by ${upi(i.upi_cutoff)}` : 'Approve your UPI mandate before the cut-off' },
    { k: 'Allotment decided', d: t?.allotment, est: true, sub: 'Check status on the registrar’s site' },
    { k: 'Money released', d: t?.refund, est: true, sub: 'Unused money unblocked, shares credited' },
    { k: 'Listing day', d: t?.listing, est: t?.listing_is_estimate, sub: 'Shares start trading on the exchange' },
  ].filter((s) => s.d)
  let current = steps.findIndex((s) => s.d >= today)
  if (current === -1) current = steps.length - 1
  return (
    <ol className="steps">
      {steps.map((s, k) => (
        <li key={s.k} className={k < current ? 'done' : k === current ? 'now' : ''}>
          <span className="dot">{k < current ? <Icon name="check" size={12} /> : null}</span>
          <div>
            <b>{s.k}</b>
            <span className="when-d">{longDay(s.d)}{s.est ? ' · estimate' : ''}</span>
            <small>{s.sub}</small>
          </div>
        </li>
      ))}
    </ol>
  )
}

/* ---------- subscription ---------- */
function SubscriptionBlock({ symbol, status, final = false }) {
  const { data: s, error, retry } = useApi(`/api/ipos/${symbol}/subscription`, { interval: status === 'open' || final ? 60000 : 0 })
  if (error) return <ErrorBox onRetry={retry} />
  if (!s) return <Skeleton h={160} />
  if (!s.available) return <p className="muted">No bidding figures yet. They appear here once bidding starts.</p>
  const by = Object.fromEntries(s.rows.map((r) => [r.key, r]))
  const keys = SUB_ORDER.filter((k) => by[k])
  return (
    <>
      <SubBars rows={s.rows} keys={keys} big />
      <details className="how"><summary>What this tells you, and what it does not</summary><ul className="plain"><li>It tells you how many times the shares on offer have been bid for so far, by each kind of investor.</li><li>Institutions (QIB) bid late and carry most weight; retail and small NII bids often arrive on the last day.</li><li>It does not tell you whether the company is good, whether the price is fair, or that the shares will list higher. Heavy demand has not guaranteed a listing gain.</li></ul></details>
      <p className="fine">The thin line marks 1x (fully subscribed). Combined NSE + BSE bids as published by NSE (“{s.source_text}”). Last checked {istTime(s.fetched_at)}. Totals are provisional and often jump on the last day.</p>
    </>
  )
}

/* ---------- odds ---------- */
function kindLabel(c) {
  if (c.kind === 'full') return <Tip text={GLOSSARY.fullAllotment}>{c.provisional ? 'Full allotment so far (may change)' : 'Full allotment'}</Tip>
  if (c.kind === 'proportional' && c.category === 'employee') return <Tip text={GLOSSARY.employee}>Draw, in proportion to bids</Tip>
  if (c.kind === 'proportional') return <Tip text={GLOSSARY.proportional}>{`About ${plural(c.lots_expected, 'lot')}`}</Tip>
  return <Tip text={GLOSSARY.lottery}>Lottery</Tip>
}

function RangeBar({ lo, hi, full }) {
  const l = Math.round((full ? 1 : lo) * 100), h = Math.round((full ? 1 : hi) * 100)
  return (
    <div className="rbar" role="img" aria-label={`Chance between ${l} and ${h} percent`}>
      <span className="rbar-fill" style={{ left: full ? 0 : l + '%', width: full ? '100%' : Math.max(h - l, 2) + '%' }} />
      {[25, 50, 75].map((m) => <i key={m} style={{ left: m + '%' }} />)}
    </div>
  )
}

function OddsBlock({ symbol, accounts, setAccounts, summary }) {
  const { data: o, error, retry } = useApi(`/api/ipos/${symbol}/odds?accounts=${accounts}`, { interval: 60000 })
  if (error && !o) return <ErrorBox onRetry={retry} />
  if (!o) return <Skeleton h={220} />
  if (!o.available) return <p className="muted">{o.reason}</p>
  const cats = summary ? o.categories.filter((c) => c.category === 'retail') : o.categories
  return (
    <>
      {!summary && (
        <div className="acct-pick">
          <Tip text={GLOSSARY.accounts}><b>Demat accounts applying</b></Tip>
          <div className="stepper" role="group" aria-label="Number of demat accounts">
            {[1, 2, 3, 4, 5, 6].map((n) => (
              <button key={n} className={n === accounts ? 'on' : ''} aria-pressed={n === accounts} onClick={() => setAccounts(n)}>{n}</button>
            ))}
          </div>
        </div>
      )}
      <div className={'odds-grid' + (summary ? ' one' : '')}>
        {cats.map((c) => (
          <div className="odds-card" key={c.category}>
            <div className="odds-h">
              <Tip text={CATEGORIES[c.category].tip}><b>{summary ? CATEGORIES[c.category].name : CATEGORIES[c.category].long}</b></Tip>
              {c.subscription_x ? <span className="chip">{c.subscription_x.toFixed(2)}x subscribed</span> : null}
            </div>
            <div className="odds-big">{c.kind === 'full' ? '~100%' : range(c.p_accounts_low, c.p_accounts_high)}</div>
            <RangeBar lo={c.p_accounts_low} hi={c.p_accounts_high} full={c.kind === 'full'} />
            {c.one_in && <p className="odds-ratio" title="The chance of one application, counted out. It stays the same however many applications are made; more accounts only mean more tries.">{c.one_in}</p>}
            <div className="odds-meta">
              <span>{kindLabel(c)}</span>
              <span>{inr(c.amount_blocked)} blocked · {plural(c.lots_applied, 'lot')}</span>
            </div>
          </div>
        ))}
      </div>
      {!summary && (
        <>
          <details className="how">
            <summary>How these were worked out</summary>
            <ul>
              {o.categories.map((c) => (
                <li key={c.category}><b>{CATEGORIES[c.category].long}:</b> {c.note}
                  {c.with_retail_low != null && ` Applying in both Retail and this quota: ${range(c.with_retail_low, c.with_retail_high)} chance of at least one win.`}
                  {c.assumed_avg_lots && ` Assumed ${c.assumed_avg_lots[0]}–${c.assumed_avg_lots[1]} lots per application, roughly ${c.applications_est[0].toLocaleString('en-IN')}–${c.applications_est[1].toLocaleString('en-IN')} applications.`}</li>
              ))}
            </ul>
            <p>The line under each range counts the same chance out for one application (for example 1 in 4). It does not change with the number of accounts; more accounts only mean more tries, which is what the big range above shows.</p>
            <p>Price used: {inr(o.price_used)} (top of the band). {o.scope_note}</p>
          </details>
          <p className="fine">{o.disclaimer} Figures as of {istTime(o.observed_at)}; the last day can change them a lot.</p>
        </>
      )}
    </>
  )
}

/* ---------- health check ---------- */
function Ring({ counts, size = 132 }) {
  const total = counts.Green + counts.Amber + counts.Red || 1
  const r = 52, c = 2 * Math.PI * r
  let off = 0
  const seg = (n, col) => {
    const len = (n / total) * c
    const el = <circle key={col} cx="60" cy="60" r={r} fill="none" stroke={col} strokeWidth="12" strokeDasharray={`${Math.max(len - 3, 0)} ${c}`} strokeDashoffset={-off} strokeLinecap="round" />
    off += len
    return el
  }
  return (
    <svg width={size} height={size} viewBox="0 0 120 120" className="ring" role="img" aria-label={`${counts.Green} green, ${counts.Amber} amber, ${counts.Red} red`}>
      <circle cx="60" cy="60" r={r} fill="none" stroke="var(--line)" strokeWidth="12" />
      <g transform="rotate(-90 60 60)">{seg(counts.Green, 'var(--good)')}{seg(counts.Amber, 'var(--warn)')}{seg(counts.Red, 'var(--bad)')}</g>
    </svg>
  )
}

function CheckRow({ i }) {
  const hasValue = i.colour || (i.kind && i.value_text)
  return (
    <li className="check">
      <details>
        <summary>
          <span className={'dot-s ' + (DOT[i.colour] || 'none')} title={i.colour || 'Not judged by code'} />
          <span className="ct">{i.title}</span>
          <span className="cv">{hasValue ? i.value_text : i.evidence?.length ? 'Read this page' : '—'}</span>
          <Icon name="chevron" size={16} className="chev" />
        </summary>
        <div className="check-body">
          {i.kind
            ? <>{i.colour && <p>{i.value_text}.</p>}{i.reason && <p>{i.reason}</p>}</>
            : <p>{i.colour ? ({ Green: i.green, Amber: i.amber, Red: i.red }[i.colour]) : i.reason}</p>}
          {i.evidence?.length > 0 && (
            <ul className="quotes">{i.evidence.map((e, k) => <li key={k}><b>Page {e.page}</b> “{e.quote}”</li>)}</ul>
          )}
          <p><b>What it is:</b> {i.what}</p>
          <p><b>Why it matters:</b> {i.why}</p>
          {i.green && <p className="bands"><span className="b good">Green</span> {i.green} {i.amber && <><span className="b warn">Amber</span> {i.amber}</>} {i.red && <><span className="b bad">Red</span> {i.red}</>}</p>}
          {i.caveat && <p><b>Keep in mind:</b> {i.caveat}</p>}
          {i.period && <p className="fine">Based on {i.period}.</p>}
        </div>
      </details>
    </li>
  )
}

function EvidenceList({ symbol }) {
  const { data: e } = useApi(`/api/ipos/${symbol}/evidence`)
  if (!e || !e.available) return null
  return (
    <details className="how evidence">
      <summary>Audit trail: every figure with its page and quote ({e.facts.length})</summary>
      <p className="fine">Amounts in {e.unit}. “Checked” means the quote was found on that page of the offer document.</p>
      <div className="tscroll">
        <table className="tbl">
          <thead><tr><th>Figure</th><th>Period</th><th className="num">Value</th><th className="num">Page</th><th>Checked</th></tr></thead>
          <tbody>
            {e.facts.map((f, k) => (
              <tr key={k} className={f.verified ? '' : 'unverified'}>
                <td>{f.metric.replace(/_/g, ' ')}<small>{f.quote}</small></td>
                <td>{f.period}</td><td className="num">{money(f.value)}</td><td className="num">{f.page}</td>
                <td>{f.verified ? '✓' : '✗ unverified'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  )
}

// the old signal says "long term / listing only / skip" from the user's own thresholds (checklist quality + subscription);
// the verdict (report card) reads every section. Where they point different ways, say so and why, instead of showing two answers unexplained.
const SIG_VIEW = { long_term: 'long', listing_only: 'listing', skip: 'skip' }
const HEAD_VIEW = { 'Apply (long term)': 'long', 'Apply (listing only)': 'listing', Wait: 'skip', Avoid: 'skip' }

function SignalBlock({ symbol }) {
  const { data: s } = useApi(`/api/ipos/${symbol}/signal`, { interval: 120000 })
  const { data: rep } = useApi(`/api/ipos/${symbol}/report`, { interval: 300000 })
  if (!s || !s.available) return null
  if (rep?.verdict?.own_rules) return null            // merged into the verdict on the Overview: one answer, with its difference stated
  const tone = { long_term: 'good', listing_only: 'warn', skip: 'bad' }[s.code] || 'mute'
  const head = rep?.verdict?.headline
  const differs = head && HEAD_VIEW[head] && SIG_VIEW[s.code] !== HEAD_VIEW[head]
  return (
    <div className={'signal ' + tone}>
      <small className="muted">Your own rules (settings): health check and demand</small>
      <b>{s.label}</b>
      <p>{s.why}</p>
      {differs && (
        <p className="fine"><b>Why this can differ from the verdict:</b> the report card says “{head}” because it also weighs valuation, peers, risks, governance and news, and applies its own cut-offs to the financial ratios (the flags that drove it are on the report card).
          This box applies only your thresholds to the health checklist and the subscription.</p>
      )}
      <details className="how"><summary>Rules that fired</summary>
        <ul className="plain">{s.fired.map((f, k) => <li key={k}>{f}</li>)}</ul>
        <p className="fine">Not checked yet: {s.not_checked.join('; ')}.</p>
      </details>
      <p className="fine">{s.disclaimer} <a href="#/history">How past IPOs were subscribed</a></p>
    </div>
  )
}

function HealthBlock({ symbol, summary }) {
  const { data: a, error, retry } = useApi(`/api/ipos/${symbol}/analysis`)
  const [filter, setFilter] = useState('All')
  if (error && !a) return <ErrorBox onRetry={retry} />
  if (!a) return <Skeleton h={summary ? 120 : 320} />
  if (!a.available) return <AnalysisWait symbol={symbol} reason={a.reason} />
  const s = a.checklist.score
  const items = a.checklist.items
  if (summary) {
    return (
      <div className="health-sum">
        <Ring counts={s.counts} size={96} />
        <div>
          <p className="hs-line"><b className="g">{s.counts.Green}</b> green · <b className="a">{s.counts.Amber}</b> amber · <b className="r">{s.counts.Red}</b> red</p>
          <p className="muted">{s.judged} checks read from the prospectus.</p>
          {s.failed_gates.length > 0 && <p className="hs-warn"><Icon name="shield" size={14} /> Lost money in its latest full year.</p>}
        </div>
      </div>
    )
  }
  const groups = [...new Set(items.map((i) => i.group))]
  const visible = (i) => filter === 'All' || i.colour === filter
  return (
    <>
      {a.note && <p className="callout warn">{a.note}</p>}
      {a.unverified_facts > 0 && <p className="callout bad">{a.unverified_facts} figures could not be matched to their page and are not used.</p>}
      {s.failed_gates.length > 0 && <p className="callout bad">Fails a mandatory check: the company lost money in its latest full year.</p>}
      <div className="health-top">
        <div className="ring-wrap"><Ring counts={s.counts} /><div className="ring-c"><b>{s.judged}</b><span>checks</span></div></div>
        <div className="health-sum-l">
          <h3>{s.counts.Green} green, {s.counts.Amber} amber, {s.counts.Red} red</h3>
          <p className="muted">{s.percent != null && `Score ${s.percent}%. `}{s.judged} of the {s.of_tracker} items on the checklist can be checked by code so far. This describes the company; it never tells you whether to apply.</p>
          <div className="chips" role="group" aria-label="Filter checks">
            {['All', 'Red', 'Amber', 'Green'].map((f) => (
              <button key={f} className={'chip-b ' + f.toLowerCase() + (filter === f ? ' on' : '')} onClick={() => setFilter(f)} aria-pressed={filter === f}>
                {f}{f !== 'All' && ` ${s.counts[f]}`}
              </button>
            ))}
          </div>
        </div>
      </div>
      {groups.map((g) => {
        const rows = items.filter((i) => i.group === g && visible(i))
        if (!rows.length) return null
        return (
          <div key={g} className="cgroup">
            <h4>{g}</h4>
            <ul className="checks">{rows.map((i) => <CheckRow key={i.id} i={i} />)}</ul>
          </div>
        )
      })}
      <p className="fine">{a.scope_note}{a.unit && <> Statements read: {Object.entries(a.basis).map(([k, v]) => `${v} (page ${a.pages[k]?.join(', ')})`).join('; ')}. Amounts in {a.unit}.</>}</p>
      {a.warnings.length > 0 && <p className="fine">Notes: {a.warnings.join(' ')}</p>}
      <EvidenceList symbol={symbol} />
      <p className="fine">{a.disclaimer}</p>
    </>
  )
}

/* ---------- anchors ---------- */
const ANCHOR_WAIT = {
  none: 'The anchor letter has not been downloaded yet. It is fetched automatically once NSE publishes it.',
  pending: 'The anchor letter is downloaded and will be read within about ten minutes.',
  no_ocr: 'The anchor letter is a scanned image and the free text reader (OCR) is not installed, so names cannot be shown. Open the document link to read it.',
  unreadable: 'The anchor letter could not be read after three tries. Open the document link to read it.',
}

function AnchorBlock({ i }) {
  const { data: a, error, retry } = useApi(`/api/ipos/${i.symbol}/anchor`)
  const [all, setAll] = useState(false)
  if (!i.anchor_url) return <p className="muted">Anchor investors are announced the day before bidding opens. Check back then.</p>
  if (error && !a) return <ErrorBox onRetry={retry} />
  if (!a) return <Skeleton h={200} />
  if (a.state !== 'read' && a.state !== 'incomplete') return <p className="muted">{ANCHOR_WAIT[a.state] || ANCHOR_WAIT.pending}</p>
  const total = a.investors.reduce((s, x) => s + (x.amount || 0), 0)
  const top = Math.max(...a.investors.map((x) => x.pct_of_anchor || 0), 1)
  const rows = all ? a.investors : a.investors.slice(0, 10)
  return (
    <>
      <div className="kpis">
        <div><b>{a.investors.length}</b><span>institutions</span></div>
        <div><b>{crore(total)}</b><span>invested</span></div>
        <div><b>₹{a.read.price}</b><span>per share</span></div>
      </div>
      {a.state === 'incomplete' && <p className="callout warn">Read incompletely: {a.read.message}. Treat this list as partial and check the letter.</p>}
      <div className="tscroll">
        <table className="tbl">
          <thead><tr><th>Investor</th><th className="num">Shares</th><th className="num"><Tip text="This investor's share of all the shares given to anchor investors.">Share</Tip></th><th className="num">Paid</th></tr></thead>
          <tbody>
            {rows.map((x, k) => (
              <tr key={k}>
                <td>{x.name || '(name not readable)'}</td>
                <td className="num">{x.shares.toLocaleString('en-IN')}</td>
                <td className="num"><span className="mini-bar"><i style={{ width: ((x.pct_of_anchor || 0) / top) * 100 + '%' }} /></span>{x.pct_of_anchor == null ? '—' : x.pct_of_anchor.toFixed(2) + '%'}</td>
                <td className="num">{crore(x.amount)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {a.investors.length > 10 && <button className="btn sm" onClick={() => setAll(!all)}>{all ? 'Show top 10' : `Show all ${a.investors.length}`}</button>}
      <p className="fine">{a.state === 'read' ? `Checked: the shares add up exactly to the ${a.read.total_shares.toLocaleString('en-IN')} the letter states. ` : ''}{a.note}</p>
    </>
  )
}

/* ---------- page ---------- */
const TABS = [
  { id: 'overview', label: 'Overview' },
  { id: 'financials', label: 'Financials' },
  { id: 'peers', label: 'Peers' },
  { id: 'risks', label: 'Risks' },
  { id: 'technicals', label: 'Technicals' },
  { id: 'news', label: 'News' },
  { id: 'chances', label: 'Your chances' },
  { id: 'health', label: 'Health check' },
  { id: 'anchors', label: 'Anchors' },
  { id: 'documents', label: 'Documents' },
]

function Card({ title, tip, action, children, className = '' }) {
  return (
    <section className={'card panel ' + className}>
      <div className="panel-h"><h2>{tip ? <Tip text={tip}>{title}</Tip> : title}</h2>{action}</div>
      {children}
    </section>
  )
}

export default function Detail({ route }) {
  const { symbol, tab } = route
  const { data: i, error, retry } = useApi(`/api/ipos/${symbol}`)
  const [accounts, setAccounts] = useState(1)
  useEffect(() => { if (i) document.title = `${i.company} IPO · IPO-AI` ; return () => { document.title = 'IPO-AI' } }, [i])

  const tabs = TABS
  const active = TABS.some((t) => t.id === tab) ? tab : 'overview'
  const setTab = (id) => go(hrefIpo(symbol, id).slice(1))
  useEffect(() => { document.querySelector('.tabbar button[aria-selected="true"]')?.scrollIntoView({ inline: 'center', block: 'nearest' }) }, [active, i])

  if (error && !i) {
    return <div className="wrap page-pad"><a className="back" href="#/"><Icon name="back" size={16} /> All IPOs</a><ErrorBox message={error.message.includes('404') ? `We don’t know an IPO called “${symbol}”.` : undefined} onRetry={retry} /></div>
  }
  if (!i) {
    return <div className="wrap page-pad"><Skeleton h={28} w={120} /><Skeleton h={64} w="60%" style={{ marginTop: 20 }} /><Skeleton h={280} style={{ marginTop: 24 }} /></div>
  }

  const t = timing(i)
  const live = i.status === 'open' || i.status === 'closed'
  const share = () => {
    const url = location.href
    if (navigator.share) navigator.share({ title: `${i.company} IPO`, url }).catch(() => {})
    else navigator.clipboard?.writeText(url).then(() => toast('Link copied'))
  }
  const src = i.evidence?.detail_snapshot_id || i.evidence?.source_snapshot_id

  return (
    <div className="wrap page-pad">
      <a className="back" href="#/"><Icon name="back" size={16} /> All IPOs</a>

      <header className="d-head">
        <Avatar name={i.company} size={64} />
        <div className="d-title">
          <StatusPill ipo={i} />
          <h1 className="h-serif">{i.company}</h1>
          <p className="muted">{i.symbol} · {i.issue_type || 'Mainboard IPO'}</p>
        </div>
        <div className="d-actions">
          <WatchButton symbol={i.symbol} className="boxed" />
          {i.close_date && i.status === 'open' && <button className="btn" onClick={() => { downloadCalendar(i); toast('Reminder file downloaded') }}><Icon name="calendar" size={16} /> Remind me</button>}
          <button className="btn" onClick={share}><Icon name="share" size={16} /> Share</button>
        </div>
      </header>

      <div className={'keybar' + (i.gmp ? ' has-gmp' : '')}>
        <div><span>Price band</span><b>{priceBand(i)}</b></div>
        <div><span>1 lot ({i.lot_size ? i.lot_size + ' shares' : '—'})</span><b>{inr(i.min_application_amount)}</b></div>
        <div><span>Max retail bid</span><b>{i.retail_max_lots ? `${i.retail_max_lots} lots` : '—'}</b></div>
        {i.gmp && <div className="kb-gmp"><span>Grey market <em>unofficial</em></span><b className={i.gmp.gmp_rs < 0 ? 'neg' : ''}>{i.gmp.pct_of_cap != null ? <>{i.gmp.pct_of_cap > 0 ? '+' : i.gmp.pct_of_cap < 0 ? '−' : ''}{Math.abs(i.gmp.pct_of_cap)}%<small>{i.gmp.gmp_rs > 0 ? '+' : i.gmp.gmp_rs < 0 ? '−' : ''}{inr(Math.abs(i.gmp.gmp_rs))}</small></> : <>{i.gmp.gmp_rs > 0 ? '+' : i.gmp.gmp_rs < 0 ? '−' : ''}{inr(Math.abs(i.gmp.gmp_rs))}</>}</b></div>}
        <div className={t.urgent ? 'urgent' : ''}><span>{{ upcoming: 'Opens', open: 'Closes', closed: 'Lists', listed: 'Listed' }[i.status]}</span><b>{t.text.replace(/^(Opens|Closes|Lists|Listed)\s*/i, '') || t.text}</b></div>
      </div>

      <div className="tabbar" role="tablist">
        {tabs.map((x) => (
          <button key={x.id} role="tab" aria-selected={active === x.id} className={active === x.id ? 'on' : ''} onClick={() => setTab(x.id)}>{x.label}</button>
        ))}
      </div>

      <div className="d-grid">
        <div className="d-main">
          {active === 'overview' && (
            <>
              <Card title="Report card: what looks right and what looks wrong"><ReportBlock symbol={i.symbol} /></Card>
              <Card title="Your IPO timeline" tip={GLOSSARY.timetable}>
                <Timeline i={i} />
                {i.timetable?.note && <p className="fine">{i.timetable.note}</p>}
              </Card>
              {live && (
                <Card title="How bidding is going" tip={GLOSSARY.subscription} action={i.status === 'open' && <span className="chip live-chip"><i className="live-dot" /> Live</span>}>
                  <SubscriptionBlock symbol={i.symbol} status={i.status} final={i.bidding === 'final'} />
                </Card>
              )}
              {i.status === 'listed' && <Card title="Subscription at close"><SubscriptionBlock symbol={i.symbol} status="listed" /></Card>}
              <GmpCard symbol={i.symbol} />
              <Card title="The deal in plain terms">
                <dl className="terms">
                  <div><dt><Tip text={GLOSSARY.priceBand}>Price band</Tip></dt><dd>{priceBand(i)}</dd></div>
                  <div><dt><Tip text={GLOSSARY.lot}>Lot size</Tip></dt><dd>{i.lot_size ? `${i.lot_size} shares` : '—'}</dd></div>
                  <div><dt><Tip text={GLOSSARY.retail}>Most a retail investor can bid</Tip></dt><dd>{i.retail_max_lots ? `${i.retail_max_lots} lots (${inr(i.retail_max_amount)})` : '—'}</dd></div>
                  <div><dt>Bidding opens</dt><dd>{day(i.open_date)}</dd></div>
                  <div><dt>Bidding closes</dt><dd>{day(i.close_date)}</dd></div>
                  <div><dt><Tip text={GLOSSARY.upi}>UPI approval cut-off</Tip></dt><dd>{upi(i.upi_cutoff)}</dd></div>
                  <div><dt><Tip text={GLOSSARY.registrar}>Registrar</Tip></dt><dd>{i.registrar || '—'}</dd></div>
                  <div><dt><Tip text={GLOSSARY.leadManagers}>Lead managers</Tip></dt><dd>{i.lead_managers || '—'}</dd></div>
                </dl>
                {i.issue_size_text && <details className="how"><summary>Issue size, as NSE words it</summary><p>{i.issue_size_text}</p></details>}
              </Card>
              <Card title="What you are paying for" action={<a className="link" href={hrefIpo(i.symbol, 'financials')}>Full financials</a>}>
                <ValuationBlock symbol={i.symbol} />
              </Card>
            </>
          )}

          {active === 'financials' && (
            <>
              <Card title="What you are paying for" tip={GLOSSARY.marketCap}><ValuationBlock symbol={i.symbol} /></Card>
              <Card title="Company financials"><FinancialsBlock symbol={i.symbol} onHealth={() => setTab('health')} /></Card>
            </>
          )}

          {active === 'peers' && <Card title="How it compares with its peers"><PeersBlock symbol={i.symbol} /></Card>}

          {active === 'risks' && <><Card title="Risk summary"><RiskSummary symbol={i.symbol} /></Card><Card title="Risk factors in the prospectus"><RisksBlock symbol={i.symbol} /></Card></>}

          {active === 'technicals' && (
            <>
              <Card title="Demand during bidding" tip={GLOSSARY.subscription}><TechnicalsBlock symbol={i.symbol} status={i.status} final={i.bidding === 'final'} section="trend" /></Card>
              <Card title="Compared with past IPOs"><TechnicalsBlock symbol={i.symbol} status={i.status} section="history" /></Card>
              <Card title="Market mood"><TechnicalsBlock symbol={i.symbol} status={i.status} section="market" /></Card>
              <Card title="Price and lock-ins"><PriceBlock symbol={i.symbol} /></Card>
            </>
          )}

          {active === 'news' && <Card title="News about the company"><NewsBlock symbol={i.symbol} /></Card>}

          {active === 'chances' && (
            (i.status === 'open' || i.status === 'closed')
              ? <Card title="Your chance of getting shares" tip={GLOSSARY.odds} action={<span className="chip">Estimate</span>}>
                  <OddsBlock symbol={i.symbol} accounts={accounts} setAccounts={setAccounts} />
                </Card>
              : <Card title="Your chance of getting shares"><Empty title={i.status === 'upcoming' ? 'Opens when bidding starts' : 'Bidding is over'} body={i.status === 'upcoming' ? 'Allotment chances need live bidding numbers. We’ll show them here the moment bidding opens.' : 'This IPO has listed, so allotment chances no longer apply.'} action={i.status === 'upcoming' ? <button className="btn primary" onClick={() => { if (toggleWatch(i.symbol) === 'added') toast('We’ll keep it on your watchlist') }}>Add to watchlist</button> : null} /></Card>
          )}

          {active === 'health' && (
            <Card title="Prospectus health check" tip={GLOSSARY.checklist}><HealthBlock symbol={i.symbol} /></Card>
          )}

          {active === 'anchors' && (
            <Card title="Anchor investors" tip={GLOSSARY.anchor}><AnchorBlock i={i} /></Card>
          )}

          {active === 'documents' && (
            <Card title="Official documents">
              <ul className="docs">
                {i.rhp_url
                  ? <li><a href={i.rhp_url} target="_blank" rel="noreferrer"><Icon name="file" /> <span><b>Offer document (RHP)</b><small>The company’s official prospectus, zip file <Tip text={GLOSSARY.rhp} plain>?</Tip></small></span><Icon name="external" size={16} /></a></li>
                  : <li className="muted">The offer document link is not published yet.</li>}
                {i.anchor_url && <li><a href={i.anchor_url} target="_blank" rel="noreferrer"><Icon name="file" /> <span><b>Anchor investor allocation report</b><small>Who bought before bidding opened, zip file</small></span><Icon name="external" size={16} /></a></li>}
              </ul>
              <p className="fine">Source: NSE{src ? `, fetched ${new Date(src.fetched_at).toLocaleString('en-IN')} (record #${src.id}, fingerprint ${src.sha256.slice(0, 8)})` : ''}.</p>
            </Card>
          )}
        </div>

        <aside className="d-side">
          {(i.status === 'open' || i.status === 'closed') && active !== 'chances' && (
            <Card title="Your chance (Retail)" action={<a className="link" href={hrefIpo(i.symbol, 'chances')}>All categories</a>}>
              <OddsBlock symbol={i.symbol} accounts={1} setAccounts={() => {}} summary />
            </Card>
          )}
          {active !== 'health' && (
            <Card title="Health check" action={<a className="link" href={hrefIpo(i.symbol, 'health')}>Open</a>}>
              <HealthBlock symbol={i.symbol} summary />
              <SignalBlock symbol={i.symbol} />
            </Card>
          )}
        </aside>
      </div>
      <p className="legal">Information only, not investment advice. {i.symbol} figures come from NSE and the offer document; check them before you decide.</p>
    </div>
  )
}
