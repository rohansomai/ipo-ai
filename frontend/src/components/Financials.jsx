import { ErrorBox, Skeleton, Tip } from './ui.jsx'
import { SplitBar } from './Report.jsx'
import { useApi } from '../lib/api.js'
import AnalysisWait from './AnalysisWait.jsx'
import { GLOSSARY } from '../glossary.js'
import { istTime } from '../lib/util.js'

const cr = (n) => (n == null ? '—' : n.toLocaleString('en-IN', { maximumFractionDigits: Math.abs(n) >= 100 ? 0 : 1 }))
const sgn = (g) => (g == null ? '' : `${g > 0 ? '+' : ''}${g}%`)
const x1 = (n) => (n == null ? '—' : `${n.toLocaleString('en-IN', { maximumFractionDigits: 1 })}x`)
const periodLabel = (p) => (/^\d+M /.test(p) ? p.replace(/^(\d+)M /, '$1 months to ') : p)
const isYear = (p) => /^FY\d+/.test(p)

/* ---------- company KPI table and management's reasons (Phase 7d) ---------- */
const ITEM = { total_income: 'Total income', revenue: 'Revenue from operations', other_income: 'Other income', materials: 'Cost of materials', employee: 'Employee cost',
  finance: 'Finance costs', other_expenses: 'Other expenses', total_expenses: 'Total expenses', pbt: 'Profit before tax', profit: 'Profit for the period', depreciation: 'Depreciation' }

/* ---------- revenue split, gross profit and per-share series: each shown only where the prospectus prints it and the numbers check out ---------- */
function FinMore({ f }) {
  const splits = f.revenue_splits || [], gp = f.gross_profit, ps = f.extra?.per_share
  const psRead = ps?.status === 'read'
  if (!splits.length && !gp && !psRead) return null
  const per = (rows) => rows[0] ? Object.keys(rows[0].values) : []
  return (
    <section className="card">
      <h3>Where the money comes from, and per share</h3>
      {splits.map((sp, i) => (
        <div key={i} className="tscroll">
          <table className="tbl fin">
            <thead><tr><th>{sp.heading ? sp.heading.replace(/^[^A-Za-z]+/, '').slice(0, 70) : 'Revenue split'} <span className="muted">p.{sp.page}</span></th>{sp.periods.map((p) => <th key={p} className="num">{periodLabel(p)}</th>)}</tr></thead>
            <tbody>
              {sp.rows.map((r) => <tr key={r.label}><td>{r.label}</td>{sp.periods.map((p) => <td key={p} className="num">{cr(r.values[p])} <span className="muted">({r.share[p] ?? '—'}%)</span></td>)}</tr>)}
              <tr><td><b>Revenue from operations</b></td>{sp.periods.map((p) => <td key={p} className="num"><b>{cr(sp.total[p])}</b></td>)}</tr>
            </tbody>
          </table>
        </div>
      ))}
      {splits.length > 0 && <p className="fine">₹ crore, rows as the prospectus labels them. A table is shown only when its rows add up to its total and the total equals the revenue in the restated statements.</p>}
      {gp && (
        <div className="tscroll">
          <table className="tbl fin">
            <thead><tr><th>Gross profit, as the company prints it <span className="muted">p.{Object.values(gp.values)[0]?.page}</span></th>{Object.keys(gp.values).map((p) => <th key={p} className="num">{periodLabel(p)}</th>)}</tr></thead>
            <tbody>
              <tr><td>Gross profit (₹ crore)</td>{Object.values(gp.values).map((v, i) => <td key={i} className="num">{cr(v.value)}</td>)}</tr>
              <tr><td>Share of revenue</td>{Object.keys(gp.values).map((p) => <td key={p} className="num">{gp.margin[p] != null ? `${gp.margin[p]}%` : '—'}</td>)}</tr>
            </tbody>
          </table>
          <p className="fine">{Object.values(gp.values)[0]?.definition ? `The company's definition: “${Object.values(gp.values)[0].definition}” ` : ''}{gp.note}</p>
        </div>
      )}
      {psRead && (
        <div className="tscroll">
          <table className="tbl fin">
            <thead><tr><th>Per share, as printed <span className="muted">p.{ps.eps[0].page}</span></th>{ps.eps.map((e) => <th key={e.year} className="num">{e.year}</th>)}</tr></thead>
            <tbody>
              <tr><td>Basic earnings per share (₹)</td>{ps.eps.map((e) => <td key={e.year} className="num">{e.basic}</td>)}</tr>
              <tr><td>Diluted earnings per share (₹)</td>{ps.eps.map((e) => <td key={e.year} className="num">{e.diluted}</td>)}</tr>
              {ps.nav?.length > 0 && <tr><td>Net asset value per share (₹) <span className="muted">p.{ps.nav[0].page}</span></td>{ps.eps.map((e) => <td key={e.year} className="num">{ps.nav.find((n) => n.year === e.year)?.value ?? '—'}</td>)}</tr>}
            </tbody>
          </table>
          <p className="fine">{ps.note} Share counts are restated for bonus issues and splits, so the years can be compared with each other.</p>
        </div>
      )}
    </section>
  )
}

