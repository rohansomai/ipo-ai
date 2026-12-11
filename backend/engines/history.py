"""Market trend and base rates from the stored history (pure functions; the caller reads the rows).

What this can and cannot say:
  - It knows how heavily past issues were subscribed at the close and how the Nifty moved. It does NOT know listing
    returns or application counts (no source we can fetch), so it cannot say what happened to the share price, and
    it cannot calibrate lots per application. Those stay as stated assumptions in engines/odds.py.
"""
from statistics import median

CATS = {"retail": "Retail", "snii": "Small NII", "bnii": "Big NII", "qib": "Institutions", "total": "Overall"}


def market_trend(closes):
    """closes: [(iso_day, close)] oldest first. -> dict with 5- and 20-trading-day change and a plain label, or None."""
    if len(closes) < 21:
        return None
    last = closes[-1][1]
    c5, c20 = (last / closes[-6][1] - 1) * 100, (last / closes[-21][1] - 1) * 100
    label = "rising" if c5 >= 0 and c20 >= 0 else "falling" if c5 < 0 and c20 < 0 else "mixed"
    return {"as_of": closes[-1][0], "change_5d_pct": round(c5, 2), "change_20d_pct": round(c20, 2), "label": label}


def times_by_issue(rows):
    """rows: iterable of (symbol, open_date, key, offered, bid) -> {(symbol, open_date): {key: times}}."""
    out = {}
    for sym, od, key, offered, bid in rows:
        if offered and bid is not None:
            out.setdefault((sym, od), {})[key] = bid / offered
    return out


def _pct(vals, q):
    s = sorted(vals)
    return s[min(len(s) - 1, int(q * (len(s) - 1) + 0.5))]


def base_rates(issues):
    """issues: {(symbol, open_date): {key: times}} -> per category: n, share fully subscribed, median, 10th and 90th percentile."""
    out = {}
    for key, name in CATS.items():
        vals = [v[key] for v in issues.values() if key in v]
        if len(vals) < 10:
            continue
        out[key] = {"name": name, "n": len(vals), "share_over_1x": round(sum(1 for x in vals if x > 1) / len(vals), 3),
                    "median": round(median(vals), 2), "p10": round(_pct(vals, .1), 2), "p90": round(_pct(vals, .9), 2)}
    return out


def rank(issues, key, x):
    """Share of past issues whose `key` subscription was below x (None when there is too little history)."""
    vals = [v[key] for v in issues.values() if key in v]
    return round(sum(1 for v in vals if v < x) / len(vals), 3) if len(vals) >= 10 and x is not None else None
