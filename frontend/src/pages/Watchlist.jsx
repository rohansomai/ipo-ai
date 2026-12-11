import IpoCard from '../components/IpoCard.jsx'
import { Empty, ErrorBox, Skeleton } from '../components/ui.jsx'
import { useApi } from '../lib/api.js'
import { useWatchlist } from '../lib/store.js'

export default function Watchlist() {
  const watch = useWatchlist()
  const { data, error, retry } = useApi('/api/ipos?tab=all', { interval: 60000 })
  const items = data ? data.ipos.filter((i) => watch.includes(i.symbol)) : []
  return (
    <div className="wrap page-pad">
      <div className="pg-head">
        <h1 className="h-serif">Your watchlist</h1>
        <p className="muted">{watch.length} tracked. Saved on this device only.</p>
      </div>
      {error && !data && <ErrorBox onRetry={retry} />}
      {!data && !error && <div className="grid">{[0, 1].map((k) => <div className="card" key={k}><Skeleton h={120} /></div>)}</div>}
      {data && items.length === 0 && (
        <Empty title="Nothing on your watchlist yet" body="Tap the star on any IPO to follow it. Its subscription and timing will show up here."
          action={<a className="btn primary" href="#/browse/open">Find IPOs to follow</a>} />
      )}
      {items.length > 0 && <div className="grid">{items.map((i) => <IpoCard key={i.symbol} ipo={i} />)}</div>}
    </div>
  )
}
