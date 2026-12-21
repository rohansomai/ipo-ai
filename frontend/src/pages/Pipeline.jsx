import { ErrorBox, Skeleton } from '../components/ui.jsx'
import { PSTATUS, Rail, seconds } from '../components/PipelineBits.jsx'
import { useApi } from '../lib/api.js'
import { STATUS } from '../lib/util.js'

const KEY = [['done', 'Done'], ['running', 'Running now'], ['queued', 'In the queue'], ['partial', 'Done, with gaps'], ['waiting', 'Waiting'], ['failed', 'Failed']]

export default function Pipeline() {
  const { data: p, error, retry } = useApi('/api/pipeline', { interval: 10000 })
  const q = p?.queue
  return (
    <div className="wrap page-pad">
      <div className="pg-head">
        <h1 className="h-serif">Pipeline</h1>
        <p className="muted">Every step the app takes for each IPO, from spotting it on NSE to reviewing how it listed. Open one to see what we do at each step and where it stands.</p>
      </div>

      {q && (
        <section className="card panel pl-now" aria-live="polite">
          <div>
            <small>Analysis queue</small>
            {q.running ? <b>Working on {q.running.company}: {q.running.stage_label.toLowerCase()} ({q.running.elapsed_s}s)</b>
              : q.anchor_reading ? <b>Reading the anchor letter for {q.anchor_reading.company}</b>
              : q.queued.length ? <b>Next run in about {Math.max(1, Math.round((q.next_tick_in_s ?? 0) / 60))} min</b>
              : <b>Nothing waiting. Every prospectus we know of has been read.</b>}
          </div>
          <div className="pl-now-n"><b>{q.queued.length}</b><span>waiting</span></div>
          <div className="pl-now-n"><b>{seconds(q.typical_seconds)}</b><span>usual time each</span></div>
          {!q.scheduler_on && <p className="fine">The background jobs are off on this server, so nothing new is analysed.</p>}
        </section>
      )}

      <div className="pl-key" aria-label="Key">{KEY.map(([k, l]) => <span key={k}><i className={'pdot ' + k} /> {l}</span>)}</div>
      {error && !p && <ErrorBox onRetry={retry} />}
      {!p && !error && <div className="pl-list">{[0, 1, 2].map((k) => <div className="card pl-row" key={k}><Skeleton h={64} /></div>)}</div>}
      {p && (
        <>
          <div className="pl-heads" aria-hidden="true"><span>IPO</span><span>{p.groups.map((g) => g.title).join('  ›  ')}</span><span>Now</span></div>
          <ul className="pl-list">
            {p.ipos.map((i) => {
              const pct = Math.round((100 * i.overview.done) / i.overview.total)
              const f = i.overview.focus
              return (
                <li key={i.symbol}>
                  <a className="card pl-row" href={`#/pipeline/${i.symbol}`}>
                    <div className="pl-who">
                      <b>{i.company}</b>
                      <small><span className={'pill ' + STATUS[i.status].tone}>{STATUS[i.status].label}</span> {i.symbol}</small>
                    </div>
                    <div className="pl-mid">
                      <Rail strip={i.strip} groups={p.groups} groupOf={p.stage_groups} titles={p.stage_titles} />
                      <div className="pl-bar" aria-label={`${i.overview.done} of ${i.overview.total} stages done`}><i style={{ width: pct + '%' }} /></div>
                    </div>
                    <div className="pl-focus">
                      {f ? <><span className={'chipst ' + f.status}>{PSTATUS[f.status].label}</span><b>{f.title}</b></> : <b>All stages done</b>}
                      <small>{i.overview.done} of {i.overview.total} stages</small>
                    </div>
                  </a>
                </li>
              )
            })}
          </ul>
        </>
      )}
    </div>
  )
}