function FinExtras({ x }) {
  if (!x || !Object.keys(x).length) return null
  const k = x.kpi, r = x.reasons
  return (
    <section className="card">
      <h3>The company's own numbers, and its reasons</h3>
      {k?.status === 'read' ? (
        <>
          <div className="tscroll"><table className="tbl">
            <thead><tr><th>Key performance indicator</th><th>Unit</th>{k.periods_printed?.length === k.rows[0]?.values.length ? k.periods_printed.map((p) => <th key={p} className="num">{p}</th>) : <th className="num" colSpan={5}>Latest period first, as printed</th>}</tr></thead>
            <tbody>{k.rows.map((row) => (
              <tr key={row.n}><td>{row.label}</td><td>{row.unit || ''}</td>{row.values.map((v, i) => <td key={i} className="num">{v == null ? 'NA' : v}</td>)}</tr>
            ))}</tbody>
          </table></div>
          <p className="fine">The company's table on page {k.page}; these are the company's own measures and some are not defined by accounting standards. Periods, in order: {k.periods_printed?.length ? k.periods_printed.join('; ') : 'see the page'}.</p>
        </>
      ) : <p className="muted">{k?.why || 'The KPI table was not read.'}</p>}
      <h4 className="rk-sub">What the company says changed, and why</h4>
      {r?.status === 'read' ? (
        <ul className="plain">{r.rows.map((row, i) => (
          <li key={i}><b>{ITEM[row.item] || row.item}</b> {row.change}{row.pct != null ? ` ${row.pct}%` : ''} <small>(page {row.page})</small>
            <div className="fine">{row.reason ? `“${row.reason}”` : 'The sentence gives no reason; the quote is: “' + row.quote + '”'}</div></li>
        ))}</ul>
      ) : <p className="muted">{r?.why || 'Not read.'}</p>}
      <p className="fine">Quoted from the Management's Discussion section, pages {r?.pages ? r.pages.join(' to ') : ''}. The company's explanation, not a check of it; some sentences carry no reason.</p>
    </section>
  )
}

/* ---------- revenue and profit by year ---------- */
function YearBars({ s }) {
  const rev = s.groups.flatMap((g) => g.rows).find((r) => r.key === 'revenue')
  const pat = s.groups.flatMap((g) => g.rows).find((r) => r.key === 'pat')
  const years = s.years.filter((y) => rev?.values[y] != null)
  if (years.length < 2 || !rev) return null
  const narrow = window.innerWidth < 600
  const W = narrow ? 340 : 560, H = 210, top = 22, bottom = 30
  const all = years.flatMap((y) => [rev.values[y], pat?.values[y] ?? 0])
  const max = Math.max(...all, 1), min = Math.min(...all, 0)
  const y = (v) => top + ((max - v) / (max - min)) * (H - top - bottom)
  const slot = (W - 20) / years.length, bw = Math.min(46, slot / 3)
  return (
    <figure className="fchart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Revenue and profit for ${years.join(', ')}`}>
        <line x1="10" x2={W - 10} y1={y(0)} y2={y(0)} stroke="var(--line-2)" />
        {years.map((yr, i) => {
          const cx = 10 + slot * i + slot / 2
          return (
            <g key={yr}>
              {[[rev.values[yr], 'var(--brand)', -bw - 2], [pat?.values[yr], 'var(--upcoming)', 2]].map(([v, col, dx], k) => v == null ? null : (
                <g key={k}>
                  <rect x={cx + dx} y={Math.min(y(v), y(0))} width={bw} height={Math.max(Math.abs(y(v) - y(0)), 1.5)} rx="3" fill={col} />
                  <text x={cx + dx + bw / 2} y={(v >= 0 ? y(v) : y(0)) - 5} textAnchor="middle" fontSize="11" fontWeight="600" fill="var(--ink)">{cr(v)}</text>
                </g>
              ))}
              <text x={cx} y={H - 9} textAnchor="middle" fontSize="12" fill="var(--muted)">{yr}</text>
            </g>
          )
        })}
      </svg>
      <figcaption><i style={{ background: 'var(--brand)' }} /> Revenue <i style={{ background: 'var(--upcoming)' }} /> Profit after tax <span>₹ crore</span></figcaption>
    </figure>
  )
}

/* ---------- what the price band values the company at ---------- */
function Valuation({ v, industry, demand }) {
  if (!v.available) return <p className="callout warn">{v.reason}</p>
  const chk = v.check || {}
  const tiles = [
    ['P/E', 'prospectus basis', v.pe != null ? x1(v.pe) : v.eps != null && v.eps <= 0 ? 'Loss-making' : 'Not readable', `${GLOSSARY.pe} This one is the share price divided by the earnings per share the prospectus prints, so it can be compared with the peer P/Es in the prospectus.`],
    ['P/E', 'with new shares', v.pe_post != null ? x1(v.pe_post) : v.eps_post != null && v.eps_post <= 0 ? 'Loss-making' : 'Not readable', 'Market value after the new shares are issued, divided by last year’s profit. Higher than the prospectus-basis P/E when the company issues many new shares. Do not compare it directly with the peers’ P/E.'],
    ['P/B', 'price to book', x1(v.pb), GLOSSARY.pb],
    v.ps == null ? ['Market value', 'top of band', `₹${cr(v.market_cap_cr)} cr`, GLOSSARY.marketCap] : ['P/S', 'price to sales', x1(v.ps), GLOSSARY.ps],
  ]
  const checkText = chk.status === 'ok'
    ? `Matches ₹${chk.printed_diluted} printed on page ${chk.page}`
    : chk.status === 'differs' ? `Differs ${Math.abs(chk.gap_pct)}% from ₹${chk.printed_diluted} on page ${chk.page}`
      : chk.printed_diluted != null ? `₹${chk.printed_diluted} printed on page ${chk.page}, not compared` : 'Not cross-checked'
  return (
    <>
      <div className="kpis four val">
        {tiles.map(([k, sub, val, tip]) => <div key={k + sub}><b>{val}</b><span><Tip text={tip}>{k}</Tip><small>{sub}</small></span></div>)}
      </div>
      <dl className="terms compact">
        {v.ps != null && <div><dt>Market value at top of band</dt><dd>₹{cr(v.market_cap_cr)} cr</dd></div>}
        <div><dt>Earnings per share ({v.year}, before IPO)</dt><dd>{v.eps == null ? '—' : `₹${v.eps}`}</dd></div>
        <div><dt>Check against the prospectus</dt><dd className={chk.status === 'differs' ? 'down' : chk.status === 'ok' ? 'up' : ''}>{checkText}</dd></div>
        <div><dt>Book value per share (after IPO)</dt><dd>{v.book_value_ps == null ? '—' : `₹${v.book_value_ps}`}</dd></div>
        <div><dt>Shares after the IPO</dt><dd>{v.shares_after.toLocaleString('en-IN')}</dd></div>
        <div><dt>New shares being issued</dt><dd>{v.shares_new.toLocaleString('en-IN')}</dd></div>
      </dl>
      {industry && <p className="industry"><span>Industry</span> <b>{industry}</b> <small>our label, set from the prospectus</small></p>}
      <SplitBar split={v.split} />
      <PeerBar peers={v.peers} pe={v.pe} />
      <PeerTable t={v.peer_table} />
      <IndustryDemand d={demand} />
      <FinePrint v={v} />
      <p className="fine">{v.note}{v.page ? ` Share counts: page ${v.page} of the offer document.` : ''}</p>
    </>
  )
}

