"""FastAPI app: reads the store, runs the collectors on a schedule, serves the dashboard."""
import json
import os
import threading
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.staticfiles import StaticFiles

from app import db, services
from alerts import rules as alert_rules
from collectors import nse
from collectors.http import shared_client
from analysis import anchor_job, anchors, checklist, industry, offer, pipeline, progress, queue as analysis_queue
from collectors import gmp_ipomaster, listed_price, news as news_feed, peer_prices
from engines import gmp as gmp_engine, lender_checks, pipeline_view
from engines import backtest, financials, flags as flags_engine, history as hist, industry_demand, odds, planner, report as report_engine, signal, technicals as tech_engine, verdict_backtest
from pydantic import BaseModel, Field

FRONTEND_DIST = db.ROOT / "frontend" / "dist"
BUSY_GAP_S, QUIET_GAP_S = 3600, 6 * 3600      # refresh gap when an issue is open or near, and when nothing is
_refresh_lock = threading.Lock()


def _minutes_since(ts):
    return None if not ts else round((datetime.now(timezone.utc) - datetime.fromisoformat(ts)).total_seconds() / 60, 1)


def collector_status(conn):
    out = {}
    for name in ("calendar", "past", "details", "subscription", "anchors", "anchors_read", "analysis"):
        ok = conn.execute("SELECT finished_at, rows, message FROM collector_run WHERE name=? AND ok=1 ORDER BY id DESC LIMIT 1", (name,)).fetchone()
        last = conn.execute("SELECT finished_at, ok, message FROM collector_run WHERE name=? ORDER BY id DESC LIMIT 1", (name,)).fetchone()
        out[name] = {"last_ok_at": ok["finished_at"] if ok else None, "age_minutes": _minutes_since(ok["finished_at"]) if ok else None,
                     "last_run_ok": bool(last["ok"]) if last and last["finished_at"] else None,   # None while one is running
                     "last_message": last["message"] if last else None,
                     "rows": ok["rows"] if ok else None}
    return out


def refresh_now():
    """One full collector pass. Skipped if another is already running."""
    if not _refresh_lock.acquire(blocking=False):
        return None
    try:
        conn = db.connect()
        try:
            out = nse.refresh_all(conn)
        finally:
            conn.close()
        gmp_tick()      # the refresh button also reads the GMP page (one request); a failure is logged and never stops the refresh
        return out
    finally:
        _refresh_lock.release()


def tick():
    """Called every few minutes. Decides whether a refresh is due: hourly when an issue is open or near, else every 6 h."""
    conn = db.connect()
    try:
        today = services.today_ist()
        rows = conn.execute("SELECT * FROM ipo WHERE board='mainboard'").fetchall()
        soon = (today + timedelta(days=7)).isoformat()
        busy = False
        for r in rows:
            st = services.status_of(r, today)
            if st == "open" or (st == "upcoming" and (r["open_date"] or "9999") <= soon):
                busy = True
                break
        # age is measured from the last attempt, successful or not, so a failing source is retried at the normal gap
        last = conn.execute("SELECT finished_at FROM collector_run WHERE name='calendar' AND finished_at IS NOT NULL ORDER BY id DESC LIMIT 1").fetchone()
        age = None if not last else (datetime.now(timezone.utc) - datetime.fromisoformat(last["finished_at"])).total_seconds()
        gap = BUSY_GAP_S if busy else QUIET_GAP_S
    finally:
        conn.close()
    if age is None or age >= gap:
        refresh_now()


_sub_lock = threading.Lock()
_analysis_lock = threading.Lock()
_last_try = {}                      # symbol -> ISO time of our last subscription attempt in this process


def subscription_tick():
    """Every minute: fetch live subscription for issues whose polling is due, then send any due alerts."""
    if not _sub_lock.acquire(blocking=False):
        return
    try:
        conn = db.connect()
        try:
            now = datetime.now(timezone.utc)
            due = []
            for r in conn.execute("SELECT * FROM ipo WHERE board='mainboard' AND open_date IS NOT NULL AND close_date IS NOT NULL"):
                if services.bidding_state(r, now) == "no":
                    continue
                last = conn.execute("SELECT MAX(fetched_at) m FROM subscription_obs WHERE symbol=?", (r["symbol"],)).fetchone()["m"]
                # our last attempt for THIS issue: the later of the last stored figures and the last try in this process,
                # so a feed that keeps returning the same figures is not hammered every minute
                last_try = max(filter(None, [last, _last_try.get(r["symbol"])]), default=None)
                final_from = datetime.combine(date.fromisoformat(r["close_date"]), services.BID_END, tzinfo=services.IST)
                have_final = conn.execute("SELECT 1 FROM subscription_obs WHERE symbol=? AND observed_at>=?",
                                          (r["symbol"], final_from.astimezone(timezone.utc).isoformat(timespec="seconds"))).fetchone() is not None
                if services.subscription_poll_due(r, last_try, now, have_final):
                    due.append(r["symbol"])
            if due:
                client = shared_client()
                for sym in due:
                    _last_try[sym] = now.isoformat(timespec="seconds")
                nse.collect_subscription(conn, client, due)
                nse.collect_anchors(conn, client, due)
                for sym in due:
                    log_signal(conn, sym)
                    log_verdict(conn, sym)
            alert_rules.send_due(conn, now)
        finally:
            conn.close()
    finally:
        _sub_lock.release()


def analysis_candidates(conn, today):
    """Issues worth analysing now (open, upcoming or recently closed) that have a prospectus link and no finished run."""
    horizon = (today - timedelta(days=14)).isoformat()
    rows = conn.execute("SELECT symbol FROM ipo WHERE board='mainboard' AND rhp_url IS NOT NULL "
                        "AND COALESCE(close_date, '9999') >= ? ORDER BY COALESCE(open_date, '9999')", (horizon,)).fetchall()
    return [r["symbol"] for r in rows if pipeline.needs_analysis(conn, r["symbol"])]


def analysis_tick(symbols=None):
    """Every 10 minutes: analyse one issue that needs it. Heavy work runs in a separate process."""
    if not _analysis_lock.acquire(blocking=False):
        return
    try:
        conn = db.connect()
        try:
            # anchor letters first: they appear the day before bidding opens and take under a minute to read
            anchors_todo = anchor_job.pending(conn) if anchors.ocr_available() and not symbols else []
            if anchors_todo:
                sym = anchors_todo[0]
                progress.set_stage(sym, "anchors")
                nse.run_logged(conn, "anchors_read", lambda: (1, f"{sym}: {anchor_job.read_one(conn, sym)}"))
            # work through the waiting issues one after another (never in parallel), up to MAX_PER_TICK per cycle
            todo = symbols or analysis_candidates(conn, services.today_ist())
            for sym in todo[:analysis_queue.MAX_PER_TICK]:
                nse.run_logged(conn, "analysis", lambda sym=sym: (1, f"{sym}: run {pipeline.analyze(conn, shared_client(), sym)}"))
        finally:
            progress.clear()
            conn.close()
    finally:
        _analysis_lock.release()


_peer_lock = threading.Lock()


def peer_price_tick():
    """Every 30 minutes: price the listed peers of issues that have not listed yet (their tables are the ones people look at)."""
    if not _peer_lock.acquire(blocking=False):
        return
    try:
        conn = db.connect()
        try:
            today = services.today_ist()
            names = []
            for ipo in conn.execute("SELECT * FROM ipo WHERE board='mainboard'").fetchall():
                if services.status_of(ipo, today) == "listed":
                    continue
                run = _latest_run(conn, ipo["symbol"])
                if not run or run["status"] != "done":
                    continue
                d = conn.execute("SELECT data_json FROM text_check WHERE run_id=? AND id='offer_data'", (run["id"],)).fetchone()
                pt = (json.loads(d["data_json"]) if d and d["data_json"] else {}).get("peer_table") or {}
                names += [p["name"] for p in pt.get("peers", [])]
            if names:
                nse.run_logged(conn, "peer_prices", lambda: (lambda r: (r[0], f"{r[0]} priced, {r[1]} failed"))(peer_prices.refresh(conn, shared_client(), names)))
        finally:
            conn.close()
    finally:
        _peer_lock.release()


