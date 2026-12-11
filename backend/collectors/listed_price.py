"""Daily candles of a newly listed issue (Yahoo Finance, delayed, unofficial), for the Technicals tab.

One request per issue through the polite client. The series is accepted only when its first candle is the listing day, so a renamed or reused
symbol never shows another company's prices. Nothing is stored for an issue we cannot confirm."""
import json
from datetime import date, datetime, timedelta, timezone

CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{sym}.NS?period1={p1}&period2={p2}&interval=1d"
STALE_MINUTES = 180


def parse_candles(body, listing_date):
    """Yahoo chart JSON -> list of candle dicts from the listing day on, or None when the series does not start on the listing day."""
    res = json.loads(body)["chart"]["result"][0]
    ts, q = res["timestamp"], res["indicators"]["quote"][0]
    rows = []
    for i, t in enumerate(ts):
        c = q["close"][i]
        if c is None:
            continue
        day = datetime.fromtimestamp(t, timezone.utc).date().isoformat()   # Yahoo stamps NSE candles at 03:45 UTC, the same calendar day
        if day < listing_date:
            continue
        rows.append({"day": day, "open": q["open"][i], "high": q["high"][i], "low": q["low"][i], "close": c, "volume": q["volume"][i]})
    if not rows or rows[0]["day"] != listing_date:
        return None
    return rows


def refresh(conn, client, symbol, listing_date, now=None):
    """Fetch and store candles. Returns (ok, message). A failure is recorded so the page can say why there is no chart."""
    now = now or datetime.now(timezone.utc)
    ld = date.fromisoformat(listing_date)
    p1 = int(datetime(ld.year, ld.month, ld.day, tzinfo=timezone.utc).timestamp()) - 86400
    p2 = int((now + timedelta(days=1)).timestamp())
    try:
        rows = parse_candles(client.get(CHART.format(sym=symbol, p1=p1, p2=p2)), listing_date)
        ok, msg = (True, f"{len(rows)} days") if rows else (False, "The price series does not start on the listing day, so it is not used.")
    except Exception as e:                      # noqa: BLE001 - a failed fetch must not break the page
        rows, ok, msg = None, False, f"{type(e).__name__}: {e}"[:200]
    if ok:
        conn.execute("DELETE FROM price_daily WHERE symbol=?", (symbol,))
        conn.executemany("INSERT INTO price_daily(symbol, day, open, high, low, close, volume) VALUES(?,?,?,?,?,?,?)",
                         [(symbol, r["day"], r["open"], r["high"], r["low"], r["close"], r["volume"]) for r in rows])
    conn.execute("INSERT OR REPLACE INTO price_fetch(symbol, fetched_at, ok, message) VALUES(?,?,?,?)",
                 (symbol, now.isoformat(timespec="seconds"), int(ok), msg))
    conn.commit()
    return ok, msg


def is_stale(conn, symbol, now=None, minutes=STALE_MINUTES):
    row = conn.execute("SELECT fetched_at FROM price_fetch WHERE symbol=?", (symbol,)).fetchone()
    if not row:
        return True
    now = now or datetime.now(timezone.utc)
    return (now - datetime.fromisoformat(row["fetched_at"])).total_seconds() > minutes * 60


def load(conn, symbol):
    return [dict(r) for r in conn.execute("SELECT day, open, high, low, close, volume FROM price_daily WHERE symbol=? ORDER BY day", (symbol,))]
