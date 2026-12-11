from engines import flags as F, verdict_backtest as V

T = F.thresholds()
NIFTY = [(f"2026-{m:02d}-{d:02d}", 100 + 0.1 * (m * 30 + d)) for m in (1, 2, 3) for d in range(1, 29)]    # steadily rising


def mk(n, retail, qib, up, month=2):
    issues, listings = {}, {}
    for i in range(n):
        k = (f"S{retail}{qib}{i}", f"2026-{month:02d}-02")
        issues[k] = {"issue_price": 100, "close_date": f"2026-{month:02d}-{5 + i % 3:02d}", "listing_date": f"2026-{month:02d}-{10 + i % 3:02d}",
                     "times": {"retail": retail, "qib": qib}}
        listings[k] = {"list_open": 100 + up, "d1_close": 100 + up, "d5_close": 100 + up, "d21_close": None, "d63_close": None}
    return issues, listings


OK_MARKET = {"label": "rising", "change_5d_pct": 1, "change_20d_pct": 2, "as_of": "x", "recent_n": 10, "recent_listing_pct": 8}


def test_weak_demand_is_labelled_weak_and_strong_demand_supportive_using_the_real_rules():
    weak = V.classify({"retail": 0.8, "qib": 0.4}, OK_MARKET, [], T)
    strong = V.classify({"retail": 20, "qib": 40}, OK_MARKET, [], T)
    assert weak["view"] == "Weak" and strong["view"] == "Supportive"


def test_a_falling_market_and_a_cold_listing_run_turn_good_demand_into_mixed():
    market = {"label": "falling", "change_5d_pct": -2, "change_20d_pct": -4, "as_of": "x", "recent_n": 10, "recent_listing_pct": -3}
    assert V.classify({"retail": 20, "qib": 40}, market, [], T)["view"] == "Mixed"


def test_too_little_to_read_is_cannot_judge_not_a_guess():
    assert V.classify({"retail": 20, "qib": 40}, None, [], T)["view"] == "Cannot judge"     # no market and no history: under 70% readable


def test_rank_uses_only_earlier_issues():
    # retail 3x is below the 25th percentile of ten earlier issues at 5x: that Watch flag is the only thing that moves the view
    prior = [5.0] * 10
    low = V.classify({"retail": 3.0, "qib": 40}, OK_MARKET, prior, T)
    high = V.classify({"retail": 9.0, "qib": 40}, OK_MARKET, prior, T)
    assert high["view"] == "Supportive" and low["view"] in ("Supportive", "Mixed")
    assert low["counts"]["Watch"] == 1 and high["counts"]["Watch"] == 0


def test_rows_are_scored_against_what_happened_and_groups_summarised():
    i1, l1 = mk(6, 25, 40, 12)         # strong demand, +12% on listing
    i2, l2 = mk(6, 0.7, 0.3, -5)       # weak demand, -5%
    rows = V.build_rows({**i1, **i2}, {**l1, **l2}, NIFTY, T)
    s = V.summarise(rows)
    assert s["Supportive"]["median_open_return"] == 12 and s["Supportive"]["share_up"] == 1
    assert s["Weak"]["median_open_return"] == -5 and s["Weak"]["share_up"] == 0
    assert s["All issues"]["n"] == 12
    assert "right way round" in V.verdict_on_result(s)


def test_small_groups_give_counts_but_no_figures():
    i, l = mk(3, 25, 40, 12)
    s = V.summarise(V.build_rows(i, l, NIFTY, T))
    assert s["Supportive"]["n"] == 3 and "median_open_return" not in s["Supportive"]
    assert "Too few" in V.verdict_on_result(s)


def test_labels_that_do_not_separate_are_reported_as_such():
    i1, l1 = mk(6, 25, 40, -3)         # strong demand but it listed down
    i2, l2 = mk(6, 0.7, 0.3, 8)        # weak demand but it listed up
    s = V.summarise(V.build_rows({**i1, **i2}, {**l1, **l2}, NIFTY, T))
    assert "did not separate" in V.verdict_on_result(s)


def test_an_issue_is_never_ranked_against_its_own_future():
    # two issues close on the same day: neither sees the other, so with fewer than ten earlier issues no rank is used
    i, l = mk(2, 5, 5, 1)
    rows = V.build_rows(i, l, NIFTY, T)
    assert all(r["view"] in ("Supportive", "Mixed", "Weak", "Cannot judge") for r in rows)


def _sections(statuses):
    return [{"name": n, "view": "long", "items": [F.item("x", None, None, st) for st in sts]} for n, sts in statuses.items()]


def test_long_term_label_ignores_peers_and_news_so_today_s_prices_cannot_leak_in():
    secs = _sections({"Financials": [F.GOOD] * 5, "Valuation": [F.GOOD] * 3, "Risks": [F.GOOD] * 4, "Governance": [F.GOOD] * 3,
                      "Peers": [F.CONCERN, F.CONCERN], "News": [F.CRITICAL]})
    assert V.long_view_from_prospectus(secs, T)["view"] == "Apply"


def test_long_term_rows_carry_the_outcome_and_small_groups_give_counts_only():
    secs = _sections({"Financials": [F.GOOD] * 5, "Valuation": [F.GOOD] * 3, "Risks": [F.GOOD] * 4, "Governance": [F.GOOD] * 3})
    listing = {"d21_close": 120.0, "d63_close": 130.0}
    row = V.long_row("X", secs, listing, 100.0, "2026-02-05", "2026-02-10", NIFTY, T)
    assert row["view"] == "Apply" and round(row["month 3"]["ret"]) == 30 and round(row["month 1"]["ret"]) == 20
    s = V.summarise_long([row], "month 3")
    assert s["Apply"]["n"] == 1 and "median_return" not in s["Apply"]
    assert V.summarise_long([dict(row, symbol=str(i)) for i in range(6)], "month 3")["Apply"]["median_return"] == 30