_gmp_lock = threading.Lock()


def gmp_tick():
    """Every hour and on every manual refresh: one request for ipomaster.net's GMP page (it updates daily). Figures are stored as an unofficial, information-only source."""
    if not _gmp_lock.acquire(blocking=False):
        return
    try:
        conn = db.connect()
        try:
            nse.run_logged(conn, "gmp_ipomaster", lambda: (lambda r: (r[0], f"{r[0]} stored" + (f"; skipped: {r[1]}" if r[1] else "")))(gmp_ipomaster.refresh(conn, shared_client())))
        finally:
            conn.close()
    finally:
        _gmp_lock.release()


@asynccontextmanager
async def lifespan(app):
    sched = None
    if os.environ.get("IPO_NO_SCHEDULER") != "1":
        from apscheduler.schedulers.background import BackgroundScheduler
        c = db.connect()
        try:
            pipeline.mark_stale_runs(c)
        finally:
            c.close()
        sched = BackgroundScheduler(timezone="Asia/Kolkata")
        if os.environ.get("IPO_NO_ANALYSIS") != "1":  # heavy PDF work, skipped on small cloud hosts
            sched.add_job(analysis_tick, "interval", minutes=analysis_queue.TICK_MINUTES, id="analysis", next_run_time=datetime.now(timezone.utc) + timedelta(seconds=45),
                          max_instances=1, coalesce=True)
        sched.add_job(tick, "interval", minutes=5, next_run_time=datetime.now(timezone.utc), max_instances=1, coalesce=True)
        sched.add_job(peer_price_tick, "interval", minutes=30, next_run_time=datetime.now(timezone.utc) + timedelta(seconds=90), max_instances=1, coalesce=True)
        sched.add_job(gmp_tick, "interval", hours=1, next_run_time=datetime.now(timezone.utc) + timedelta(seconds=120), max_instances=1, coalesce=True)
        sched.add_job(subscription_tick, "interval", minutes=1, next_run_time=datetime.now(timezone.utc), max_instances=1, coalesce=True)
        sched.start()
    app.state.sched = sched
    yield
    if sched:
        sched.shutdown(wait=False)


app = FastAPI(title="IPO-AI", lifespan=lifespan)


@app.get("/api/queue")
def get_queue(request: Request):
    """What the analysis is doing now and who is waiting. Shown to users so a wait never looks like a failure."""
    conn = db.connect()
    try:
        sched = getattr(request.app.state, "sched", None)
        job = sched.get_job("analysis") if sched else None
        nxt = job.next_run_time if job else None
        return analysis_queue.build(conn, analysis_candidates(conn, services.today_ist()), nxt, scheduler_on=job is not None)
    finally:
        conn.close()


def _queue_now(conn, request):
    sched = getattr(request.app.state, "sched", None)
    job = sched.get_job("analysis") if sched else None
    return analysis_queue.build(conn, analysis_candidates(conn, services.today_ist()), job.next_run_time if job else None, scheduler_on=job is not None)


def _stages_for(conn, row, queue, today):
    st = services.status_of(row, today)
    return st, pipeline_view.build(conn, row, st, services.bidding_state(row), queue, pipeline.CODE_VERSION, pipeline.MAX_ATTEMPTS)


@app.get("/api/pipeline")
def pipeline_list(request: Request):
    """Every issue still in play (not listed, or listed in the last 10 days) with where its pipeline stands."""
    conn = db.connect()
    try:
        today = services.today_ist()
        queue = _queue_now(conn, request)
        horizon = (today - timedelta(days=10)).isoformat()
        out = []
        for row in conn.execute("SELECT * FROM ipo WHERE board='mainboard'").fetchall():
            st = services.status_of(row, today)
            if st == "listed" and (row["listing_date"] or "") < horizon:
                continue
            _, stages = _stages_for(conn, row, queue, today)
            out.append({"symbol": row["symbol"], "company": row["company"], "status": st, "open_date": row["open_date"], "close_date": row["close_date"],
                        "overview": pipeline_view.overview(stages), "strip": [{"id": s["id"], "status": s["status"]} for s in stages]})
        order = {"open": 0, "upcoming": 1, "closed": 2, "listed": 3}
        out.sort(key=lambda r: (order.get(r["status"], 9), r["open_date"] or ""))
        return {"ipos": out, "groups": [{"id": g, "title": t} for g, t in pipeline_view.GROUPS],
                "stage_titles": {c[0]: c[2] for c in pipeline_view.CATALOGUE}, "stage_groups": {c[0]: c[1] for c in pipeline_view.CATALOGUE}, "queue": queue}
    finally:
        conn.close()


@app.get("/api/pipeline/{symbol}")
def pipeline_detail(symbol: str, request: Request):
    conn = db.connect()
    try:
        row = conn.execute("SELECT * FROM ipo WHERE symbol=?", (symbol.upper(),)).fetchone()
        if not row:
            raise HTTPException(404, "Unknown symbol")
        today = services.today_ist()
        queue = _queue_now(conn, request)
        st, stages = _stages_for(conn, row, queue, today)
        run = conn.execute("SELECT id, status, code_version, started_at, finished_at, message FROM analysis_run WHERE symbol=? "
                           "ORDER BY (status IN ('done','empty')) DESC, id DESC LIMIT 1", (row["symbol"],)).fetchone()
        return {"symbol": row["symbol"], "company": row["company"], "status": st, "open_date": row["open_date"], "close_date": row["close_date"],
                "listing_date": row["listing_date"], "overview": pipeline_view.overview(stages), "stages": stages,
                "groups": [{"id": g, "title": t} for g, t in pipeline_view.GROUPS], "queue": queue,
                "run": dict(run, seconds=pipeline_view._secs(run["started_at"], run["finished_at"])) if run else None,
                "note": "Built from what is stored; nothing here changes any data. Times are UTC."}
    finally:
        conn.close()


@app.get("/api/health")
def health():
    conn = db.connect()
    try:
        cal = collector_status(conn)
        age = cal["calendar"]["age_minutes"]
        return {"now_ist": datetime.now(services.IST).isoformat(timespec="seconds"), "collectors": cal,
                "calendar_stale": age is None or age > 8 * 60,
                "ipo_count": conn.execute("SELECT COUNT(*) FROM ipo").fetchone()[0]}
    finally:
        conn.close()


@app.get("/api/ipos")
def list_ipos(tab: str = Query("open", pattern="^(open|upcoming|closed|listed|all)$"), board: str = "mainboard"):
    conn = db.connect()
    try:
        today = services.today_ist()
        rows = conn.execute("SELECT * FROM ipo WHERE board=?", (board,)).fetchall()
        views = [services.view(r, today) for r in rows]
        tags = gmp_engine.headlines(conn)
        for v in views:
            v["gmp"] = tags.get(v["symbol"])
        if tab != "all":
            views = [v for v in views if v["status"] == tab]
        reverse = tab in ("closed", "listed")
        views.sort(key=lambda v: (v["open_date"] or ""), reverse=reverse)
        return {"tab": tab, "board": board, "today": today.isoformat(), "count": len(views), "ipos": views}
    finally:
        conn.close()


@app.get("/api/ipos/{symbol}")
def get_ipo(symbol: str):
    conn = db.connect()
    try:
        row = conn.execute("SELECT * FROM ipo WHERE symbol=?", (symbol.upper(),)).fetchone()
        if not row:
            raise HTTPException(404, "Unknown symbol")
        v = services.view(row, services.today_ist())
        v["gmp"] = gmp_engine.headlines(conn).get(row["symbol"])
        snaps = {}
        for key in ("source_snapshot_id", "detail_snapshot_id"):
            if row[key]:
                s = conn.execute("SELECT id, source, url, fetched_at, sha256 FROM snapshot WHERE id=?", (row[key],)).fetchone()
                snaps[key] = dict(s) if s else None
        v["evidence"] = snaps
        return v
    finally:
        conn.close()


