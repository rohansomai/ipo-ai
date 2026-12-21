"""The pipeline page: every step the app takes for one IPO, in order, with where each one stands (read-only, from stored data).

Nothing here changes any data. A stage is one of:
  done      finished, with the evidence (counts, pages, times)
  running   being worked on right now
  queued    waiting its turn in the analysis queue
  waiting   nothing to do yet, with the reason (for example bidding has not opened)
  partial   finished but something could not be read (said in the stage text, never guessed)
  failed    tried and failed, with the reason and the number of attempts
"""
import json
from datetime import datetime, timezone

GROUPS = [("find", "Find the issue"), ("read", "Read the prospectus"), ("check", "Check and score"), ("live", "Follow the market")]

# (id, group, title, what we do in plain words, where the data comes from)
CATALOGUE = [
    ("calendar", "find", "Spot the IPO", "We watch NSE's lists of open and upcoming mainboard issues and add every new one here, with its dates.", "NSE public issue lists, every 5 minutes"),
    ("details", "find", "Read the issue details", "We read the price band, lot size, registrar, lead managers and the UPI deadline from the exchange's page for the issue.", "NSE issue detail page"),
    ("rhp_link", "find", "Prospectus published", "We wait for the exchange to publish the prospectus (the Red Herring Prospectus) and note its link.", "NSE issue detail page"),
    ("download", "read", "Download the prospectus", "We download the prospectus file once, check it is really a PDF, and keep it with a fingerprint so any later change is noticed.", "NSE document archive (a zip holding the PDF)"),
    ("pages", "read", "Read every page", "We turn each page of the PDF into text and keep it, so the later steps never open the PDF again.", "The downloaded PDF"),
    ("statements", "read", "Find the financial statements", "We locate the balance sheet, profit and loss and cash flow statements and read each line for every year shown.", "The restated financial statements in the prospectus"),
    ("text_checks", "read", "Run the rule checks", "We search the text with fixed rules for court cases, regulator actions, wilful-defaulter status, customer dependence, auditor remarks, how the money will be used, and promoter holding.", "Prospectus text, each result with its quote"),
    ("risks", "read", "Read risks and extra tables", "We read the printed risk factors, related-party dealings, supplier and approval notes, and the company's own key figures.", "Prospectus risk factors and management discussion"),
    ("anchors", "read", "Read the anchor investors", "We download the anchor allocation letter (a scanned image), read the names and amounts with text recognition, and tie them to the stated total.", "NSE anchor allocation file"),
    ("verify", "check", "Check every figure", "Every figure we read is looked up again on the page it came from. A figure that cannot be found there is marked unverified and not used.", "The stored page text"),
    ("calc", "check", "Work out ratios and flags", "From the verified figures only, we calculate growth, margins, returns, debt, cash conversion and the other health ratios, and flag the ones that look weak.", "Verified figures"),
    ("report", "check", "Score and sum up", "We combine the health check, valuation, risks and demand into the report card and a rule-based verdict. It explains itself and never says buy or avoid on its own authority.", "All the results above"),
    ("subscription", "live", "Follow the bidding", "While bidding is open we fetch the subscription figures by category: every 15 minutes, every 5 minutes on the last day, with a final fetch after the close.", "NSE live subscription (NSE and BSE combined)"),
    ("odds", "live", "Work out your chances", "From shares bid per category we estimate the chance of an allotment as a range, with the assumptions stated.", "Subscription figures, lot size and price band"),
    ("signal", "live", "Apply your rules", "We apply your thresholds to the quality score and the demand to say which of your rules the IPO meets, and log each change so it can be reviewed after listing.", "Checklist score, subscription, Nifty trend"),
    ("news", "live", "Collect news", "We gather recent news and exchange announcements about the company.", "Public news feeds"),
    ("listing", "live", "Listing and review", "After listing we record the first-day open and the early returns, and compare them with what the signal said.", "NSE listing date, Yahoo Finance prices"),
]
ORDER = [c[0] for c in CATALOGUE]


def _t(v):
    return datetime.fromisoformat(v) if v else None


def _secs(a, b):
    return round((_t(b) - _t(a)).total_seconds()) if a and b else None


def _jl(text, default):
    try:
        return json.loads(text) if text else default
    except ValueError:
        return default


def _run(conn, symbol):
    return conn.execute("SELECT * FROM analysis_run WHERE symbol=? ORDER BY (status IN ('done','empty')) DESC, id DESC LIMIT 1", (symbol,)).fetchone()


