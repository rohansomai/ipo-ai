"""Phase 2 tests: subscription parsing/storage, polling windows, collectors with a fake client, alerts, API."""
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from alerts import rules
from engines import odds as O
from app import db, services
from collectors import nse, nse_parse as P
from tests.test_phase1 import TODAY, conn, load, seed          # noqa: F401  (fixtures reused)

ACTIVE = load("nse_detail_integris.json")["activeCat"]


def utc(y, m, d, hh, mm):                      # an IST wall-clock time as an aware UTC datetime
    return datetime(y, m, d, hh, mm, tzinfo=services.IST).astimezone(timezone.utc)


# ---------- parsing ----------
def test_parse_subscription_integris():
    s = P.parse_subscription(ACTIVE)
    by = {r["key"]: r for r in s["rows"]}
    assert s["observed_at"] == "2026-12-08T10:39:00+00:00"              # 16:09 IST
    assert by["retail"]["shares_offered"] == 2417059 and by["retail"]["shares_bid"] == 4114351
    assert by["snii"]["shares_bid"] == 3335817 and by["bnii"]["shares_offered"] == 2417060
    assert by["total"]["shares_offered"] == 13044572                      # sci-notation string
    assert by["retail_cutoff"]["shares_offered"] is None                  # blank = not applicable, not 0
    assert "1(a)" not in {r["sr_no"] for r in s["rows"]}                  # splits are not stored


def test_parse_subscription_empty_or_unreadable():
    assert P.parse_subscription({}) is None
    assert P.parse_subscription({"dataList": [], "updateTime": "x"}) is None
    assert P.parse_update_time("nonsense") is None


# ---------- storage ----------
def test_store_subscription_dedupes_same_update(conn):
    s = P.parse_subscription(ACTIVE)
    assert nse.store_subscription(conn, "INTEGRIS", s) is True
    assert nse.store_subscription(conn, "INTEGRIS", s) is False           # same NSE update time
    assert conn.execute("SELECT COUNT(*) FROM subscription_obs").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM subscription_row").fetchone()[0] == len(s["rows"])


def test_old_database_gains_new_tables(tmp_path):
    p = tmp_path / "old.db"
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE ipo(symbol TEXT PRIMARY KEY, company TEXT)")      # a Phase-1-era file lacking the new tables
    c.commit()
    c.close()
    c2 = db.connect(p)
    names = {r[0] for r in c2.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"subscription_obs", "subscription_row", "anchor_file", "alert_sent"} <= names
    c2.close()


# ---------- polling windows ----------
ROW = {"open_date": "2026-12-05", "close_date": "2026-12-09"}


def test_bidding_state():
    assert services.bidding_state(ROW, utc(2026, 12, 7, 11, 0)) == "live"
    assert services.bidding_state(ROW, utc(2026, 12, 7, 18, 0)) == "paused"
    assert services.bidding_state(ROW, utc(2026, 12, 9, 17, 30)) == "final"
    assert services.bidding_state(ROW, utc(2026, 12, 10, 11, 0)) == "no"


def test_poll_due_intervals():
    now = utc(2026, 12, 7, 11, 0)
    assert services.subscription_poll_due(ROW, None, now)
    assert not services.subscription_poll_due(ROW, utc(2026, 12, 7, 10, 50).isoformat(), now)     # 10 min < 15
    assert services.subscription_poll_due(ROW, utc(2026, 12, 7, 10, 40).isoformat(), now)         # 20 min
    last_day = utc(2026, 12, 9, 11, 0)
    assert services.subscription_poll_due(ROW, utc(2026, 12, 9, 10, 54).isoformat(), last_day)    # 6 min >= 5
    assert not services.subscription_poll_due(ROW, utc(2026, 12, 9, 10, 57).isoformat(), last_day)


def test_final_fetch_retries_until_closing_figures_are_stored():
    t = utc(2026, 12, 9, 17, 25)
    assert services.subscription_poll_due(ROW, utc(2026, 12, 9, 16, 55).isoformat(), t)           # last try was pre-close
    assert not services.subscription_poll_due(ROW, utc(2026, 12, 9, 17, 22).isoformat(), t)       # tried 3 min ago
    assert services.subscription_poll_due(ROW, utc(2026, 12, 9, 17, 18).isoformat(), t)           # NSE still stale: retry after 5 min
    assert not services.subscription_poll_due(ROW, None, t, have_final=True)                      # closing figures stored
    assert not services.subscription_poll_due(ROW, None, utc(2026, 12, 9, 17, 2))                 # too early
    assert not services.subscription_poll_due(ROW, None, utc(2026, 12, 9, 19, 5))                 # gave up


