import { useState } from 'react'
import AnalysisWait from './AnalysisWait.jsx'
import { ErrorBox, Skeleton } from './ui.jsx'
import { useApi } from '../lib/api.js'

const STEP = 5
const PARTY = { company: 'Company', subsidiaries: 'Subsidiaries', promoters: 'Promoters', directors: 'Directors', kmp: 'Key managers', smp: 'Senior management', 'group companies': 'Group companies' }
const n0 = (v) => (v == null ? 'n/a' : v)

function Quote({ q, page }) {
  if (!q) return null
  if (q.length < 160) return <p className="rk-fig">Page {page}: “{q}”</p>
  return (
    <details className="rk-quote">
      <summary>Prospectus text, page {page}</summary>
      <p>“{q}”</p>
    </details>
  )
}

export function RiskExtras({ extra }) {
  if (!extra || !Object.keys(extra).length) return <p className="muted">The extra risk readings (litigation by party, related parties, suppliers, approvals) have not run for this prospectus yet.</p>
  const lit = extra.litigation, rp = extra.related_parties, sp = extra.suppliers, ap = extra.approvals
  return (
    <>
      <h3 className="rk-sub">Court cases by party, with the money involved</h3>
      {lit?.status === 'read' ? (
        <>
          <div className="tscroll"><table className="tbl">
            <thead><tr><th>Against</th><th className="num">Criminal</th><th className="num">Tax</th><th className="num">Regulatory</th><th className="num">Civil</th><th className="num">Amount (₹ crore)</th></tr></thead>
            <tbody>{lit.rows.map((r) => (
              <tr key={r.party}><td>{PARTY[r.party] || r.party}</td>
                {['criminal', 'tax', 'regulatory', 'civil'].map((c) => <td key={c} className="num">{n0(r.counts[c])}</td>)}
                <td className="num">{r.amount_cr == null ? (r.amount_printed == null ? 'not quantifiable' : `${r.amount_printed} (unit not stated)`) : r.amount_cr}</td></tr>
            ))}</tbody>
          </table></div>
          <p className="fine">Summary table on page {lit.page}, amounts printed in {lit.unit || 'an unstated unit'} and shown in rupees crore. “n/a” means the prospectus marks it not applicable.
            {lit.unread?.length > 0 && ` Rows that could not be lined up with the columns, so are left out: ${[...new Set(lit.unread)].join(', ')}.`} One case can sit in several rows (a promoter who is also a director), so do not add the rows up.</p>
        </>
      ) : <p className="muted">{lit?.why || 'Not read.'}</p>}

      <h3 className="rk-sub">Related-party transactions</h3>
      {rp?.status === 'read' ? (
        <>
          {rp.statement ? <Quote q={rp.statement.quote} page={rp.page} /> : <p className="muted">The prospectus prints no statement on transactions over 10%. The table is on page {rp.page}.</p>}
          {rp.loans_given && <Quote q={rp.loans_given.quote} page={rp.loans_given.page} />}
          {rp.loans_taken && <Quote q={rp.loans_taken.quote} page={rp.loans_taken.page} />}
          {!rp.loans_given && !rp.loans_taken && <p className="muted">No loan lines were found in the summary.</p>}
        </>
      ) : <p className="muted">{rp?.why || 'Not read.'}</p>}

      <h3 className="rk-sub">Suppliers</h3>
      {sp?.status === 'read'
        ? <ul className="plain">{Object.entries(sp.groups).map(([k, g]) => <li key={k}>{k === '1' ? 'Largest supplier' : `Top ${k} suppliers`}: <b>{g.pct}%</b> of purchases <small>(latest period the prospectus states, page {g.page})</small></li>)}</ul>
        : <p className="muted">{sp?.why || 'Not read.'}</p>}

      <h3 className="rk-sub">The auditor</h3>
      {extra.auditor?.status === 'read'
        ? <p>Statutory auditor{extra.auditor.names.length > 1 ? 's' : ''}: <b>{extra.auditor.names.join(' and ')}</b>{/\.$/.test(extra.auditor.names[extra.auditor.names.length - 1]) ? ' ' : '. '}<small>Page {extra.auditor.page}: “{extra.auditor.quote}”. How long they have been the auditor, and any change, are not stated on that page; the report card's auditor check covers qualifications and changes.</small></p>
        : <p className="muted">{extra.auditor?.why || 'Not read.'}</p>}

      <h3 className="rk-sub">The board</h3>
      {extra.board?.status === 'read'
        ? <p><b>{extra.board.independent} of {extra.board.total}</b> directors are independent. <small>Page {extra.board.page}: “{extra.board.quote}”</small></p>
        : <p className="muted">{extra.board?.why || 'Not read.'}</p>}
      {extra.directors?.status === 'read' && (
        <div className="tscroll"><table className="tbl">
          <thead><tr><th>Director</th><th>Role as printed</th><th className="num">Age</th></tr></thead>
          <tbody>{extra.directors.people.map((d) => <tr key={d.name}><td>{d.name}</td><td>{d.designation}</td><td className="num">{d.age}</td></tr>)}</tbody>
        </table></div>
      )}
      {extra.directors?.status !== 'read' && <p className="fine">The list of directors with roles and ages is not shown for this prospectus: {extra.directors?.why || 'not read'}</p>}

      <h3 className="rk-sub">Approvals and licences</h3>
      {ap?.status === 'read' ? (
        ap.pending.length ? ap.pending.map((a, k) => <Quote key={k} q={a.quote} page={a.page} />)
          : ap.none_stated ? <Quote q={ap.none_stated.quote} page={ap.none_stated.page} />
            : <p className="muted">The approvals section starts on page {ap.page}. Code found no statement that any is pending or expired, and none that says there are none. Read it.</p>
      ) : <p className="muted">{ap?.why || 'Not read.'}</p>}
      <p className="fine">Read from the prospectus text by fixed rules. A line shown here is a quote, not a judgement; what the app flags is on the report card.</p>
    </>
  )
}