@app.get("/api/ipos/{symbol}/subscription")
def get_subscription(symbol: str):
    conn = db.connect()
    try:
        sym = symbol.upper()
        if not conn.execute("SELECT 1 FROM ipo WHERE symbol=?", (sym,)).fetchone():
            raise HTTPException(404, "Unknown symbol")
        obs, rows = services.latest_subscription(conn, sym)
        if not obs:
            return {"symbol": sym, "available": False}
        for r in rows.values():
            r["times"] = services.times_subscribed(r["shares_offered"], r["shares_bid"])
        history = [dict(h) for h in conn.execute(
            "SELECT o.observed_at, r.key, r.shares_offered, r.shares_bid FROM subscription_obs o JOIN subscription_row r ON r.obs_id=o.id "
            "WHERE o.symbol=? AND r.key IN ('retail','snii','bnii','qib','total') ORDER BY o.observed_at", (sym,))]
        for h in history:
            h["times"] = services.times_subscribed(h["shares_offered"], h["shares_bid"])
        return {"symbol": sym, "available": True, "observed_at": obs["observed_at"], "source_text": obs["source_text"],
                "fetched_at": obs["fetched_at"], "rows": list(rows.values()), "history": history}
    finally:
        conn.close()


@app.get("/api/ipos/{symbol}/odds")
def get_odds(symbol: str, accounts: int = Query(1, ge=1, le=20)):
    conn = db.connect()
    try:
        sym = symbol.upper()
        ipo = conn.execute("SELECT * FROM ipo WHERE symbol=?", (sym,)).fetchone()
        if not ipo:
            raise HTTPException(404, "Unknown symbol")
        obs, rows = services.latest_subscription(conn, sym)
        if not obs or not ipo["lot_size"] or not ipo["price_cap"]:
            return {"symbol": sym, "available": False,
                    "reason": "Needs live subscription figures, the lot size and the price band." }
        sub = {k: (rows[k]["shares_offered"], rows[k]["shares_bid"]) for k in ("retail", "snii", "bnii", "shareholder", "employee") if k in rows}
        cats = odds.compute_odds(sub, ipo["lot_size"], ipo["price_cap"], accounts)
        # figures during bidding are not final: "not oversubscribed yet" must never read as guaranteed allotment
        provisional = services.status_of(ipo, services.today_ist()) == "open" and services.bidding_state(ipo) != "final"
        for c in cats:
            c["provisional"] = provisional
            if provisional and c["kind"] == "full":
                c["note"] = "Not oversubscribed so far. Bidding is still open and this usually changes by the close."
        return {"symbol": sym, "available": True, "accounts": accounts, "provisional": provisional, "observed_at": obs["observed_at"],
                "price_used": ipo["price_cap"], "lot_size": ipo["lot_size"],
                "categories": cats,
                "scope_note": ("Shareholder and employee rows appear only when the prospectus reserves those quotas. "
                               "You must be eligible: a shareholder of the listed parent on the prospectus date, or an employee."),
                "disclaimer": "Estimates from shares bid, not application counts. Not investment advice."}
    finally:
        conn.close()


@app.get("/api/ipos/{symbol}/anchor")
def get_anchor(symbol: str):
    conn = db.connect()
    try:
        ipo = conn.execute("SELECT anchor_url FROM ipo WHERE symbol=?", (symbol.upper(),)).fetchone()
        if not ipo:
            raise HTTPException(404, "Unknown symbol")
        sym = symbol.upper()
        f = conn.execute("SELECT url, fetched_at, sha256, size_bytes, note FROM anchor_file WHERE symbol=?", (sym,)).fetchone()
        r = conn.execute("SELECT * FROM anchor_read WHERE symbol=?", (sym,)).fetchone()
        current = bool(f and r and r["sha256"] == f["sha256"] and r["status"] == "done")
        investors = [dict(x) for x in conn.execute(
            "SELECT serial, name, shares, pct_of_anchor, price, amount FROM anchor_investor WHERE symbol=? ORDER BY position",
            (sym,))] if current else []
        if not f:
            state = "none"
        elif current:
            state = "read" if r["ok"] else "incomplete"
        elif r and r["status"] == "failed" and r["sha256"] == f["sha256"] and r["attempts"] >= anchor_job.MAX_ATTEMPTS:
            state = "unreadable"
        else:
            state = "pending" if anchors.ocr_available() else "no_ocr"
        return {"symbol": sym, "url": ipo["anchor_url"], "stored": dict(f) if f else None, "state": state,
                "read": ({k: r[k] for k in ("ok", "total_shares", "sum_shares", "price", "message", "read_at")}
                         if current else None),
                "investors": investors,
                "note": "Read from NSE's scanned letter with free OCR. Names may have run-together words; "
                        "the share counts are checked against the total the letter states."}
    finally:
        conn.close()


def _latest_run(conn, symbol):
    return conn.execute("SELECT * FROM analysis_run WHERE symbol=? ORDER BY (status IN ('done','empty')) DESC, id DESC LIMIT 1", (symbol,)).fetchone()


@app.get("/api/ipos/{symbol}/analysis")
def get_analysis(symbol: str):
    conn = db.connect()
    try:
        sym = symbol.upper()
        ipo = conn.execute("SELECT symbol, rhp_url FROM ipo WHERE symbol=?", (sym,)).fetchone()
        if not ipo:
            raise HTTPException(404, "Unknown symbol")
        run = _latest_run(conn, sym)
        if not run:
            reason = ("The prospectus link is not published yet." if not ipo["rhp_url"]
                      else "The analysis has not run yet. It starts automatically within about ten minutes.")
            return {"symbol": sym, "available": False, "reason": reason}
        text = {r["id"]: {"colour": r["colour"], "value_text": r["value_text"], "reason": r["reason"],
                          "evidence": json.loads(r["evidence_json"])}
                for r in conn.execute("SELECT * FROM text_check WHERE run_id=?", (run["id"],))}
        # the offer split and the promoter stake after the IPO need today's price band, so they are worked out here
        data = conn.execute("SELECT data_json FROM text_check WHERE run_id=? AND id='offer_data'", (run["id"],)).fetchone()
        band = conn.execute("SELECT price_floor, price_cap FROM ipo WHERE symbol=?", (sym,)).fetchone()
        for it in offer.price_items(json.loads(data["data_json"]) if data and data["data_json"] else None,
                                    band["price_floor"] if band else None, band["price_cap"] if band else None):
            text[it["id"]] = it
        partial = None
        if run["sector"] == "bank_nbfc":
            partial = ("lender", "This company is a lender (an NBFC or bank). The financial checks here are built for companies "
                       "that make or sell things: for a lender, borrowing is the raw material and \"days to collect\" means "
                       "nothing, so those marks would mislead and are left out. Lender checks (bad loans, capital adequacy, "
                       "cost of funds) are planned for later. The checks read from the text below still apply.")
        elif run["status"] == "empty":
            partial = ("empty", "Code could not read the financial statements in this prospectus, so the financial checks are "
                       "missing. This happens when a prospectus lays its tables out in a way the reader does not know; it is "
                       "retried whenever the reader is improved. The checks read from the text below still apply.")
        if partial:
            ev = checklist.evaluate({}, [], text)
            ev = checklist.rescore([i for i in ev["items"] if i.get("kind")])
            return {"symbol": sym, "available": True, "status": partial[0], "note": partial[1], "run_id": run["id"],
                    "checklist": ev, "unverified_facts": 0, "basis": {}, "pages": {}, "warnings": [], "unit": None,
                    "scope_note": ("Litigation, customer, auditor and defaulter checks are read from the text by fixed rules, "
                                   "each with its quote. Items marked 'Read this page' are not judged by code."),
                    "disclaimer": "Read from the offer document by code. Not investment advice."}
        if run["status"] != "done":
            msg = {"running": "The analysis is running now.", "failed": "The last analysis attempt failed; it will be retried."}[run["status"]]
            return {"symbol": sym, "available": False, "status": run["status"], "reason": msg, "detail": run["message"]}
        facts = [dict(r) for r in conn.execute("SELECT metric, period, value, verified FROM fact WHERE run_id=?", (run["id"],))]
        ratios, flags = {}, {}
        for r in conn.execute("SELECT name, period, value_text, flag FROM metric_result WHERE run_id=?", (run["id"],)):
            if r["period"] == "":
                flags[r["name"]] = r["flag"]
            else:
                ratios.setdefault(r["name"], {})[r["period"]] = r["value_text"]
        ev = checklist.evaluate({"ratios": ratios, "flags": flags}, facts, text)
        unverified = conn.execute("SELECT COUNT(*) FROM fact WHERE run_id=? AND verified=0", (run["id"],)).fetchone()[0]
        doc = conn.execute("SELECT url, fetched_at FROM document WHERE id=?", (run["document_id"],)).fetchone()
        return {"symbol": sym, "available": True, "run_id": run["id"], "finished_at": run["finished_at"],
                "basis": json.loads(run["basis"] or "{}"), "unit": run["unit"], "periods": json.loads(run["periods_json"] or "[]"),
                "pages": json.loads(run["pages_json"] or "{}"), "warnings": json.loads(run["warnings_json"] or "[]"),
                "unverified_facts": unverified, "checklist": ev, "document": dict(doc) if doc else None,
                "ratios": ratios, "scope_note": ("Figures come from the restated financial statements. Litigation, customer, auditor and "
                                                 "defaulter checks are read from the text by fixed rules, each with its quote. Items marked "
                                                 "'Read this page' are not judged by code."),
                "disclaimer": "Read from the offer document by code, each figure checked against its page. Not investment advice."}
    finally:
        conn.close()