function IndustryDemand({ d }) {
  if (!d || d.status === 'none' || !d.issues?.length) return null
  const s = d.summary
  const pct = (x) => (x == null ? '—' : `${x > 0 ? '+' : ''}${x}%`)
  return (
    <div>
      <p className="muted"><b>How the last {d.industry.toLowerCase()} IPOs were received.</b> {d.status === 'ok'
        ? <>{s.n} recent issues: opened {pct(s.avg_listing_gain_pct)} from the issue price on average ({s.positive} of {s.with_listing} opened higher), subscribed {s.avg_total_x}x on average.</>
        : <>Only {s.n} recent issue{s.n === 1 ? '' : 's'} in this industry so far, too few to call a pattern.</>}</p>
      <div className="tscroll">
        <table className="tbl fin">
          <thead><tr><th>Issue</th><th className="num">Subscribed</th><th className="num">Retail</th><th className="num">Institutions</th><th className="num">Opened</th><th className="num">After 1 month</th></tr></thead>
          <tbody>{d.issues.map((i) => (
            <tr key={i.symbol}><td>{i.company} <span className="muted">{i.listed}</span></td><td className="num">{i.total_x == null ? '—' : `${i.total_x}x`}</td>
              <td className="num">{i.retail_x == null ? '—' : `${i.retail_x}x`}</td><td className="num">{i.qib_x == null ? '—' : `${i.qib_x}x`}</td>
              <td className="num">{pct(i.listing_gain_pct)}</td><td className="num">{pct(i.gain_21d_pct)}</td></tr>
          ))}</tbody>
        </table>
      </div>
      <p className="fine">Industry labels for past issues come from a hand-kept list of the last {d.tagged_total} listings, set from company names, so some are rough. "Opened" is the first-day opening price against the issue price. Past reception does not predict this issue.</p>
    </div>
  )
}

const pct1 = (x) => (x == null ? '—' : `${x > 0 ? '+' : ''}${x}%`)

function PeerTable({ t }) {
  if (!t || t.status !== 'ok') return null
  const n = (x, d = 1) => (x == null ? '—' : x.toLocaleString('en-IN', { maximumFractionDigits: d }))
  const rk = (k, label) => t.rank[k] && <span key={k}>{label} {t.rank[k].rank} of {t.rank[k].of}</span>
  const ranks = [rk('revenue_cr', 'size'), rk('ronw', 'return on net worth'), rk('pe', 'P/E')].filter(Boolean)
  return (
    <div className="peer-table">
      <div className="tscroll">
        <table className="tbl fin">
          <thead><tr><th>Listed peers in the prospectus</th><th className="num">Revenue ₹ cr</th><th className="num">P/E</th><th className="num">P/B</th>
            <th className="num">RoNW %</th><th className="num">EPS ₹</th><th className="num">Price ₹</th>{t.live_count > 0 && <><th className="num">Live price ₹</th><th className="num">Live P/E</th><th className="num">1 month</th><th className="num">3 months</th><th className="num">Volume vs usual</th></>}</tr></thead>
          <tbody>
            <tr className="me"><td><b>This IPO</b><small className="muted">at top of band</small></td><td className="num">{n(t.issue.revenue_cr, 0)}</td>
              <td className="num">{n(t.issue.pe)}</td><td className="num">{n(t.issue.pb)}</td><td className="num">{n(t.issue.ronw)}</td><td className="num">{n(t.issue.eps, 2)}</td><td className="num">—</td>{t.live_count > 0 && <><td className="num">—</td><td className="num">{n(t.issue.pe)}</td><td className="num">—</td><td className="num">—</td><td className="num">—</td></>}</tr>
            {t.peers.map((r) => (
              <tr key={r.name}><td>{r.name}{r.basis && <small className="muted">{r.basis}</small>}</td><td className="num">{n(r.revenue_cr, 0)}</td><td className="num">{n(r.pe)}</td>
                <td className="num">{n(r.pb)}</td><td className="num">{n(r.ronw)}</td><td className="num">{n(r.eps, 2)}</td><td className="num">{n(r.price, 2)}</td>{t.live_count > 0 && <><td className="num">{r.live_price == null ? '—' : <>{n(r.live_price, 2)} <span className={r.day_pct >= 0 ? 'up' : 'down'}>{r.day_pct == null ? '' : `${r.day_pct > 0 ? '+' : ''}${r.day_pct}%`}</span></>}</td><td className="num">{n(r.live_pe)}</td><td className="num">{pct1(r.ret_1m)}</td><td className="num">{pct1(r.ret_3m)}</td><td className="num">{r.vol_ratio == null ? '—' : `${r.vol_ratio}x`}</td></>}</tr>
            ))}
            <tr className="med"><td>Peer median</td><td className="num">{n(t.median.revenue_cr, 0)}</td><td className="num">{n(t.median.pe)}</td><td className="num">{n(t.median.pb)}</td>
              <td className="num">{n(t.median.ronw)}</td><td className="num">—</td><td className="num">—</td>{t.live_count > 0 && <><td className="num">—</td><td className="num">{n(t.median.live_pe)}</td><td className="num">{pct1(t.median.ret_1m)}</td><td className="num">{pct1(t.median.ret_3m)}</td><td className="num">{t.median.vol_ratio == null ? '—' : `${t.median.vol_ratio}x`}</td></>}</tr>
          </tbody>
        </table>
      </div>
      {ranks.length > 0 && <p className="ranks">{ranks.map((r, i) => <span key={i} className="chip">{r}</span>)}<small>among this IPO and its peers (1 = highest)</small></p>}
      <p className="fine">The company named {t.named} peer{t.named === 1 ? '' : 's'}{t.shown < t.named ? `; the ${t.shown} closest in size are shown` : ''}. Figures are as printed in the prospectus
        {t.price_date ? `, prices on ${t.price_date}` : ''} (page {t.page}).{t.live_count > 0 && ` Live price and P/E (live price over the printed EPS) are delayed quotes from Yahoo Finance (1 and 3 months are the price change; volume is the last 10 days against the 50 before; delivery percentage is not in this feed) for ${t.live_count} of ${t.shown} peers, as of ${new Date(t.live_at).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' })}; a peer with no quote shows a dash.`} The company picks its peers, so read this as a reference.</p>
    </div>
  )
}

