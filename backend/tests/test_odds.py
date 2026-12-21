"""Odds engine tests: the worked example in plan.md section 6.4 (price 500, lot 30)."""
import pytest

from engines import odds as O


def test_minimum_nii_lots_matches_plan():
    assert O.min_nii_lots(30, 500) == 14          # 14 lots = Rs 2.1 lakh


def test_retail_example():
    p = O.lottery_p(3_500_000, 1, 30, 2_300_000)
    assert p == pytest.approx(0.0507, abs=1e-3)
    assert O.at_least_one(p, 4) == pytest.approx(0.189, abs=2e-3)


def test_snii_and_bnii_examples():
    assert O.lottery_p(500_000, 14, 30, 60_000) == pytest.approx(0.0198, abs=1e-3)
    assert O.lottery_p(1_000_000, 14, 30, 9_000) == pytest.approx(0.2644, abs=1e-3)


def test_undersubscribed_is_full_allotment():
    r = O.compute_odds({"retail": (1000, 800)}, 30, 500)[0]
    assert r["kind"] == "full" and r["p_low"] == r["p_high"] == 1.0


def test_oversubscribed_retail_range_and_accounts():
    r = O.compute_odds({"retail": (3_500_000, 70_000_000)}, 30, 500, accounts=4)[0]     # 20x
    assert r["kind"] == "lottery"
    assert 0 < r["p_low"] < r["p_high"] <= 1
    assert r["p_accounts_low"] > r["p_low"]
    assert r["estimated"] is True and r["assumed_avg_lots"] == [1.1, 1.6]


def test_mild_nii_oversubscription_is_proportional():
    # bNII subscribed 1.5x: 10 lakh bid = 67 lots, 67/1.5 = 44 lots >= 14 minimum -> no lottery
    r = O.compute_odds({"bnii": (1_000_000, 1_500_000)}, 30, 500)[0]
    assert r["kind"] == "proportional" and r["p_low"] == 1.0


def test_snii_minimum_bid_is_lottery_once_oversubscribed():
    r = O.compute_odds({"snii": (500_000, 1_500_000)}, 30, 500)[0]       # 14 lots / 3x < 14
    assert r["kind"] == "lottery" and r["lots_expected"] == 14


def test_missing_data():
    assert O.compute_odds({"retail": (None, None)}, 30, 500)[0]["kind"] == "unknown"


def test_employee_quota_is_proportionate_without_assumptions():
    # TMC, 9 Dec 2026: 36,363 shares reserved, 86,158 bid
    r = O.compute_odds({"employee": (36363, 86158)}, 23, 642, accounts=2)[0]
    assert r["kind"] == "proportional" and r["p_low"] == r["p_high"] == pytest.approx(36363 / 86158)
    assert r["p_accounts_low"] == pytest.approx(1 - (1 - 36363 / 86158) ** 2) and "discount" in r["note"]
    full = O.compute_odds({"employee": (900900, 94645)}, 115, 130)[0]          # InCred: 0.1x so far
    assert full["kind"] == "full" and full["p_low"] == 1.0


def test_shareholder_quota_is_a_separate_lottery_from_retail():
    out = O.compute_odds({"retail": (1_000_000, 20_000_000), "shareholder": (100_000, 500_000)}, 10, 500, accounts=1)
    retail, sh = out
    assert sh["category"] == "shareholder" and sh["kind"] == "lottery" and sh["p_high"] > retail["p_high"]
    assert sh["with_retail_high"] == pytest.approx(1 - (1 - sh["p_high"]) * (1 - retail["p_high"]))
    assert "separate draw" in sh["note"]


def test_ratio_text_says_the_per_application_chance_in_plain_counts():
    from engines.odds import ratio_text
    assert ratio_text(0.25, 0.25) == "About 1 in 4 applications gets shares"
    assert ratio_text(0.055, 0.08) == "About 1 in 13 to 1 in 18 applications gets shares"
    assert ratio_text(0.63, 0.70) == "About 6 to 7 in every 10 applications get shares"
    assert ratio_text(1.0, 1.0) == "Every application gets shares"
    assert ratio_text(None, None) is None


def test_ratio_does_not_change_with_the_number_of_accounts():
    from engines.odds import compute_odds
    sub = {"retail": (3_500_000, 70_000_000)}
    one, four = compute_odds(sub, 30, 500, accounts=1)[0], compute_odds(sub, 30, 500, accounts=4)[0]
    assert one["one_in"] == four["one_in"] and one["p_accounts_low"] != four["p_accounts_low"]