def _fin_extra(conn, run):
    row = conn.execute("SELECT data_json FROM text_check WHERE run_id=? AND id='fin_extra'", (run["id"],)).fetchone() if run else None
    return json.loads(row["data_json"]) if row and row["data_json"] else None


@app.get("/api/ipos/{symbol}/financials")
def get_financials(symbol: str):
    """The statements, ratios and value-at-the-price-band the page's Financials tab shows, from the same verified run as the checklist."""
    conn = db.connect()
    try:
        sym = symbol.upper()
        ipo = conn.execute("SELECT symbol, company, price_floor, price_cap FROM ipo WHERE symbol=?", (sym,)).fetchone()
        if not ipo:
            raise HTTPException(404, "Unknown symbol")
        run = _latest_run(conn, sym)
        if not run or run["status"] != "done":
            return {"symbol": sym, "available": False,
                    "reason": "The financial statements have not been read yet. They appear within about ten minutes of the prospectus being published."}
        facts = [dict(r) for r in conn.execute("SELECT metric, period, value, verified FROM fact WHERE run_id=?", (run["id"],))]
        periods = json.loads(run["periods_json"] or "[]")
        stmts = financials.build_statements(facts, run["unit"], periods)
        if not stmts:
            return {"symbol": sym, "available": False, "reason": "The statements in this prospectus could not be read into a table yet."}
        series = stmts.pop("series")
        lender = run["sector"] == "bank_nbfc"
        stmts["series"] = series
        perf = financials.performance_view(stmts, lender=lender)
        stmts.pop("series")
        ratios = {}
        for r in conn.execute("SELECT name, period, value_text FROM metric_result WHERE run_id=? AND period<>''", (run["id"],)):
            ratios.setdefault(r["name"], {})[r["period"]] = r["value_text"]
        data = conn.execute("SELECT data_json FROM text_check WHERE run_id=? AND id='offer_data'", (run["id"],)).fetchone()
        offer_data = json.loads(data["data_json"]) if data and data["data_json"] else None
        stmts["series"] = series
        val = financials.valuation(stmts, offer_data, ipo["price_cap"], lender=lender)
        pt0 = (offer_data or {}).get("peer_table") or {}
        if val.get("available") and val.get("peer_table", {}).get("status") == "ok":
            val["peer_table"] = financials.peer_table_view(pt0, val.get("pe"), val.get("pb"), prices=peer_prices.load_prices(conn, [p["name"] for p in pt0.get("peers", [])]))
        pt = (offer_data or {}).get("peer_table") or {}
        tag = industry.industry_tag(ipo["company"], [p["name"] for p in pt.get("peers", [])], (offer_data or {}).get("business_text"), lender=lender)
        stmts.pop("series")
        doc = conn.execute("SELECT url FROM document WHERE id=?", (run["document_id"],)).fetchone()
        return {"symbol": sym, "available": True, "lender": lender, "industry": tag["tag"], "industry_demand": industry_demand.industry_demand(conn, tag["tag"], exclude=sym), "statements": stmts, "performance": perf, "basis": json.loads(run["basis"] or "{}"),
                "pages": json.loads(run["pages_json"] or "{}"),
                "ratios": [] if lender else financials.build_ratios(ratios, stmts["periods"]),
                "extra": _fin_extra(conn, run),
                "revenue_splits": financials.revenue_split_view((_fin_extra(conn, run) or {}).get("splits"), series.get("revenue")),
                "gross_profit": financials.gross_profit_view((_fin_extra(conn, run) or {}).get("gross_lines"), series.get("revenue")),
                "valuation": val, "lender_kpis": (offer_data or {}).get("lender_kpis") if lender else None,
                "lender_checks": lender_checks.lender_checks(stmts, (offer_data or {}).get("lender_kpis"), flags_engine.thresholds()) if lender else None,
                "document_url": doc["url"] if doc else None,
                "note": ("This company is a lender, so margin, debt and cash ratios built for other businesses are left out." if lender else None),
                "disclaimer": "Read from the offer document by code, each figure checked against its page. Not investment advice."}
    finally:
        conn.close()


@app.get("/api/ipos/{symbol}/technicals")
def get_technicals(symbol: str):
    """Demand and market context: where this issue's bidding sits against past issues, and what the market has been doing."""
    conn = db.connect()
    try:
        sym = symbol.upper()
        if not conn.execute("SELECT 1 FROM ipo WHERE symbol=?", (sym,)).fetchone():
            raise HTTPException(404, "Unknown symbol")
        issues = hist.times_by_issue(conn.execute("SELECT symbol, open_date, key, shares_offered, shares_bid FROM hist_sub").fetchall())
        obs, rows = services.latest_subscription(conn, sym)
        d = signal.demand(rows if obs else None)
        base = hist.base_rates(issues)
        demand = []
        for key, name in (("retail", "Retail"), ("qib", "Institutions (QIB)"), ("nii", "Non-institutional")):
            x = d[key + "_x"]
            b = base.get(key)
            demand.append({"key": key, "name": name, "x": x, "better_than": hist.rank(issues, key, x) if b else None,
                           "median": b["median"] if b else None, "p10": b["p10"] if b else None, "p90": b["p90"] if b else None,
                           "n": b["n"] if b else None})
        closes = [(r["day"], r["close"]) for r in conn.execute("SELECT day, close FROM index_daily WHERE index_name='NIFTY50' ORDER BY day")]
        market = _with_recent(conn, hist.market_trend(closes))
        if market:
            market["series"] = [{"day": a, "close": b} for a, b in closes[-90:]]
            last = closes[-1][1]
            market["last"] = last
            hi = max(c for _, c in closes[-250:])
            market["from_high_pct"] = round((last / hi - 1) * 100, 1)
        return {"symbol": sym, "demand": demand, "observed_at": obs["observed_at"] if obs else None, "market": market,
                "disclaimer": "Context only. Heavy demand and a rising market have not guaranteed a listing gain."}
    finally:
        conn.close()


