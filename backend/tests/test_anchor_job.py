"""Anchor letters: read once per file and version, failures retried a few times, the API serves the table."""
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from analysis import anchor_job, anchors
from app import db, services
from tests.test_anchors import boxes
from tests.test_phase1 import TODAY, conn, seed          # noqa: F401  (fixtures reused)

RESULT = anchors.parse_boxes(boxes("gujvictory"))       # a real letter, already OCR'd


def fake_ocr(result, calls):
    def run(cmd, **kw):
        calls.append(cmd)
        with open(cmd[-1], "w", encoding="utf-8") as f:
            json.dump(result, f)
        return SimpleNamespace(returncode=0, stdout="", stderr="")
    return run


def add_file(conn, sha="aaa"):
    conn.execute("INSERT OR REPLACE INTO anchor_file(symbol,url,fetched_at,sha256,path,size_bytes,note) VALUES (?,?,?,?,?,?,?)",
                 ("INTEGRIS", "https://example.invalid/a.zip", "2026-12-03T10:00:00+00:00", sha, "a.zip", 10, ""))
    conn.commit()


def test_letter_is_read_once_then_again_when_the_file_changes(conn):
    seed(conn)
    add_file(conn)
    assert anchor_job.pending(conn) == ["INTEGRIS"]
    calls = []
    msg = anchor_job.read_one(conn, "INTEGRIS", fake_ocr(RESULT, calls))
    assert "7 investors" in msg and "add up" in msg
    assert anchor_job.pending(conn) == []
    rows = conn.execute("SELECT * FROM anchor_investor WHERE symbol='INTEGRIS' ORDER BY position").fetchall()
    assert len(rows) == 7 and rows[0]["shares"] == 986860 and rows[0]["serial"] == "1"
    add_file(conn, sha="bbb")                                  # NSE replaced the letter
    assert anchor_job.pending(conn) == ["INTEGRIS"]


def test_incomplete_read_is_stored_but_marked_not_ok(conn):
    seed(conn)
    add_file(conn)
    partial = dict(RESULT, rows=RESULT["rows"][:5], sum_shares=sum(r["shares"] for r in RESULT["rows"][:5]), ok=False)
    msg = anchor_job.read_one(conn, "INTEGRIS", fake_ocr(partial, []))
    assert "do not match" in msg
    assert conn.execute("SELECT ok FROM anchor_read WHERE symbol='INTEGRIS'").fetchone()["ok"] == 0


def test_failures_are_retried_at_most_three_times(conn):
    seed(conn)
    add_file(conn)

    def boom(cmd, **kw):
        return SimpleNamespace(returncode=1, stdout="", stderr="onnxruntime crashed")
    for _ in range(anchor_job.MAX_ATTEMPTS):
        assert anchor_job.pending(conn) == ["INTEGRIS"]
        with pytest.raises(RuntimeError):
            anchor_job.read_one(conn, "INTEGRIS", boom)
    assert anchor_job.pending(conn) == []


def test_api_serves_the_investor_table(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "api_anchor.db")
    c = db.connect()
    seed(c)
    c.execute("UPDATE ipo SET anchor_url='https://example.invalid/a.zip' WHERE symbol='INTEGRIS'")
    add_file(c)
    anchor_job.read_one(c, "INTEGRIS", fake_ocr(RESULT, []))
    c.close()
    monkeypatch.setattr(services, "today_ist", lambda now=None: TODAY)
    from app.main import app
    a = TestClient(app).get("/api/ipos/integris/anchor").json()
    assert a["state"] == "read" and a["read"]["ok"] and a["read"]["price"] == 152
    assert len(a["investors"]) == 7 and a["investors"][0]["amount"] == 150002720
