"""Price-based indicators for an issue after it lists, and the lock-in dates that decide when more shares can reach the market.

Pure functions. Candles are dicts {day, open, high, low, close, volume}, oldest first. An indicator that needs more trading days than we
have is None, never an estimate: a newly listed issue has little to show and the page says so.
"""
from datetime import date, timedelta
import calendar


def sma(closes, n):
    return round(sum(closes[-n:]) / n, 2) if len(closes) >= n else None


def rsi(closes, n=14):
    """Wilder's relative strength index over the last `n` periods; None with fewer than n+1 closes."""
    if len(closes) < n + 1:
        return None
    gains = losses = 0.0
    for a, b in zip(closes[:n], closes[1:n + 1]):
        d = b - a
        gains, losses = gains + max(d, 0), losses + max(-d, 0)
    ag, al = gains / n, losses / n
    for a, b in zip(closes[n:], closes[n + 1:]):
        d = b - a
        ag, al = (ag * (n - 1) + max(d, 0)) / n, (al * (n - 1) + max(-d, 0)) / n
    return 100.0 if al == 0 else round(100 - 100 / (1 + ag / al), 1)


def summary(rows, issue_price=None):
    """Latest price against the issue price and the averages, RSI, 52-week range and volume against its usual. None for what cannot be said."""
    if not rows:
        return None
    closes = [r["close"] for r in rows]
    last = closes[-1]
    pct = lambda a, b: round((a / b - 1) * 100, 1) if b else None            # noqa: E731
    s20, s50, s200 = sma(closes, 20), sma(closes, 50), sma(closes, 200)
    hi = max((r["high"] if r.get("high") is not None else r["close"]) for r in rows[-250:])
    lo = min((r["low"] if r.get("low") is not None else r["close"]) for r in rows[-250:])
    vols = [r["volume"] for r in rows if r.get("volume") is not None]
    base = vols[-60:-10]
    vol_ratio = round((sum(vols[-10:]) / 10) / (sum(base) / len(base)), 2) if len(vols) >= 40 and base and sum(base) else None
    return {"last": round(last, 2), "as_of": rows[-1]["day"], "days": len(rows), "first_open": rows[0].get("open"),
            "vs_issue_pct": pct(last, issue_price) if issue_price else None,
            "sma20": s20, "sma50": s50, "sma200": s200, "vs_sma50_pct": pct(last, s50) if s50 else None,
            "rsi14": rsi(closes), "hi52": round(hi, 2), "lo52": round(lo, 2), "from_hi_pct": pct(last, hi),
            "vol_ratio": vol_ratio, "short_history": len(rows) < 20}


def returns_since_listing(rows, issue_price):
    """Close after 1, 5, 21 and 63 trading days (day 1 = listing day) as a % of the issue price, for the table under the chart."""
    out = []
    for n in (1, 5, 21, 63):
        if len(rows) >= n and issue_price:
            out.append({"day": n, "date": rows[n - 1]["day"], "close": round(rows[n - 1]["close"], 2),
                        "vs_issue_pct": round((rows[n - 1]["close"] / issue_price - 1) * 100, 1)})
    return out


def _add_months(d, m):
    y, mo = divmod(d.month - 1 + m, 12)
    y, mo = d.year + y, mo + 1
    return date(y, mo, min(d.day, calendar.monthrange(y, mo)[1]))


def lockins(allotment, today=None):
    """Dates after which shares held back at the IPO may be sold, counted from the allotment date. These are the usual SEBI minimum periods for
    a mainboard issue; the prospectus governs and may state longer ones, so each row says so. `allotment` is an ISO date (an estimate until the
    registrar confirms it)."""
    if not allotment:
        return []
    a = date.fromisoformat(allotment)
    today = today or date.today()
    rows = [("Half of the anchor investors' shares", a + timedelta(days=30), "30 days after allotment"),
            ("The rest of the anchor investors' shares", a + timedelta(days=90), "90 days after allotment"),
            ("Pre-IPO shareholders other than promoters", _add_months(a, 6), "6 months after allotment"),
            ("Promoters' holding above the minimum contribution", _add_months(a, 6), "6 months after allotment"),
            ("Promoters' minimum contribution", _add_months(a, 18), "18 months after allotment")]
    return [{"what": w, "date": d.isoformat(), "rule": r, "days_away": (d - today).days, "passed": d <= today,
             "note": "Usual SEBI minimum. The prospectus governs; check it for this issue."} for w, d, r in rows]
