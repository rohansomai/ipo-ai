import sqlite3
from datetime import datetime, timedelta, timezone

from analysis import progress, queue as Q
from app import db

NOW = datetime(2026, 12, 18, 6, 0, tzinfo=timezone.utc)


def conn_with(runs):
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript("CREATE TABLE ipo(symbol TEXT, company TEXT); CREATE TABLE analysis_run(id INTEGER PRIMARY KEY, symbol TEXT, status TEXT, started_at TEXT, finished_at TEXT);")
    for s in "ABCD":
        c.execute("INSERT INTO ipo VALUES(?,?)", (s, s + " Ltd"))
    for st, a, b in runs:
        c.execute("INSERT INTO analysis_run(symbol,status,started_at,finished_at) VALUES('A',?,?,?)", (st, a, b))
    return c


def iso(dt):
    return dt.isoformat()


def test_typical_ignores_cached_runs_and_defaults_when_unknown():
    runs = [("done", iso(NOW), iso(NOW + timedelta(seconds=s))) for s in (3, 4, 90, 100, 110)]
    assert Q.typical_seconds(conn_with(runs)) == 100
    assert Q.typical_seconds(conn_with([])) == Q.DEFAULT_SECONDS


def test_queue_positions_and_eta_with_a_running_job():
    progress.clear()
    c = conn_with([("running", iso(NOW - timedelta(seconds=30)), None)])
    c.execute("UPDATE analysis_run SET symbol='A'")
    q = Q.build(c, ["A", "B", "C"], NOW + timedelta(minutes=4), now=NOW)
    assert q["running"]["symbol"] == "A" and q["running"]["elapsed_s"] == 30
    assert [(x["symbol"], x["position"]) for x in q["queued"]] == [("B", 1), ("C", 2)]
    assert q["queued"][0]["eta_minutes"] == 4 and q["queued"][1]["eta_minutes"] == 6      # 90 s left, then 120 s per issue, itself included


def test_idle_queue_waits_for_the_next_cycle_and_reports_anchor_reading():
    progress.set_stage("D", "anchors")
    q = Q.build(conn_with([]), ["B"], NOW + timedelta(minutes=6), now=NOW)
    assert q["running"] is None and q["anchor_reading"]["symbol"] == "D"
    assert q["queued"][0]["eta_minutes"] == 8 and q["next_tick_in_s"] == 360               # 6 min to the cycle + 2 min of work
    progress.clear()