function PeerBar({ peers, pe }) {
  if (!peers) return null
  if (peers.status !== 'ok') return <p className="muted">{peers.note}{peers.page ? ` (page ${peers.page})` : ''}</p>
  const kind = peers.mid_kind === 'composite' ? 'composite' : peers.mid_kind || 'average'
  const pts = [peers.low, peers.high, pe].filter((x) => x != null)
  const lo = Math.max(0, Math.min(...pts) * 0.8), hi = Math.max(...pts) * 1.12
  const pos = (x) => Math.min(100, Math.max(0, ((x - lo) / (hi - lo || 1)) * 100))
  const verdict = pe != null && peers.position
  return (
    <div className="peerbar">
      <div className="pb-h">
        <b>P/E against the peers the prospectus names</b>
        {verdict && <span className={'chip ' + (peers.premium_pct == null ? 'mute' : peers.premium_pct > 0 ? 'warn' : 'good')}>{peers.position}{peers.premium_pct != null && ` · ${Math.abs(peers.premium_pct)}% ${peers.premium_pct >= 0 ? 'above' : 'below'} ${kind}`}</span>}
      </div>
      <div className="pb-track" role="img" aria-label={`Peers trade at P/E ${peers.low} to ${peers.high}${pe != null ? `, this IPO ${pe}` : ''}`}>
        <span className="pb-range" style={{ left: pos(peers.low) + '%', width: pos(peers.high) - pos(peers.low) + '%' }} />
        {peers.mid != null && <span className="pb-mid" style={{ left: pos(peers.mid) + '%' }} />}
        {pe != null && <span className="pb-me" style={{ left: pos(pe) + '%' }}><em>This IPO {x1(pe)}</em></span>}
      </div>
      <div className="pb-axis"><span>Peers low {x1(peers.low)}</span>{peers.mid != null && <span>{kind} {x1(peers.mid)}</span>}<span>Peers high {x1(peers.high)}</span></div>
      <p className="fine">The company chooses its peers, so treat this as a reference, not a sector verdict (page {peers.page}).</p>
    </div>
  )
}