# ---------- collectors with a fake client ----------
class FakeClient:
    def __init__(self, bodies, fail=()):
        self.bodies, self.fail, self.calls = bodies, set(fail), []

    def get(self, url, referer=None, accept=None):
        self.calls.append(url)
        for key, body in self.bodies.items():
            if key in url:
                if key in self.fail:
                    raise nse.FetchError("boom")
                return body if isinstance(body, bytes) else json.dumps(body).encode()
        raise nse.FetchError("no body")


def test_collect_subscription_stores_and_logs(conn):
    seed(conn)
    c = FakeClient({"INTEGRIS": ACTIVE})
    assert nse.collect_subscription(conn, c, ["INTEGRIS"]) is True
    assert conn.execute("SELECT COUNT(*) FROM subscription_obs").fetchone()[0] == 1
    run = conn.execute("SELECT ok, rows FROM collector_run WHERE name='subscription'").fetchone()
    assert run["ok"] == 1 and run["rows"] == 1
    nse.collect_subscription(conn, c, ["INTEGRIS"])                         # same figures again: no new row
    assert conn.execute("SELECT COUNT(*) FROM subscription_obs").fetchone()[0] == 1


def test_collect_subscription_failure_is_logged_not_raised(conn):
    seed(conn)
    assert nse.collect_subscription(conn, FakeClient({"INTEGRIS": ACTIVE}, fail=["INTEGRIS"]), ["INTEGRIS"]) is False
    assert conn.execute("SELECT ok FROM collector_run WHERE name='subscription'").fetchone()["ok"] == 0


def test_non_json_reply_is_rejected_and_not_saved(conn):
    seed(conn)
    before = conn.execute("SELECT COUNT(*) FROM snapshot").fetchone()[0]
    assert nse.collect_subscription(conn, FakeClient({"INTEGRIS": b"<html>blocked</html>"}), ["INTEGRIS"]) is False
    assert conn.execute("SELECT COUNT(*) FROM snapshot").fetchone()[0] == before


def test_anchor_downloaded_once(conn, tmp_path, monkeypatch):
    monkeypatch.setattr(nse, "DATA", tmp_path)
    seed(conn)
    url = conn.execute("SELECT anchor_url FROM ipo WHERE symbol='INTEGRIS'").fetchone()[0]
    assert url
    c = FakeClient({url.rsplit("/", 1)[-1]: b"%PDF-fake"})
    nse.collect_anchors(conn, c, ["INTEGRIS"])
    nse.collect_anchors(conn, c, ["INTEGRIS"])
    assert len(c.calls) == 1
    f = conn.execute("SELECT * FROM anchor_file WHERE symbol='INTEGRIS'").fetchone()
    assert f["size_bytes"] == 9 and Path(f["path"]).read_bytes() == b"%PDF-fake"


# ---------- alerts ----------
def test_alert_not_recorded_when_telegram_off(conn, monkeypatch):
    seed(conn)
    monkeypatch.delenv("IPO_TELEGRAM_TOKEN", raising=False)
    conn.execute("UPDATE ipo SET close_date='2026-12-09' WHERE symbol='INTEGRIS'")
    now = utc(2026, 12, 9, 11, 0)
    assert rules.due_alerts(conn, now)
    assert rules.send_due(conn, now) == 0
    assert conn.execute("SELECT COUNT(*) FROM alert_sent").fetchone()[0] == 0        # fires once it is switched on


def test_alert_sent_once(conn, monkeypatch):
    seed(conn)
    monkeypatch.setenv("IPO_TELEGRAM_TOKEN", "t")
    monkeypatch.setenv("IPO_TELEGRAM_CHAT_ID", "c")
    conn.execute("UPDATE ipo SET close_date='2026-12-09' WHERE symbol='INTEGRIS'")
    nse.store_subscription(conn, "INTEGRIS", P.parse_subscription(ACTIVE))
    sent = []

    class R:
        status_code = 200

    def post(url, json=None, timeout=None):
        sent.append(json["text"])
        return R()

    now = utc(2026, 12, 9, 11, 0)
    assert rules.send_due(conn, now, post) >= 1
    assert rules.send_due(conn, now, post) == 0
    assert any("LAST DAY" in t and "Retail 1.70x" in t for t in sent)


