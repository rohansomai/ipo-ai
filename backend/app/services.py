"""Status, timetable, bidding windows and subscription lookups derived from stored rows."""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
RETAIL_LIMIT = 200_000          # a Retail application may not exceed ₹2 lakh


def today_ist(now=None):
    return (now or datetime.now(timezone.utc)).astimezone(IST).date()


def add_business_days(d: date, n: int) -> date:
    """Weekends skipped. Exchange holidays are NOT known here, so results are labelled estimates."""
    while n > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def status_of(row, today: date, now=None):
    """upcoming / open / closed / listed. An issue is open through the closing day until bidding ends at BID_END (5 pm IST) and 'closed' from
    then on, not from midnight. The time of day only counts when `today` is the real current day, so a date passed for another day is judged by date."""
    o = date.fromisoformat(row["open_date"]) if row["open_date"] else None
    c = date.fromisoformat(row["close_date"]) if row["close_date"] else None
    listing = date.fromisoformat(row["listing_date"]) if row["listing_date"] else None
    if o and o > today:
        return "upcoming"
    if o and c and o <= today <= c:
        n = (now or datetime.now(timezone.utc)).astimezone(IST)
        if today == c and today == n.date() and n.time() >= BID_END:
            return "closed"
        return "open"
    if listing and listing <= today:
        return "listed"
    if c and c < today:
        return "closed" if (today - c).days <= 14 else "listed"
    return "upcoming"


def timetable(row):
    """Allotment, refund and listing dates. The listing date from NSE wins when present; otherwise T+1, T+2, T+3."""
    if not row["close_date"]:
        return None
    t = date.fromisoformat(row["close_date"])
    est = {"allotment": add_business_days(t, 1), "refund": add_business_days(t, 2), "listing": add_business_days(t, 3)}
    out = {k: v.isoformat() for k, v in est.items()}
    out["listing_is_estimate"] = not row["listing_date"]
    if row["listing_date"]:
        out["listing"] = row["listing_date"]
    out["note"] = ("Allotment, refund and (if not yet announced by NSE) listing dates are estimates: "
                   "SEBI's T+3 timetable counted in working days, weekends skipped, exchange holidays not known.")
    return out


def view(row, today: date):
    r = dict(row)
    r["status"] = status_of(row, today)
    o = date.fromisoformat(row["open_date"]) if row["open_date"] else None
    c = date.fromisoformat(row["close_date"]) if row["close_date"] else None
    r["days_to_open"] = (o - today).days if o else None
    r["days_to_close"] = (c - today).days if c else None
    lot, cap = row["lot_size"], row["price_cap"]
    if lot and cap:
        r["min_application_amount"] = round(lot * cap)
        r["retail_max_lots"] = int(RETAIL_LIMIT // (lot * cap))
        r["retail_max_amount"] = round(r["retail_max_lots"] * lot * cap) if r["retail_max_lots"] else None
    else:
        r["min_application_amount"] = r["retail_max_lots"] = r["retail_max_amount"] = None
    r["price_band_announced"] = bool(row["price_cap"])
    r["timetable"] = timetable(row)
    r["bidding"] = bidding_state(row)
    return r


# ---------------------------------------------------------------- bidding window and polling
BID_START, BID_END = time(10, 0), time(17, 0)      # exchange bidding hours; the last day closes at 5 pm for Retail
FINAL_FROM, FINAL_UNTIL = time(17, 5), time(19, 0)  # closing figures usually appear a few minutes after 5 pm; retry until 7 pm
LAST_DAY_GAP_S, NORMAL_GAP_S = 5 * 60, 15 * 60


def bidding_state(row, now=None):
    """'live' (bids being taken right now), 'paused' (an open day but outside 10:00-17:00), 'final' (closing day,
    after the close), 'no' (not an issue day at all). Dates are IST."""
    now = (now or datetime.now(timezone.utc)).astimezone(IST)
    if not row["open_date"] or not row["close_date"]:
        return "no"
    o, c = date.fromisoformat(row["open_date"]), date.fromisoformat(row["close_date"])
    d, t = now.date(), now.time()
    if not (o <= d <= c):
        return "no"
    if d == c and t >= BID_END:
        return "final"
    return "live" if BID_START <= t < BID_END else "paused"


def subscription_poll_due(row, last_try_iso, now=None, have_final=False):
    """Whether subscription figures should be fetched now (last_try_iso = our last attempt for this issue).
    Every 15 min while bidding is live, every 5 min on the last day. After the close, every 5 min until the closing
    figures (an update stamped at or after 5 pm) are stored, giving up at 7 pm."""
    now = now or datetime.now(timezone.utc)
    last = datetime.fromisoformat(last_try_iso) if last_try_iso else None
    age = None if last is None else (now - last).total_seconds()
    st = bidding_state(row, now)
    if st == "live":
        last_day = row["close_date"] == now.astimezone(IST).date().isoformat()
        return age is None or age >= (LAST_DAY_GAP_S if last_day else NORMAL_GAP_S)
    if st == "final":
        t = now.astimezone(IST).time()
        if have_final or not (FINAL_FROM <= t < FINAL_UNTIL):
            return False
        return age is None or age >= LAST_DAY_GAP_S
    return False


# ---------------------------------------------------------------- latest subscription (shared by the API and alerts)
def times_subscribed(offered, bid):
    """How many times the shares on offer were bid for; None when either figure is missing."""
    return bid / offered if offered and bid is not None else None


def latest_subscription(conn, symbol):
    """(observation row as dict or None, {key: row dict}) for the newest figures NSE gave for this issue."""
    obs = conn.execute("SELECT * FROM subscription_obs WHERE symbol=? ORDER BY observed_at DESC LIMIT 1", (symbol,)).fetchone()
    if not obs:
        return None, {}
    rows = {r["key"]: dict(r) for r in conn.execute("SELECT * FROM subscription_row WHERE obs_id=? ORDER BY rowid", (obs["id"],))}
    return dict(obs), rows