export function RisksBlock({ symbol }) {
  const { data: r, error, retry } = useApi(`/api/ipos/${symbol}/risks`)
  const [cat, setCat] = useState(null) // null = the specific ones, across every kind
  const [n, setN] = useState(STEP)
  if (error && !r) return <ErrorBox onRetry={retry} />
  if (!r) return <Skeleton h={260} />
  if (!r.available) return <><AnalysisWait symbol={symbol} reason={r.reason} /><RiskExtras extra={r.extra} /></>

  const cats = Object.entries(r.by_category).sort((a, b) => b[1] - a[1])
  const top = cats[0]?.[1] || 1
  const pool = cat ? r.risks.filter((x) => x.category === cat) : r.risks.filter((x) => x.specific)
  const shown = pool.slice(0, n)
  const pick = (c) => { setCat(c === cat ? null : c); setN(STEP) }

  return (
    <>
      <p className="rk-head"><b>{r.count} risk factors</b>, {r.specific} of them about something specific to this company.</p>

      <div className="rk-cats" role="group" aria-label="Risks by kind">
        {cats.map(([c, k]) => (
          <button key={c} className={'rk-cat' + (cat === c ? ' on' : '')} onClick={() => pick(c)} aria-pressed={cat === c}>
            <span className="rk-name">{c}</span>
            <span className="rk-bar"><i style={{ width: `${(k / top) * 100}%` }} /></span>
            <span className="rk-n">{k}</span>
          </button>
        ))}
      </div>

      <h3 className="rk-sub">{cat ? cat : 'Specific to this company'}</h3>
      {pool.length === 0 ? <p className="muted">Nothing in this group.</p> : (
        <ul className="risklist">
          {shown.map((x) => (
            <li key={x.n}>
              <details>
                <summary>
                  <span className="rk-title">{x.heading}</span>
                  <span className="rk-meta">Page {x.page}{cat ? '' : `, ${x.category.toLowerCase()}`}</span>
                </summary>
                <div className="rk-full">
                  <p>{x.heading}</p>
                  {x.body && <p className="rk-body">{x.body}{x.body.length >= 230 ? '…' : ''}</p>}
                  {x.sample?.length > 0 && <p className="rk-fig">Figures quoted: {x.sample.join(', ')}</p>}
                  <p className="fine">The full text is on page {x.page} of the prospectus. Open it under Documents.</p>
                </div>
              </details>
            </li>
          ))}
        </ul>
      )}
      {pool.length > STEP && (
        <button className="btn ghost rk-more" onClick={() => setN(n >= pool.length ? STEP : pool.length)}>
          {n >= pool.length ? 'Show fewer' : `Show all ${pool.length}`}
        </button>
      )}
      <RiskExtras extra={r.extra} />
      <p className="fine">Headings are read from pages {r.pages[0]} to {r.pages[1]} of the prospectus and sorted by keyword. The number of risks says nothing about how risky the company is.</p>
    </>
  )
}

const SEV = { Critical: 'bad', Concern: 'bad', Watch: 'warn', Good: 'good' }

export function RiskSummary({ symbol }) {
  const { data: r } = useApi(`/api/ipos/${symbol}/report`, { interval: 300000 })
  const s = r?.risk_summary
  if (!s) return null
  return (
    <section className="rk-summary" aria-label="Risk summary">
      <p className="rk-head">{s.line}</p>
      <div className="rp-chips">
        {s.blocks.map((b) => (
          <span key={b.name} className={'rp-chip ' + (SEV[b.status] || 'mute')}><b>{b.name}</b><span>{b.status || 'Not readable'}</span><small>{b.line}</small></span>
        ))}
      </div>
      {s.most_serious.length > 0
        ? <><p className="rk-sub2">Most serious first</p><ol className="plain">{s.most_serious.map((m, k) => <li key={k}>{m.sentence}</li>)}</ol></>
        : <p className="muted">No Watch, Concern or Critical flags among the risk checks that could be read.</p>}
      <p className="fine">{s.note}</p>
    </section>
  )
}
