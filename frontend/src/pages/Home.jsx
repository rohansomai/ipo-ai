import { useEffect, useMemo, useState } from 'react'
import IpoCard, { IpoTable, SubBars } from '../components/IpoCard.jsx'
import { Empty, ErrorBox, Icon, Segmented, Skeleton, StatusPill } from '../components/ui.jsx'
import { useApi } from '../lib/api.js'
import { go, hrefIpo } from '../lib/router.js'
import { setPalette } from '../lib/store.js'
import { DEFAULT_SORT, SORTS, priceBand, range, timing } from '../lib/util.js'

const TABS = [
  { id: 'open', label: 'Open now' },
  { id: 'upcoming', label: 'Upcoming' },
  { id: 'closed', label: 'Closed' },
  { id: 'listed', label: 'Listed' },
]
const PAGE = 18

function Featured({ ipo }) {
  const { data: s } = useApi(`/api/ipos/${ipo.symbol}/subscription`, { interval: 60000 })
  const { data: o } = useApi(`/api/ipos/${ipo.symbol}/odds?accounts=1`, { interval: 60000 })
  const retail = o?.available ? o.categories.find((c) => c.category === 'retail') : null
  const t = timing(ipo)
  return (
    <a className="feat" href={hrefIpo(ipo.symbol)}>
      <div className="feat-h">
        <span className="feat-tag"><i className="live-dot" /> Live now</span>
        <span className={'when' + (t.urgent ? ' urgent' : '')}>{t.text}</span>
      </div>
      <h3>{ipo.company}</h3>
      <p className="feat-sub">{priceBand(ipo)} · 1 lot {ipo.min_application_amount ? '₹' + ipo.min_application_amount.toLocaleString('en-IN') : '—'}</p>
      {s?.available ? <SubBars rows={s.rows} keys={['retail', 'snii', 'bnii', 'qib']} /> : <div className="subbars ghost"><i /><i /><i /><i /></div>}
      {retail && (
        <div className="feat-odds">
          <span>Retail allotment chance</span>
          <b>{retail.kind === 'full' ? 'Full allotment so far' : range(retail.p_accounts_low, retail.p_accounts_high)}</b>
        </div>
      )}
      <span className="feat-go">See all chances <Icon name="arrow" size={15} /></span>
    </a>
  )
}

function Hero({ ipos, loading }) {
  const featured = useMemo(
    () => (ipos || []).filter((i) => i.status === 'open').sort(SORTS.closing.fn)[0],
    [ipos],
  )
  const open = (ipos || []).filter((i) => i.status === 'open')
  return (
    <section className="hero">
      <div className="wrap hero-in">
        <div className="hero-copy">
          <span className="eyebrow"><i className="live-dot" /> Live from NSE · Indian mainboard IPOs</span>
          <h1>Every IPO, read end to end.</h1>
          <p className="lede">
            Financials, peers, risk factors, live demand and your allotment chances, read from each prospectus and NSE.
            Every figure shows its page. We compare and explain; we do not tell you to buy or avoid.
          </p>
          <div className="hero-cta">
            <a className="btn primary lg" href="#/browse/open" onClick={(e) => { e.preventDefault(); document.getElementById('discover')?.scrollIntoView({ behavior: 'smooth' }) }}>
              {open.length ? `Browse ${open.length} open IPO${open.length === 1 ? '' : 's'}` : 'Browse IPOs'} <Icon name="arrow" size={18} />
            </a>
            <a className="btn ghost lg" href="#/plan"><Icon name="target" size={18} /> Plan my money</a>
          </div>
        </div>
        <div className="hero-side">
          {loading ? <div className="feat"><Skeleton h={22} w="60%" /><Skeleton h={14} w="40%" style={{ marginTop: 10 }} /><Skeleton h={90} style={{ marginTop: 18 }} /></div>
            : featured ? <Featured ipo={featured} />
            : <div className="feat quiet"><b>No IPO is open right now.</b><p>Upcoming issues are listed below.</p></div>}
        </div>
      </div>
    </section>
  )
}

