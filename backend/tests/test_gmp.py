from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app
from engines import gmp

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)


def ago(h):
    return (NOW - timedelta(hours=h)).isoformat()


def test_latest_reading_per_source_with_percent_of_cap():
    rows = [{"id": 1, "gmp_rs": 40, "source": "Site A", "observed_at": ago(30)},
            {"id": 2, "gmp_rs": 55, "source": "site a ", "observed_at": ago(2)},
            {"id": 3, "gmp_rs": 30, "source": "Site B", "observed_at": ago(5)}]
    v = gmp.view(rows, 500, NOW)
    assert [r["id"] for r in v["readings"]] == [2, 3]                      # newest first, one per source (names compared loosely)
    assert v["readings"][0]["pct_of_cap"] == 11.0 and v["readings"][0]["implied_price"] == 555
    assert not v["readings"][0]["older_than_a_day"] and v["available"]
    assert "Unofficial" in v["warning"] and "average" in v["how"]


def test_old_readings_are_marked_then_hidden():
    rows = [{"id": 1, "gmp_rs": 10, "source": "A", "observed_at": ago(30)}]
    assert gmp.view(rows, 100, NOW)["readings"][0]["older_than_a_day"] is True
    rows[0]["observed_at"] = ago(73)
    v = gmp.view(rows, 100, NOW)
    assert v["available"] is False and v["readings"] == []


def test_no_percent_when_the_band_is_unknown_and_negative_is_kept():
    v = gmp.view([{"id": 1, "gmp_rs": -12, "source": "A", "observed_at": ago(1)}], None, NOW)
    r = v["readings"][0]
    assert r["gmp_rs"] == -12 and r["pct_of_cap"] is None and r["implied_price"] is None


def test_typing_mistakes_are_refused():
    assert gmp.check_entry(50, 500) is None and gmp.check_entry(-50, 500) is None
    assert "typing mistake" in gmp.check_entry(1600, 500)
    assert gmp.check_entry(float("nan"), 500) == "That is not a number."


@pytest.fixture()
def client(tmp_path, monkeypatch):
    path = tmp_path / "g.db"
    monkeypatch.setattr(db, "DB_PATH", path, raising=False)
    conn = db.connect(path)
    conn.execute("INSERT INTO ipo(symbol, company, board, price_cap, first_seen, last_seen) VALUES('AAA','A Ltd','mainboard',500,'2026-12-20T00:00:00+00:00','2026-12-20T00:00:00+00:00')")
    conn.commit()
    conn.close()
    real = db.connect
    monkeypatch.setattr(db, "connect", lambda p=None: real(path))
    return TestClient(app)


def test_enter_read_and_delete_a_reading(client):
    assert client.get("/api/ipos/AAA/gmp").json()["available"] is False
    r = client.post("/api/ipos/AAA/gmp", json={"gmp_rs": 45, "source": "My broker"})
    assert r.status_code == 201
    g = client.get("/api/ipos/AAA/gmp").json()
    assert g["available"] and g["can_edit"] and g["readings"][0]["pct_of_cap"] == 9.0 and g["readings"][0]["source"] == "My broker"
    assert client.delete(f"/api/ipos/AAA/gmp/{g['readings'][0]['id']}").status_code == 200
    assert client.get("/api/ipos/AAA/gmp").json()["available"] is False


def test_route_refuses_bad_input_and_other_machines(client):
    assert client.post("/api/ipos/AAA/gmp", json={"gmp_rs": 5000, "source": "x"}).status_code == 422                 # above 3x the band
    assert client.post("/api/ipos/AAA/gmp", json={"gmp_rs": 5, "source": "x", "seen_at": "tomorrow"}).status_code == 422
    future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    assert client.post("/api/ipos/AAA/gmp", json={"gmp_rs": 5, "source": "x", "seen_at": future}).status_code == 422
    assert client.post("/api/ipos/ZZZ/gmp", json={"gmp_rs": 5, "source": "x"}).status_code == 404
    assert client.get("/api/ipos/ZZZ/gmp").status_code == 404
    other = TestClient(app, client=("203.0.113.9", 5000))
    assert other.post("/api/ipos/AAA/gmp", json={"gmp_rs": 5, "source": "x"}).status_code == 403
    assert other.get("/api/ipos/AAA/gmp").json()["can_edit"] is False                                             # anyone may read, nobody else may write


def test_headlines_give_the_newest_current_reading_per_issue(tmp_path):
    conn = db.connect(tmp_path / "h.db")
    for sym, cap in (("AAA", 100), ("BBB", 200)):
        conn.execute("INSERT INTO ipo(symbol, company, board, price_cap, first_seen, last_seen) VALUES(?,?,?,?,?,?)", (sym, sym, "mainboard", cap, "2026-12-01", "2026-12-01"))
    for sym, g, src, h in (("AAA", 10, "S1", 5), ("AAA", 12, "S2", 1), ("BBB", 5, "S1", 80)):      # BBB's only reading is older than 72 h
        conn.execute("INSERT INTO gmp_obs(symbol, gmp_rs, source, observed_at, entered_at) VALUES(?,?,?,?,?)", (sym, g, src, ago(h), ago(h)))
    conn.commit()
    out = gmp.headlines(conn, NOW)
    assert set(out) == {"AAA"} and out["AAA"]["gmp_rs"] == 12 and out["AAA"]["pct_of_cap"] == 12.0 and out["AAA"]["sources"] == 2
