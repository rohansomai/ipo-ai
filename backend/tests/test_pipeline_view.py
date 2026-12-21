import json

from analysis import worker
from app import db
from engines import pipeline_view as PV

NOW_Q = {"running": None, "anchor_reading": None, "queued": [], "scheduler_on": True}


def make(tmp_path, **ipo):
    conn = db.connect(tmp_path / "t.db")
    row = {"symbol": "AAA", "company": "A Ltd", "board": "mainboard", "open_date": "2026-12-18", "close_date": "2026-12-22",
           "first_seen": "2026-12-17T10:00:00+00:00", "last_seen": "2026-12-18T05:00:00+00:00", "detail_fetched_at": "2026-12-17T10:05:00+00:00", "lot_size": 27, "price_cap": 539,
           "price_text": "512-539", "registrar": "KFin", "rhp_url": "https://x/RHP_AAA.zip"}
    row.update(ipo)
    cols = ",".join(row)
    conn.execute(f"INSERT INTO ipo({cols}) VALUES({','.join('?' * len(row))})", list(row.values()))
    conn.commit()
    return conn, conn.execute("SELECT * FROM ipo WHERE symbol='AAA'").fetchone()


def stages(conn, ipo, status="open", queue=NOW_Q):
    return {s["id"]: s for s in PV.build(conn, ipo, status, "live", queue, "8-6", 3)}


def add_run(conn, status="done", facts=3, sector="general", timings=None):
    conn.execute("INSERT INTO document(symbol, kind, url, sha256, path, size_bytes, fetched_at) VALUES('AAA','rhp','https://x/RHP_AAA.zip','abcdef123456','p',12582912,'2026-12-18T05:00:00+00:00')")
    conn.execute("INSERT INTO analysis_run(id, symbol, document_id, code_version, status, started_at, finished_at, page_count, pages_json, periods_json, warnings_json, sector, stages_json) "
                 "VALUES(1,'AAA',1,'8-6',?,'2026-12-18T05:01:00+00:00','2026-12-18T05:02:30+00:00',700,?,?,?,?,?)",
                 (status, json.dumps({"bs": [210], "pl": [212]}), json.dumps(["FY25", "FY26"]), "[]", sector, json.dumps(timings or {})))
    for i in range(facts):
        conn.execute("INSERT INTO fact(run_id, metric, period, value, unit, page, quote, verified) VALUES(1,'m',?,1,'m',210,'q',?)", (f"FY{i}", 0 if i == 2 else 1))
    conn.commit()


def test_no_prospectus_yet_means_waiting_with_a_reason(tmp_path):
    conn, ipo = make(tmp_path, rhp_url=None)
    s = stages(conn, ipo)
    assert s["rhp_link"]["status"] == "waiting" and "has not published" in s["rhp_link"]["text"]
    assert s["download"]["status"] == "waiting" and s["statements"]["status"] == "waiting"


def test_queued_issue_shows_its_place_and_eta(tmp_path):
    conn, ipo = make(tmp_path)
    q = dict(NOW_Q, queued=[{"symbol": "AAA", "position": 2, "eta_minutes": 5}])
    s = stages(conn, ipo, queue=q)
    assert s["download"]["status"] == "queued" and "Place 2" in s["download"]["text"] and "5 min" in s["download"]["next"]


def test_failed_download_shows_attempts_and_reason(tmp_path):
    conn, ipo = make(tmp_path)
    conn.execute("INSERT INTO download_failure(symbol, url, attempts, last_at, message) VALUES('AAA','u',3,'2026-12-18T05:00:00+00:00','HTTP 503')")
    conn.commit()
    d = stages(conn, ipo)["download"]
    assert d["status"] == "failed" and d["problems"] == ["HTTP 503"] and ("Attempts", "3 of 3") in d["counts"] and "Paused" in d["next"]


def test_finished_run_shows_counts_pages_timings_and_unverified_figures(tmp_path):
    conn, ipo = make(tmp_path)
    add_run(conn, facts=3, timings={"pages": 20.5, "locate": 1.0, "statements": 2.0, "verify": 0.4})
    s = stages(conn, ipo)
    assert s["download"]["status"] == "done" and ("File size", "12.0 MB") in s["download"]["counts"]
    assert s["pages"]["seconds"] == 20.5 and ("Pages", 700) in s["pages"]["counts"]
    assert s["statements"]["pages"] == [210, 212] and s["statements"]["seconds"] == 3.0 and ("Figures read", 3) in s["statements"]["counts"]
    v = s["verify"]
    assert v["status"] == "partial" and ("Not found", 1) in v["counts"] and "not used" in v["problems"][0]


def test_lender_and_empty_runs_are_partial_and_say_why(tmp_path):
    conn, ipo = make(tmp_path)
    add_run(conn, status="empty", facts=0, sector="bank_nbfc")
    st = stages(conn, ipo)["statements"]
    assert st["status"] == "partial" and "lender" in st["text"]


def test_overview_points_at_the_stage_in_focus(tmp_path):
    conn, ipo = make(tmp_path, rhp_url=None)
    ov = PV.overview(list(stages(conn, ipo).values()))
    assert ov["total"] == len(PV.CATALOGUE) and ov["done"] >= 2
    assert ov["focus"]["id"] in ("rhp_link", "subscription")
    running = {"s": "x", "status": "running", "id": "r", "title": "R"}
    assert PV.overview([{"id": "a", "status": "waiting", "title": "A"}, running])["focus"]["id"] == "r"


def test_worker_timer_adds_up_repeated_blocks():
    t = {}
    with worker._timed(t, "statements"):
        pass
    with worker._timed(t, "statements"):
        pass
    assert set(t) == {"statements"} and t["statements"] >= 0