/* ---------- the fine print that decides whether the headline numbers are real ---------- */
function FinePrint({ v }) {
  const rup = (n) => `₹${n.toLocaleString('en-IN', { maximumFractionDigits: 2 })} crore`
  const rows = []
  const w = v.waca
  if (w?.status === 'ok' && w.rows.length) {
    rows.push({ tone: 'mute', title: 'What earlier buyers paid', page: w.page,
      body: w.rows.map((r) => `${r.label}: ${r.value == null ? 'none' : `₹${r.value}`}${r.times_at_cap != null ? ` (top of band is ${r.times_at_cap}x that)` : ''}`).join(' · ') })
  }
  const pl = v.pledge
  if (pl?.status === 'none') rows.push({ tone: 'good', title: 'Promoter pledge', body: 'None of the promoters’ shares are pledged.', page: pl.page })
  else if (pl?.status === 'present') rows.push({ tone: 'bad', title: 'Promoter pledge', body: `Some promoter shares are pledged as security for loans. ${pl.quote || ''}`, page: pl.page })
  else if (pl?.status === 'qualified') rows.push({ tone: 'warn', title: 'Promoter pledge', body: 'None pledged, with an exception. Read the page.', page: pl.page })
  else rows.push({ tone: 'mute', title: 'Promoter pledge', body: 'Not read from this prospectus. Check the capital structure section.' })
  const c = v.contingent
  if (c?.status === 'ok') {
    const big = c.pct_net_worth > 25
    rows.push({ tone: big ? 'warn' : 'mute', title: 'Claims not on the balance sheet', page: c.page,
      body: `${rup(c.total_cr)}${c.pct_net_worth != null ? `, ${c.pct_net_worth}% of last year’s net worth` : ''}${!c.total_printed ? ' (our sum; the prospectus prints no total)' : ''}. ${c.items.slice(0, 4).map((i) => `${i.label.toLowerCase()} ${rup(i.cr)}`).join('; ')}.` })
  } else if (c?.status === 'none') rows.push({ tone: 'good', title: 'Claims not on the balance sheet', body: 'None for the latest period.', page: c.page })
  else rows.push({ tone: 'mute', title: 'Claims not on the balance sheet', body: 'Not read from this prospectus. Check the financial section.' })
  const e = v.esop
  if (e?.status === 'ok') rows.push({ tone: e.pct_of_shares > 5 ? 'warn' : 'mute', title: 'Employee stock options', page: e.page,
    body: `${e.options.toLocaleString('en-IN')} ${e.kind === 'arising' ? 'shares would arise from options granted' : 'options outstanding'}${e.pct_of_shares != null ? `, ${e.pct_of_shares}% of shares before the IPO` : ''}. If exercised, they share the profit with you.` })
  else if (e?.status === 'none') rows.push({ tone: 'good', title: 'Employee stock options', body: 'The company says it has no option scheme.', page: e.page })
  else if (e?.status === 'multiple') rows.push({ tone: 'mute', title: 'Employee stock options', body: 'Several schemes, so no single total. Read the page.', page: e.page })
  else rows.push({ tone: 'mute', title: 'Employee stock options', body: 'Not read from this prospectus.' })
  const cap = v.capacity
  if (cap?.status === 'read') rows.push({ tone: 'mute', title: 'Capacity use', page: cap.page, body: cap.rows.map((r) => `${r.label}: ${r.values.map((x) => `${x}%`).join(', ')}`).join(' · ') + ' (latest period first)' })
  return (
    <section className="fineprint">
      <h3>Read before you apply</h3>
      <ul className="fp">
        {rows.map((r) => (
          <li key={r.title} className={r.tone}>
            <i aria-hidden="true" />
            <div><b>{r.title}</b><span>{r.body}</span></div>
            {r.page && <em>p.{r.page}</em>}
          </li>
        ))}
      </ul>
    </section>
  )
}