@app.get("/api/ipos/{symbol}/price")
def get_price(symbol: str):
    """Price after listing (delayed, unofficial) with averages, RSI, range and volume, plus the lock-in dates for any issue with a timetable."""
    conn = db.connect()
    try:
        sym = symbol.upper()
        ipo = conn.execute("SELECT * FROM ipo WHERE symbol=?", (sym,)).fetchone()
        if not ipo:
            raise HTTPException(404, "Unknown symbol")
        today = services.today_ist()
        status = services.status_of(ipo, today)
        tt = services.timetable(ipo)
        lock = tech_engine.lockins(tt["allotment"] if tt else None, today)
        out = {"symbol": sym, "status": status, "lockins": lock, "lockin_note": "Counted from an estimated allotment date until the registrar confirms it."}
        if status != "listed" or not ipo["listing_date"]:
            return {**out, "available": False, "reason": "The share has not started trading yet. Price indicators appear after listing."}
        if listed_price.is_stale(conn, sym):
            try:
                listed_price.refresh(conn, shared_client(), sym, ipo["listing_date"])
            except Exception:                                  # noqa: BLE001
                pass
        rows = listed_price.load(conn, sym)
        if not rows:
            f = conn.execute("SELECT message FROM price_fetch WHERE symbol=?", (sym,)).fetchone()
            return {**out, "available": False, "reason": f"No price history could be confirmed ({f['message'] if f else 'not fetched yet'})."}
        s = tech_engine.summary(rows, ipo["price_cap"])
        return {**out, "available": True, "summary": s, "series": [{"day": r["day"], "close": r["close"], "volume": r["volume"]} for r in rows[-250:]],
                "returns": tech_engine.returns_since_listing(rows, ipo["price_cap"]), "issue_price": ipo["price_cap"],
                "note": "Delayed prices from Yahoo Finance, not an official feed. " + ("Fewer than 20 trading days so far, so the averages and RSI are mostly blank by design." if s["short_history"] else "")}
    finally:
        conn.close()


@app.get("/api/ipos/{symbol}/news")
def get_news(symbol: str):
    """Headlines about the company from a public feed, refreshed when older than six hours. Headlines and links only; no sentiment score."""
    conn = db.connect()
    try:
        sym = symbol.upper()
        ipo = conn.execute("SELECT symbol, company FROM ipo WHERE symbol=?", (sym,)).fetchone()
        if not ipo:
            raise HTTPException(404, "Unknown symbol")
        if news_feed.is_stale(conn, sym):
            try:
                news_feed.refresh(conn, shared_client(), sym, ipo["company"])
            except Exception:                                  # noqa: BLE001
                pass
        return {"symbol": sym, **news_feed.summary(conn, sym)}
    finally:
        conn.close()


def _report_for(conn, sym):
    ipo = conn.execute("SELECT * FROM ipo WHERE symbol=?", (sym,)).fetchone()
    today = services.today_ist()
    close = date.fromisoformat(ipo["close_date"]) if ipo["close_date"] else None
    state = {"status": services.status_of(ipo, today), "last_day": bool(close and today >= close)}
    safe = lambda fn: (lambda: fn(sym))                        # noqa: E731
    parts = {}
    for key, fn in (("analysis", get_analysis), ("fin", get_financials), ("risk", get_risks), ("tech", get_technicals), ("news", get_news)):
        try:
            parts[key] = fn(sym)
        except HTTPException:
            raise
        except Exception:                                      # noqa: BLE001 - one broken reader must not blank the whole report
            import logging
            logging.getLogger("ipoai").exception("report part %s failed for %s", key, sym)
            parts[key] = None
    price = None
    if state["status"] == "listed":
        try:
            price = get_price(sym)
        except Exception:                                      # noqa: BLE001
            price = None
    sections = report_engine.build(parts["analysis"], parts["fin"], parts["risk"], parts["tech"], price, parts["news"], state)
    return state, sections


@app.get("/api/ipos/{symbol}/report")
def get_report(symbol: str):
    """Eight section report cards in one flag format, the right / needs a look / wrong lists and, in personal mode, the rule-based verdict."""
    conn = db.connect()
    try:
        sym = symbol.upper()
        if not conn.execute("SELECT 1 FROM ipo WHERE symbol=?", (sym,)).fetchone():
            raise HTTPException(404, "Unknown symbol")
        state, sections = _report_for(conn, sym)
        public = os.environ.get("IPO_PUBLIC_MODE") == "1"
        out = {"symbol": sym, "state": state, "sections": sections, "lists": report_engine.lists(sections), "mode": "public" if public else "personal",
               "thresholds": report_engine.F.thresholds(), "risk_summary": report_engine.risk_summary(sections),
               "note": "Every cut-off is our own rule of thumb, shown beside the result. Not readable is never counted as good or as a flag; it lowers coverage."}
        if public:
            out["verdict"] = None
            out["verdict_note"] = "The verdict is switched off in public mode until a legal opinion is in."
        else:
            out["verdict"] = report_engine.verdict(sections, state)
            ipo = conn.execute("SELECT * FROM ipo WHERE symbol=?", (sym,)).fetchone()
            sig, _ = _signal_for(conn, ipo)
            out["verdict"]["own_rules"] = report_engine.compare_signal(sig, out["verdict"])
        return out
    finally:
        conn.close()


def log_verdict(conn, symbol):
    """Writes the verdict to verdict_log when its headline or views change. Never raises."""
    try:
        if os.environ.get("IPO_PUBLIC_MODE") == "1" or not conn.execute("SELECT 1 FROM ipo WHERE symbol=?", (symbol,)).fetchone():
            return
        state, sections = _report_for(conn, symbol)
        v = report_engine.verdict(sections, state)
        key = (v["headline"], v["long_term"]["view"], v["listing"]["view"])
        last = conn.execute("SELECT headline, long_view, listing_view FROM verdict_log WHERE symbol=? ORDER BY id DESC LIMIT 1", (symbol,)).fetchone()
        if last and (last["headline"], last["long_view"], last["listing_view"]) == key:
            return
        fired = [f"{d['section']}: {d['name']} = {d['status']}" for d in v["drivers"]]
        conn.execute("INSERT INTO verdict_log(symbol, logged_at, headline, long_view, listing_view, coverage, fired_json) VALUES(?,?,?,?,?,?,?)",
                     (symbol, datetime.now(timezone.utc).isoformat(timespec="seconds"), *key, v["long_term"]["coverage"], json.dumps(fired)))
        conn.commit()
    except Exception:                                          # noqa: BLE001
        import logging
        logging.getLogger("ipoai").exception("verdict log failed for %s", symbol)


@app.get("/api/ipos/{symbol}/verdict-log")
def get_verdict_log(symbol: str):
    conn = db.connect()
    try:
        rows = conn.execute("SELECT logged_at, headline, long_view, listing_view, coverage, fired_json FROM verdict_log WHERE symbol=? ORDER BY id DESC LIMIT 50",
                            (symbol.upper(),)).fetchall()
        return {"symbol": symbol.upper(), "log": [{**{k: r[k] for k in ("logged_at", "headline", "long_view", "listing_view", "coverage")},
                                                   "fired": json.loads(r["fired_json"] or "[]")} for r in rows]}
    finally:
        conn.close()


def _risk_extra(conn, run):
    row = conn.execute("SELECT data_json FROM text_check WHERE run_id=? AND id='risk_extra'", (run["id"],)).fetchone() if run else None
    return json.loads(row["data_json"]) if row and row["data_json"] else None


@app.get("/api/ipos/{symbol}/risks")
def get_risks(symbol: str):
    """The risk factors the prospectus prints, as headings with page numbers, grouped and counted. Nothing is judged or scored."""
    conn = db.connect()
    try:
        sym = symbol.upper()
        if not conn.execute("SELECT 1 FROM ipo WHERE symbol=?", (sym,)).fetchone():
            raise HTTPException(404, "Unknown symbol")
        run = _latest_run(conn, sym)
        row = conn.execute("SELECT data_json FROM text_check WHERE run_id=? AND id='risk_factors'", (run["id"],)).fetchone() if run else None
        d = json.loads(row["data_json"]) if row and row["data_json"] else None
        if not d or d.get("status") != "read":
            return {"symbol": sym, "available": False, "extra": _risk_extra(conn, run),
                    "reason": "The risk factors have not been read from this prospectus yet." if not run or run["status"] != "done"
                    else "We could not read the risk factors section of this prospectus. Open the offer document to read it."}
        risks = d["risks"]
        by_category, by_group = {}, {"Internal": 0, "External": 0, "Other": 0}
        for r in risks:
            by_category[r["category"]] = by_category.get(r["category"], 0) + 1
            g = (r.get("group") or "").lower()
            by_group["Internal" if "internal" in g else "External" if "external" in g else "Other"] += 1
        extra = _risk_extra(conn, run)
        return {"symbol": sym, "available": True, "extra": extra, "count": len(risks), "pages": [d["first_page"], d["last_page"]],
                "by_category": by_category, "by_group": by_group, "specific": sum(1 for r in risks if r.get("specific")),
                "complete": d.get("complete"), "printed_count": d.get("printed_count"), "missing_numbers": d.get("missing_numbers", []),
                "risks": [{"n": r["n"], "printed": r["printed"], "page": r["page"], "heading": r["heading"], "category": r["category"],
                           "specific": r["specific"], "sample": r["sample"], "body": r.get("body", "")} for r in risks],
                "note": "Headings are read from the prospectus by code and sorted by keyword. A risk marked specific names a figure or a fact "
                        "about this company; the number of risks says nothing about how risky the company is."}
    finally:
        conn.close()


