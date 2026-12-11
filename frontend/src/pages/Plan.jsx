import { useState } from 'react'
import { postJson } from '../lib/api.js'
import { addApp, setProfile, useProfile } from '../lib/mine.js'
import { toast } from '../lib/store.js'
import { day, inr } from '../lib/util.js'

const STYLES = [
  ['safer', 'Safer', 'Only companies that meet your long-term quality bar.'],
  ['balanced', 'Balanced', 'Allows a lower quality bar; mandatory checks still apply.'],
  ['hunter', 'Listing hunter', 'Puts strong demand first. Mandatory checks still apply.'],
]
const CAT = { retail: 'Retail', snii: 'Small NII', bnii: 'Big NII', shareholder: 'Shareholder quota', employee: 'Employee quota' }
const pct = (p) => (p == null ? 'unclear' : `${Math.round(p * 100)}%`)
const list = (s) => String(s || '').split(/[,\s]+/).filter(Boolean)

export default function Plan() {
  const prof = useProfile()
  const [plan, setPlan] = useState(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const setAcct = (k, patch) => setProfile({ ...prof, accounts: prof.accounts.map((a, j) => (j === k ? { ...a, ...patch } : a)) })

  const run = async () => {
    setBusy(true); setErr(null)
    try {
      setPlan(await postJson('/api/plan', {
        budget: Number(prof.budget), style: prof.style,
        accounts: prof.accounts.map((a) => ({ name: a.name || 'Account', funds: Number(a.funds) || 0, shareholder_of: list(a.shareholder_of), employee_of: list(a.employee_of) })),
      }))
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  const track = (l) => { addApp({ symbol: l.symbol, name: l.name, account: l.account, category: l.category, lots: l.lots, amount: l.amount }); toast(`Added ${l.symbol} to My applications`) }

  return (
    <div className="wrap page-pad">
      <div className="pg-head">
        <h1 className="h-serif">Plan my money</h1>
        <p className="muted">Tell us your budget and demat accounts. Nothing here is stored on our server. Each person applies only from their own demat and bank account.</p>
      </div>

      <section className="card panel plan-form">
        <div className="pf-row">
          <label>Budget for IPOs this week (₹)<input type="number" min="0" value={prof.budget} onChange={(e) => setProfile({ ...prof, budget: e.target.value })} /></label>
          <fieldset className="styles">
            <legend>Style</legend>
            {STYLES.map(([id, name, help]) => (
              <label key={id} className={'style-opt' + (prof.style === id ? ' on' : '')}>
                <input type="radio" name="style" checked={prof.style === id} onChange={() => setProfile({ ...prof, style: id })} />
                <b>{name}</b><small>{help}</small>
              </label>
            ))}
          </fieldset>
        </div>
        <h2>Demat accounts</h2>
        {prof.accounts.map((a, k) => (
          <div className="acct-edit" key={k}>
            <label>Name<input value={a.name} maxLength={40} onChange={(e) => setAcct(k, { name: e.target.value })} /></label>
            <label>Free funds (₹)<input type="number" min="0" value={a.funds} onChange={(e) => setAcct(k, { funds: e.target.value })} /></label>
            <label>Shareholder of (symbols)<input value={a.shareholder_of} placeholder="e.g. TMCINDIA" onChange={(e) => setAcct(k, { shareholder_of: e.target.value })} /></label>
            <label>Employee of (symbols)<input value={a.employee_of} onChange={(e) => setAcct(k, { employee_of: e.target.value })} /></label>
            {prof.accounts.length > 1 && <button className="btn sm" onClick={() => setProfile({ ...prof, accounts: prof.accounts.filter((_, j) => j !== k) })}>Remove</button>}
          </div>
        ))}
        <div className="pf-actions">
          <button className="btn" disabled={prof.accounts.length >= 10} onClick={() => setProfile({ ...prof, accounts: [...prof.accounts, { name: '', funds: 0, shareholder_of: '', employee_of: '' }] })}>Add an account</button>
          <button className="btn primary" disabled={busy} onClick={run}>{busy ? 'Working…' : 'Make my plan'}</button>
        </div>
        {err && <p className="danger" role="alert">{err}</p>}
      </section>

      {plan && <PlanView plan={plan} track={track} />}
    </div>
  )
}

function PlanView({ plan, track }) {
  const s = plan.summary
  return (
    <>
      {plan.verdict === 'skip' ? (
        <section className="card panel"><h2>{plan.message}</h2></section>
      ) : (
        <section className="card panel">
          <h2>Your plan</h2>
          <p><b>{inr(s.blocked)}</b> blocked of your {inr(s.budget)} ({s.blocked_pct}%), across {s.ipos} IPO{s.ipos > 1 ? 's' : ''} and {s.accounts} account{s.accounts > 1 ? 's' : ''}.
            {s.chance_any_mid != null ? <> Chance of at least one allotment: about <b>{pct(s.chance_any_mid)}</b> (range {pct(s.chance_any_low)}–{pct(s.chance_any_high)}).</> : <> Chance of a win is not clear yet: bidding is still open.</>}
            {' '}If every line won you would pay {inr(s.pay_if_all_win)}.</p>
          <div className="tscroll">
            <table className="tbl">
              <thead><tr><th>IPO</th><th>Account</th><th>Category</th><th className="num">Lots</th><th className="num">Amount</th><th className="num">Chance</th><th></th></tr></thead>
              <tbody>
                {plan.lines.map((l, k) => (
                  <tr key={k}>
                    <td><a href={`#/ipo/${l.symbol}`}>{l.name}</a><small>{l.why}</small></td>
                    <td>{l.account}</td><td>{CAT[l.category]}</td><td className="num">{l.lots}</td><td className="num">{inr(l.amount)}</td>
                    <td className="num">{pct(l.p_low)}–{pct(l.p_high)}</td>
                    <td><button className="btn sm" onClick={() => track(l)}>I applied</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {plan.notes?.map((n, k) => <p className="fine" key={k}>{n}</p>)}
          <h3>When</h3>
          <ul className="plain">{plan.timeline.map((t) => <li key={t.symbol}><b>{t.name}</b>: apply by {day(t.apply_by)}; allotment about {day(t.allotment)}, refund about {day(t.refund)}, listing about {day(t.listing)} (estimates).</li>)}</ul>
        </section>
      )}
      {plan.skipped.length > 0 && (
        <section className="card panel"><h2>Left out, and why</h2>
          <ul className="plain">{plan.skipped.map((x) => <li key={x.symbol}><b>{x.name}</b>: {x.reason}</li>)}</ul></section>
      )}
      {plan.alternatives.length > 0 && (
        <details className="how"><summary>Other options (not in the plan)</summary>
          <ul className="plain">{plan.alternatives.map((o, k) => <li key={k}><b>{o.name}</b>, {CAT[o.category]} from {o.account}: {inr(o.amount)} blocked, {pct(o.p_low)}–{pct(o.p_high)} chance. {o.note}</li>)}</ul></details>
      )}
      {plan.coming_soon.length > 0 && (
        <section className="card panel"><h2>Opening within a week</h2>
          <ul className="plain">{plan.coming_soon.map((c) => <li key={c.symbol}><a href={`#/ipo/${c.symbol}`}>{c.name}</a>: opens in {c.days_to_open} day{c.days_to_open === 1 ? '' : 's'}{c.quality != null ? `, checklist quality ${c.quality}%` : ''}. A reserve of {inr(plan.reserve)} is kept back for these.</li>)}</ul></section>
      )}
      {plan.how_to_apply && (
        <details className="how"><summary>How to apply</summary><ol>{plan.how_to_apply.map((h, k) => <li key={k}>{h}</li>)}</ol></details>
      )}
      <p className="fine">{plan.disclaimer}</p>
    </>
  )
}
