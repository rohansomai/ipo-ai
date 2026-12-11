"""Which alerts are due. Each (issue, kind) is sent at most once, recorded in alert_sent."""
from datetime import datetime, time, timezone

from app import services
from alerts import telegram

OPENS_FROM = time(9, 0)              # "opens today" goes out from 9 am
LAST_DAY_FROM = time(10, 0)          # the morning of the closing day: still time to apply


def _x(rows, key):
    r = rows.get(key)
    t = services.times_subscribed(r["shares_offered"], r["shares_bid"]) if r else None
    return f"{t:.2f}x" if t is not None else "no figure yet"


def _already_sent(conn, symbol, kind):
    return conn.execute("SELECT 1 FROM alert_sent WHERE symbol=? AND kind=?", (symbol, kind)).fetchone() is not None


def alert_candidates(conn, now):
    """[(symbol, kind, text)] that apply right now, whether or not anyone has been told yet."""
    ist = now.astimezone(services.IST)
    today = ist.date().isoformat()
    out = []
    for r in conn.execute("SELECT * FROM ipo WHERE board='mainboard' AND (open_date=? OR close_date=?)", (today, today)):
        if r["open_date"] == today and ist.time() >= OPENS_FROM:
            out.append((r["symbol"], "opens_today", f"{r['company']} opens for bidding today ({r['price_text'] or 'price band awaited'}). "
                        "Open the dashboard to see the analysis."))
        if r["close_date"] == today and LAST_DAY_FROM <= ist.time() < services.BID_END:
            _, sub = services.latest_subscription(conn, r["symbol"])
            out.append((r["symbol"], "last_day", f"LAST DAY: {r['company']} closes at {services.BID_END.strftime('%I %p').lstrip('0').lower()} today. "
                        f"Times the shares on offer were bid for so far: Retail {_x(sub, 'retail')}, "
                        f"small NII {_x(sub, 'snii')}, big NII {_x(sub, 'bnii')}. Estimates only, not advice."))
    return out


def due_alerts(conn, now):
    """[(symbol, kind, text)] not yet sent to the owner's Telegram."""
    return [a for a in alert_candidates(conn, now) if not _already_sent(conn, a[0], a[1])]


def send_due(conn, now=None, post=None):
    """Send what is due. When Telegram is not configured nothing is recorded, so it fires once it is switched on."""
    now = now or datetime.now(timezone.utc)
    sent = 0
    for sym, kind, text in due_alerts(conn, now):
        if telegram.send(text, post):
            conn.execute("INSERT OR IGNORE INTO alert_sent(symbol, kind, sent_at) VALUES (?,?,?)",
                         (sym, kind, now.isoformat(timespec="seconds")))
            conn.commit()
            sent += 1
    return sent