@app.get("/api/ipos/{symbol}/evidence")
def get_evidence(symbol: str):
    conn = db.connect()
    try:
        sym = symbol.upper()
        run = _latest_run(conn, sym)                            # the same run the checklist is built from
        if run and run["status"] != "done":
            run = None
        if not run:
            if not conn.execute("SELECT 1 FROM ipo WHERE symbol=?", (sym,)).fetchone():
                raise HTTPException(404, "Unknown symbol")
            return {"symbol": sym, "available": False}
        facts = [dict(r) for r in conn.execute(
            "SELECT metric, period, value, unit, page, quote, verified, verify_msg FROM fact WHERE run_id=? ORDER BY metric, period", (run["id"],))]
        return {"symbol": sym, "available": True, "unit": run["unit"], "facts": facts}
    finally:
        conn.close()


def log_signal(conn, symbol):
    """Writes the current signal to signal_log when it differs from the last one logged. Never raises: a logging failure must not stop collection."""
    try:
        ipo = conn.execute("SELECT * FROM ipo WHERE symbol=?", (symbol,)).fetchone()
        sig, _ = _signal_for(conn, ipo) if ipo else (None, None)
        if not sig:
            return
        d = sig["demand"]
        key = (sig["code"], sig["quality"], round(d["retail_x"] or 0, 1), round(d["qib_x"] or 0, 1))
        last = conn.execute("SELECT code, quality, retail_x, qib_x FROM signal_log WHERE symbol=? ORDER BY id DESC LIMIT 1", (symbol,)).fetchone()
        if last and (last["code"], last["quality"], round(last["retail_x"] or 0, 1), round(last["qib_x"] or 0, 1)) == key:
            return
        closed = int(services.bidding_state(ipo) == "final" or services.status_of(ipo, services.today_ist()) in ("closed", "listed"))
        conn.execute("INSERT INTO signal_log(symbol, logged_at, code, label, quality, retail_x, qib_x, closed) VALUES(?,?,?,?,?,?,?,?)",
                     (symbol, datetime.now(timezone.utc).isoformat(timespec="seconds"), sig["code"], sig["label"], sig["quality"], d["retail_x"], d["qib_x"], closed))
        conn.commit()
    except Exception:                                  # noqa: BLE001
        import logging
        logging.getLogger("ipoai").exception("signal log failed for %s", symbol)


def _with_recent(conn, market):
    """Adds the average first-day-open return of the last 10 listings to the market block (context only)."""
    if not market:
        return market
    rows = conn.execute("SELECT l.list_open, i.issue_price FROM hist_listing l JOIN hist_ipo i USING(symbol, open_date) "
                        "WHERE i.issue_price>0 AND l.list_open IS NOT NULL ORDER BY i.listing_date DESC LIMIT 10").fetchall()
    if len(rows) >= 5:
        market = dict(market, recent_n=len(rows), recent_listing_pct=sum((r[0] / r[1] - 1) * 100 for r in rows) / len(rows))
    return market


def _signal_for(conn, ipo_row):
    """The rule signal for one IPO row, or (None, reason). Uses the same checklist the page shows."""
    sym = ipo_row["symbol"]
    a = get_analysis(sym)
    if not a.get("available"):
        return None, a.get("reason") or "No analysis yet."
    today = services.today_ist()
    close = date.fromisoformat(ipo_row["close_date"]) if ipo_row["close_date"] else None
    state = {"status": services.status_of(ipo_row, today), "last_day": bool(close and today >= close),
             "partial": a.get("status") if a.get("status") in ("lender", "empty") else None}
    obs, rows = services.latest_subscription(conn, sym)
    closes = [(r["day"], r["close"]) for r in conn.execute("SELECT day, close FROM index_daily WHERE index_name='NIFTY50' ORDER BY day")]
    issues = hist.times_by_issue(conn.execute("SELECT symbol, open_date, key, shares_offered, shares_bid FROM hist_sub").fetchall())
    d = signal.demand(rows if obs else None)
    ranks = {k: hist.rank(issues, k, d[k + "_x"]) for k in ("retail", "qib")}
    return signal.compute_signal(a["checklist"]["items"], rows if obs else None, state, market=_with_recent(conn, hist.market_trend(closes)),
                                 ranks=ranks, peer_context=_peer_context(sym)), None


def _peer_context(sym):
    """How the issue's P/E sits against the peers the prospectus names, for the signal's context lines. {'line'} when it can be said,
    otherwise {'gap'} with the reason it cannot. Context only: it never changes the signal."""
    try:
        v = get_financials(sym).get("valuation") or {}
    except Exception:
        return {"gap": "the financial data could not be loaded"}
    if not v.get("available"):
        return {"gap": v.get("reason") or "the valuation is not available yet"}
    pv, pe = v.get("peers") or {}, v.get("pe")
    if pv.get("status") == "none":
        return {"gap": "the prospectus says there are no comparable listed companies"}
    if pv.get("status") != "ok" or pe is None:
        return {"gap": "the prospectus' peer P/E could not be read" if pv.get("status") != "ok" else "this issue has no P/E (no profit per share)"}
    gap = f", {abs(pv['premium_pct'])}% {'above' if pv['premium_pct'] >= 0 else 'below'} their {pv.get('mid_kind') or 'average'}" if pv.get("premium_pct") is not None else ""
    return {"line": f"Valuation: at the top of the band the P/E is {pe:g}x, {pv['position']} ({pv['low']:g}x to {pv['high']:g}x){gap}. "
                    "The company chooses these peers; shown for context, it does not change the answer."}


@app.get("/api/history/summary")
def history_summary():
    conn = db.connect()
    try:
        issues = hist.times_by_issue(conn.execute("SELECT symbol, open_date, key, shares_offered, shares_bid FROM hist_sub").fetchall())
        closes = [(r["day"], r["close"]) for r in conn.execute("SELECT day, close FROM index_daily WHERE index_name='NIFTY50' ORDER BY day")]
        span = conn.execute("SELECT MIN(open_date) a, MAX(open_date) b FROM hist_ipo WHERE symbol||open_date IN (SELECT symbol||open_date FROM hist_sub)").fetchone()
        return {"issues": len(issues), "from": span["a"], "to": span["b"], "rates": hist.base_rates(issues), "market": hist.market_trend(closes),
                "not_available": ["Application counts (basis of allotment): no source we can fetch, so the odds assumptions are not calibrated. "
                                  "Listing returns are now back-tested; see the back-test above."],
                "disclaimer": "Final subscription of past mainboard issues, from NSE. Past demand does not predict a future listing gain."}
    finally:
        conn.close()


@app.get("/api/settings")
def get_settings():
    return {"settings": signal.settings(), "defaults": signal.DEFAULTS, "limits": signal.LIMITS}


@app.put("/api/settings")
async def put_settings(request: Request):
    if request.client and request.client.host not in ("127.0.0.1", "::1", "testclient"):
        raise HTTPException(403, "Only allowed from this computer")
    try:
        body = await request.json()
    except ValueError:
        raise HTTPException(400, "Send a JSON object")
    clean, err = signal.validate(body if isinstance(body, dict) else None)
    if err:
        raise HTTPException(400, err)
    signal.save_settings({**signal.settings(), **clean})
    return {"settings": signal.settings()}