def build(conn, ipo, status, bidding, queue, code_version, max_attempts, now=None):
    """Stages for one issue. ipo: the `ipo` row; status: upcoming/open/closed/listed; bidding: services.bidding_state(ipo);
    queue: the dict from analysis.queue.build (or None)."""
    now = now or datetime.now(timezone.utc)
    sym = ipo["symbol"]
    run = _run(conn, sym)
    doc = conn.execute("SELECT * FROM document WHERE symbol=? AND kind='rhp' ORDER BY id DESC LIMIT 1", (sym,)).fetchone()
    fail = conn.execute("SELECT * FROM download_failure WHERE symbol=?", (sym,)).fetchone()
    running = queue and queue.get("running") and queue["running"]["symbol"] == sym and queue["running"]
    waiting = queue and next((q for q in queue.get("queued", []) if q["symbol"] == sym), None)
    anchor_now = queue and queue.get("anchor_reading") and queue["anchor_reading"]["symbol"] == sym
    timings = _jl(run["stages_json"], {}) if run and "stages_json" in run.keys() else {}
    done_run = bool(run and run["status"] in ("done", "empty"))
    pages = _jl(run["pages_json"], {}) if run else {}
    warnings = _jl(run["warnings_json"], []) if run else []
    nfacts = nver = 0
    ntext = nrisk = nmetric = 0
    if done_run:
        nfacts, nver = conn.execute("SELECT COUNT(*), COALESCE(SUM(verified),0) FROM fact WHERE run_id=?", (run["id"],)).fetchone()
        tc = {r["id"]: r for r in conn.execute("SELECT id, colour, reason FROM text_check WHERE run_id=?", (run["id"],))}
        ntext = sum(1 for r in tc.values() if r["colour"])
        nrisk = sum(1 for k in ("risk_factors", "risk_extra", "fin_extra") if k in tc)
        nmetric = conn.execute("SELECT COUNT(*) FROM metric_result WHERE run_id=?", (run["id"],)).fetchone()[0]
    failed_runs = conn.execute("SELECT COUNT(*) FROM analysis_run WHERE symbol=? AND code_version=? AND status='failed'", (sym, code_version)).fetchone()[0]
    last_failed = conn.execute("SELECT message, finished_at FROM analysis_run WHERE symbol=? AND status='failed' ORDER BY id DESC LIMIT 1", (sym,)).fetchone()
    queue_note = (f"Place {waiting['position']} in the queue, ready in about {waiting['eta_minutes']} min." if waiting else None)

    S = {}

    def put(sid, st, text, at=None, seconds=None, counts=None, pg=None, problems=None, nxt=None):
        S[sid] = {"status": st, "text": text, "at": at, "seconds": seconds, "counts": counts or [], "pages": pg or [],
                  "problems": problems or [], "next": nxt}

    # ---- find
    put("calendar", "done", f"Seen on NSE since {ipo['first_seen'][:10]}." if ipo["first_seen"] else "On NSE's list.", at=ipo["first_seen"],
        counts=[("Opens", ipo["open_date"] or "not set"), ("Closes", ipo["close_date"] or "not set")])
    if ipo["detail_fetched_at"] and ipo["lot_size"]:
        put("details", "done", "Price band, lot size and registrar read.", at=ipo["detail_fetched_at"],
            counts=[("Price band", ipo["price_text"] or "not announced"), ("Lot size", ipo["lot_size"]), ("Registrar", ipo["registrar"] or "not shown")])
    elif ipo["detail_fetched_at"]:
        put("details", "partial", "The price band or lot size is not announced yet.", at=ipo["detail_fetched_at"], nxt="Checked again within the hour.")
    else:
        put("details", "waiting", "Not fetched yet.", nxt="Fetched with the next calendar refresh.")
    if ipo["rhp_url"]:
        put("rhp_link", "done", "The prospectus link is published.", counts=[("Link", "available")])
    else:
        put("rhp_link", "waiting", "NSE has not published the prospectus yet.", nxt="Checked on every calendar refresh (about every 5 minutes).")

    # ---- read
    if doc:
        put("download", "done", "Downloaded and fingerprinted.", at=doc["fetched_at"],
            counts=[("File size", f"{doc['size_bytes'] / 1048576:.1f} MB"), ("Fingerprint", doc["sha256"][:10])])
    elif fail:
        put("download", "failed", "The download failed.", at=fail["last_at"], problems=[fail["message"]],
            counts=[("Attempts", f"{fail['attempts']} of {max_attempts}")],
            nxt="Paused for a few hours after repeated failures, then tried again." if fail["attempts"] >= max_attempts else "Will be retried.")
    elif not ipo["rhp_url"]:
        put("download", "waiting", "Waiting for the prospectus link.")
    elif running and running["stage"] == "downloading":
        put("download", "running", "Downloading now.")
    else:
        put("download", "queued" if waiting else "waiting", queue_note or "Starts with the next analysis cycle (every 10 minutes).",
            nxt=queue_note)

    def stage_from_run(sid, ok_text, counts, pg=None, seconds=None, problems=None, partial=None):
        if done_run:
            if partial:
                put(sid, "partial", partial, at=run["finished_at"], counts=counts, pg=pg, seconds=seconds, problems=problems)
            else:
                put(sid, "done", ok_text, at=run["finished_at"], counts=counts, pg=pg, seconds=seconds, problems=problems)
        elif running:
            put(sid, "running" if (running["stage"] == "reading") else "queued", "Part of the analysis that is running now.")
        elif run and run["status"] == "failed":
            put(sid, "failed", "The analysis failed before this step.", problems=[last_failed["message"]] if last_failed else None,
                counts=[("Failed attempts", f"{failed_runs} of {max_attempts}")],
                nxt="Will be retried." if failed_runs < max_attempts else "Not retried until the code is updated.")
        elif doc:
            put(sid, "queued" if waiting else "waiting", queue_note or "Starts with the next analysis cycle.", nxt=queue_note)
        else:
            put(sid, "waiting", "Waiting for the download.")

    lender = bool(run and run["sector"] == "bank_nbfc")
    empty = bool(run and run["status"] == "empty")
    tsum = lambda *k: round(sum(timings.get(x, 0) for x in k), 1) if timings else None
    stage_from_run("pages", "Every page turned into text.", [("Pages", run["page_count"])] if run and run["page_count"] else [], seconds=tsum("pages"))
    stage_from_run("statements", f"{nfacts} figures read.",
                   [("Figures read", nfacts), ("Years", ", ".join(_jl(run["periods_json"], []) if run else []) or "none")],
                   pg=sorted({v[0] for v in pages.values() if v}) if pages else [], seconds=tsum("locate", "statements"),
                   problems=[w for w in warnings if "statement" in w][:5],
                   partial=("This is a lender (NBFC or bank): its financial figures are not read, by design. Lender checks are planned." if lender
                            else "The statements could not be read in this layout, so the financial checks are shown as not readable." if empty else None))
    stage_from_run("text_checks", f"{ntext} checks judged from the text.", [("Checks judged", ntext)], seconds=tsum("text_checks"))
    stage_from_run("risks", "Risk factors and extra tables read.", [("Readers finished", f"{nrisk} of 3")], seconds=tsum("risks", "risk_extra", "fin_extra"),
                   partial=None if nrisk == 3 or not done_run else "Some of these readers could not read this prospectus; they show as not readable.")

    af = conn.execute("SELECT * FROM anchor_file WHERE symbol=?", (sym,)).fetchone()
    ar = conn.execute("SELECT * FROM anchor_read WHERE symbol=?", (sym,)).fetchone()
    ninv = conn.execute("SELECT COUNT(*) FROM anchor_investor WHERE symbol=?", (sym,)).fetchone()[0]
    if anchor_now:
        put("anchors", "running", "Reading the letter now.")
    elif ar and ar["ok"]:
        put("anchors", "done", f"{ninv} anchor investors read and tied to the stated total.", at=ar["read_at"], counts=[("Investors", ninv)])
    elif ar and ar["status"] == "failed":
        put("anchors", "failed", "The letter could not be read.", at=ar["read_at"], problems=[ar["message"] or "unknown"],
            counts=[("Attempts", ar["attempts"])])
    elif ar:
        put("anchors", "partial", "Read, but the amounts did not tie to the stated total, so they are not shown.", at=ar["read_at"],
            problems=[ar["message"] or ""], counts=[("Investors found", ninv)])
    elif af:
        put("anchors", "queued", "The letter is downloaded and waits to be read.", at=af["fetched_at"], nxt="Read at the start of the next analysis cycle.")
    else:
        put("anchors", "waiting", "NSE publishes the anchor letter the day before bidding opens.")

    # ---- check
    if done_run:
        bad = nfacts - nver
        put("verify", "done" if not bad else "partial", f"{nver} of {nfacts} figures found on their page." if nfacts else "No figures to check.",
            at=run["finished_at"], seconds=tsum("verify"), counts=[("Checked", nfacts), ("Found on page", nver), ("Not found", bad)],
            problems=[f"{bad} figure(s) were not found on their page and are not used."] if bad else None)
        put("calc", "done" if nmetric else "partial", f"{nmetric} ratios and flags worked out." if nmetric else "No ratios could be worked out.",
            at=run["finished_at"], seconds=tsum("calc"), counts=[("Ratios and flags", nmetric)])
    else:
        stage_from_run("verify", "", [])
        stage_from_run("calc", "", [])
    vl = conn.execute("SELECT * FROM verdict_log WHERE symbol=? ORDER BY id DESC LIMIT 1", (sym,)).fetchone()
    if vl:
        put("report", "done", f"Latest verdict: {vl['headline']}.", at=vl["logged_at"], counts=[("Long-term view", vl["long_view"]), ("Listing view", vl["listing_view"]), ("Coverage", vl["coverage"])])
    elif done_run:
        put("report", "waiting", "Built when the page is first opened.", nxt="Recomputed each time the report card is viewed.")
    else:
        put("report", "waiting", "Needs the analysis above first.")

    # ---- live
    nobs = conn.execute("SELECT COUNT(*), MAX(observed_at) FROM subscription_obs WHERE symbol=?", (sym,)).fetchone()
    if nobs[0]:
        done = status in ("closed", "listed")
        put("subscription", "done" if done else "running", "Final figures stored." if done else "Following the bidding.", at=nobs[1],
            counts=[("Snapshots", nobs[0])], nxt=None if done else "Every 15 min while open, every 5 min on the last day.")
    elif status == "upcoming":
        put("subscription", "waiting", f"Bidding opens {ipo['open_date']}.", nxt="Starts when bidding opens at 10:00.")
    else:
        put("subscription", "waiting", "No figures stored yet.", nxt="Fetched at the next poll.")
    if nobs[0] and ipo["lot_size"] and ipo["price_cap"]:
        put("odds", "done" if status in ("closed", "listed") else "running", "Chances estimated from the latest figures.", at=nobs[1],
            nxt=None if status in ("closed", "listed") else "Recomputed every time the page is opened.")
    else:
        put("odds", "waiting", "Needs subscription figures, the lot size and the price band.")
    sl = conn.execute("SELECT * FROM signal_log WHERE symbol=? ORDER BY id DESC LIMIT 1", (sym,)).fetchone()
    nsl = conn.execute("SELECT COUNT(*) FROM signal_log WHERE symbol=?", (sym,)).fetchone()[0]
    if sl:
        put("signal", "done", f"Latest signal: {sl['label']}.", at=sl["logged_at"], counts=[("Changes logged", nsl)])
    else:
        put("signal", "waiting", "Logged once bidding figures exist.")
    nf = conn.execute("SELECT * FROM news_fetch WHERE symbol=? ORDER BY fetched_at DESC LIMIT 1", (sym,)).fetchone()
    nn = conn.execute("SELECT COUNT(*) FROM news_item WHERE symbol=?", (sym,)).fetchone()[0]
    if nf and nf["ok"]:
        put("news", "done", f"{nn} stories collected.", at=nf["fetched_at"], counts=[("Stories", nn)], nxt="Refreshed when the news tab is opened.")
    elif nf:
        put("news", "failed", "The last news fetch failed.", at=nf["fetched_at"], problems=[nf["message"] or "unknown"])
    else:
        put("news", "waiting", "Fetched when the news tab is first opened.")
    li = conn.execute("SELECT * FROM hist_listing WHERE symbol=? ORDER BY open_date DESC LIMIT 1", (sym,)).fetchone()
    if li and li["list_open"] and ipo["price_cap"]:
        put("listing", "done", f"Opened {(li['list_open'] / ipo['price_cap'] - 1) * 100:+.1f}% against the top of the price band.", counts=[("First-day open", li["list_open"])])
    elif status == "listed" or (ipo["listing_date"] and ipo["listing_date"] <= now.date().isoformat()):
        put("listing", "waiting", "Listed; prices are collected by the history job.", nxt="Picked up when the history is next refreshed.")
    else:
        put("listing", "waiting", f"Lists about {ipo['listing_date']}." if ipo["listing_date"] else "Not listed yet.")

    out = []
    for sid, grp, title, what, source in CATALOGUE:
        out.append({"id": sid, "group": grp, "title": title, "what": what, "source": source, **S[sid]})
    return out


def overview(stages):
    """One line for the list page: share of stages done, the stage in focus, and counts by status."""
    counts = {}
    for s in stages:
        counts[s["status"]] = counts.get(s["status"], 0) + 1
    focus = next((s for s in stages if s["status"] in ("running",)), None) or next((s for s in stages if s["status"] in ("failed",)), None) \
        or next((s for s in stages if s["status"] == "queued"), None) or next((s for s in stages if s["status"] in ("waiting", "partial")), None)
    done = counts.get("done", 0) + counts.get("partial", 0)
    return {"done": done, "total": len(stages), "counts": counts, "focus": {"id": focus["id"], "title": focus["title"], "status": focus["status"]} if focus else None}
