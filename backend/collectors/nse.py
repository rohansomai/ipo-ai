"""NSE collectors: calendar (open + upcoming), recent past issues, per-issue detail, live subscription, anchor files."""
import hashlib
import json
from datetime import datetime, timedelta, timezone

from app import services
from app.db import DATA
from collectors import nse_parse as P
from collectors.http import FetchError, PoliteClient, save_snapshot, shared_client

BASE = "https://www.nseindia.com"
CURRENT = f"{BASE}/api/ipo-current-issue"
UPCOMING = f"{BASE}/api/all-upcoming-issues?category=ipo"
PAST = f"{BASE}/api/public-past-issues"
ACTIVE_CAT = BASE + "/api/ipo-active-category?symbol={sym}"
MAX_ANCHOR_BYTES = 25 * 1024 * 1024
REFERER = f"{BASE}/market-data/all-upcoming-issues-ipo"

FIELDS = ["company", "board", "open_date", "close_date", "listing_date", "price_floor", "price_cap", "price_text",
          "issue_type", "issue_shares", "lot_size", "registrar", "lead_managers", "upi_cutoff", "issue_size_text",
          "rhp_url", "anchor_url", "nse_status"]


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def upsert_ipo(conn, row, snapshot_id=None, now=None, detail=False):
    """Insert or update. A newer non-empty value wins; an empty value never wipes what we already know."""
    now = now or now_iso()
    if not conn.execute("SELECT 1 FROM ipo WHERE symbol=?", (row["symbol"],)).fetchone():
        conn.execute("INSERT INTO ipo(symbol, company, board, first_seen, last_seen) VALUES (?,?,?,?,?)",
                     (row["symbol"], row["company"], row.get("board", "mainboard"), now, now))
    merge = [k for k in FIELDS if k not in ("company", "board")]
    sets = [f"{k}=COALESCE(?, {k})" for k in merge] + ["company=?", "last_seen=?"]
    vals = [row.get(k) for k in merge] + [row["company"], now]
    if detail:
        sets += ["detail_fetched_at=?", "detail_snapshot_id=?"]
        vals += [now, snapshot_id]
    elif snapshot_id:
        sets.append("source_snapshot_id=?")
        vals.append(snapshot_id)
    conn.execute(f"UPDATE ipo SET {', '.join(sets)} WHERE symbol=?", vals + [row["symbol"]])
    conn.commit()                    # never hold the write lock across the next network call


def _with_failures(msg, failed):
    return msg + (f"; failed: {', '.join(failed)}" if failed else "")


def run_logged(conn, name, fn):
    """Run one collector, log the outcome. A failure is recorded and never crashes the scheduler."""
    started = now_iso()
    cur = conn.execute("INSERT INTO collector_run(name, started_at) VALUES (?,?)", (name, started))
    run_id = cur.lastrowid
    conn.commit()
    try:
        rows, msg = fn()
        conn.execute("UPDATE collector_run SET finished_at=?, ok=1, rows=?, message=? WHERE id=?",
                     (now_iso(), rows, msg, run_id))
        ok = True
    except Exception as e:                       # noqa: BLE001 - recorded, shown on the dashboard
        conn.execute("UPDATE collector_run SET finished_at=?, ok=0, rows=0, message=? WHERE id=?",
                     (now_iso(), f"{type(e).__name__}: {e}"[:500], run_id))
        ok = False
    conn.commit()
    return ok


def _fetch_json(conn, client, source, url, referer=REFERER):
    body = client.get(url, referer=referer)
    data = json.loads(body)                      # a non-JSON reply (block page) is an error, not evidence
    sid, _ = save_snapshot(conn, source, url, body)
    return data, sid


def collect_calendar(conn, client):
    def work():
        n = 0
        data, sid = _fetch_json(conn, client, "nse_current", CURRENT)
        for row in P.parse_current(data):
            upsert_ipo(conn, row, sid)
            n += 1
        data, sid = _fetch_json(conn, client, "nse_upcoming", UPCOMING)
        for row in P.parse_upcoming(data):
            upsert_ipo(conn, row, sid)
            n += 1
        conn.commit()
        return n, "current + upcoming mainboard issues"
    return run_logged(conn, "calendar", work)


def collect_past(conn, client):
    def work():
        data, sid = _fetch_json(conn, client, "nse_past", PAST)
        rows = P.parse_past(data)
        recent = [r for r in rows if (r["close_date"] or "") >= _days_ago(120)]
        for row in recent:
            upsert_ipo(conn, row, sid)
        conn.commit()
        return len(recent), f"{len(recent)} mainboard issues from the last 120 days (of {len(rows)} on record)"
    return run_logged(conn, "past", work)


def collect_details(conn, client, symbols):
    def work():
        n, failed = 0, []
        for sym in symbols:
            url = f"{BASE}/api/ipo-detail?symbol={sym}&series=EQ"
            try:
                data, sid = _fetch_json(conn, client, "nse_detail", url,
                                           referer=f"{BASE}/market-data/issue-information?symbol={sym}&series=EQ")
            except FetchError:
                failed.append(sym)
                continue
            fields = P.parse_detail(data)
            row = conn.execute("SELECT company FROM ipo WHERE symbol=?", (sym,)).fetchone()
            upsert_ipo(conn, {"symbol": sym, "company": row["company"], **fields}, sid, detail=True)
            n += 1
        conn.commit()
        msg = _with_failures(f"{n} detail pages", failed)
        if failed and n == 0:
            raise FetchError(msg)
        return n, msg
    return run_logged(conn, "details", work)