@app.get("/api/review")
def post_listing_review(limit: int = Query(20, ge=1, le=100)):
    """Recently listed issues: what the signal said (as logged, or rebuilt from the closing demand) and how the listing went."""
    conn = db.connect()
    try:
        cfg = signal.settings()
        times = hist.times_by_issue(conn.execute("SELECT symbol, open_date, key, shares_offered, shares_bid FROM hist_sub").fetchall())
        rows = conn.execute("SELECT i.*, l.list_open, l.d1_close, l.d5_close, l.d21_close FROM hist_ipo i JOIN hist_listing l USING(symbol, open_date) "
                            "WHERE i.issue_price>0 ORDER BY i.listing_date DESC LIMIT ?", (limit,)).fetchall()
        out = []
        for r in rows:
            logged = conn.execute("SELECT label, code, quality, retail_x, qib_x FROM signal_log WHERE symbol=? AND closed=1 ORDER BY id DESC LIMIT 1", (r["symbol"],)).fetchone()
            t = times.get((r["symbol"], r["open_date"]), {})
            strong = t.get("retail") is not None and t.get("qib") is not None and t["retail"] > cfg["strong_retail_x"] and t["qib"] > cfg["strong_qib_x"]
            ret = lambda p: None if p is None else round((p / r["issue_price"] - 1) * 100, 1)
            out.append({"symbol": r["symbol"], "company": r["company"], "listing_date": r["listing_date"], "issue_price": r["issue_price"],
                        "listing_pct": ret(r["list_open"]), "day1_pct": ret(r["d1_close"]), "week1_pct": ret(r["d5_close"]), "month1_pct": ret(r["d21_close"]),
                        "retail_x": t.get("retail"), "qib_x": t.get("qib"),
                        "said": logged["label"] if logged else ("Strong demand by your rule" if strong else "Demand not strong by your rule"),
                        "source": "logged at the time" if logged else "rebuilt from the closing demand (the signal was not logged then)",
                        "went_with": None if ret(r["list_open"]) is None else (ret(r["list_open"]) > 0) == (strong if not logged else logged["code"] in ("long_term", "listing_only"))})
        scored = [o for o in out if o["went_with"] is not None]
        return {"issues": out, "went_with": sum(1 for o in scored if o["went_with"]), "scored": len(scored),
                "disclaimer": "Listing return is the first-day open against the issue price. A few issues prove nothing; see the back-test for the larger picture."}
    finally:
        conn.close()


@app.get("/api/history/backtest")
def history_backtest():
    conn = db.connect()
    try:
        times = hist.times_by_issue(conn.execute("SELECT symbol, open_date, key, shares_offered, shares_bid FROM hist_sub").fetchall())
        issues = {(r["symbol"], r["open_date"]): {"issue_price": r["issue_price"], "close_date": r["close_date"], "listing_date": r["listing_date"],
                                                   "times": times.get((r["symbol"], r["open_date"]), {})}
                  for r in conn.execute("SELECT * FROM hist_ipo WHERE listing_date IS NOT NULL")}
        listings = {(r["symbol"], r["open_date"]): dict(r) for r in conn.execute("SELECT * FROM hist_listing")}
        nifty = [(r["day"], r["close"]) for r in conn.execute("SELECT day, close FROM index_daily WHERE index_name='NIFTY50' ORDER BY day")]
        rows = backtest.build_rows(issues, listings, nifty)
        missed = conn.execute("SELECT COUNT(*) FROM hist_listing_miss").fetchone()[0]
        return {"issues": len(rows), "listing_prices_missing": missed, "all": backtest.summarise(rows), **backtest.by_group(rows, signal.settings()),
                "settings": signal.settings(),
                "not_tested": ["The checklist quality score: no checklist exists for old issues, so the long-term side of the signal is not back-tested.",
                               "Listing price is the first-day opening price from Yahoo Finance, not the exchange's discovered listing price."],
                "disclaimer": "Past results do not predict future ones. This shows how the demand rule would have sorted past issues, nothing more."}
    finally:
        conn.close()


@app.get("/api/history/verdict-backtest")
def history_verdict_backtest():
    """The verdict's listing view replayed on past issues, as it would have stood at each close (engines/verdict_backtest.py)."""
    if os.environ.get("IPO_PUBLIC_MODE") == "1":
        return {"issues": 0, "hidden": True, "reason": "The verdict and its back-test are switched off in public mode until a legal opinion is in."}
    conn = db.connect()
    try:
        times = hist.times_by_issue(conn.execute("SELECT symbol, open_date, key, shares_offered, shares_bid FROM hist_sub").fetchall())
        issues = {(r["symbol"], r["open_date"]): {"issue_price": r["issue_price"], "close_date": r["close_date"], "listing_date": r["listing_date"],
                                                   "times": times.get((r["symbol"], r["open_date"]), {})}
                  for r in conn.execute("SELECT * FROM hist_ipo WHERE listing_date IS NOT NULL")}
        listings = {(r["symbol"], r["open_date"]): dict(r) for r in conn.execute("SELECT * FROM hist_listing")}
        nifty = [(r["day"], r["close"]) for r in conn.execute("SELECT day, close FROM index_daily WHERE index_name='NIFTY50' ORDER BY day")]
        rows = verdict_backtest.build_rows(issues, listings, nifty)
        summ = verdict_backtest.summarise(rows)
        return {"issues": len(rows), "with_result": sum(1 for r in rows if "listing" in r), "by_view": summ,
                "reading": verdict_backtest.verdict_on_result(summ), "thresholds": flags_engine.thresholds(),
                "not_tested": ["The long-term view: no checklist exists for old issues, so it cannot be tested on them.",
                               "Post-listing price checks: they are outcomes, so they are left out of the replay.",
                               "Issues that closed before the Nifty history begins (Dec 2023) have no market reading, so they were judged on the demand checks alone.",
                               "Listing price is the first-day opening price from Yahoo Finance, not the exchange's discovered price."],
                "disclaimer": "Past results do not predict future ones. This shows how the listing view would have sorted past issues, nothing more."}
    finally:
        conn.close()


@app.get("/api/history/verdict-backtest-longterm")
def history_verdict_backtest_longterm():
    """The long-term view on every issue with a stored prospectus analysis that has listed, against what the shares did afterwards.
    Today the sample is far too small to say anything; the page shows that count rather than a result."""
    if os.environ.get("IPO_PUBLIC_MODE") == "1":
        return {"hidden": True, "reason": "The verdict and its back-test are switched off in public mode until a legal opinion is in."}
    conn = db.connect()
    try:
        nifty = [(r["day"], r["close"]) for r in conn.execute("SELECT day, close FROM index_daily WHERE index_name='NIFTY50' ORDER BY day")]
        analysed = [r["symbol"] for r in conn.execute("SELECT symbol FROM ipo")]
        rows = []
        T = flags_engine.thresholds()
        for sym in analysed:
            h = conn.execute("SELECT i.close_date, h.listing_date, h.issue_price, l.* FROM ipo i JOIN hist_ipo h ON h.symbol=i.symbol AND h.open_date=i.open_date "
                             "LEFT JOIN hist_listing l ON l.symbol=i.symbol AND l.open_date=i.open_date WHERE i.symbol=? AND h.listing_date IS NOT NULL", (sym,)).fetchone()
            if not h:
                continue
            try:
                a = get_analysis(sym)
            except HTTPException:
                continue
            if not a.get("available"):
                continue
            try:
                sections = report_engine.build(a, get_financials(sym), get_risks(sym), None, None, None, {"status": "listed", "last_day": True}, T)
            except Exception:                                  # noqa: BLE001 - one unreadable issue must not blank the table
                continue
            rows.append(verdict_backtest.long_row(sym, sections, dict(h), h["issue_price"], h["close_date"], h["listing_date"], nifty, T))
        out = {"analysed_and_listed": len(rows), "with_month1": sum(1 for r in rows if "month 1" in r), "with_month3": sum(1 for r in rows if "month 3" in r),
               "by_view_month3": verdict_backtest.summarise_long(rows, "month 3"), "by_view_month1": verdict_backtest.summarise_long(rows, "month 1"),
               "min_per_group": verdict_backtest.MIN_N}
        out["reading"] = ("Too few analysed issues have listed long enough ago to say anything about the long-term view. About 40 older prospectuses "
                          "need to be analysed first (plan 24.4).") if out["with_month3"] < 20 else "See the table; groups under 5 issues show counts only."
        out["not_tested"] = ["Peers and News are left out of the replay: both use today's prices and headlines, which would leak the result into the label.",
                             "Only issues with a stored prospectus analysis can be labelled."]
        out["disclaimer"] = "Past results do not predict future ones."
        return out
    finally:
        conn.close()