def test_no_last_day_alert_after_close(conn):
    seed(conn)
    conn.execute("UPDATE ipo SET close_date='2026-12-09', open_date='2026-12-05' WHERE symbol='INTEGRIS'")
    assert not [a for a in rules.due_alerts(conn, utc(2026, 12, 9, 17, 30)) if a[1] == "last_day"]


# ---------- API ----------
@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "api2.db")
    c = db.connect()
    seed(c)
    nse.store_subscription(c, "INTEGRIS", P.parse_subscription(ACTIVE))
    c.commit()
    c.close()
    monkeypatch.setattr(services, "today_ist", lambda now=None: TODAY)
    from app.main import app
    return TestClient(app)


def test_api_subscription_and_odds(client):
    s = client.get("/api/ipos/integris/subscription").json()
    assert s["available"] and s["observed_at"].startswith("2026-12-08T10:39")
    retail = next(r for r in s["rows"] if r["key"] == "retail")
    assert retail["times"] == pytest.approx(1.702, abs=1e-3)
    o = client.get("/api/ipos/integris/odds?accounts=3").json()
    assert o["available"] and o["accounts"] == 3
    cats = {c["category"]: c for c in o["categories"]}
    assert set(cats) == {"retail", "snii", "bnii"} and cats["retail"]["estimated"] is True
    assert cats["retail"]["p_accounts_high"] >= cats["retail"]["p_high"]


def test_api_unknown_and_no_data(client):
    assert client.get("/api/ipos/nope/subscription").status_code == 404
    assert client.get("/api/ipos/nope/odds").status_code == 404
    other = client.get("/api/ipos?tab=all").json()["ipos"]
    sym = next(i["symbol"] for i in other if i["symbol"] != "INTEGRIS")
    assert client.get(f"/api/ipos/{sym}/subscription").json()["available"] is False
    assert client.get(f"/api/ipos/{sym}/odds").json()["available"] is False


def test_api_anchor(client):
    a = client.get("/api/ipos/integris/anchor").json()
    assert a["url"] and a["stored"] is None


# ---------- review fixes ----------
def test_odds_survive_blank_bid_figure():
    r = O.compute_odds({"retail": (1_000_000, None)}, 30, 500)[0]
    assert r["kind"] == "unknown"


def test_bnii_assumption_never_below_its_ten_lakh_floor():
    r = O.compute_odds({"bnii": (1_000_000, 50_000_000)}, 30, 500)[0]     # 50x: forces a lottery
    assert r["kind"] == "lottery"
    assert r["assumed_avg_lots"][0] >= 67                                  # smallest big-NII bid is 67 lots at Rs 15,000/lot


def test_open_issue_shows_so_far_wording(client, monkeypatch):
    monkeypatch.setattr(services, "bidding_state", lambda row, now=None: "live")
    c = client.get("/api/ipos/integris/odds").json()
    assert c["provisional"] is True
    assert all(x["provisional"] for x in c["categories"])


def test_after_close_figures_are_not_provisional(client, monkeypatch):
    monkeypatch.setattr(services, "bidding_state", lambda row, now=None: "final")
    assert client.get("/api/ipos/integris/odds").json()["provisional"] is False



def test_reserved_quota_rows_are_found_by_name():
    from collectors import nse_parse
    data = {"updateTime": "Updated as on 09-Dec-2026 14:21:00", "dataList": [
        {"srNo": "3", "category": "Retail Individual Investors(RIIs)", "noOfShareOffered": "41089008", "noOfSharesBid": "1614715"},
        {"srNo": "4", "category": "Employees", "noOfShareOffered": "900900", "noOfSharesBid": "94645"},
        {"srNo": "4(a)", "category": "Cut Off", "noOfShareOffered": "", "noOfSharesBid": "79810"},
        {"srNo": "5", "category": "Shareholders", "noOfShareOffered": "500000", "noOfSharesBid": "1200"}]}
    rows = {r["key"]: r for r in nse_parse.parse_subscription(data)["rows"]}
    assert set(rows) == {"retail", "employee", "shareholder"}
    assert rows["employee"]["shares_offered"] == 900900 and rows["shareholder"]["shares_bid"] == 1200
