"""Signal rules and the planner. The planner cases are the examples listed in plan section 17.3."""
import pytest

from engines import odds, planner, signal

CFG = signal.DEFAULTS
LOT_AMOUNT = 15_000


def items(**colours):
    base = {"profitability": "Green", "revenue_growth": "Green", "auditor_remarks": "Green", "litigation": "Green",
            "wilful_defaulter": "Green", "use_of_proceeds": "Green", "roe": "Green", "roce": "Green"}
    base.update(colours)
    return [{"id": k, "title": k, "colour": v} for k, v in base.items()]


def rows(retail_x, qib_x):
    return {"retail": {"shares_offered": 1000, "shares_bid": 1000 * retail_x}, "qib": {"shares_offered": 1000, "shares_bid": 1000 * qib_x}}


CLOSED = {"status": "closed", "last_day": True}


# ---- signal -----------------------------------------------------------------------------------------------------------
def test_a_failed_mandatory_check_always_skips():
    s = signal.compute_signal(items(profitability="Red"), rows(50, 50), CLOSED)
    assert s["code"] == "skip" and s["failed_gates"] == ["profitability"] and "lost money" in s["fired"][0]
    assert signal.compute_signal(items(litigation="Red"), rows(50, 50), {"status": "open", "last_day": False})["code"] == "skip"


def test_wait_for_the_last_day_whatever_the_demand():
    s = signal.compute_signal(items(), rows(50, 50), {"status": "open", "last_day": False})
    assert s["code"] == "wait"


def test_long_term_listing_only_and_skip():
    assert signal.compute_signal(items(), rows(1, 1), CLOSED)["code"] == "long_term"
    weak_quality = items(roe="Red", roce="Red", revenue_growth="Amber", auditor_remarks="Amber", litigation="Amber")
    strong = signal.compute_signal(weak_quality, rows(3, 2), CLOSED)
    assert strong["quality"] < 60 and strong["strong_demand"] and strong["code"] == "listing_only"
    weak = signal.compute_signal(weak_quality, rows(1.2, 0.5), CLOSED)
    assert weak["code"] == "skip" and "Retail subscribed 1.20x" in " ".join(weak["fired"])


def test_unreadable_profit_or_a_lender_gives_no_signal():
    no_profit = [i for i in items() if i["id"] != "profitability"]
    assert signal.compute_signal(no_profit, rows(5, 5), CLOSED)["code"] == "cannot_judge"
    lender = signal.compute_signal(items(), rows(5, 5), dict(CLOSED, partial="lender"))
    assert lender["code"] == "cannot_judge" and lender["quality"] is None and "lender" in lender["why"]


def test_signal_states_what_it_cannot_check():
    s = signal.compute_signal(items(), rows(1, 1), CLOSED)
    assert len(s["not_checked"]) == 2 and not any("GMP" in x or "grey" in x.lower() for x in s["fired"])


# ---- planner ----------------------------------------------------------------------------------------------------------
def ipo(symbol="AAA", retail_x=3.0, quality_items=None, status="open", cats=None, days=None, lot_amount=LOT_AMOUNT, **kw):
    sig = signal.compute_signal(quality_items or items(), rows(retail_x, 2), CLOSED)
    sub = {"retail": (1_000_000, 1_000_000 * retail_x), "snii": (500_000, 800_000), "bnii": (900_000, 1_400_000)}
    sub.update(kw.get("sub", {}))
    categories = cats if cats is not None else odds.compute_odds(sub, 100, lot_amount / 100, 1)
    for c in categories:
        c["provisional"] = kw.get("provisional", False)
    return {"symbol": symbol, "name": symbol + " Ltd", "status": status, "days_to_open": days, "close_date": "2026-12-11",
            "signal": sig, "lot_amount": lot_amount, "categories": categories, "timetable": {"allotment": "2026-12-14"}}


def plan(budget, accounts, ipos, style="safer", **kw):
    return planner.build_plan(budget, accounts, style, ipos, CFG, **kw)


def test_small_budget_never_exceeds_itself():
    p = plan(30_000, [{"name": "Me", "funds": 30_000}], [ipo("AAA"), ipo("BBB")])
    assert p["verdict"] == "plan" and len(p["lines"]) <= 2 and p["summary"]["blocked"] <= 30_000


def test_four_accounts_two_shareholders_get_separate_second_draw():
    accts = [{"name": n, "funds": 100_000, "shareholder_of": ["AAA"] if n in ("A", "B") else []} for n in "ABCD"]
    sub = {"shareholder": (50_000, 200_000)}
    i = ipo("AAA", cats=odds.compute_odds({"retail": (1_000_000, 3_000_000), "shareholder": (50_000, 200_000)}, 100, 150, 1))
    p = plan(400_000, accts, [i], reserve_pct=0, cap_pct=100)
    cats = sorted((l["account"], l["category"]) for l in p["lines"])
    assert [c for c in cats if c[1] == "retail"] == [(a, "retail") for a in "ABCD"]
    assert [c for c in cats if c[1] == "shareholder"] == [("A", "shareholder"), ("B", "shareholder")]
    assert p["summary"]["chance_any_mid"] > max(l["p_mid"] for l in p["lines"])     # separate draws add up


