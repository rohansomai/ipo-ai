import json

from collectors import history as H
from engines import history as E, signal


def test_parse_history_keeps_mainboard_and_dates():
    rows = [{"securityType": "Equity", "symbol": "AAA", "company": "A Ltd", "ipoStartDate": "04-DEC-2026", "ipoEndDate": "08-DEC-2026",
             "listingDate": "-", "issuePrice": "-", "issueType": "Fresh Issue"},
            {"securityType": "Equity", "symbol": "BBB", "company": "B", "ipoStartDate": "16-SEP-2026", "ipoEndDate": "18-SEP-2026",
             "listingDate": "23-SEP-2026", "issuePrice": "84", "issueType": "OFS"},
            {"securityType": "SME", "symbol": "CCC"}]
    out = H.parse_history(rows)
    assert [r["symbol"] for r in out] == ["AAA", "BBB"]
    assert out[0]["issue_price"] is None and out[0]["listing_date"] is None
    assert out[1]["issue_price"] == 84 and out[1]["listing_date"] == "2026-09-23" and out[1]["open_date"] == "2026-09-16"


def test_parse_yahoo_skips_missing_closes():
    body = json.dumps({"chart": {"result": [{"timestamp": [1700000000, 1700086400, 1700172800],
                                             "indicators": {"quote": [{"close": [100.0, None, 102.0]}]}}]}})
    assert [c for _, c in H.parse_yahoo(body)] == [100.0, 102.0]


def test_market_trend_labels():
    up = [(f"d{i}", 100 + i) for i in range(30)]
    down = [(f"d{i}", 200 - i) for i in range(30)]
    mixed = [(f"d{i}", 100 + i) for i in range(25)] + [(f"e{i}", 124 - i) for i in range(5)]
    assert E.market_trend(up)["label"] == "rising" and E.market_trend(down)["label"] == "falling"
    assert E.market_trend(mixed)["label"] == "mixed"
    assert E.market_trend(up[:10]) is None


def test_base_rates_and_rank():
    issues = {(f"S{i}", "d"): {"retail": i / 2} for i in range(1, 21)}        # 0.5x .. 10x
    r = E.base_rates(issues)["retail"]
    assert r["n"] == 20 and r["share_over_1x"] == 0.9 and r["median"] == 5.25
    assert E.rank(issues, "retail", 5.1) == 0.5 and E.rank(issues, "retail", None) is None
    assert E.base_rates({("S", "d"): {"retail": 2}}) == {}                      # too little history to say anything


def test_signal_shows_market_and_rank_without_changing_the_answer():
    items = [{"id": k, "title": k, "colour": "Green"} for k in ("profitability", "revenue_growth", "auditor_remarks", "litigation")]
    mk = {"label": "falling", "change_5d_pct": -2.0, "change_20d_pct": -4.0, "as_of": "x"}
    s = signal.compute_signal(items, {"retail": {"shares_offered": 10, "shares_bid": 30}, "qib": {"shares_offered": 10, "shares_bid": 20}},
                              {"status": "closed", "last_day": True}, market=mk, ranks={"retail": 0.8})
    assert s["code"] == "long_term"
    assert any("Nifty is falling" in f for f in s["fired"]) and any("higher than 80%" in f for f in s["fired"])