/* ---------- lender asset quality, as the prospectus prints it ---------- */
function LenderKpis({ k }) {
  const rows = Object.values(k || {})
  if (!rows.length) return null
  const cols = rows.find((r) => r.periods)?.periods
  const fmt = (r, v) => (r.unit === '%' ? `${v}%` : v.toLocaleString('en-IN'))
  return (
    <div className="tscroll">
      <table className="tbl fin">
        <thead><tr><th>Lender measures (as printed)</th>{cols ? cols.map((c) => <th key={c} className="num">{c}</th>) : <th className="num">Values, latest first</th>}</tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.label}>
              <td>{r.label}{r.unit !== '%' && ` (${r.unit})`} <span className="muted">p.{r.page}</span></td>
              {cols && r.periods ? r.values.map((v, i) => <td key={i} className="num">{fmt(r, v)}</td>) : <td className="num">{r.values.map((v) => fmt(r, v)).join(' · ')}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

const TONE = { Good: 'good', Watch: 'warn', Concern: 'bad', Critical: 'bad' }

function LenderChecks({ items }) {
  if (!items?.length) return null
  return (
    <div className="tscroll">
      <table className="tbl fin">
        <thead><tr><th>Check (lenders are judged on these, not on margins)</th><th>Result</th><th className="num">This lender</th><th>Our rule of thumb</th></tr></thead>
        <tbody>
          {items.map((i) => (
            <tr key={i.name}>
              <td>{i.name}{i.source && <span className="muted"> · {i.source}</span>}</td>
              <td><span className={'dot-s ' + (TONE[i.status] || 'none')} /> {i.status}</td>
              <td className="num">{i.value || <span className="muted">{i.note || '—'}</span>}</td>
              <td className="muted">{i.rule || '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/* ---------- the statement table ---------- */
function Statements({ s }) {
  const cols = s.periods
  return (
    <div className="tscroll">
      <table className="tbl fin">
        <thead>
          <tr><th>₹ crore</th>{cols.map((p) => <th key={p} className={'num' + (isYear(p) ? '' : ' part')}>{periodLabel(p)}</th>)}</tr>
        </thead>
        {s.groups.map((g) => (
          <tbody key={g.title}>
            <tr className="grp"><td colSpan={cols.length + 1}>{g.title}</td></tr>
            {g.rows.map((r) => (
              <tr key={r.key}>
                <td>{r.label}</td>
                {cols.map((p) => (
                  <td key={p} className={'num' + (isYear(p) ? '' : ' part') + (r.values[p] < 0 ? ' neg' : '')}>
                    {r.values[p] == null ? '—' : cr(r.values[p])}
                    {r.growth?.[p] != null && <small className={r.growth[p] >= 0 ? 'up' : 'down'}>{sgn(r.growth[p])}</small>}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        ))}
      </table>
    </div>
  )
}

function MarginLines({ perf, years }) {
  const defs = [['ebitda_margin', 'EBITDA', 'var(--brand)'], ['pat_margin', 'Net profit', 'var(--upcoming)']]
  const rows = defs.map(([k, l, c]) => [perf.rows.find((r) => r.key === k), l, c]).filter(([r]) => r)
  const ys = years.filter((y) => rows.some(([r]) => r.values[y] != null))
  if (ys.length < 2 || !rows.length) return null
  const W = 560, H = 170, top = 18, bottom = 28, pad = 40
  const all = rows.flatMap(([r]) => ys.map((y) => r.values[y]).filter((v) => v != null))
  const max = Math.max(...all, 0), min = Math.min(...all, 0)
  const span = max - min || 1
  const Y = (v) => top + ((max - v) / span) * (H - top - bottom)
  const X = (i) => pad + (i * (W - pad * 2)) / (ys.length - 1)
  return (
    <figure className="fchart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Margins for ${ys.join(', ')}`}>
        <line x1={pad - 10} x2={W - pad + 10} y1={Y(0)} y2={Y(0)} stroke="var(--line-2)" />
        {rows.map(([r, l, c]) => {
          const pts = ys.map((y, i) => (r.values[y] == null ? null : [X(i), Y(r.values[y]), r.values[y]])).filter(Boolean)
          return (
            <g key={l}>
              <polyline fill="none" stroke={c} strokeWidth="2.5" points={pts.map((q) => q[0] + ',' + q[1]).join(' ')} />
              {pts.map((q, i) => (
                <g key={i}>
                  <circle cx={q[0]} cy={q[1]} r="3.5" fill={c} />
                  <text x={q[0]} y={q[1] - 8} textAnchor="middle" fontSize="11" fontWeight="600" fill="var(--ink)">{q[2]}%</text>
                </g>
              ))}
            </g>
          )
        })}
        {ys.map((y, i) => <text key={y} x={X(i)} y={H - 8} textAnchor="middle" fontSize="12" fill="var(--muted)">{y}</text>)}
      </svg>
      <figcaption>{rows.map(([, l, c]) => <span key={l} className="lg"><i style={{ background: c }} />{l} margin </span>)}<span>% of sales</span></figcaption>
    </figure>
  )
}

function Performance({ perf, periods, years }) {
  if (!perf) return null
  const { rows, summary, flags, stub } = perf
  const hasEbitda = rows.some((r) => r.key === 'ebitda_margin')
  return (
    <section className="perf">
      <h3>How the business performed</h3>
      {summary && <p className="lead-in"><b>{summary}</b></p>}
      <MarginLines perf={perf} years={years} />
      <div className="tscroll">
        <table className="tbl fin">
          <thead><tr><th>Margins, costs and earnings quality</th>{periods.map((p) => <th key={p} className={'num' + (isYear(p) ? '' : ' part')}>{periodLabel(p)}</th>)}</tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.key}>
                <td><Tip text={r.hint}>{r.label}</Tip></td>
                {periods.map((p) => <td key={p} className={'num' + (isYear(p) ? '' : ' part')}>{r.values[p] == null ? '—' : r.values[p]}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {stub && (stub.revenue != null || stub.pat != null) && (
        <p className="muted">{periodLabel(stub.later)} against {periodLabel(stub.earlier)}: sales {sgn(stub.revenue) || '—'}, {stub.ebitda != null ? `EBITDA ${sgn(stub.ebitda)}, ` : ''}profit after tax {sgn(stub.pat) || '—'}.</p>
      )}
      {!hasEbitda && <p className="fine">EBITDA could not be worked out for this issue because depreciation was not read from the statements.</p>}
      {flags.length > 0 ? (
        <div className="callout warn">
          <b>Worth a closer look</b>
          <ul>{flags.map((f) => <li key={f.id}>{f.text}</li>)}</ul>
          <span className="fine">Prompts to read the prospectus, not verdicts. The cut-offs are our own rules of thumb.</span>
        </div>
      ) : <p className="muted">None of our performance prompts fired for the latest year.</p>}
    </section>
  )
}

function Ratios({ groups, periods }) {
  if (!groups.length) return null
  return (
    <div className="tscroll">
      <table className="tbl fin">
        <thead><tr><th>Key ratios</th>{periods.map((p) => <th key={p} className={'num' + (isYear(p) ? '' : ' part')}>{periodLabel(p)}</th>)}</tr></thead>
        {groups.map((g) => (
          <tbody key={g.title}>
            <tr className="grp"><td colSpan={periods.length + 1}>{g.title}</td></tr>
            {g.rows.map((r) => (
              <tr key={r.label}>
                <td><Tip text={r.hint}>{r.label}</Tip></td>
                {periods.map((p) => <td key={p} className={'num' + (isYear(p) ? '' : ' part')}>{r.values[p] === 'n/a' ? '—' : r.values[p]}</td>)}
              </tr>
            ))}
          </tbody>
        ))}
      </table>
    </div>
  )
}

/* a collapsible block: long pages stay short, and a jump chip opens and scrolls to the block */
function Fold({ id, title, hint, open, children }) {
  return (
    <details className="fold" id={id} open={open}>
      <summary><span>{title}</span>{hint && <small>{hint}</small>}</summary>
      <div className="fold-body">{children}</div>
    </details>
  )
}

function jump(id) {
  const el = document.getElementById(id)
  if (!el) return
  el.open = true
  el.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' })
}

export function FinancialsBlock({ symbol, onHealth }) {
  const { data: f, error, retry } = useApi(`/api/ipos/${symbol}/financials`)
  if (error && !f) return <ErrorBox onRetry={retry} />
  if (!f) return <Skeleton h={360} />
  if (!f.available) return <AnalysisWait symbol={symbol} reason={f.reason} />
  const s = f.statements
  const latest = s.latest_year
  const row = (k) => s.groups.flatMap((g) => g.rows).find((r) => r.key === k)
  const rev = row('revenue'), pat = row('pat'), ebitda = row('ebitda')
  const head = [
    rev && ['Revenue', `₹${cr(rev.values[latest])} cr`, rev.growth?.[latest], latest],
    ebitda && ['EBITDA', `₹${cr(ebitda.values[latest])} cr`, ebitda.growth?.[latest], latest],
    pat && ['Profit after tax', `₹${cr(pat.values[latest])} cr`, pat.growth?.[latest], latest],
  ].filter(Boolean)
  return (
    <>
      {f.note && <p className="callout warn">{f.note}</p>}
      <div className="kpis">
        {head.map(([k, v, g, yr]) => (
          <div key={k}><b>{v}</b><span>{k}, {yr}{g != null && <em className={g >= 0 ? 'up' : 'down'}> {sgn(g)} on last year</em>}</span></div>
        ))}
      </div>
      {s.revenue_cagr != null && <p className="muted lead-in">Revenue has grown about <b>{s.revenue_cagr}% a year</b> from {s.years[0]} to {latest}.</p>}
      <YearBars s={s} />
      <nav className="jumpbar" aria-label="Sections on this page">
        {[...(f.lender_checks ? [['fin-lender', 'Lender checks']] : []), ['fin-perf', 'Performance'], ['fin-stmt', 'Statements'], ['fin-ratio', 'Ratios'], ['fin-more', 'Revenue and per share'], ['fin-own', 'Company’s own view']].map(([id, l]) => (
          <button key={id} onClick={() => jump(id)}>{l}</button>
        ))}
      </nav>
      {f.lender_checks && (
        <Fold id="fin-lender" title="How the lender is doing" hint="Profit, growth, return, bad loans, capital, borrowing" open>
          <LenderChecks items={f.lender_checks} />
        </Fold>
      )}
      <Fold id="fin-perf" title="How the business performed" hint="Margins and earnings quality" open>
        <Performance perf={f.performance} periods={s.periods} years={s.years} />
      </Fold>
      <Fold id="fin-stmt" title="Profit and loss, balance sheet, cash flow" hint={`In ₹ crore, ${s.periods.length} periods`}>
        <Statements s={s} />
        <LenderKpis k={f.lender_kpis} />
      </Fold>
      <Fold id="fin-ratio" title="Key ratios" hint="Returns, leverage, working capital">
        <Ratios groups={f.ratios} periods={s.periods} />
      </Fold>
      <Fold id="fin-more" title="Revenue split and per share" hint="As the prospectus prints it">
        <FinMore f={f} />
      </Fold>
      <Fold id="fin-own" title="The company’s own numbers and reasons" hint="KPIs and management’s explanations">
        <FinExtras x={f.extra} />
      </Fold>
      <p className="fine">
        Restated {f.basis.pl || ''} statements from the offer document{f.pages.pl ? `, page ${f.pages.pl.join(', ')}` : ''}. Amounts shown in ₹ crore; columns that are not a full year are muted and not comparable with full years.
        EBITDA is worked out as profit before tax (before the one-off line, where the statement prints one) + interest + depreciation − other income. {f.disclaimer}
        {onHealth && <> <button className="linkbtn" onClick={onHealth}>See the colour-coded health check</button>.</>}
      </p>
    </>
  )
}

export function ValuationBlock({ symbol }) {
  const { data: f, error, retry } = useApi(`/api/ipos/${symbol}/financials`)
  if (error && !f) return <ErrorBox onRetry={retry} />
  if (!f) return <Skeleton h={150} />
  if (!f.available) return <AnalysisWait symbol={symbol} reason={f.reason} />
  return <Valuation v={f.valuation} industry={f.industry} demand={f.industry_demand} />
}

/* ---------- technicals: demand over time, against history, and the market ---------- */
const SERIES = [
  ['retail', 'Retail', 'var(--brand)'], ['snii', 'Small NII', 'var(--upcoming)'],
  ['bnii', 'Big NII', 'var(--warn)'], ['qib', 'Institutions', 'var(--bad)'],
]

function TrendChart({ history }) {
  const rows = history.filter((h) => SERIES.some(([k]) => k === h.key) && h.times != null)
  const times = [...new Set(rows.map((h) => h.observed_at))].sort()
  if (times.length < 2) return <p className="muted">The line chart appears once we have a few readings during bidding.</p>
  const t0 = new Date(times[0]).getTime(), t1 = new Date(times[times.length - 1]).getTime()
  const max = Math.max(1.4, ...rows.map((h) => h.times)) * 1.08
  const W = window.innerWidth < 600 ? 340 : 600, H = 230, L = 36, R = 10, T = 12, B = 28
  const px = (t) => L + ((new Date(t).getTime() - t0) / (t1 - t0 || 1)) * (W - L - R)
  const py = (v) => T + (1 - v / max) * (H - T - B)
  const ticks = [0, 1, 2, 3, 4, 5, 10, 20, 50].filter((v) => v <= max)
  const day = (t) => new Date(t).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', timeZone: 'Asia/Kolkata' })
  const days = [...new Set(times.map(day))]
  return (
    <figure className="fchart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Times subscribed by category over the bidding period">
        {ticks.map((v) => (
          <g key={v}>
            <line x1={L} x2={W - R} y1={py(v)} y2={py(v)} stroke={v === 1 ? 'var(--ink)' : 'var(--line)'} strokeDasharray={v === 1 ? '4 3' : ''} />
            <text x={L - 6} y={py(v) + 4} textAnchor="end" fontSize="11" fill="var(--muted)">{v}x</text>
          </g>
        ))}
        {SERIES.map(([k, , col]) => {
          const pts = rows.filter((h) => h.key === k).sort((a, b) => a.observed_at.localeCompare(b.observed_at))
          if (pts.length < 2) return null
          return <polyline key={k} fill="none" stroke={col} strokeWidth="2.2" strokeLinejoin="round" points={pts.map((h) => `${px(h.observed_at).toFixed(1)},${py(h.times).toFixed(1)}`).join(' ')} />
        })}
        {days.length > 1 && days.map((d) => {
          const t = times.find((tt) => day(tt) === d)
          return <text key={d} x={px(t)} y={H - 8} fontSize="11" fill="var(--muted)" textAnchor="start">{d}</text>
        })}
      </svg>
      <figcaption>
        {SERIES.map(([k, name, col]) => {
          const last = rows.filter((h) => h.key === k).sort((a, b) => a.observed_at.localeCompare(b.observed_at)).pop()
          return last ? <span key={k} className="lg"><i style={{ background: col }} /> {name} <b>{last.times.toFixed(2)}x</b></span> : null
        })}
        <span>Dashed line: 1x, fully subscribed</span>
      </figcaption>
    </figure>
  )
}

const LOG = (v) => Math.log10(Math.max(v, 0.1))
const POS = (v) => Math.min(100, Math.max(0, ((LOG(v) - LOG(0.1)) / (LOG(300) - LOG(0.1))) * 100))

function VsHistory({ rows, live }) {
  const shown = rows.filter((r) => r.median != null)
  if (!shown.length) return null
  return (
    <div className="vs-hist">
      {shown.map((r) => (
        <div key={r.key} className="vs-row">
          <div className="vs-h"><b>{r.name}</b><span>{r.x == null ? 'No bids yet' : `${r.x.toFixed(2)}x now`}{r.better_than != null && ` · ahead of ${Math.round(r.better_than * 100)}% of ${r.n} past issues`}</span></div>
          <div className="vs-track" role="img" aria-label={`${r.name}: typical ${r.median} times, middle 80% of past issues between ${r.p10} and ${r.p90}`}>
            <span className="vs-range" style={{ left: POS(r.p10) + '%', width: POS(r.p90) - POS(r.p10) + '%' }} />
            <span className="vs-med" style={{ left: POS(r.median) + '%' }} />
            {r.x != null && <span className="vs-now" style={{ left: POS(r.x) + '%' }} />}
          </div>
          <div className="vs-axis"><span>0.1x</span><span>1x</span><span>10x</span><span>100x</span></div>
          <p className="fine">Past issues: typical {r.median}x, the middle 80% between {r.p10}x and {r.p90}x.</p>
        </div>
      ))}
      {live && <p className="fine">Institutions usually place most of their bids on the last day, so their figure often jumps late. Judge it again after the close.</p>}
    </div>
  )
}

function Spark({ series }) {
  const W = 320, H = 70
  const vals = series.map((p) => p.close)
  const lo = Math.min(...vals), hi = Math.max(...vals)
  const pts = series.map((p, i) => `${((i / (series.length - 1)) * W).toFixed(1)},${(H - 6 - ((p.close - lo) / (hi - lo || 1)) * (H - 12)).toFixed(1)}`).join(' ')
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="spark" role="img" aria-label="Nifty 50 over the last 90 trading days" preserveAspectRatio="none">
      <polyline points={pts} fill="none" stroke="var(--brand)" strokeWidth="2" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
    </svg>
  )
}

const pc = (n) => (n == null ? '—' : `${n > 0 ? '+' : ''}${n}%`)

function Market({ m }) {
  if (!m) return <p className="muted">Market data is not available yet.</p>
  return (
    <div className="market">
      <div>
        <p className="mk-big">Nifty 50 <b className={m.label}>{m.label}</b></p>
        <Spark series={m.series} />
        <p className="fine">Last 90 trading days, to {m.as_of}.</p>
      </div>
      <dl className="terms compact">
        <div><dt>Nifty level</dt><dd>{Math.round(m.last).toLocaleString('en-IN')}</dd></div>
        <div><dt>Last 5 trading days</dt><dd>{pc(m.change_5d_pct)}</dd></div>
        <div><dt>Last 20 trading days</dt><dd>{pc(m.change_20d_pct)}</dd></div>
        <div><dt>Below its 1-year high</dt><dd>{m.from_high_pct}%</dd></div>
        {m.recent_n && <div><dt><Tip text="How much the last IPOs' first trade price differed from their issue price, on average. A mood gauge for IPO appetite, not a forecast.">Average listing day gain, last {m.recent_n} IPOs</Tip></dt><dd>{pc(Math.round(m.recent_listing_pct * 10) / 10)}</dd></div>}
      </dl>
    </div>
  )
}

export function TechnicalsBlock({ symbol, status, section, final = false }) {
  const sub = useApi(`/api/ipos/${symbol}/subscription`, { interval: status === 'open' || final ? 60000 : 0 })
  const t = useApi(`/api/ipos/${symbol}/technicals`, { interval: status === 'open' || final ? 120000 : 0 })
  if (section === 'trend') {
    if (sub.error && !sub.data) return <ErrorBox onRetry={sub.retry} />
    if (!sub.data) return <Skeleton h={230} />
    if (!sub.data.available) return <p className="muted">No bidding figures yet. The chart fills in as bidding runs.</p>
    return (
      <>
        <TrendChart history={sub.data.history} />
        <p className="fine">Each point is a reading of combined NSE and BSE bids as published by NSE. Last checked {istTime(sub.data.fetched_at)}. Figures during bidding are provisional.</p>
      </>
    )
  }
  if (t.error && !t.data) return <ErrorBox onRetry={t.retry} />
  if (!t.data) return <Skeleton h={200} />
  if (section === 'history') return <><VsHistory rows={t.data.demand} live={status === 'open'} /><p className="fine">Compared with the final subscription of every mainboard issue NSE has listed. Past demand does not predict a listing gain.</p></>
  return <><Market m={t.data.market} /><p className="fine">{t.data.disclaimer}</p></>
}
