"""History for the base rates and the market-trend rule (plan Phase 4).

Three sources, each downloaded once and then only topped up:
  - NSE public-past-issues: every mainboard issue on record (dates, issue price, listing date)
  - NSE ipo-active-category per past issue: the final subscription by category (about 3 KB each)
  - Nifty 50 daily closes from Yahoo Finance (NSE's own index-history endpoint answers 503 to a plain client)
Not available from any source we can fetch without guessing: basis-of-allotment files (number of applications), listing prices.
"""
import json
from datetime import date, datetime, timezone

from collectors import nse, nse_parse as P
from collectors.http import save_snapshot

YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/%5ENSEI?range={rng}&interval=1d"
HISTORY_FROM = "2023-12-01"        # three years of subscriptions; older issues are listed but not fetched
KEYS = ("qib", "nii", "bnii", "snii", "retail", "total")


def _d(text):
    try:
        return datetime.strptime(text, "%d-%b-%Y").date().isoformat()
    except (TypeError, ValueError):
        return None


def parse_history(rows):
    """Mainboard rows of public-past-issues -> hist_ipo dicts (issue price and listing date only when stated)."""
    out = []
    for r in rows:
        if r.get("securityType") != "Equity" or not r.get("symbol"):
            continue
        price = P._first_number(r.get("issuePrice")) if r.get("issuePrice") not in (None, "-", "") else None
        out.append({"symbol": r["symbol"], "company": r.get("company"), "open_date": _d(r.get("ipoStartDate")),
                    "close_date": _d(r.get("ipoEndDate")), "listing_date": _d(r.get("listingDate")), "issue_price": price,
                    "issue_type": r.get("issueType")})
    return out


def load_past(conn, client):
    data, sid = nse._fetch_json(conn, client, "nse_past", nse.PAST)
    rows = parse_history(data)
    for r in rows:
        conn.execute("INSERT INTO hist_ipo(symbol, company, open_date, close_date, listing_date, issue_price, issue_type) "
                     "VALUES(:symbol,:company,:open_date,:close_date,:listing_date,:issue_price,:issue_type) "
                     "ON CONFLICT(symbol, open_date) DO UPDATE SET company=:company, close_date=:close_date, listing_date=:listing_date, "
                     "issue_price=:issue_price, issue_type=:issue_type", r)
    conn.commit()
    return len(rows)


def load_subscriptions(conn, client, limit=400, since=HISTORY_FROM, today=None):
    """Final subscription for past issues that closed on or after `since` and are not stored yet. Returns (stored, failed)."""
    today = (today or date.today()).isoformat()
    todo = conn.execute("SELECT symbol, open_date FROM hist_ipo WHERE close_date>=? AND close_date<? AND symbol||open_date NOT IN "
                        "(SELECT symbol||open_date FROM hist_sub) AND symbol||open_date NOT IN (SELECT symbol||open_date FROM hist_sub_miss) "
                        "ORDER BY close_date DESC LIMIT ?", (since, today, limit)).fetchall()
    ok = bad = 0
    for r in todo:
        try:
            data, _ = nse._fetch_json(conn, client, "nse_hist_sub", nse.ACTIVE_CAT.format(sym=r["symbol"]))
            parsed = P.parse_subscription(data)
        except Exception as e:                       # noqa: BLE001 - one bad issue must not stop the rest
            conn.execute("INSERT OR REPLACE INTO hist_sub_miss(symbol, open_date, reason) VALUES(?,?,?)", (r["symbol"], r["open_date"], str(e)[:200]))
            bad += 1
            continue
        if not parsed:
            conn.execute("INSERT OR REPLACE INTO hist_sub_miss(symbol, open_date, reason) VALUES(?,?,?)", (r["symbol"], r["open_date"], "empty"))
            bad += 1
            continue
        for row in parsed["rows"]:
            conn.execute("INSERT OR REPLACE INTO hist_sub(symbol, open_date, key, shares_offered, shares_bid) VALUES(?,?,?,?,?)",
                         (r["symbol"], r["open_date"], row["key"], row["shares_offered"], row["shares_bid"]))
        ok += 1
        conn.commit()
    conn.commit()
    return ok, bad