def test_big_nii_appears_only_as_an_alternative_with_its_warning():
    p = plan(1_200_000, [{"name": "Me", "funds": 1_200_000}], [ipo("AAA")], cap_pct=100, reserve_pct=0)
    big = [o for o in p["alternatives"] if o["category"] == "bnii"]
    assert big and big[0]["amount"] > 1_000_000 and "Net banking" in big[0]["note"]
    assert all(l["category"] != "bnii" for l in p["lines"])


def test_final_undersubscribed_retail_switches_to_extra_lots():
    i = ipo("AAA", retail_x=0.6)                      # final figures: every valid application is allotted in full
    p = plan(500_000, [{"name": "Me", "funds": 500_000}], [i], reserve_pct=0, cap_pct=100)
    assert p["lines"][0]["lots"] == 13 and p["lines"][0]["amount"] <= 200_000
    live = ipo("AAA", retail_x=0.6, provisional=True)
    one = plan(500_000, [{"name": "Me", "funds": 500_000}], [live], reserve_pct=0, cap_pct=100)
    assert one["lines"][0]["lots"] == 1 and one["summary"]["unsure_lines"] == 1 and one["summary"]["chance_any_mid"] is None


def test_budget_below_one_lot_or_nothing_passing_is_skip_this_week():
    assert plan(10_000, [{"name": "Me", "funds": 10_000}], [ipo("AAA")])["verdict"] == "skip"
    bad = ipo("AAA", quality_items=items(profitability="Red"))
    p = plan(100_000, [{"name": "Me", "funds": 100_000}], [bad])
    assert p["verdict"] == "skip" and p["skipped"][0]["reason"].startswith("Fails your mandatory checks")
    assert plan(100_000, [], [ipo("AAA")])["verdict"] == "skip"


def test_styles_set_the_quality_bar():
    mid = items(roe="Red", roce="Red", revenue_growth="Amber", auditor_remarks="Amber", litigation="Amber", use_of_proceeds="Amber")   # quality 50%
    i = ipo("AAA", quality_items=mid)
    q = i["signal"]["quality"]
    assert CFG["quality_floor"] <= q < CFG["quality_threshold"]
    acct = [{"name": "Me", "funds": 100_000}]
    assert plan(100_000, acct, [i], "safer")["verdict"] == "skip"
    assert plan(100_000, acct, [i], "balanced")["verdict"] == "plan"


def test_cap_per_ipo_and_reserve_for_ipos_opening_soon():
    accts = [{"name": n, "funds": 100_000} for n in "ABCDEF"]
    soon = ipo("SOON", status="upcoming", days=2)
    p = plan(200_000, accts, [ipo("AAA"), soon], cap_pct=40)
    assert p["reserve"] == 50_000 and p["summary"]["blocked"] <= 80_000       # capped at 40% of the budget
    assert p["coming_soon"][0]["symbol"] == "SOON"


def test_chance_of_any_win_is_exact():
    p = plan(100_000, [{"name": "A", "funds": 50_000}, {"name": "B", "funds": 50_000}], [ipo("AAA")], reserve_pct=0)
    ps = [l["p_mid"] for l in p["lines"]]
    assert p["summary"]["chance_any_mid"] == pytest.approx(1 - (1 - ps[0]) * (1 - ps[1]))


def test_settings_validation(tmp_path, monkeypatch):
    monkeypatch.setattr(signal, "SETTINGS_FILE", tmp_path / "settings.json")
    assert signal.validate({"quality_threshold": "70"})[0] == {"quality_threshold": 70.0}
    assert signal.validate({"nope": 1})[1].startswith("Unknown")
    assert signal.validate({"quality_threshold": 150})[1] and signal.validate({"quality_threshold": "x"})[1]
    assert signal.validate({"quality_floor": 80, "quality_threshold": 60})[1]          # floor above the bar
    signal.save_settings({"quality_threshold": 70})
    assert signal.settings()["quality_threshold"] == 70 and signal.settings()["quality_floor"] == CFG["quality_floor"]


def test_peer_context_replaces_the_not_checked_line():
    s = signal.compute_signal(items(), rows(1, 1), CLOSED, peer_context={"line": "Valuation: P/E 20x, inside the peer range."})
    assert "Valuation: P/E 20x, inside the peer range." in s["fired"]
    assert not any(n.startswith("Valuation against peers") for n in s["not_checked"])
    s = signal.compute_signal(items(), rows(1, 1), CLOSED, peer_context={"gap": "the prospectus says there are no comparable listed companies"})
    assert "Valuation against peers: the prospectus says there are no comparable listed companies" in s["not_checked"]
