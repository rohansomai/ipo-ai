import json
from datetime import date, datetime, timezone

from collectors import listed_price, news
from engines import technicals as TE


def candles(n, start=100.0, step=1.0):
    return [{"day": f"2026-01-{k + 1:02d}", "open": start + k * step, "high": start + k * step + 1, "low": start + k * step - 1,
             "close": start + k * step, "volume": 1000 + k} for k in range(n)]


def test_indicators_blank_until_enough_days():
    rows = candles(10)
    s = TE.summary(rows, 100)
    assert s["sma20"] is None and s["rsi14"] is None and s["short_history"] and s["vs_issue_pct"] == 9.0
    s = TE.summary(candles(60), 100)
    assert s["sma20"] is not None and s["sma50"] is not None and s["sma200"] is None and s["rsi14"] == 100.0
    assert TE.rsi([5.0] * 20) == 100.0 or TE.rsi([5.0] * 20) is None


def test_rsi_of_falling_series_is_zero():
    assert TE.rsi([float(x) for x in range(30, 0, -1)]) == 0.0


def test_lockins_from_allotment():
    rows = TE.lockins("2026-12-11", today=date(2026, 12, 20))
    assert rows[0]["date"] == "2027-01-10" and rows[1]["date"] == "2027-03-11" and rows[4]["date"] == "2028-06-11"
    assert TE.lockins(None) == []


def _yahoo(days):
    ts = [int(datetime(*d, 3, 45, tzinfo=timezone.utc).timestamp()) for d in days]
    n = len(ts)
    q = {"open": [10.0] * n, "high": [11.0] * n, "low": [9.0] * n, "close": [10.5] * n, "volume": [100] * n}
    return json.dumps({"chart": {"result": [{"timestamp": ts, "indicators": {"quote": [q]}}]}}).encode()


def test_candles_accepted_only_when_series_starts_on_listing_day():
    ok = listed_price.parse_candles(_yahoo([(2026, 12, 14), (2026, 12, 15)]), "2026-12-14")
    assert len(ok) == 2 and ok[0]["day"] == "2026-12-14"
    assert listed_price.parse_candles(_yahoo([(2026, 12, 15), (2026, 12, 16)]), "2026-12-14") is None   # another company's older series


RSS = b"""<?xml version="1.0"?><rss><channel>
<item><title>Acme Gears IPO opens today - Mint</title><link>http://a/1</link><pubDate>Mon, 07 Dec 2026 08:00:00 GMT</pubDate><source>Mint</source></item>
<item><title>SEBI order against Acme Gears promoter - Mint</title><link>http://a/2</link><pubDate>Tue, 08 Dec 2026 08:00:00 GMT</pubDate><source>Mint</source></item>
<item><title>Other firm raid story</title><link>http://a/3</link></item>
<item><title></title><link>http://a/4</link></item></channel></rss>"""


def test_feed_parse_company_match_and_clear_terms_only():
    items = news.parse_feed(RSS)
    assert len(items) == 3
    mine = [i for i in items if news.about_company(i["title"], "Acme Gears Limited")]
    assert [i["url"] for i in mine] == ["http://a/1", "http://a/2"]
    assert news.match_terms(mine[0]["title"]) is None
    assert news.match_terms(mine[1]["title"])[1] == "concern"
    assert news.match_terms("Company posts record profit and a new plant") is None
