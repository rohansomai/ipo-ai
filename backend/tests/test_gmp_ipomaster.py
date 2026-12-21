from datetime import datetime, timezone

import pytest

from app import db
from collectors import gmp_ipomaster as gm

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)

# layout copied from the page's GMP table (21 Dec 2026): name cell carries "IPO Mainboard BSE,NSE", GMP in rupees with sign in the next cell
PAGE = """<table><tr class="h"><th>IPO</th><th>GMP</th><th>GMP %</th><th>Est. listing</th><th>Gain / lot</th><th>Subs.</th><th>Price</th><th>Size</th><th>Dates</th></tr>
<tr><th scope="row"><a href="x">Krishna Buildspace IPO</a><span>Mainboard</span> BSE,NSE</th><td>\u20b97</td><td>+5.15%</td><td>\u20b9143</td><td>+\u20b9770</td><td>\u2014</td><td>\u20b9136</td><td>\u20b9134.64 Cr</td><td>22 Dec</td></tr>
<tr><td>Supreet Chemicals IPO Mainboard</td><td>\u2212\u20b93</td><td>-2%</td><td></td><td></td><td></td><td>\u20b9142</td><td></td><td></td></tr>
<tr><td>Unread Co IPO Mainboard</td><td>\u2014</td><td></td><td></td><td></td><td></td><td>\u20b9100</td><td></td><td></td></tr>
<tr><td>Anjali Labtech IPO Mainboard</td><td>\u20b940</td><td></td><td></td><td></td><td></td><td>\u20b9999</td><td></td><td></td></tr>
<tr><td>Someone Else IPO Mainboard</td><td>\u20b95</td><td></td><td></td><td></td><td></td><td>\u20b950</td><td></td><td></td></tr>
</table><table><tr><th>Measure</th><th>Formula</th></tr><tr><td>GMP</td><td>x</td></tr></table>"""


def test_parse_reads_rupees_with_sign_and_leaves_unreadable_rows_out():
    rows = gm.parse(PAGE)
    assert [(r["name"], r["gmp_rs"], r["price"]) for r in rows] == [
        ("Krishna Buildspace", 7.0, 136.0), ("Supreet Chemicals", -3.0, 142.0),
        ("Anjali Labtech", 40.0, 999.0), ("Someone Else", 5.0, 50.0)]      # "Unread Co" has a dash, not a figure: left out
    assert gm.parse("<html>no table</html>") == []


def test_name_key_ignores_limited_and_case():
    assert gm.name_key("Krishna Buildspace Limited") == gm.name_key("KRISHNA  BUILDSPACE") == "krishna buildspace"
    assert gm.name_key("Krishna Buildspace") != gm.name_key("Krishna Build")


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "g.db")
    for sym, name, cap in [("KBUILD", "Krishna Buildspace Limited", 136), ("SUPREET", "Supreet Chemicals Limited", 142), ("ANJALILAB", "Anjali Labtech Limited", 569)]:
        c.execute("INSERT INTO ipo(symbol, company, board, price_cap, first_seen, last_seen) VALUES(?,?,?,?,?,?)", (sym, name, "mainboard", cap, "2026-12-01", "2026-12-01"))
    c.commit()
    return c


def test_refresh_stores_only_exact_name_and_price_matches(conn):
    stored, note = gm.refresh(conn, None, NOW, get=lambda url, accept=None: PAGE.encode("utf-8"))
    got = {r["symbol"]: (r["gmp_rs"], r["source"]) for r in conn.execute("SELECT symbol, gmp_rs, source FROM gmp_obs")}
    assert got == {"KBUILD": (7.0, "IPO Master"), "SUPREET": (-3.0, "IPO Master")}
    assert stored == 2 and "ANJALILAB price differs" in note          # a price that does not equal our band is never trusted


def test_refresh_fails_loudly_when_the_layout_changes(conn):
    with pytest.raises(ValueError):
        gm.refresh(conn, None, NOW, get=lambda url, accept=None: b"<html>moved</html>")
    assert conn.execute("SELECT COUNT(*) FROM gmp_obs").fetchone()[0] == 0