@app.get("/api/ipos/{symbol}/signal")
def get_signal(symbol: str):
    conn = db.connect()
    try:
        ipo = conn.execute("SELECT * FROM ipo WHERE symbol=?", (symbol.upper(),)).fetchone()
        if not ipo:
            raise HTTPException(404, "Unknown symbol")
        sig, why = _signal_for(conn, ipo)
        if sig is None:
            return {"symbol": ipo["symbol"], "available": False, "reason": why}
        return {"symbol": ipo["symbol"], "available": True, **sig,
                "disclaimer": "Which of your own rules this company meets. It is not a recommendation to invest, and a listing gain is never guaranteed."}
    finally:
        conn.close()


class PlanAccount(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    funds: float = Field(ge=0, le=1e9)
    shareholder_of: list[str] = Field(default_factory=list, max_length=20)
    employee_of: list[str] = Field(default_factory=list, max_length=20)


class PlanRequest(BaseModel):
    budget: float = Field(gt=0, le=1e9)
    accounts: list[PlanAccount] = Field(max_length=20)
    style: str = "safer"
    reserve_pct: float = Field(planner.DEFAULT_RESERVE_PCT, ge=0, le=90)
    cap_pct: float = Field(planner.DEFAULT_CAP_PCT, ge=10, le=100)


@app.post("/api/plan")
def make_plan(req: PlanRequest):
    """Nothing about the budget or the accounts is stored: they arrive in the request and the plan goes back."""
    conn = db.connect()
    try:
        today = services.today_ist()
        cfg = signal.settings()
        ipos = []
        for row in conn.execute("SELECT * FROM ipo WHERE board='mainboard'").fetchall():
            v = services.view(row, today)
            if v["status"] not in ("open", "upcoming") or not row["lot_size"] or not row["price_cap"]:
                continue
            sig, _ = _signal_for(conn, row)
            if sig is None:
                sig = signal.compute_signal([], None, {"status": v["status"], "last_day": False})
            obs, rows = services.latest_subscription(conn, row["symbol"])
            sub = {k: (rows[k]["shares_offered"], rows[k]["shares_bid"]) for k in ("retail", "snii", "bnii", "shareholder", "employee") if k in rows}
            cats = odds.compute_odds(sub, row["lot_size"], row["price_cap"], 1) if obs else []
            provisional = v["status"] == "open" and services.bidding_state(row) != "final"
            for c in cats:
                c["provisional"] = provisional
            ipos.append({"symbol": row["symbol"], "name": row["company"], "status": v["status"], "days_to_open": v["days_to_open"],
                         "close_date": row["close_date"], "signal": sig, "lot_amount": row["lot_size"] * row["price_cap"],
                         "categories": cats, "timetable": v["timetable"]})
        accts = [{"name": a.name, "funds": a.funds, "shareholder_of": [x.upper() for x in a.shareholder_of],
                  "employee_of": [x.upper() for x in a.employee_of]} for a in req.accounts]
        plan = planner.build_plan(req.budget, accts, req.style, ipos, cfg, req.reserve_pct, req.cap_pct)
        plan["how_to_apply"] = planner.HOW_TO_APPLY
        plan["disclaimer"] = planner.DISCLAIMER
        plan["as_of"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        plan["settings"] = cfg
        return plan
    finally:
        conn.close()


@app.post("/api/ipos/{symbol}/analyze", status_code=202)
def analyze_now(symbol: str, request: Request):
    if request.client and request.client.host not in ("127.0.0.1", "::1", "testclient"):
        raise HTTPException(403, "Only allowed from this computer")
    threading.Thread(target=analysis_tick, args=([symbol.upper()],), daemon=True).start()
    return {"accepted": True}


def _is_owner_machine(request: Request):
    return bool(request.client and request.client.host in ("127.0.0.1", "::1", "testclient"))


class GmpEntry(BaseModel):
    gmp_rs: float = Field(ge=-100000, le=100000)
    source: str = Field(min_length=1, max_length=60)
    seen_at: str | None = None            # ISO time the figure was seen; now when omitted


@app.get("/api/ipos/{symbol}/gmp")
def get_gmp(symbol: str, request: Request):
    """Unofficial grey-market premium readings, information only (engines/gmp.py). Entering them is allowed from the owner's own computer only."""
    conn = db.connect()
    try:
        row = conn.execute("SELECT symbol, price_cap FROM ipo WHERE symbol=?", (symbol.upper(),)).fetchone()
        if not row:
            raise HTTPException(404, "Unknown symbol")
        rows = [dict(r) for r in conn.execute("SELECT id, gmp_rs, source, observed_at FROM gmp_obs WHERE symbol=?", (row["symbol"],))]
        return dict(gmp_engine.view(rows, row["price_cap"]), symbol=row["symbol"], can_edit=_is_owner_machine(request))
    finally:
        conn.close()


@app.post("/api/ipos/{symbol}/gmp", status_code=201)
def add_gmp(symbol: str, entry: GmpEntry, request: Request):
    if not _is_owner_machine(request):
        raise HTTPException(403, "Grey-market figures can only be entered from the computer that runs the app")
    conn = db.connect()
    try:
        row = conn.execute("SELECT symbol, price_cap FROM ipo WHERE symbol=?", (symbol.upper(),)).fetchone()
        if not row:
            raise HTTPException(404, "Unknown symbol")
        bad = gmp_engine.check_entry(entry.gmp_rs, row["price_cap"])
        if bad:
            raise HTTPException(422, bad)
        now = datetime.now(timezone.utc)
        try:
            seen = datetime.fromisoformat(entry.seen_at) if entry.seen_at else now
        except ValueError:
            raise HTTPException(422, "The time must look like 2026-12-21T14:30:00+05:30")
        if seen.tzinfo is None:
            seen = seen.replace(tzinfo=services.IST)
        if seen > now + timedelta(minutes=5):
            raise HTTPException(422, "The time is in the future")
        conn.execute("INSERT INTO gmp_obs(symbol, gmp_rs, source, observed_at, entered_at) VALUES(?,?,?,?,?)",
                     (row["symbol"], entry.gmp_rs, entry.source.strip(), seen.astimezone(timezone.utc).isoformat(timespec="seconds"), now.isoformat(timespec="seconds")))
        conn.commit()
        return {"saved": True}
    finally:
        conn.close()


@app.delete("/api/ipos/{symbol}/gmp/{obs_id}")
def delete_gmp(symbol: str, obs_id: int, request: Request):
    if not _is_owner_machine(request):
        raise HTTPException(403, "Grey-market figures can only be changed from the computer that runs the app")
    conn = db.connect()
    try:
        n = conn.execute("DELETE FROM gmp_obs WHERE id=? AND symbol=?", (obs_id, symbol.upper())).rowcount
        conn.commit()
        if not n:
            raise HTTPException(404, "No such reading")
        return {"deleted": True}
    finally:
        conn.close()


@app.post("/api/refresh", status_code=202)
def refresh(request: Request):
    if not _is_owner_machine(request):
        raise HTTPException(403, "Manual refresh is only allowed from this computer")
    threading.Thread(target=refresh_now, daemon=True).start()
    return {"accepted": True}


if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="ui")
