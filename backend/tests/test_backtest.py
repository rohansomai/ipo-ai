from engines import backtest as B

CFG = {"strong_retail_x": 2.0, "strong_qib_x": 1.0}
NIFTY = [(f"2026-01-{d:02d}", 100 + d) for d in range(1, 29)]


def mk(n, retail, qib, up):
    issues, listings = {}, {}
    for i in range(n):
        k = (f"S{retail}{i}", "2026-01-02")
        issues[k] = {"issue_price": 100, "close_date": "2026-01-05", "listing_date": "2026-01-08", "times": {"retail": retail, "qib": qib}}
        listings[k] = {"list_open": 100 + up, "d1_close": 100 + up, "d5_close": 100 + 2 * up, "d21_close": None, "d63_close": None}
    return issues, listings


def test_groups_split_by_the_demand_rule_and_measure_against_nifty():
    i1, l1 = mk(6, 5, 3, 10)        # strong demand, +10% on listing
    i2, l2 = mk(6, 1.2, 0.5, -4)    # weak demand, -4%
    rows = B.build_rows({**i1, **i2}, {**l1, **l2}, NIFTY)
    g = B.by_group(rows, CFG)
    assert g["rule"]["strong"]["listing"]["median_return"] == 10 and g["rule"]["strong"]["listing"]["share_up"] == 1
    assert g["rule"]["not_strong"]["listing"]["median_return"] == -4 and g["rule"]["not_strong"]["listing"]["share_up"] == 0
    d1 = g["rule"]["strong"]["day 1"]
    nifty_move = (NIFTY[7][1] / NIFTY[4][1] - 1) * 100            # close on 5 Jan to close on 8 Jan (listing day)
    assert abs(d1["median_vs_nifty"] - (10 - nifty_move)) < 0.1
    assert "month 1" not in g["rule"]["strong"]                    # no data, so nothing is claimed


def test_too_few_issues_gives_no_numbers():
    i, l = mk(3, 5, 3, 10)
    assert B.by_group(B.build_rows(i, l, NIFTY), CFG)["rule"]["strong"] == {}
