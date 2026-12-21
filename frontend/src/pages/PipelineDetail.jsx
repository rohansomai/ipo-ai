import { useState } from 'react'
import { ErrorBox, Icon, Skeleton } from '../components/ui.jsx'
import { PSTATUS, Rail, seconds, since } from '../components/PipelineBits.jsx'
import { useApi } from '../lib/api.js'
import { STATUS } from '../lib/util.js'

function Stage({ s, n, open, setOpen }) {
  const st = PSTATUS[s.status]
  return (
    <li className={'stg ' + s.status} id={'stage-' + s.id}>
      <span className="stg-node" aria-hidden="true">{st.icon}</span>
      <div className="stg-card">
        <button className="stg-head" aria-expanded={open} onClick={() => setOpen(!open)}>
          <span className="stg-n">{String(n).padStart(2, '0')}</span>
          <span className="stg-t"><b>{s.title}</b><small>{s.text}</small></span>
          <span className="stg-r">
            <span className={'chipst ' + s.status}>{st.label}</span>
            {(s.at || s.seconds != null) && <small>{s.seconds != null ? seconds(s.seconds) : since(s.at)}{s.seconds != null && s.at ? ` · ${since(s.at)}` : ''}</small>}
          </span>
          <Icon name="chevron" size={16} className="stg-chev" />
        </button>
        {open && (
          <div className="stg-body">
            <div className="stg-cols">
              <div><h4>What we do</h4><p>{s.what}</p></div>
              <div><h4>Data from</h4><p>{s.source}</p></div>
            </div>
            {s.counts.length > 0 && <dl className="stg-counts">{s.counts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{String(v)}</dd></div>)}</dl>}
            {s.pages.length > 0 && <p className="stg-pages"><small>Prospectus pages used</small>{s.pages.map((p) => <code key={p}>p. {p}</code>)}</p>}
            {s.problems.length > 0 && <div className="callout warn" role="note"><b>What went wrong or could not be read</b><ul className="plain">{s.problems.map((x, k) => <li key={k}>{x}</li>)}</ul></div>}
            {s.next && <p className="stg-next"><b>Next:</b> {s.next}</p>}
          </div>
        )}
      </div>
    </li>
  )
}

export default function PipelineDetail({ route }) {
  const { symbol } = route
  const { data: d, error, retry } = useApi(`/api/pipeline/${symbol}`, { interval: 8000 })
  const [openIds, setOpenIds] = useState(null)       // null = the stage in focus is open by default
  if (error && !d) return <div className="wrap page-pad"><a className="back" href="#/pipeline"><Icon name="back" size={16} /> Pipeline</a><ErrorBox message={error.message.includes('404') ? `We don’t know an IPO called “${symbol}”.` : undefined} onRetry={retry} /></div>
  if (!d) return <div className="wrap page-pad"><Skeleton h={28} w={160} /><Skeleton h={90} style={{ marginTop: 18 }} /><Skeleton h={320} style={{ marginTop: 18 }} /></div>
  const focus = d.overview.focus?.id
  const isOpen = (id) => (openIds ? openIds.includes(id) : id === focus)
  const toggle = (id) => setOpenIds((cur) => { const base = cur ?? (focus ? [focus] : []); return base.includes(id) ? base.filter((x) => x !== id) : [...base, id] })
  const pick = (id) => { setOpenIds((cur) => [...new Set([...(cur ?? (focus ? [focus] : [])), id])]); document.getElementById('stage-' + id)?.scrollIntoView({ behavior: 'smooth', block: 'center' }) }
  const strip = d.stages.map((s) => ({ id: s.id, status: s.status }))
  const groupOf = Object.fromEntries(d.stages.map((s) => [s.id, s.group]))
  const titles = Object.fromEntries(d.stages.map((s) => [s.id, s.title]))
  const pct = Math.round((100 * d.overview.done) / d.overview.total)
  const run = d.run
  let n = 0
  return (
    <div className="wrap page-pad pl-detail">
      <a className="back" href="#/pipeline"><Icon name="back" size={16} /> Pipeline</a>
      <header className="pl-hero">
        <div>
          <span className={'pill ' + STATUS[d.status].tone}>{STATUS[d.status].label}</span>
          <h1 className="h-serif">{d.company}</h1>
          <p className="muted">{d.symbol} · <a href={`#/ipo/${d.symbol}`}>Open the IPO page</a></p>
        </div>
        <div className="pl-hero-meter">
          <div className="pl-big"><b>{d.overview.done}</b><span>of {d.overview.total} stages</span></div>
          <div className="pl-bar big" aria-hidden="true"><i style={{ width: pct + '%' }} /></div>
          <Rail strip={strip} groups={d.groups} groupOf={groupOf} titles={titles} active={focus} onPick={pick} />
          <small className="muted">{d.overview.focus ? `Now: ${d.overview.focus.title}` : 'Everything that can run has run.'}</small>
        </div>
      </header>

      {d.queue.queued.some((x) => x.symbol === d.symbol) && (
        <div className="callout" role="status">In the analysis queue: place {d.queue.queued.find((x) => x.symbol === d.symbol).position}, ready in about {d.queue.queued.find((x) => x.symbol === d.symbol).eta_minutes} minutes.</div>
      )}
      {run && <p className="fine pl-run">Latest analysis run #{run.id}: {run.status}{run.seconds != null ? `, took ${seconds(run.seconds)}` : ''}, code version {run.code_version}.</p>}

      <div className="pl-tl">
        {d.groups.map((g, gi) => (
          <section key={g.id} className="pl-sec">
            <h2><span>{String(gi + 1).padStart(2, '0')}</span> {g.title}</h2>
            <ol className="stg-list">
              {d.stages.filter((s) => s.group === g.id).map((s) => { n += 1; return <Stage key={s.id} s={s} n={n} open={isOpen(s.id)} setOpen={() => toggle(s.id)} /> })}
            </ol>
          </section>
        ))}
      </div>
      <p className="fine">{d.note}</p>
    </div>
  )
}
