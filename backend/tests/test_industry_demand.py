import sqlite3
from engines import industry_demand as D


def _db():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript("""
    CREATE TABLE hist_ipo (symbol, open_date, company, close_date, listing_date, issue_price, issue_type);
    CREATE TABLE hist_sub (symbol, open_date, key, shares_offered, shares_bid);
    CREATE TABLE hist_listing (symbol, open_date, list_open, d1_close, d5_close, d21_close, d63_close, days_seen);""")
    for i, (sym, price, op, d21, tot) in enumerate([("A", 100, 130, 150, 40), ("B", 200, 190, 180, 2), ("C", 50, 50, None, 10), ("D", 80, 120, 100, 90)]):
        c.execute("INSERT INTO hist_ipo VALUES (?,?,?,?,?,?,?)", (sym, "2026-0%d-01" % (i + 1), sym + " Ltd", None, "2026-0%d-09" % (i + 1), price, None))
        c.execute("INSERT INTO hist_listing VALUES (?,?,?,?,?,?,?,?)", (sym, "2026-0%d-01" % (i + 1), op, None, None, d21, None, 5))
        c.execute("INSERT INTO hist_sub VALUES (?,?,?,?,?)", (sym, "2026-0%d-01" % (i + 1), "total", 10, 10 * tot))
    return c


SEED = {"A": {"industry": "X", "source": "name"}, "B": {"industry": "X", "source": "name"}, "C": {"industry": "X", "source": "name"},
        "D": {"industry": "Y", "source": "name"}}


def test_same_industry_issues_are_summarised_and_the_issue_itself_is_left_out():
    r = D.industry_demand(_db(), "X", seed=SEED)
    assert r["status"] == "ok" and r["summary"]["n"] == 3
    assert [i["symbol"] for i in r["issues"]] == ["C", "B", "A"]                   # newest listing first
    assert r["issues"][2]["listing_gain_pct"] == 30.0 and r["issues"][2]["gain_21d_pct"] == 50.0 and r["issues"][2]["total_x"] == 40.0
    assert r["summary"]["positive"] == 1 and r["summary"]["avg_listing_gain_pct"] == 8.3     # (30 - 5 + 0) / 3 = 8.33
    assert D.industry_demand(_db(), "X", exclude="a", seed=SEED)["summary"]["n"] == 2


def test_thin_none_and_other():
    assert D.industry_demand(_db(), "Y", seed=SEED)["status"] == "thin"
    assert D.industry_demand(_db(), "Other", seed=SEED)["status"] == "none"
    assert D.industry_demand(_db(), "Z", seed=SEED)["status"] == "none"


def test_the_seed_file_loads_and_uses_the_tag_names_the_tagger_uses():
    from analysis.industry import INDUSTRIES, OTHER
    seed = D.load_seed()
    assert len(seed) == 40
    known = {t for t, _ in INDUSTRIES} | {OTHER}
    assert {v["industry"] for v in seed.values()} <= known
