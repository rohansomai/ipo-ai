// Shared pieces of the pipeline pages: status words, the stage "rail" of dots, relative times.
export const PSTATUS = {
  done: { label: 'Done', icon: '✓' },
  running: { label: 'Running now', icon: '●' },
  queued: { label: 'In the queue', icon: '…' },
  waiting: { label: 'Waiting', icon: '○' },
  partial: { label: 'Done, with gaps', icon: '◐' },
  failed: { label: 'Failed', icon: '!' },
}

export function since(iso) {
  if (!iso) return null
  const s = (Date.now() - new Date(iso).getTime()) / 1000
  if (s < 0) return 'just now'
  if (s < 90) return 'just now'
  if (s < 5400) return `${Math.round(s / 60)} min ago`
  if (s < 129600) return `${Math.round(s / 3600)} h ago`
  return `${Math.round(s / 86400)} days ago`
}

export const seconds = (n) => (n == null ? null : n < 90 ? `${Math.round(n)} s` : `${(n / 60).toFixed(1)} min`)

// One dot per stage, grouped into the four sections, joined by a line: a small map of the whole pipeline.
export function Rail({ strip, groups, groupOf, titles, active, onPick }) {
  return (
    <div className="rail" role="list" aria-label="Pipeline stages">
      {groups.map((g) => (
        <div className="rail-g" key={g.id} role="presentation">
          {strip.filter((s) => groupOf[s.id] === g.id).map((s) => (
            <i key={s.id} role="listitem" tabIndex={onPick ? 0 : undefined} className={`pdot ${s.status}${active === s.id ? ' on' : ''}`}
              title={`${titles[s.id]}: ${PSTATUS[s.status].label}`} aria-label={`${titles[s.id]}: ${PSTATUS[s.status].label}`}
              onClick={onPick ? () => onPick(s.id) : undefined} onKeyDown={onPick ? (e) => { if (e.key === 'Enter') onPick(s.id) } : undefined} />
          ))}
        </div>
      ))}
    </div>
  )
}
