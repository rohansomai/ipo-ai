import { prefetch, useApi } from '../lib/api.js'
import { hrefIpo } from '../lib/router.js'
import { toast, toggleWatch, useWatchlist } from '../lib/store.js'
import { day, inr, priceBand, shortDay, timing } from '../lib/util.js'
import { Avatar, Icon, StatusPill } from './ui.jsx'
import { GmpTag } from './Gmp.jsx'

export const SUB_LABEL = { retail: 'Retail', snii: 'Small NII', bnii: 'Big NII', qib: 'Institutions', shareholder: 'Shareholders', employee: 'Employees', policyholder: 'Policyholders', total: 'Total' }

// Square-root scale so 1x is clearly visible even when a category is 40x subscribed.
const barW = (x) => Math.max(2, Math.sqrt(Math.min(x, 50) / 50) * 100)
const oneX = Math.sqrt(1 / 50) * 100

export function SubBars({ rows, keys = ['retail', 'snii', 'bnii', 'qib'], big = false }) {
  const by = Object.fromEntries(rows.map((r) => [r.key, r]))
  return (
    <div className={'subbars' + (big ? ' big' : '')}>
      {keys.filter((k) => by[k] && by[k].times != null).map((k) => {
        const x = by[k].times
        return (
          <div className="subrow" key={k}>
            <span className="sl">{SUB_LABEL[k]}</span>
            <span className="track" role="img" aria-label={`${SUB_LABEL[k]} ${x.toFixed(2)} times subscribed`}>
              <span className={'fill' + (x >= 1 ? ' over' : '')} style={{ width: barW(x) + '%' }} />
              <span className="mark" style={{ left: oneX + '%' }} />
            </span>
            <span className="sx">{x.toFixed(x >= 100 ? 0 : 2)}x</span>
          </div>
        )
      })}
    </div>
  )
}

export function WatchButton({ symbol, className = '' }) {
  const list = useWatchlist()
  const on = list.includes(symbol)
  const click = (e) => {
    e.preventDefault()
    e.stopPropagation()
    const r = toggleWatch(symbol)
    toast(r === 'added' ? 'Added to your watchlist' : 'Removed from watchlist')
  }
  return (
    <button className={'icon-btn watch ' + className + (on ? ' on' : '')} onClick={click} aria-pressed={on}
      aria-label={on ? 'Remove from watchlist' : 'Add to watchlist'} title={on ? 'In your watchlist' : 'Add to watchlist'}>
      <Icon name="star" fill={on} />
    </button>
  )
}

function CardSub({ ipo }) {
  const live = ipo.status === 'open'
  const { data: s } = useApi(`/api/ipos/${ipo.symbol}/subscription`, { interval: live ? 60000 : 0, enabled: live || ipo.status === 'closed' })
  if (!s) return <div className="subbars ghost" aria-hidden="true"><i /><i /><i /></div>
  if (!s.available) return <p className="card-note">Bidding numbers appear here once bidding starts.</p>
  return <SubBars rows={s.rows} keys={['retail', 'snii', 'bnii']} />
}

function Cell({ x }) {
  if (x == null) return <td className="num dim">—</td>
  return <td className={'num ' + (x >= 1 ? 'over' : 'under')}>{x.toFixed(x >= 100 ? 0 : 2)}x</td>
}

