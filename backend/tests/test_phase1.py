"""Phase 1 tests. Fixtures are real NSE responses saved on 8 Dec 2026 (tests/fixtures)."""
import json
import os
from datetime import date
from pathlib import Path

os.environ["IPO_NO_SCHEDULER"] = "1"

import pytest
from fastapi.testclient import TestClient

from app import db, services
from collectors import nse, nse_parse as P
from collectors.http import PoliteClient, save_snapshot

FX = Path(__file__).parent / "fixtures"
load = lambda n: json.loads((FX / n).read_text(encoding="utf-8"))
TODAY = date(2026, 12, 8)


# ---------- parsing ----------
def test_price_and_date_parsing():
    assert P.parse_price("Rs 450 to Rs.473") == (450.0, 473.0)
    assert P.parse_price("Rs.114") == (114.0, 114.0)
    assert P.parse_price("Rs. 611 to Rs. 642") == (611.0, 642.0)
    assert P.parse_price("-") == (None, None)
    assert P.parse_date("08-Dec-2026") == "2026-12-08"
    assert P.parse_date("08-DEC-2026") == "2026-12-08"
    assert P.parse_date("-") is None


def test_board_filter_keeps_mainboard_only():
    cur = P.parse_current(load("nse_current.json"))
    names = {r["company"] for r in cur}
    assert "Integris Medtech Limited" in names
    assert "Shree Balajee Tapes and Packaging Limited" not in names       # SME
    assert all(r["board"] == "mainboard" for r in cur)
    up = {r["company"] for r in P.parse_upcoming(load("nse_upcoming.json"))}
    assert "InCred Holdings Limited" in up
    assert "Adani Enterprises Limited" not in up                          # debt issue
    assert "Aditya Creative Ornaments Limited" not in up                  # SME


def test_detail_parsing_integris():
    d = P.parse_detail(load("nse_detail_integris.json"))
    assert d["lot_size"] == 31
    assert d["registrar"] == "KFin Technologies Limited"
    assert d["upi_cutoff"] == "2026-12-08 5:00 PM"
    assert d["rhp_url"].endswith("RHP_INTEGRIS.zip")
    assert d["anchor_url"].endswith("ANCHOR_INTEGRIS.zip")
    assert "ICICI Securities" in d["lead_managers"]


# ---------- store ----------
@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    yield c
    c.close()


def seed(conn):
    for row in P.parse_current(load("nse_current.json")) + P.parse_upcoming(load("nse_upcoming.json")) + P.parse_past(load("nse_past.json")):
        nse.upsert_ipo(conn, row, 1)
    d = P.parse_detail(load("nse_detail_integris.json"))
    nse.upsert_ipo(conn, {"symbol": "INTEGRIS", "company": "Integris Medtech Limited", **d}, 2, detail=True)
    conn.commit()


def test_upsert_never_wipes_known_values(conn):
    seed(conn)
    # the past-issues feed has no lot size or registrar: a later pass must not erase what detail gave us
    nse.upsert_ipo(conn, {"symbol": "INTEGRIS", "company": "Integris Medtech Limited", "price_text": "Rs 450 to Rs.473"}, 3)
    r = conn.execute("SELECT * FROM ipo WHERE symbol='INTEGRIS'").fetchone()
    assert r["lot_size"] == 31 and r["registrar"] == "KFin Technologies Limited"


def test_snapshot_keeps_file_only_when_changed(conn, tmp_path, monkeypatch):
    monkeypatch.setattr("collectors.http.SNAPSHOT_DIR", tmp_path / "snaps")
    _, c1 = save_snapshot(conn, "t", "http://x/a", b"one")
    _, c2 = save_snapshot(conn, "t", "http://x/a", b"one")
    _, c3 = save_snapshot(conn, "t", "http://x/a", b"two")
    assert (c1, c2, c3) == (True, False, True)
    assert len(list((tmp_path / "snaps" / "t").iterdir())) == 2


# ---------- derived fields ----------
def test_status_and_timetable(conn):
    seed(conn)
    row = lambda s: conn.execute("SELECT * FROM ipo WHERE symbol=?", (s,)).fetchone()
    assert services.status_of(row("INTEGRIS"), TODAY) == "open"
    assert services.status_of(row("INCRDFIN"), TODAY) == "upcoming"
    v = services.view(row("INTEGRIS"), TODAY)
    assert v["min_application_amount"] == 31 * 473                 # one lot at the cap price
    assert v["retail_max_lots"] == 13 and v["retail_max_amount"] == 13 * 31 * 473   # same 13 lots as Chittorgarh's table
    t = v["timetable"]                                             # close Tue 8 Dec -> Wed 9, Thu 10, Fri 11
    assert (t["allotment"], t["refund"], t["listing"]) == ("2026-12-09", "2026-12-10", "2026-12-11")
    assert t["listing_is_estimate"] is True


def test_weekend_is_skipped():
    assert services.add_business_days(date(2026, 12, 4), 1) == date(2026, 12, 7)   # Fri -> Mon


# ---------- polite client ----------
def test_client_waits_between_requests_to_the_same_host():
    sleeps, t = [], [0.0]
    c = PoliteClient(min_gap_seconds=2.5, sleep=lambda s: (sleeps.append(s), t.__setitem__(0, t[0] + s)), clock=lambda: t[0])

    class R:
        status_code, content = 200, b"{}"
    c._http.get = lambda *a, **k: R()
    c.get("https://example.com/a")
    c.get("https://example.com/b")
    assert sleeps and sleeps[-1] == pytest.approx(2.5)


# ---------- API ----------
@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "api.db")
    c = db.connect()
    seed(c)
    c.close()
    monkeypatch.setattr(services, "today_ist", lambda now=None: TODAY)
    from app.main import app
    return TestClient(app)


def test_api_tabs(client):
    open_ = client.get("/api/ipos?tab=open").json()
    assert open_["count"] >= 1 and all(i["status"] == "open" for i in open_["ipos"])
    assert all(i["board"] == "mainboard" for i in open_["ipos"])
    up = client.get("/api/ipos?tab=upcoming").json()
    assert "INCRDFIN" in {i["symbol"] for i in up["ipos"]}


def test_api_detail_and_404(client):
    r = client.get("/api/ipos/integris").json()
    assert r["registrar"] == "KFin Technologies Limited" and r["min_application_amount"] == 14663
    assert r["evidence"]["detail_snapshot_id"] is None or isinstance(r["evidence"]["detail_snapshot_id"], dict)
    assert client.get("/api/ipos/NOPE").status_code == 404


def test_health_reports_stale_when_never_collected(client):
    h = client.get("/api/health").json()
    assert h["calendar_stale"] is True and h["ipo_count"] > 0
