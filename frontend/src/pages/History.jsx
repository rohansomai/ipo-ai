import { ErrorBox, Skeleton } from '../components/ui.jsx'
import { useApi } from '../lib/api.js'

const x = (n) => `${n.toFixed(2)}x`
const GROUPS = { strong: 'Strong demand (your rule)', not_strong: 'Not strong demand' }
const sgn = (n) => (n == null ? '—' : `${n > 0 ? '+' : ''}${n}%`)

function Outcomes({ title, groups, names }) {
  const rows = Object.entries(groups).flatMap(([k, byH]) => Object.entries(byH).map(([h, v]) => ({ k: names?.[k] || k, h, ...v })))
  if (!rows.length) return null
  return (
    <div className="tscroll">
      <table className="tbl">
        <caption>{title}</caption>
        <thead><tr><th>Group</th><th>When</th><th className="num">Issues</th><th className="num">Ended above issue price</th><th className="num">Median return</th><th className="num">Median vs Nifty</th></tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i}><td>{r.k}</td><td>{r.h}</td><td className="num">{r.n}</td><td className="num">{Math.round(r.share_up * 100)}%</td><td className="num">{sgn(r.median_return)}</td><td className="num">{sgn(r.median_vs_nifty)}</td></tr>)}</tbody>
      </table>
    </div>
  )
}

export default function History() {
  const { data: h, error, retry } = useApi('/api/history/summary')
  const { data: b } = useApi('/api/history/backtest')
  const { data: rv } = useApi('/api/review')
  const { data: vb } = useApi('/api/history/verdict-backtest')
  const { data: vl } = useApi('/api/history/verdict-backtest-longterm')
  return (
    <div className="wrap page-pad">
      <div className="pg-head">
        <h1 className="h-serif">How past IPOs were subscribed</h1>
        <p className="muted">Final subscription at the close for mainboard issues, from NSE. It shows what normal demand looks like, so a live figure can be put in context.</p>
      </div>
      {error && !h && <ErrorBox onRetry={retry} />}
      {!h && !error && <Skeleton h={200} />}
      {h && (
        <>
          <section className="card panel">
            <p><b>{h.issues}</b> issues{h.from ? `, opened ${h.from} to ${h.to}` : ''}.
              {h.market && <> The Nifty is <b>{h.market.label}</b>: {h.market.change_5d_pct > 0 ? '+' : ''}{h.market.change_5d_pct}% over 5 trading days, {h.market.change_20d_pct > 0 ? '+' : ''}{h.market.change_20d_pct}% over 20 (to {h.market.as_of}).</>}</p>
            <div className="tscroll">
              <table className="tbl">
                <thead><tr><th>Category</th><th className="num">Issues</th><th className="num">Fully subscribed</th><th className="num">Typical (median)</th><th className="num">Low (10th pct)</th><th className="num">High (90th pct)</th></tr></thead>
                <tbody>
                  {Object.values(h.rates).map((r) => (
                    <tr key={r.name}><td>{r.name}</td><td className="num">{r.n}</td><td className="num">{Math.round(r.share_over_1x * 100)}%</td>
                      <td className="num">{x(r.median)}</td><td className="num">{x(r.p10)}</td><td className="num">{x(r.p90)}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
          {b && b.issues > 0 && (
            <section className="card panel">
              <h2>Would the demand rule have helped? (back-test)</h2>
              <p className="muted">{b.issues} past issues with a listing price ({b.listing_prices_missing} could not be read). Returns are from the issue price; the first-day open stands in for the listing price.</p>
              <Outcomes title="By your demand rule" groups={b.rule} names={GROUPS} />
              <Outcomes title="By how heavily Retail was subscribed" groups={b.bands} />
              <ul className="plain">{b.not_tested.map((n, k) => <li key={k}>{n}</li>)}</ul>
              <p className="fine">{b.disclaimer}</p>
            </section>
          )}
          {vb && vb.issues > 0 && (
            <section className="card panel">
              <h2>Would the verdict's listing view have helped? (back-test)</h2>
              <p className="muted">{vb.issues} past issues, each labelled as it would have stood at the close of bidding ({vb.with_result} with a listing price). Nothing was tuned to the results.</p>
              <div className="tscroll">
                <table className="tbl">
                  <thead><tr><th>Label</th><th className="num">Issues</th><th className="num">Opened above issue price</th><th className="num">Median opening return</th><th className="num">Median vs Nifty, month 1</th></tr></thead>
                  <tbody>{Object.entries(vb.by_view).map(([k, v]) => (
                    <tr key={k}><td>{k}</td><td className="num">{v.n}</td>
                      <td className="num">{v.share_up == null ? 'too few' : `${Math.round(v.share_up * 100)}%`}</td>
                      <td className="num">{v.median_open_return == null ? '—' : sgn(v.median_open_return)}</td>
                      <td className="num">{v['month 1'] ? sgn(v['month 1'].median_vs_nifty) : '—'}</td></tr>))}</tbody>
                </table>
              </div>
              <p><b>Reading:</b> {vb.reading}</p>
              {vl && vl.analysed_and_listed != null && <p><b>Long-term view:</b> {vl.analysed_and_listed} analysed issues have listed, {vl.with_month3} with a 3-month result. {vl.reading}</p>}
              <ul className="plain">{vb.not_tested.map((n, k) => <li key={k}>{n}</li>)}</ul>
              <p className="fine">{vb.disclaimer}</p>
            </section>
          )}
          {rv && rv.issues.length > 0 && (
            <section className="card panel">
              <h2>Recent listings: did the signal match?</h2>
              <p className="muted">The rule matched the listing result (up or not) in {rv.went_with} of the last {rv.scored} issues. Settings: <a href="#/settings">change thresholds</a>.</p>
              <div className="tscroll">
                <table className="tbl">
                  <thead><tr><th>IPO</th><th>Listed</th><th>What it said</th><th className="num">Listing</th><th className="num">Day 1</th><th className="num">Month 1</th><th>Matched</th></tr></thead>
                  <tbody>{rv.issues.map((o) => (
                    <tr key={o.symbol + o.listing_date}>
                      <td><a href={`#/ipo/${o.symbol}`}>{o.company}</a><small>{o.source}</small></td><td>{o.listing_date}</td><td>{o.said}</td>
                      <td className="num">{sgn(o.listing_pct)}</td><td className="num">{sgn(o.day1_pct)}</td><td className="num">{sgn(o.month1_pct)}</td>
                      <td>{o.went_with == null ? '—' : o.went_with ? 'Yes' : 'No'}</td>
                    </tr>))}</tbody>
                </table>
              </div>
              <p className="fine">{rv.disclaimer}</p>
            </section>
          )}
          <section className="card panel"><h2>What this cannot tell you</h2>
            <ul className="plain">{h.not_available.map((n, k) => <li key={k}>{n}</li>)}</ul></section>
          <p className="fine">{h.disclaimer}</p>
        </>
      )}
    </div>
  )
}