function Row({ ipo }) {
  const t = timing(ipo)
  const live = ipo.status === 'open' || ipo.status === 'closed'
  const { data: s } = useApi(`/api/ipos/${ipo.symbol}/subscription`, { interval: ipo.status === 'open' || ipo.bidding === 'final' ? 60000 : 0, enabled: live })
  const by = s?.available ? Object.fromEntries(s.rows.map((r) => [r.key, r.times])) : {}
  return (
    <tr onClick={() => { location.hash = hrefIpo(ipo.symbol) }} onMouseEnter={() => prefetch(`/api/ipos/${ipo.symbol}`)}>
      <td className="co">
        <a href={hrefIpo(ipo.symbol)} onClick={(e) => e.stopPropagation()}><Avatar name={ipo.company} size={32} /><span><b>{ipo.company}</b><small>{ipo.symbol}</small>{ipo.gmp && <GmpTag g={ipo.gmp} />}</span></a>
      </td>
      <td><span className={'when' + (t.urgent ? ' urgent' : '')}>{t.text}</span></td>
      <td className="num">{priceBand(ipo)}</td>
      <td className="num">{ipo.min_application_amount ? inr(ipo.min_application_amount) : '—'}</td>
      {live ? <><Cell x={by.retail} /><Cell x={by.snii} /><Cell x={by.bnii} /><Cell x={by.qib} /></> : <td className="num dim" colSpan={4}>{ipo.status === 'upcoming' ? 'Bidding not started' : `Listed ${day(ipo.listing_date)}`}</td>}
      <td className="star"><WatchButton symbol={ipo.symbol} /></td>
    </tr>
  )
}

export function IpoTable({ list }) {
  return (
    <div className="card tbl-card">
      <div className="tscroll">
        <table className="tbl ipo-tbl">
          <thead><tr><th>Company</th><th>When</th><th className="num">Price band</th><th className="num">1 lot</th>
            <th className="num">Retail</th><th className="num">Small NII</th><th className="num">Big NII</th><th className="num">Institutions</th><th /></tr></thead>
          <tbody>{list.map((i) => <Row key={i.symbol} ipo={i} />)}</tbody>
        </table>
      </div>
      <p className="fine pad">Times subscribed. Green means more bids than shares on offer.</p>
    </div>
  )
}

export default function IpoCard({ ipo }) {
  const t = timing(ipo)
  const warm = () => { prefetch(`/api/ipos/${ipo.symbol}`); if (ipo.status !== 'upcoming') prefetch(`/api/ipos/${ipo.symbol}/subscription`) }
  return (
    <article className={'card ipo-card' + (t.urgent ? ' urgent' : '')} onMouseEnter={warm} onFocus={warm}>
      <a className="card-link" href={hrefIpo(ipo.symbol)} aria-label={`${ipo.company}, ${t.text}`} />
      <div className="card-top">
        <Avatar name={ipo.company} />
        <div className="card-title">
          <h3>{ipo.company}</h3>
          <p>{ipo.symbol} · {ipo.issue_type || 'Mainboard IPO'}</p>
        </div>
        <WatchButton symbol={ipo.symbol} />
      </div>
      <div className="card-status">
        <StatusPill ipo={ipo} />
        <span className={'when' + (t.urgent ? ' urgent' : '')}>{t.text}</span>
      </div>
      {ipo.gmp && <div className="card-gmp"><GmpTag g={ipo.gmp} /></div>}
      <dl className="facts">
        <div><dt>Price band</dt><dd>{priceBand(ipo)}</dd></div>
        <div><dt>1 lot</dt><dd>{ipo.min_application_amount ? inr(ipo.min_application_amount) : '—'}</dd></div>
        <div><dt>Bidding</dt><dd>{ipo.open_date ? `${shortDay(ipo.open_date)} – ${shortDay(ipo.close_date)}` : '—'}</dd></div>
      </dl>
      {(ipo.status === 'open' || ipo.status === 'closed') && (
        <div className="card-sub">
          <div className="mini-h"><span>Subscribed</span><span className="muted">times bid</span></div>
          <CardSub ipo={ipo} />
        </div>
      )}
      {ipo.status === 'upcoming' && <p className="card-note">{ipo.price_band_announced ? `Bidding opens ${day(ipo.open_date)}.` : 'Price band not announced yet.'}</p>}
      {ipo.status === 'listed' && <p className="card-note">Started trading {day(ipo.listing_date)}.</p>}
      <div className="card-go">View details <Icon name="arrow" size={15} /></div>
    </article>
  )
}
