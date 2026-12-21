"""The analysis queue as users see it: what is running, who waits, how long it usually takes (pure reads of the database)."""
from datetime import datetime, timezone
from statistics import median

from analysis import progress

DEFAULT_SECONDS = 120          # used until enough real runs exist to measure
TICK_MINUTES = 10
MAX_PER_TICK = 5


def _secs(a, b):
    return (datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds()


def typical_seconds(conn):
    """Median time of the last 20 real runs. Runs under 20 s were answered from the page cache, so they are not typical."""
    d = [_secs(r["started_at"], r["finished_at"]) for r in conn.execute(
        "SELECT started_at, finished_at FROM analysis_run WHERE status='done' AND finished_at IS NOT NULL ORDER BY id DESC LIMIT 60")]
    d = [x for x in d if x >= 20][:20]
    return round(median(d)) if len(d) >= 3 else DEFAULT_SECONDS


def build(conn, candidates, next_tick_at=None, scheduler_on=True, now=None):
    """candidates: symbols that still need analysis, in processing order (the running one may be among them)."""
    now = now or datetime.now(timezone.utc)
    names = {r["symbol"]: r["company"] for r in conn.execute("SELECT symbol, company FROM ipo")}
    typ = typical_seconds(conn)
    cur = progress.current()
    row = conn.execute("SELECT symbol, started_at FROM analysis_run WHERE status='running' ORDER BY id DESC LIMIT 1").fetchone()
    running = None
    if cur and cur["stage"] != "anchors" or row:
        sym = cur["symbol"] if cur else row["symbol"]
        stage = cur["stage"] if cur else "reading"
        started = datetime.fromisoformat(row["started_at"]) if row and row["symbol"] == sym else now
        running = {"symbol": sym, "company": names.get(sym, sym), "stage": stage, "stage_label": progress.STAGES.get(stage, stage),
                   "elapsed_s": round((now - started).total_seconds()), "typical_s": typ}
    anchor = cur["symbol"] if cur and cur["stage"] == "anchors" else None
    waiting = [s for s in candidates if not running or s != running["symbol"]]
    wait_next = 0
    if not running and next_tick_at:
        wait_next = max(0, (next_tick_at - now).total_seconds())
    queued = []
    for i, s in enumerate(waiting):
        busy = max(0, typ - running["elapsed_s"]) if running else 0
        eta = wait_next + busy + (i + 1) * typ + (TICK_MINUTES * 60 * (i // MAX_PER_TICK))
        queued.append({"symbol": s, "company": names.get(s, s), "position": i + 1, "eta_minutes": max(1, round(eta / 60))})
    return {"running": running, "anchor_reading": {"symbol": anchor, "company": names.get(anchor, anchor)} if anchor else None,
            "queued": queued, "typical_seconds": typ, "tick_minutes": TICK_MINUTES, "scheduler_on": scheduler_on,
            "next_tick_in_s": None if not next_tick_at else max(0, round((next_tick_at - now).total_seconds()))}
