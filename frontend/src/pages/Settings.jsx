import { useEffect, useState } from 'react'
import { fetchJson } from '../lib/api.js'
import { toast } from '../lib/store.js'

const FIELDS = [
  ['quality_threshold', 'Long-term bar (checklist quality %)', 'Companies at or above this meet your long-term rules. Safer style needs it.'],
  ['quality_floor', 'Balanced floor (checklist quality %)', 'The lowest quality the Balanced style accepts. Cannot be above the long-term bar.'],
  ['strong_retail_x', 'Strong demand: Retail above (times)', 'Retail subscribed more than this many times counts toward strong demand.'],
  ['strong_qib_x', 'Strong demand: Institutions above (times)', 'Institutions subscribed more than this many times. Both rules must hold.'],
]

export default function Settings() {
  const [data, setData] = useState(null)
  const [vals, setVals] = useState({})
  const [err, setErr] = useState(null)
  useEffect(() => { fetchJson('/api/settings', { force: true }).then((d) => { setData(d); setVals(d.settings) }).catch((e) => setErr(e.message)) }, [])
  const save = async () => {
    setErr(null)
    const r = await fetch('/api/settings', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(vals) })
    const j = await r.json().catch(() => ({}))
    if (!r.ok) { setErr(j.detail || `Server said ${r.status}`); return }
    setVals(j.settings); toast('Settings saved')
  }
  return (
    <div className="wrap page-pad">
      <div className="pg-head">
        <h1 className="h-serif">Signal settings</h1>
        <p className="muted">These are the thresholds behind the signal and the planner. The <a href="#/history">back-test</a> shows how a setting would have sorted past issues. They are starting points, not advice.</p>
      </div>
      <section className="card panel plan-form">
        {!data && !err && <p className="muted">Loading…</p>}
        {data && FIELDS.map(([k, label, help]) => (
          <label key={k}>{label}
            <input type="number" min={data.limits[k][0]} max={data.limits[k][1]} step="any" value={vals[k] ?? ''} onChange={(e) => setVals({ ...vals, [k]: e.target.value })} />
            <small>{help} Default: {data.defaults[k]}.</small>
          </label>
        ))}
        {err && <p className="danger" role="alert">{err}</p>}
        {data && <div className="pf-actions"><button className="btn primary" onClick={save}>Save</button><button className="btn" onClick={() => setVals(data.defaults)}>Reset to defaults</button></div>}
      </section>
    </div>
  )
}
