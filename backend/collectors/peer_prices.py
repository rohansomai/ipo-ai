"""Live (delayed) prices for the listed peers a prospectus names, so the peer table can show today's price and P/E next to the printed ones.

Two steps, both through the polite client: find a peer's exchange symbol once by name search (kept in peer_ticker), then fetch its latest
price (peer_price). A symbol is accepted only when the search result's name matches the peer's name, and the page hides a price that is far from the
printed one, so a wrong match never shows as a fact."""
import json
import re
from datetime import datetime, timezone

SEARCH = "https://query1.finance.yahoo.com/v1/finance/search?q={q}&quotesCount=6&newsCount=0"
CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=3mo&interval=1d"
_NOISE = {"limited", "ltd", "private", "pvt", "india", "indian", "company", "co", "corporation", "corp", "the", "and", "of", "industries", "services"}


def name_norm(name):
    return re.sub(r"[^a-z0-9 ]", "", re.sub(r"\s+", " ", (name or "").lower().replace("&", " and "))).strip()


def _tokens(name):
    return {w for w in name_norm(name).split() if w not in _NOISE and len(w) > 1}


def pick_symbol(name, quotes):
    """The NSE symbol whose short name shares the peer's distinctive words, or None. Requires every distinctive word of the shorter name."""
    want = _tokens(name)
    if not want:
        return None
    for q in quotes:
        sym = q.get("symbol") or ""
        if not sym.endswith(".NS") or "-" in sym:
            continue
        have = _tokens(q.get("shortname") or q.get("longname") or "")
        small, big = (want, have) if len(want) <= len(have) else (have, want)
        # exchange short names abbreviate ("ENG.", "BUS FIN"): a word matches when it equals or begins the other's word
        if small and all(any(a == b or (len(a) >= 3 and b.startswith(a)) or (len(b) >= 3 and a.startswith(b)) for b in big) for a in small):
            return {"symbol": sym, "shortname": q.get("shortname") or q.get("longname")}
    return None


def parse_price(body):
    """Yahoo chart JSON -> {'price', 'prev_close', 'market_time'} or None. prev_close is the close before the latest candle."""
    res = json.loads(body)["chart"]["result"][0]
    meta, ts = res["meta"], res.get("timestamp") or []
    closes = [c for c in (res["indicators"]["quote"][0].get("close") or []) if c is not None]
    price = meta.get("regularMarketPrice")
    if price is None or not closes:
        return None
    prev = closes[-2] if len(closes) >= 2 else None
    when = datetime.fromtimestamp(meta["regularMarketTime"], timezone.utc).isoformat(timespec="seconds") if meta.get("regularMarketTime") else None
    out = {"price": float(price), "prev_close": float(prev) if prev else None, "market_time": when}
    out.update(trend(res))
    return out


def trend(res):
    """Price change over about 1 and 3 months and recent volume against the usual: {'ret_1m','ret_3m','vol_ratio','days'}. Each is None when
    there are too few trading days to say. vol_ratio = average of the last 10 days over the average of the 50 days before them."""
    q = res["indicators"]["quote"][0]
    rows = [(c, v) for c, v in zip(q.get("close") or [], q.get("volume") or []) if c is not None]
    closes = [c for c, _ in rows]
    vols = [v for _, v in rows if v is not None]
    n = len(closes)
    pct = lambda a, b: round((a / b - 1) * 100, 1) if b else None
    base = vols[-60:-10]
    ratio = round((sum(vols[-10:]) / 10) / (sum(base) / len(base)), 2) if len(vols) >= 40 and base and sum(base) else None
    return {"ret_1m": pct(closes[-1], closes[-22]) if n >= 22 else None, "ret_3m": pct(closes[-1], closes[0]) if n >= 55 else None,
            "vol_ratio": ratio, "days": n}


def refresh(conn, client, names, max_age_minutes=30, now=None, limit=60):
    """Resolve and price the given peer names. One failing peer never stops the rest. Returns (priced, failed)."""
    now = now or datetime.now(timezone.utc)
    stamp = now.isoformat(timespec="seconds")
    done = failed = 0
    for name in list(dict.fromkeys(names))[:limit]:
        key = name_norm(name)
        row = conn.execute("SELECT symbol, status FROM peer_ticker WHERE name_norm=?", (key,)).fetchone()
        if row is None:
            try:
                # the search returns nothing for some names written with 'Limited' or 'Ltd', so ask with the distinctive words only
                words = re.sub(r"(?i)\b(?:limited|ltd\.?|private|pvt\.?)\b", "", name).strip()
                quotes = json.loads(client.get(SEARCH.format(q=re.sub(r"\s+", "%20", words))))["quotes"]
                if not quotes:                                  # an empty answer may be throttling: try again next time, do not record 'none'
                    failed += 1
                    continue
                hit = pick_symbol(name, quotes)
            except Exception:                                   # noqa: BLE001
                failed += 1
                continue
            conn.execute("INSERT OR REPLACE INTO peer_ticker VALUES (?,?,?,?,?,?)", (key, name, hit["symbol"] if hit else None,
                                                                                       hit["shortname"] if hit else None, stamp, "ok" if hit else "none"))
            conn.commit()
            row = {"symbol": hit["symbol"] if hit else None, "status": "ok" if hit else "none"}
        if row["status"] != "ok":
            continue
        last = conn.execute("SELECT fetched_at FROM peer_price WHERE symbol=?", (row["symbol"],)).fetchone()
        if last and (now - datetime.fromisoformat(last["fetched_at"])).total_seconds() < max_age_minutes * 60:
            continue
        try:
            p = parse_price(client.get(CHART.format(sym=row["symbol"])))
        except Exception:                                       # noqa: BLE001
            p = None
        if not p:
            failed += 1
            continue
        conn.execute("INSERT OR REPLACE INTO peer_price VALUES (?,?,?,?,?)", (row["symbol"], p["price"], p["prev_close"], p["market_time"], stamp))
        conn.execute("INSERT OR REPLACE INTO peer_trend VALUES (?,?,?,?,?,?)", (row["symbol"], p["ret_1m"], p["ret_3m"], p["vol_ratio"], p["days"], stamp))
        conn.commit()
        done += 1
    return done, failed


def load_prices(conn, names):
    """{name_norm: {symbol, price, prev_close, market_time, fetched_at}} for the names that have a symbol and a price."""
    out = {}
    for name in names:
        key = name_norm(name)
        r = conn.execute("SELECT t.symbol, p.price, p.prev_close, p.market_time, p.fetched_at, r.ret_1m, r.ret_3m, r.vol_ratio FROM peer_ticker t "
                         "JOIN peer_price p ON p.symbol=t.symbol LEFT JOIN peer_trend r ON r.symbol=t.symbol WHERE t.name_norm=? AND t.status='ok'", (key,)).fetchone()
        if r:
            out[key] = dict(r)
    return out
