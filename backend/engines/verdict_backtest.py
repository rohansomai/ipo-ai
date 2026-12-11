"""Back-test of the verdict's listing view on past issues (docs/dashboard-review.md section 4.3, plan 24.4).

It runs the real rules (engines/report.py: demand, technicals, _listing_view) on each past issue using only what was known at the close of
bidding, then compares the label with what happened. Nothing here is tuned to the outcome: thresholds are the ones in engines/flags.py.

What it can test: the listing view's two inputs that exist for old issues, final QIB and retail demand, and the market (Nifty trend over 5 and
20 days before the close, the average opening return of the 10 listings before this one). What it cannot test: the long-term view (no
checklist exists for old issues) and the post-listing price checks, which are outcomes, not inputs. Rank of retail demand uses only issues
that closed earlier, so no issue is judged against its own future.
Pure functions; the caller reads the rows.
"""
from bisect import bisect_right
from statistics import median

from engines import backtest as B, flags as F, history as hist, report as R

LABELS = ["Supportive", "Mixed", "Weak", "Cannot judge"]
MIN_N = 5                       # fewer issues than this in a group: no figures are given


def _market(days, closes, close_date, prior_listings):
    """Nifty trend as of close_date, plus the average opening return of the (up to) 10 listings before it. None when the index history is short."""
    n = bisect_right(days, close_date)
    m = hist.market_trend(list(zip(days[:n], closes[:n])))
    if m and len(prior_listings) >= 5:
        last = prior_listings[-10:]
        m = dict(m, recent_n=len(last), recent_listing_pct=sum(last) / len(last))
    return m


def classify(times, market, prior_retail, T):
    """The listing view for one issue as it stood at the close. times: {'retail': x, 'qib': x}; prior_retail: retail multiples of earlier issues."""
    r = times.get("retail")
    bt = round(sum(1 for v in prior_retail if v < r) / len(prior_retail), 3) if r is not None and len(prior_retail) >= 10 else None
    tech = {"demand": [{"key": "qib", "x": times.get("qib")}, {"key": "retail", "x": r, "better_than": bt, "n": len(prior_retail)}], "market": market}
    state = {"status": "closed"}
    sections = []
    for name, items in (("Demand", R.demand(tech, state, T)), ("Technicals", R.technicals(tech, None, state, T))):
        s = F.summarize(items)
        sections.append({"name": name, "view": "listing", **s, "items": items})
    return R._listing_view(sections, state, T)


def build_rows(issues, listings, nifty, T=None):
    """issues: {(sym, open): {issue_price, close_date, listing_date, times}}; listings: {(sym, open): row}; nifty: [(day, close)].
    Returns one row per issue that has both a label and a listing result, oldest first."""
    T = T or F.thresholds()
    days, closes = [d for d, _ in nifty], [c for _, c in nifty]
    order = sorted((k for k, i in issues.items() if i.get("close_date") and i.get("listing_date")), key=lambda k: issues[k]["close_date"])
    out = []
    for k in order:
        i = issues[k]
        times = i["times"]
        if times.get("retail") is None and times.get("qib") is None:
            continue
        prior_retail = [issues[j]["times"]["retail"] for j in order if issues[j]["close_date"] < i["close_date"] and issues[j]["times"].get("retail") is not None]
        prior_open = [(listings[j]["list_open"] / issues[j]["issue_price"] - 1) * 100 for j in order
                      if issues[j]["listing_date"] <= i["close_date"] and j in listings and listings[j].get("list_open") and issues[j].get("issue_price")]
        v = classify(times, _market(days, closes, i["close_date"], prior_open), prior_retail, T)
        row = {"symbol": k[0], "close_date": i["close_date"], "view": v["view"], "coverage": v.get("coverage")}
        l = listings.get(k)
        if l and i.get("issue_price"):
            for name, col, n in B.HORIZONS:
                px = l.get(col)
                if px is None:
                    continue
                ret = (px / i["issue_price"] - 1) * 100
                nm = B._nifty_move(closes, days, i["close_date"], i["listing_date"], n)
                row[name] = {"ret": ret, "excess": None if nm is None else ret - nm}
        out.append(row)
    return out