def store_subscription(conn, symbol, parsed, snapshot_id=None, now=None):
    """Save one observation. Returns True if it is new (NSE re-serves the same figures between updates)."""
    now = now or now_iso()
    cur = conn.execute("INSERT OR IGNORE INTO subscription_obs(symbol, observed_at, source_text, fetched_at, snapshot_id) "
                       "VALUES (?,?,?,?,?)", (symbol, parsed["observed_at"], parsed["source_text"], now, snapshot_id))
    if cur.rowcount == 0:
        return False
    conn.executemany("INSERT INTO subscription_row(obs_id, sr_no, key, category_text, shares_offered, shares_bid) "
                     "VALUES (?,?,?,?,?,?)",
                     [(cur.lastrowid, r["sr_no"], r["key"], r["category_text"], r["shares_offered"], r["shares_bid"])
                      for r in parsed["rows"]])
    return True


def collect_subscription(conn, client, symbols):
    """Live bidding figures (NSE + BSE combined) for the issues that are open now."""
    def work():
        new, failed = 0, []
        for sym in symbols:
            try:
                data, sid = _fetch_json(conn, client, "nse_subscription", ACTIVE_CAT.format(sym=sym),
                                           referer=f"{BASE}/market-data/issue-information?symbol={sym}&series=EQ")
            except (FetchError, ValueError):
                failed.append(sym)
                continue
            parsed = P.parse_subscription(data)
            if parsed and store_subscription(conn, sym, parsed, sid):
                new += 1
            conn.commit()
        if failed and len(failed) == len(symbols):
            raise FetchError(f"no subscription data for: {', '.join(failed)}")
        return new, _with_failures(f"{new} new observations", failed)
    return run_logged(conn, "subscription", work)


def collect_anchors(conn, client, symbols):
    """Download the anchor-investor allotment file once per issue. Stored and linked only: NSE publishes it as a
    scanned image, so the investor names cannot be read by code without OCR."""
    def work():
        got, failed = 0, []
        for sym in symbols:
            row = conn.execute("SELECT anchor_url FROM ipo WHERE symbol=?", (sym,)).fetchone()
            if not row or not row["anchor_url"]:
                continue
            if conn.execute("SELECT 1 FROM anchor_file WHERE symbol=?", (sym,)).fetchone():
                continue
            try:
                body = client.get(row["anchor_url"], referer=REFERER, accept="*/*")
            except FetchError:
                failed.append(sym)
                continue
            if len(body) > MAX_ANCHOR_BYTES:
                failed.append(sym)
                continue
            d = DATA / "ipos" / sym.lower() / "anchor_raw"
            d.mkdir(parents=True, exist_ok=True)
            path = d / (row["anchor_url"].rstrip("/").rsplit("/", 1)[-1].split("?")[0][:80] or "anchor.bin")
            path.write_bytes(body)
            conn.execute("INSERT INTO anchor_file(symbol,url,fetched_at,sha256,path,size_bytes,note) VALUES (?,?,?,?,?,?,?)",
                         (sym, row["anchor_url"], now_iso(), hashlib.sha256(body).hexdigest(), str(path), len(body),
                          "scanned allotment letter; read with OCR when it is installed"))
            conn.commit()
            got += 1
        return got, _with_failures(f"{got} anchor files downloaded", failed)
    return run_logged(conn, "anchors", work)


def _days_ago(n):
    return (services.today_ist() - timedelta(days=n)).isoformat()


def refresh_all(conn, client: PoliteClient | None = None, today=None, detail_max_age_hours=6):
    """One full pass: calendar, past (if stale), details for issues that matter now."""
    client = client or shared_client()
    results = {"calendar": collect_calendar(conn, client)}
    last_past = conn.execute("SELECT finished_at FROM collector_run WHERE name='past' AND ok=1 ORDER BY id DESC LIMIT 1").fetchone()
    if not last_past or (datetime.now(timezone.utc) - datetime.fromisoformat(last_past["finished_at"])).total_seconds() > 24 * 3600:
        results["past"] = collect_past(conn, client)
    today = today or _days_ago(0)
    horizon = _days_ago(-14)
    cutoff = datetime.now(timezone.utc).timestamp() - detail_max_age_hours * 3600
    need = []
    for r in conn.execute("SELECT symbol, close_date, open_date, detail_fetched_at FROM ipo WHERE board='mainboard'"):
        closed = (r["close_date"] or "9999") < today
        relevant = (r["close_date"] or "") >= _days_ago(14) and (r["open_date"] or "9999") <= horizon
        # open and upcoming issues are refreshed every few hours; closed ones only once (their terms no longer change)
        stale = not r["detail_fetched_at"] or (not closed and datetime.fromisoformat(r["detail_fetched_at"]).timestamp() < cutoff)
        if relevant and stale:
            need.append(r["symbol"])
    if need:
        results["details"] = collect_details(conn, client, need)
    return results
