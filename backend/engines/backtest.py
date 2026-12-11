"""Backtest of the demand rule on past issues (pure functions).

What it can test: whether closing demand (known before listing) went with the listing result. What it cannot test: the
quality score (we have no checklist for old issues), so the "long-term" side of the signal is not backtested.
Returns are measured from the issue price. 'vs Nifty' is the Nifty's move from the last bidding day's close to the
close of the same trading day number after listing.
"""
from bisect import bisect_left
from statistics import median

HORIZONS = (("listing", "list_open", 0), ("day 1", "d1_close", 1), ("week 1", "d5_close", 5), ("month 1", "d21_close", 21), ("month 3", "d63_close", 63))


def _nifty_move(closes, days, close_date, listing_date, n):
    """Nifty % change from the close on/before close_date to the close n-1 trading days after the listing day (n=0: listing-day open unavailable)."""
    if n == 0:
        return None
    i0 = bisect_left(days, listing_date)
    ib = bisect_left(days, close_date)
    if ib >= len(days) or i0 + n - 1 >= len(days):
        return None
    base = closes[ib] if days[ib] <= close_date else closes[max(ib - 1, 0)]
    return (closes[i0 + n - 1] / base - 1) * 100


def build_rows(issues, listings, nifty):
    """issues: {(sym, open): {'issue_price', 'close_date', 'listing_date', 'times': {key: x}}}; listings: {(sym, open): row}; nifty: [(day, close)]."""
    days = [d for d, _ in nifty]
    closes = [c for _, c in nifty]
    out = []
    for k, i in issues.items():
        l = listings.get(k)
        if not l or not i["issue_price"]:
            continue
        r = {"symbol": k[0], "times": i["times"]}
        for name, col, n in HORIZONS:
            px = l[col]
            if px is None:
                continue
            ret = (px / i["issue_price"] - 1) * 100
            nm = _nifty_move(closes, days, i["close_date"], i["listing_date"], n)
            r[name] = {"ret": ret, "excess": None if nm is None else ret - nm}
        if "listing" in r:
            out.append(r)
    return out


def summarise(rows):
    res = {}
    for name, _, _ in HORIZONS:
        v = [r[name] for r in rows if name in r]
        if len(v) < 5:
            continue
        ex = [x["excess"] for x in v if x["excess"] is not None]
        res[name] = {"n": len(v), "share_up": round(sum(1 for x in v if x["ret"] > 0) / len(v), 3), "median_return": round(median(x["ret"] for x in v), 1),
                     "median_vs_nifty": round(median(ex), 1) if len(ex) >= 5 else None}
    return res


def by_group(rows, cfg):
    """Splits issues by the demand rule (strong = retail above strong_retail_x and institutions above strong_qib_x) and by retail-demand bands."""
    def strong(r):
        t = r["times"]
        return t.get("retail") is not None and t.get("qib") is not None and t["retail"] > cfg["strong_retail_x"] and t["qib"] > cfg["strong_qib_x"]
    groups = {"strong": [r for r in rows if strong(r) and r["times"]], "not_strong": [r for r in rows if not strong(r) and "retail" in r["times"]]}
    bands = {}
    for lo, hi, name in ((0, 1, "Retail under 1x"), (1, 5, "Retail 1x to 5x"), (5, 20, "Retail 5x to 20x"), (20, 1e9, "Retail over 20x")):
        bands[name] = [r for r in rows if r["times"].get("retail") is not None and lo <= r["times"]["retail"] < hi]
    return {"rule": {k: summarise(v) for k, v in groups.items()}, "bands": {k: summarise(v) for k, v in bands.items()}}