def summarise(rows):
    """Per label: how many issues, and for those with a listing result the share that opened above the issue price, the median opening return,
    and the later horizons against the Nifty. Groups under MIN_N give counts only. "All issues" is the base rate to compare each label with."""
    res = {}
    for label in LABELS + ["All issues"]:
        grp = rows if label == "All issues" else [r for r in rows if r["view"] == label]
        scored = [r for r in grp if "listing" in r]
        e = {"n": len(grp), "n_with_result": len(scored)}
        if len(scored) >= MIN_N:
            e["share_up"] = round(sum(1 for r in scored if r["listing"]["ret"] > 0) / len(scored), 3)
            e["median_open_return"] = round(median(r["listing"]["ret"] for r in scored), 1)
            for name in ("day 1", "week 1", "month 1", "month 3"):
                v = [r[name] for r in scored if name in r]
                ex = [x["excess"] for x in v if x["excess"] is not None]
                if len(ex) >= MIN_N:
                    e[name] = {"n": len(ex), "median_vs_nifty": round(median(ex), 1)}
        res[label] = e
    return res


def verdict_on_result(summary):
    """One plain sentence on whether the labels sorted issues the right way round, or why that cannot be said."""
    s, w = summary.get("Supportive", {}), summary.get("Weak", {})
    if "median_open_return" not in s or "median_open_return" not in w:
        return "Too few issues in the Supportive or Weak group to say whether the labels separate good listings from bad ones."
    gap = round(s["median_open_return"] - w["median_open_return"], 1)
    if gap > 0 and s["share_up"] > w["share_up"]:
        return (f"Supportive issues opened {s['median_open_return']:+.1f}% (median) and {s['share_up']:.0%} were above the issue price; "
                f"Weak issues opened {w['median_open_return']:+.1f}% and {w['share_up']:.0%} were above it. The labels sorted them the right way round.")
    return (f"The labels did not separate the results: Supportive opened {s['median_open_return']:+.1f}% against {w['median_open_return']:+.1f}% for Weak. "
            "The listing view should not be relied on until the rules are reviewed.")


# ---- long-term view -------------------------------------------------------------------------------------------------------------------
# Only issues with a stored prospectus analysis can be labelled (the checklist needs the offer document), and only those that listed long
# enough ago have an outcome. Peers and News are left out of the replay: both read live prices and today's headlines, which would leak the
# result into the label. So the label here is the long-term view from Financials, Valuation, Risks and Governance alone.
PROSPECTUS_SECTIONS = ("Financials", "Valuation", "Risks", "Governance")
LONG_LABELS = ["Apply", "Wait", "Avoid", "Cannot judge"]


def long_view_from_prospectus(sections, T=None):
    T = T or F.thresholds()
    return R._long_view([s for s in sections if s["name"] in PROSPECTUS_SECTIONS], T)


def long_row(symbol, sections, listing, issue_price, close_date, listing_date, nifty, T=None):
    """One labelled issue with whatever outcome exists (month 1 and month 3 from the issue price, and against the Nifty)."""
    v = long_view_from_prospectus(sections, T)
    row = {"symbol": symbol, "view": v["view"], "coverage": v.get("coverage"), "why": v.get("why")}
    days, closes = [d for d, _ in nifty], [c for _, c in nifty]
    for name, col, n in B.HORIZONS:
        if name in ("month 1", "month 3") and listing and listing.get(col) is not None and issue_price:
            ret = (listing[col] / issue_price - 1) * 100
            nm = B._nifty_move(closes, days, close_date, listing_date, n)
            row[name] = {"ret": ret, "excess": None if nm is None else ret - nm}
    return row


def summarise_long(rows, horizon="month 3"):
    res = {}
    for label in LONG_LABELS + ["All issues"]:
        grp = rows if label == "All issues" else [r for r in rows if r["view"] == label]
        scored = [r for r in grp if horizon in r]
        e = {"n": len(grp), "n_with_result": len(scored)}
        if len(scored) >= MIN_N:
            e["share_up"] = round(sum(1 for r in scored if r[horizon]["ret"] > 0) / len(scored), 3)
            e["median_return"] = round(median(r[horizon]["ret"] for r in scored), 1)
            ex = [r[horizon]["excess"] for r in scored if r[horizon]["excess"] is not None]
            if len(ex) >= MIN_N:
                e["median_vs_nifty"] = round(median(ex), 1)
        res[label] = e
    return res
