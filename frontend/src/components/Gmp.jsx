import { useState } from 'react'
import { fetchJson, useApi } from '../lib/api.js'
import { toast } from '../lib/store.js'
import { Icon } from './ui.jsx'

const inr = (n) => '₹' + Number(n).toLocaleString('en-IN', { maximumFractionDigits: 2 })
const signed = (n) => (n > 0 ? '+' : n < 0 ? '−' : '') + inr(Math.abs(n))
const pct = (n) => (n > 0 ? '+' : n < 0 ? '−' : '') + Math.abs(n) + '%'
const age = (h) => (h < 1 ? 'less than an hour ago' : h < 48 ? `${Math.round(h)} h ago` : `${Math.round(h / 24)} days ago`)
const tone = (n) => (n > 0 ? 'up' : n < 0 ? 'down' : 'flat')

// Small unofficial GMP tag for cards, tables and the page header. `g` is the `gmp` field the API puts on each issue (null when none is current).
export function GmpTag({ g }) {
  if (!g) return null
  const old = g.older_than_a_day
  return (
    <span className={`gmp-tag ${tone(g.gmp_rs)}${old ? ' old' : ''}`} title={`Unofficial grey-market premium from ${g.source}, ${age(g.age_hours)}${g.sources > 1 ? `. ${g.sources} sources have a figure; open the issue to compare.` : '.'} Not used in any check, signal or verdict.`}>
      {g.pct_of_cap != null ? <><b>GMP {pct(g.pct_of_cap)}</b><span>{signed(g.gmp_rs)}</span></> : <b>GMP {signed(g.gmp_rs)}</b>}
      <i>unofficial</i>
    </span>
  )
}

// The figure against the top of the price band: centre line = top of the band, the bar runs to where the figure puts the price. Scale: ±100% of the band.
function Ladder({ r, cap }) {
  if (r.pct_of_cap == null) return null
  const p = Math.max(-100, Math.min(100, r.pct_of_cap))
  const left = p >= 0 ? 50 : 50 + p / 2
  return (
    <div className="gmp-ladder" aria-hidden="true">
      <div className="gmp-track">
        <span className={`gmp-fill ${tone(r.gmp_rs)}`} style={{ left: left + '%', width: Math.abs(p) / 2 + '%' }} />
        <span className="gmp-mid" />
        <span className={`gmp-dot ${tone(r.gmp_rs)}`} style={{ left: 50 + p / 2 + '%' }} />
      </div>
      <div className="gmp-ends"><span>Top of band {inr(cap)}</span><span>{inr(r.implied_price)} implied</span></div>
    </div>
  )
}

// Unofficial grey-market premium, information only. Hidden for visitors when nothing is current; the owner also gets a form to add a figure.
export default function GmpCard({ symbol }) {
  const { data: g } = useApi(`/api/ipos/${symbol}/gmp`, { interval: 60000 })
  const [amount, setAmount] = useState('')
  const [source, setSource] = useState(() => localStorage.getItem('gmp-source') || '')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  if (!g || (!g.available && !g.can_edit)) return null

  const reload = () => fetchJson(`/api/ipos/${symbol}/gmp`, { force: true })
  const save = async (e) => {
    e.preventDefault()
    setBusy(true); setErr('')
    try {
      const r = await fetch(`/api/ipos/${symbol}/gmp`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ gmp_rs: Number(amount), source: source.trim() }) })
      if (!r.ok) { const j = await r.json().catch(() => ({})); setErr(typeof j.detail === 'string' ? j.detail : 'Could not save. Check the number and the source.'); return }
      localStorage.setItem('gmp-source', source.trim())
      setAmount(''); toast('Saved'); reload()
    } finally { setBusy(false) }
  }
  const remove = async (id) => { await fetch(`/api/ipos/${symbol}/gmp/${id}`, { method: 'DELETE' }); toast('Removed'); reload() }

  return (
    <section className="card panel gmp">
      <div className="panel-h"><h2>Grey-market premium</h2><span className="chip gmp-chip">Unofficial</span></div>
      <p className="gmp-short"><Icon name="shield" size={15} /> Traded outside the exchange. Not used in any check, signal, plan or verdict.</p>
      {g.available ? (
        <ul className="gmp-list">
          {g.readings.map((r) => (
            <li key={r.id} className={r.older_than_a_day ? 'old' : ''}>
              <div className="gmp-fig">
                <b className={tone(r.gmp_rs)}>{r.pct_of_cap != null ? pct(r.pct_of_cap) : signed(r.gmp_rs)}</b>
                <span>{r.pct_of_cap != null ? `${signed(r.gmp_rs)} on the top of the band` : 'Price band not announced yet'}</span>
              </div>
              <Ladder r={r} cap={g.price_cap} />
              <div className="gmp-meta"><span>{r.source}</span><span>{age(r.age_hours)}{r.older_than_a_day ? ' · older than a day' : ''}</span></div>
              {g.can_edit && <button className="gmp-x" aria-label={`Remove ${r.source}'s figure`} onClick={() => remove(r.id)}><Icon name="x" size={14} /></button>}
            </li>
          ))}
        </ul>
      ) : <p className="muted">No current figure. Readings older than {g.hidden_after_hours / 24} days are not shown.</p>}
      <details className="gmp-why">
        <summary>What this number is, and is not</summary>
        <p>{g.warning}</p>
        {g.available && <p>{g.how}</p>}
      </details>
      {g.can_edit && (
        <details className="gmp-add" open={!g.available}>
          <summary>Add a figure you saw</summary>
          <form className="gmp-form" onSubmit={save}>
            <label>Figure in ₹ (negative if below the band)<input type="number" step="any" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} required /></label>
            <label>Where you saw it<input type="text" maxLength={60} value={source} onChange={(e) => setSource(e.target.value)} placeholder="Site or broker name" required /></label>
            <button className="btn sm primary" disabled={busy}>{busy ? 'Saving…' : 'Save figure'}</button>
            {err && <p className="callout bad" role="alert">{err}</p>}
          </form>
        </details>
      )}
    </section>
  )
}