function Discover({ ipos, error, retry, tabFromRoute }) {
  const counts = useMemo(() => {
    const c = { open: 0, upcoming: 0, closed: 0, listed: 0 }
    ;(ipos || []).forEach((i) => { c[i.status]++ })
    return c
  }, [ipos])
  const initial = tabFromRoute || (!ipos || counts.open ? 'open' : counts.upcoming ? 'upcoming' : 'closed')
  const [tab, setTab] = useState(initial)
  const [q, setQ] = useState('')
  const [sort, setSort] = useState(null)
  const [shown, setShown] = useState(PAGE)
  const [view, setViewState] = useState(() => localStorage.getItem('ipoai.view') || 'cards')
  const setView = (v) => { setViewState(v); try { localStorage.setItem('ipoai.view', v) } catch { /* private mode */ } }

  // follow the URL (stat tiles, shared links) and pick a sensible tab once data arrives
  useEffect(() => { if (tabFromRoute) setTab(tabFromRoute) }, [tabFromRoute])
  const [picked, setPicked] = useState(false)
  useEffect(() => {
    if (ipos && !picked && !tabFromRoute) { setTab(counts.open ? 'open' : counts.upcoming ? 'upcoming' : 'closed'); setPicked(true) }
  }, [ipos, picked, tabFromRoute, counts])
  useEffect(() => { setShown(PAGE); setSort(null) }, [tab, q])

  const sortKey = sort || DEFAULT_SORT[tab]
  const list = useMemo(() => {
    const needle = q.trim().toLowerCase()
    return (ipos || [])
      .filter((i) => i.status === tab && (!needle || i.company.toLowerCase().includes(needle) || i.symbol.toLowerCase().includes(needle)))
      .sort(SORTS[sortKey].fn)
  }, [ipos, tab, q, sortKey])

  const sortOptions = tab === 'upcoming' ? ['opening', 'name'] : tab === 'open' ? ['closing', 'name'] : ['recent', 'name']
  const tabs = TABS.map((t) => ({ ...t, count: ipos ? counts[t.id] : null }))
  const changeTab = (id) => { setTab(id); go(`/browse/${id}`) }

  return (
    <section id="discover" className="wrap discover">
      <div className="disc-bar">
        <Segmented options={tabs} value={tab} onChange={changeTab} label="IPO status" />
        <div className="disc-tools">
          <label className="field-search">
            <Icon name="search" size={16} />
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Filter by name" aria-label="Filter IPOs by name" />
          </label>
          <Segmented options={[{ id: 'cards', label: 'Cards' }, { id: 'table', label: 'Table' }]} value={view} onChange={setView} label="Layout" />
          <select className="select" value={sortKey} onChange={(e) => setSort(e.target.value)} aria-label="Sort">
            {sortOptions.map((k) => <option key={k} value={k}>{SORTS[k].label}</option>)}
          </select>
        </div>
      </div>

      {error && !ipos && <ErrorBox message="We couldn’t reach the server. Is it running?" onRetry={retry} />}
      {!ipos && !error && (
        <div className="grid">{[0, 1, 2].map((k) => <div className="card" key={k}><Skeleton h={44} w="70%" /><Skeleton h={14} w="40%" style={{ marginTop: 14 }} /><Skeleton h={64} style={{ marginTop: 16 }} /></div>)}</div>
      )}
      {ipos && list.length === 0 && (
        <Empty
          title={q ? `No IPO matches “${q}”` : tab === 'open' ? 'No IPO is open right now' : 'Nothing here yet'}
          body={q ? 'Try a shorter name or clear the filter.' : tab === 'open' ? 'Check what’s opening soon.' : undefined}
          action={!q && tab === 'open' ? <div className="row"><button className="btn primary" onClick={() => changeTab('upcoming')}>See upcoming</button></div> : q ? <button className="btn" onClick={() => setQ('')}>Clear filter</button> : null}
        />
      )}
      {ipos && list.length > 0 && (
        <>
          {view === 'table' ? <IpoTable list={list.slice(0, shown)} /> : <div className="grid">{list.slice(0, shown).map((i) => <IpoCard key={i.symbol} ipo={i} />)}</div>}
          {list.length > shown && <div className="more"><button className="btn" onClick={() => setShown((n) => n + PAGE)}>Show {Math.min(PAGE, list.length - shown)} more of {list.length - shown}</button></div>}
        </>
      )}
    </section>
  )
}

const COVERS = [
  ['financials', 'Financials', 'Revenue, profit, margins, ratios and cash flow, restated, with the page for each'],
  ['peers', 'Peers', 'The listed peers the company names, with live prices and P/E'],
  ['risks', 'Risks', 'Every risk factor in the prospectus, court cases by party, related parties'],
  ['technicals', 'Technicals', 'Demand during bidding, against past IPOs, and the market mood'],
  ['news', 'News', 'Recent headlines about the company'],
  ['chances', 'Your chances', 'Allotment odds by category, from live bids'],
  ['health', 'Health check', 'Colour-coded checks, each with the quote and page'],
  ['anchors', 'Anchors', 'Who the anchor investors are and their lock-ins'],
]

function Covers({ ipos }) {
  return (
    <section className="wrap covers" aria-labelledby="covers-h">
      <h2 id="covers-h">What every IPO page covers</h2>
      <dl className="covers-grid">
        {COVERS.map(([k, t, d]) => <div key={k}><dt>{t}</dt><dd>{d}</dd></div>)}
      </dl>
      <p className="fine">Putting money in? <a href="#/plan">Plan my money</a> spreads a budget across open IPOs. See <a href="#/history">how past IPOs fared</a>.</p>
    </section>
  )
}

export default function Home({ route }) {
  const { data, error, retry } = useApi('/api/ipos?tab=all', { interval: 60000 })
  const ipos = data?.ipos || null
  // stat tiles and shared /browse/… links land on the list, not the hero
  useEffect(() => { if (route.tab) document.getElementById('discover')?.scrollIntoView({ behavior: 'smooth' }) }, [route.tab])
  return (
    <>
      <Hero ipos={ipos} loading={!ipos && !error} />
      <Discover ipos={ipos} error={error} retry={retry} tabFromRoute={route.tab} />
      <Covers />
    </>
  )
}
