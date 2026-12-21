"""Grey-market premium (GMP), shown as information only. Nothing here feeds the signal, the planner or the verdict.

GMP is an unofficial price quoted in trades outside the exchange. Figures come from ipomaster.net (collectors/gmp_ipomaster.py) or are typed in
by the owner, each with its source and time. We show each reading as it is, with its age, and never average, merge or forecast from them.
"""
from datetime import datetime, timedelta, timezone

FRESH_HOURS = 24          # older than this is marked "older than a day"
HIDE_HOURS = 72           # older than this is not shown at all (it says nothing about today)
MAX_ABS_TIMES_CAP = 3     # a figure above 3x the top of the band (or below -3x) is refused as a typing mistake

WARNING = ("Unofficial. This price is quoted in trades outside the stock exchange. It is not from NSE, SEBI or the company, it is unregulated, "
           "it can be wrong or pushed by a few traders, and it says nothing certain about the listing price. We do not use it in any check, signal, plan or verdict.")


def _t(v):
    d = datetime.fromisoformat(v)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def check_entry(gmp_rs, price_cap):
    """Returns an error sentence, or None when the figure is acceptable."""
    if gmp_rs != gmp_rs or abs(gmp_rs) == float("inf"):
        return "That is not a number."
    if price_cap and abs(gmp_rs) > MAX_ABS_TIMES_CAP * price_cap:
        return f"That is more than {MAX_ABS_TIMES_CAP} times the top of the price band (Rs {price_cap:g}); it looks like a typing mistake."
    return None


def view(rows, price_cap, now=None):
    """rows: dicts with id, gmp_rs, source, observed_at (ISO). Latest reading per source, newest first; readings older than 72 h are left out."""
    now = now or datetime.now(timezone.utc)
    latest = {}
    for r in rows:
        k = r["source"].strip().lower()
        if k not in latest or _t(r["observed_at"]) > _t(latest[k]["observed_at"]):
            latest[k] = r
    out = []
    for r in sorted(latest.values(), key=lambda r: _t(r["observed_at"]), reverse=True):
        age = (now - _t(r["observed_at"])).total_seconds() / 3600
        if age > HIDE_HOURS:
            continue
        item = {"id": r["id"], "gmp_rs": r["gmp_rs"], "source": r["source"], "observed_at": r["observed_at"], "age_hours": round(max(age, 0), 1),
                "older_than_a_day": age > FRESH_HOURS, "pct_of_cap": None, "implied_price": None}
        if price_cap:
            item["pct_of_cap"] = round(100 * r["gmp_rs"] / price_cap, 1)
            item["implied_price"] = round(price_cap + r["gmp_rs"], 2)
        out.append(item)
    return {"available": bool(out), "readings": out, "price_cap": price_cap, "warning": WARNING,
            "how": "Each line is one source's figure as entered, with the time it was seen. The percentage is the figure divided by the top of the price band. "
                   "Sources often disagree; we show them side by side and never average them.",
            "hidden_after_hours": HIDE_HOURS}


def headlines(conn, now=None):
    """{symbol: newest current reading} for every issue that has one, for the page header and the Discover cards. Same rules as view():
    newest reading per source, nothing older than 72 h. `sources` says how many sources have a current figure (they may disagree)."""
    caps = {r["symbol"]: r["price_cap"] for r in conn.execute("SELECT symbol, price_cap FROM ipo")}
    by = {}
    for r in conn.execute("SELECT id, symbol, gmp_rs, source, observed_at FROM gmp_obs"):
        by.setdefault(r["symbol"], []).append(dict(r))
    out = {}
    for sym, rows in by.items():
        v = view(rows, caps.get(sym), now)
        if v["available"]:
            top = v["readings"][0]
            out[sym] = {k: top[k] for k in ("gmp_rs", "pct_of_cap", "implied_price", "source", "age_hours", "older_than_a_day")} | {"sources": len(v["readings"])}
    return out

