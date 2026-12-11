import { Empty } from '../components/ui.jsx'
import { removeApp, updateApp, useApps } from '../lib/mine.js'
import { inr } from '../lib/util.js'

const CAT = { retail: 'Retail', snii: 'Small NII', bnii: 'Big NII', shareholder: 'Shareholder quota', employee: 'Employee quota' }
const STATUS = { applied: 'Applied', allotted: 'Allotted', not_allotted: 'Not allotted', listed: 'Listed / sold' }

export default function Applications() {
  const apps = useApps()
  const blocked = apps.filter((a) => a.status === 'applied').reduce((n, a) => n + (Number(a.amount) || 0), 0)
  return (
    <div className="wrap page-pad">
      <div className="pg-head">
        <h1 className="h-serif">My applications</h1>
        <p className="muted">A private log kept only in this browser. Add lines from “Plan my money” with “I applied”, then update each one when allotment is announced.</p>
      </div>
      {apps.length === 0 ? (
        <Empty title="No applications logged yet" body="Make a plan, apply from your broker app, then tap “I applied” to track it here."
          action={<a className="btn primary" href="#/plan">Plan my money</a>} />
      ) : (
        <section className="card panel">
          <p>Money currently blocked in applications still awaiting allotment: <b>{inr(blocked)}</b></p>
          <div className="tscroll">
            <table className="tbl">
              <thead><tr><th>IPO</th><th>Account</th><th>Category</th><th className="num">Lots</th><th className="num">Amount</th><th>Status</th><th>Lots allotted</th><th></th></tr></thead>
              <tbody>
                {apps.map((a) => (
                  <tr key={a.id}>
                    <td><a href={`#/ipo/${a.symbol}`}>{a.name || a.symbol}</a></td>
                    <td>{a.account}</td><td>{CAT[a.category] || a.category}</td><td className="num">{a.lots}</td><td className="num">{inr(a.amount)}</td>
                    <td><select value={a.status} aria-label="Status" onChange={(e) => updateApp(a.id, { status: e.target.value })}>
                      {Object.entries(STATUS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></td>
                    <td>{a.status === 'allotted' || a.status === 'listed'
                      ? <input type="number" min="0" className="mini" aria-label="Lots allotted" value={a.allotted ?? ''} onChange={(e) => updateApp(a.id, { allotted: e.target.value })} /> : '—'}</td>
                    <td><button className="linkbtn danger" onClick={() => removeApp(a.id)}>Remove</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  )
}