def parse_yahoo(body):
    res = json.loads(body)["chart"]["result"][0]
    stamps, closes = res["timestamp"], res["indicators"]["quote"][0]["close"]
    return [(datetime.fromtimestamp(t, timezone.utc).date().isoformat(), c) for t, c in zip(stamps, closes) if c is not None]


def load_nifty(conn, client, rng="3y"):
    url = YAHOO.format(rng=rng)
    body = client.get(url)
    rows = parse_yahoo(body)
    save_snapshot(conn, "yahoo_nifty", url, body)
    for d, c in rows:
        conn.execute("INSERT OR REPLACE INTO index_daily(index_name, day, close) VALUES('NIFTY50',?,?)", (d, c))
    conn.commit()
    return len(rows)


# ---------------------------------------------------------------- listing prices (Yahoo, one request per issue)
YAHOO_EQ = "https://query1.finance.yahoo.com/v8/finance/chart/{sym}.NS?period1={p1}&period2={p2}&interval=1d"


def parse_listing(body, listing_date):
    """Yahoo chart JSON -> dict of the first-day open and the closes on trading day 1, 5, 21 and 63 (day 1 = listing day), or None.
    Uses only candles on or after the listing date; a series that does not start on the listing date is rejected, so a stale or
    renamed symbol never produces a wrong 'listing price'."""
    res = json.loads(body)["chart"]["result"][0]
    ts, q = res["timestamp"], res["indicators"]["quote"][0]
    days = [(datetime.fromtimestamp(t, timezone.utc).date().isoformat(), o, c) for t, o, c in zip(ts, q["open"], q["close"]) if c is not None]
    days = [d for d in days if d[0] >= listing_date]
    if not days or days[0][0] != listing_date or days[0][1] is None:
        return None
    at = lambda n: days[n - 1][2] if len(days) >= n else None
    return {"list_open": days[0][1], "d1_close": at(1), "d5_close": at(5), "d21_close": at(21), "d63_close": at(63), "days_seen": len(days)}


def load_listings(conn, client, limit=400, since=HISTORY_FROM, today=None):
    from datetime import timedelta
    today = (today or date.today()).isoformat()
    todo = conn.execute("SELECT symbol, open_date, listing_date FROM hist_ipo WHERE listing_date IS NOT NULL AND listing_date>=? AND listing_date<? "
                        "AND symbol||open_date NOT IN (SELECT symbol||open_date FROM hist_listing) "
                        "AND symbol||open_date NOT IN (SELECT symbol||open_date FROM hist_listing_miss) ORDER BY listing_date DESC LIMIT ?",
                        (since, today, limit)).fetchall()
    ok = bad = 0
    for r in todo:
        ld = date.fromisoformat(r["listing_date"])
        p1 = int(datetime(ld.year, ld.month, ld.day, tzinfo=timezone.utc).timestamp()) - 86400
        p2 = p1 + 86400 * 135
        try:
            parsed = parse_listing(client.get(YAHOO_EQ.format(sym=r["symbol"], p1=p1, p2=p2)), r["listing_date"])
            reason = None if parsed else "series does not start on the listing date"
        except Exception as e:                      # noqa: BLE001 - one bad symbol must not stop the rest
            parsed, reason = None, f"{type(e).__name__}: {e}"[:200]
        if parsed:
            conn.execute("INSERT OR REPLACE INTO hist_listing(symbol, open_date, list_open, d1_close, d5_close, d21_close, d63_close, days_seen) "
                         "VALUES(?,?,?,?,?,?,?,?)", (r["symbol"], r["open_date"], *[parsed[k] for k in ("list_open", "d1_close", "d5_close", "d21_close", "d63_close", "days_seen")]))
            ok += 1
        else:
            conn.execute("INSERT OR REPLACE INTO hist_listing_miss(symbol, open_date, reason) VALUES(?,?,?)", (r["symbol"], r["open_date"], reason))
            bad += 1
        conn.commit()
    return ok, bad
