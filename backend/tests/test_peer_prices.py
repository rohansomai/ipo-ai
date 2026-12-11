import json
import sqlite3
from collectors import peer_prices as P
from engines import financials as F


def test_symbol_matching_accepts_exchange_abbreviations_and_rejects_other_companies():
    q = [{"symbol": "TEXRAIL.BO", "shortname": "TEXMACO RAIL & ENGINEERING LTD"}, {"symbol": "TEXRAIL.NS", "shortname": "TEXMACO RAIL & ENG. LTD."}]
    assert P.pick_symbol("Texmaco Rail & Engineering Limited", q)["symbol"] == "TEXRAIL.NS"
    assert P.pick_symbol("Five-Star Business Finance Limited", [{"symbol": "FIVESTAR.NS", "shortname": "FIVE-STAR BUS FIN LTD"}])["symbol"] == "FIVESTAR.NS"
    assert P.pick_symbol("Tata Power Limited", [{"symbol": "TATASTEEL.NS", "shortname": "TATA STEEL LTD"}]) is None
    assert P.pick_symbol("Happy Forgings Ltd", [{"symbol": "HAPPYFORGE-BL.NS", "shortname": "HAPPY FORGINGS LIMITED"}]) is None   # trade-for-trade series, not the stock


def test_price_is_read_from_the_chart_with_the_previous_close():
    body = json.dumps({"chart": {"result": [{"meta": {"regularMarketPrice": 110.5, "regularMarketTime": 1796897375},
                                              "timestamp": [1, 2, 3], "indicators": {"quote": [{"close": [100.0, 105.0, 110.5]}]}}]}})
    p = P.parse_price(body)
    assert p["price"] == 110.5 and p["prev_close"] == 105.0 and p["market_time"].startswith("2026-")


class _Client:
    def __init__(self):
        self.calls = []

    def get(self, url):
        self.calls.append(url)
        if "search" in url:
            return json.dumps({"quotes": [{"symbol": "ABC.NS", "shortname": "ABC INDUSTRIES LTD"}]}).encode()
        return json.dumps({"chart": {"result": [{"meta": {"regularMarketPrice": 50.0, "regularMarketTime": 1796897375}, "timestamp": [1, 2],
                                                  "indicators": {"quote": [{"close": [48.0, 50.0]}]}}]}}).encode()


def _db():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript("""CREATE TABLE peer_ticker (name_norm TEXT PRIMARY KEY, name, symbol, shortname, resolved_at TEXT NOT NULL, status TEXT NOT NULL);
                       CREATE TABLE peer_price (symbol TEXT PRIMARY KEY, price REAL, prev_close REAL, market_time TEXT, fetched_at TEXT NOT NULL);
                       CREATE TABLE peer_trend (symbol TEXT PRIMARY KEY, ret_1m REAL, ret_3m REAL, vol_ratio REAL, days INTEGER, fetched_at TEXT NOT NULL);""")
    return c


def test_refresh_resolves_once_and_respects_the_price_age():
    c, cl = _db(), _Client()
    assert P.refresh(c, cl, ["ABC Industries Limited"]) == (1, 0)
    n = len(cl.calls)
    assert P.refresh(c, cl, ["ABC Industries Limited"]) == (0, 0) and len(cl.calls) == n         # fresh enough: no new requests
    assert P.load_prices(c, ["ABC Industries Limited"])[P.name_norm("ABC Industries Limited")]["price"] == 50.0


def test_peer_view_adds_live_price_pe_and_drops_a_price_that_cannot_be_the_same_company():
    tbl = {"found": True, "page": 5, "unit": 1e6, "company": {"revenue": 100.0}, "peers": [
        {"name": "ABC Industries Limited", "revenue": 200.0, "price": 40.0, "pe": 20.0, "eps_diluted": 2.0, "ronw": 10.0, "check": True},
        {"name": "Odd Limited", "revenue": 300.0, "price": 40.0, "pe": 20.0, "eps_diluted": 2.0, "ronw": 10.0, "check": True}]}
    prices = {P.name_norm("ABC Industries Limited"): {"symbol": "ABC.NS", "price": 50.0, "prev_close": 48.0, "market_time": "2026-12-10T09:00:00+00:00"},
              P.name_norm("Odd Limited"): {"symbol": "ODD.NS", "price": 400.0, "prev_close": 390.0, "market_time": "2026-12-10T09:00:00+00:00"}}
    v = F.peer_table_view(tbl, 25.0, 2.0, prices=prices)
    a, b = v["peers"]
    assert (a["live_price"], a["live_pe"], a["day_pct"], a["since_print_pct"]) == (50.0, 25.0, 4.2, 25.0)
    assert "live_price" not in b and v["live_count"] == 1 and v["median"]["live_pe"] == 25.0


def test_live_price_is_left_out_when_the_prospectus_prints_no_price_to_check_it_against():
    tbl = {"found": True, "page": 5, "unit": 1e6, "company": {"revenue": 100.0}, "peers": [
        {"name": "ABC Industries Limited", "revenue": 200.0, "price": None, "pe": 20.0, "eps_diluted": 2.0, "ronw": 10.0, "check": True}]}
    prices = {P.name_norm("ABC Industries Limited"): {"symbol": "ABC.NS", "price": 50.0, "prev_close": 48.0, "market_time": "2026-12-10T09:00:00+00:00"}}
    v = F.peer_table_view(tbl, 25.0, 2.0, prices=prices)
    assert "live_price" not in v["peers"][0] and v["live_count"] == 0


def test_trend_reads_price_change_and_volume_against_usual_and_says_none_when_short():
    closes = [100.0 + i for i in range(60)]
    vols = [1000] * 50 + [2000] * 10
    r = {"indicators": {"quote": [{"close": closes, "volume": vols}]}}
    t = P.trend(r)
    assert t["ret_3m"] == 59.0 and t["ret_1m"] == round((159 / 138 - 1) * 100, 1) and t["vol_ratio"] == 2.0 and t["days"] == 60
    short = P.trend({"indicators": {"quote": [{"close": closes[:10], "volume": vols[:10]}]}})
    assert short["ret_1m"] is None and short["ret_3m"] is None and short["vol_ratio"] is None


def test_peer_sentences_use_plain_words_and_the_right_direction():
    tbl = {"found": True, "page": 5, "unit": 1e6, "company": {"revenue": 100.0, "ronw": 12.0}, "peers": [
        {"name": "A Ltd", "revenue": 120.0, "price": 40.0, "pe": 30.0, "eps_diluted": 1.0, "ronw": 10.0, "check": True},
        {"name": "B Ltd", "revenue": 900.0, "price": 40.0, "pe": 40.0, "eps_diluted": 1.0, "ronw": 20.0, "check": True},
        {"name": "C Ltd", "revenue": 50.0, "price": 40.0, "pe": 20.0, "eps_diluted": 1.0, "ronw": 5.0, "check": True}]}
    v = F.peer_table_view(tbl, 35.0, None)
    s = " ".join(v["summary"])
    assert "On P/E it is the second most expensive of 4 (" in s and "above the peer median P/E of 30x" in s
    assert "return on net worth it is second of 4" in s and "closest in size is A Ltd" in s and "named 3 listed peers" in s
    assert v["closest"] == "A Ltd" and v["pe_vs_median_pct"] == 17
    assert "the most expensive of 4" in " ".join(F.peer_table_view(tbl, 99.0, None)["summary"])
    assert "the cheapest of 4" in " ".join(F.peer_table_view(tbl, 5.0, None)["summary"])
