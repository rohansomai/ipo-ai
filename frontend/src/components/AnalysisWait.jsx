import { useEffect, useRef } from 'react'
import { refreshPrefix, useApi } from '../lib/api.js'

const STEPS = [['queued', 'Waiting its turn'], ['downloading', 'Downloading the prospectus'], ['reading', 'Reading the prospectus'], ['saving', 'Saving the results']]
const mins = (m) => (m <= 1 ? 'about a minute' : `about ${m} minutes`)

// Shown in place of a "not available yet" line while this issue's analysis is queued or running, so a wait never looks like a failure.
export default function AnalysisWait({ symbol, reason }) {
  const { data: q } = useApi('/api/queue', { interval: 5000 })
  const seen = useRef(false)
  const run = q?.running?.symbol === symbol ? q.running : null
  const wait = q?.queued?.find((x) => x.symbol === symbol)
  const active = !!(run || wait)
  useEffect(() => {
    if (active) seen.current = true
    else if (seen.current && q) { seen.current = false; refreshPrefix(`/api/ipos/${symbol}/`) }
  }, [active, q, symbol])
  if (!q || !active) return reason ? <p className="muted">{reason}</p> : null
  const at = run ? STEPS.findIndex(([k]) => k === run.stage) : 0
  return (
    <div className="awaiting" role="status" aria-live="polite">
      <b>{run ? 'Analysing this prospectus now' : 'Analysis is queued'}</b>
      <div className="steps">
        {STEPS.map(([k, label], i) => <span key={k} className={i < at ? 'done' : i === at ? 'now' : ''}>{i < at ? '✓ ' : ''}{label}</span>)}
      </div>
      {run
        ? <p className="muted">Running for {run.elapsed_s}s. It usually takes {run.typical_s < 90 ? 'about a minute or two' : mins(Math.round(run.typical_s / 60))}. This page fills in by itself.</p>
        : <p className="muted">Place {wait.position} in the queue{q.running ? ` behind ${q.running.company}` : ''}. Ready in {mins(wait.eta_minutes)}. This page fills in by itself.</p>}
    </div>
  )
}
