"""Phase 7a: the valuation must agree with the EPS the prospectus prints, cost of goods must be read whole, and
impossible working-capital days must never be stored. Wordings and numbers are from real prospectuses (Dec 2026 issues)."""
from analysis import labels, offer as O
from engines import financials as F
from tests.test_calc import BASE, run_calc

SWARA = ("Some of the quantitative factors which may form the basis for calculating the Offer Price are set forth below:\n"
         "1. Basic and diluted earnings per Equity Share (“EPS”)\nFinancial Year/Period Basic EPS (₹) Diluted EPS (₹) Weight\n"
         "For the three months ended June 30, 2026* 0.68 0.67 -\nMarch 31, 2026 4.24 4.24 3\nMarch 31, 2025 3.69 3.69 2\n"
         "March 31, 2024 4.35 4.35 1\nWeighted Average 4.07 4.07\n"
         "2. Price/Earning (“P/E”) ratio in relation to the Price Band\nBased on basic EPS for the financial year ended March 31, 2026 [●] [●]")
MATANGI = ("1. Basic & Diluted Earnings per share (EPS):\nYear/Month ended EPS Basic/ Diluted(₹) Weight\n"
           "March 31, 2025 (Consolidated) 10.79 2\nMarch 31, 2026 (Consolidated) 10.36 3\nWeighted Average 9.27\n"
           "2. Price to Earnings (P/E) ratio in relation to Offer Price of ₹[●]\nMarch 31, 2026 20.98 3\nWeighted Average 23.53")


def test_printed_eps_is_read_for_the_latest_full_year():
    b = O.read_basis(["cover", SWARA])
    assert (b["eps_year"], b["eps_basic"], b["eps_diluted"], b["eps_page"]) == (2026, 4.24, 4.24, 2)


def test_consolidated_tag_is_skipped_and_the_pe_table_is_not_taken_for_eps():
    b = O.read_basis([MATANGI])
    assert (b["eps_year"], b["eps_diluted"]) == (2026, 10.36)            # not the 20.98 in the P/E table below it


def test_a_loss_is_read_with_its_sign():
    page = "Basic EPS\nDiluted EPS\nWeighted Average (3.26) (3.26)\n1. Basic and diluted EPS\nMarch 31, 2026 (3.09) (3.09) 3"
    assert O.read_basis([page])["eps_diluted"] == -3.09


STMTS = {"latest_year": "FY26", "series": {"net_worth": {"FY26": 2308.46}, "pat": {"FY26": 291.65}, "revenue": {"FY26": 2578.6}}}
OFFER = {"shares_before": 108_338_049, "structure_page": 90, "fresh": {"shares": None, "rupees": 6.0e9, "text": "face value of ₹ 1 each"},
         "ofs": {"shares": 0, "rupees": 0, "text": None},
         "printed": {"eps_basic": 27.16, "eps_diluted": 27.03, "eps_year": 2026, "eps_page": 171, "eps_quote": "March 31, 2026 27.16 27.03 3"}}


def test_a_matching_share_count_gives_two_named_pes():
    v = F.valuation(STMTS, OFFER, 473.0)
    assert v["available"] and v["check"]["status"] == "ok"
    assert v["pe"] == 17.5                                              # 473 / 27.03: the prospectus basis
    assert v["pe_post"] == 19.6                                         # post-IPO value / profit: higher because of the new shares
    assert v["pe_post"] > v["pe"]


def test_a_gap_of_five_to_twenty_five_percent_still_shows_but_says_so():
    mid = dict(OFFER, shares_before=95_000_000)                         # profit per share 30.70 against 27.03 printed: +13.6%
    v = F.valuation(STMTS, mid, 473.0)
    assert v["available"] and v["check"]["status"] == "differs"
    assert v["pe"] == 17.5 and "average number of shares" in v["note"]  # the prospectus-basis P/E does not depend on our share count


def test_a_gap_above_twenty_five_percent_hides_the_valuation():
    bad = dict(OFFER, shares_before=60_000_000)                         # profit per share 48.6 against 27.03 printed
    v = F.valuation(STMTS, bad, 473.0)
    assert not v["available"] and v["check"]["status"] == "failed" and "27.03" in v["reason"]


def test_a_loss_maker_with_paid_up_capital_above_net_worth_is_not_refused():
    # Atomberg: paid-up capital Rs 5,152 mn is above net worth Rs 1,861 mn because of accumulated losses; printed EPS is -3.09
    st = {"latest_year": "FY26", "series": {"net_worth": {"FY26": 186.146}, "pat": {"FY26": -148.881}, "revenue": {"FY26": 1293.8}}}
    off = {"shares_before": 515_251_381, "structure_page": 114,
           "fresh": {"shares": None, "rupees": 4.25e9, "text": "Fresh Issue of up to [●] Equity Shares of face value of ₹10 each"},
           "ofs": {"shares": 71_225_656, "rupees": None, "text": None},
           "printed": {"eps_basic": -3.09, "eps_diluted": -3.09, "eps_year": 2026, "eps_page": 200, "eps_quote": "March 31, 2026 (3.09) (3.09) 3"}}
    v = F.valuation(st, off, 127.0)
    assert v["available"] and v["pe"] is None and v["check"]["status"] == "differs"


def test_printed_eps_alone_gives_the_prospectus_pe_when_our_profit_is_missing():
    st = {"latest_year": "FY26", "series": {"net_worth": {"FY26": 100.0}, "revenue": {"FY26": 500.0}}}   # Lalbaba: P&L not read
    off = dict(OFFER, printed={"eps_basic": 5.8, "eps_diluted": 5.8, "eps_year": 2026, "eps_page": 159, "eps_quote": "x"})
    v = F.valuation(st, off, 422.0)
    assert v["available"] and v["pe"] == 72.8 and v["pe_post"] is None and v["check"]["status"] == "unchecked"


def test_without_a_printed_table_the_valuation_still_shows_but_says_it_was_not_checked():
    v = F.valuation(STMTS, dict(OFFER, printed={}), 473.0)
    assert v["available"] and v["check"]["status"] == "unchecked" and "Not cross-checked" in v["note"]


def test_tolerance_is_five_percent_of_the_closer_of_basic_and_diluted():
    c = F.eps_check(291.65, 108_338_049, {"eps_basic": 28.0, "eps_diluted": 25.9, "eps_year": 2026, "eps_page": 1}, "FY26")
    assert c["status"] == "ok"                                          # own 26.92 is 3.9% from the diluted figure


def test_price_to_sales_is_not_given_for_a_lender():
    assert F.valuation(STMTS, OFFER, 473.0, lender=True)["ps"] is None
    assert F.valuation(STMTS, OFFER, 473.0)["ps"] is not None


# ---- cost of goods and working-capital days ------------------------------------------------------------------------------

def _metric(label):
    c = labels.clean_label if hasattr(labels, "clean_label") else None
    from analysis.numbers import clean_label
    text = clean_label(label)
    return next((r.metric for r in labels.PL if r.pattern.search(text)), None)


def test_singular_and_bracketed_cost_lines_are_all_cost_of_goods():
    for line in ("Cost of material consumed", "Cost of Material Consumed", "Cost of raw material and components consumed",
                 "Cost of materials consumed", "(Increase)/ decrease in inventories of finished goods, work-in-progress and traded goods",
                 "Changes in Inventories", "Purchase of traded goods", "Purchases of stock-in-trade"):
        assert _metric(line) == "cogs_part", line
    assert _metric("Other expenses") == "other_expenses"


def test_negative_cost_of_goods_gives_no_days(tmp_path):
    # Gujarat Victory before the fix: only the inventory change (-91) had been read as cost of goods
    items = dict(BASE, receivables=[300, 305, 1000], inventory=[760, 760, 794], payables=[800, 986, 984], cogs=[-60, -247, -91])
    r = run_calc(tmp_path, items)["ratios"]
    assert set(r["DIO (days, on COGS)"].values()) == {"n/a"} and set(r["DPO (days, on COGS)"].values()) == {"n/a"}
    assert set(r["Cash conversion cycle"].values()) == {"n/a"}


def test_whole_cost_of_goods_gives_believable_days(tmp_path):
    items = dict(BASE, receivables=[300, 305, 1000], inventory=[760, 760, 794], payables=[800, 986, 984], cogs=[4780, 5570, 7387])
    r = run_calc(tmp_path, items)["ratios"]
    assert r["DIO (days, on COGS)"]["FY26"] == "39 days"
    assert r["Cash conversion cycle"]["FY26"] != "n/a"


def test_days_beyond_four_years_are_not_stored(tmp_path):
    items = dict(BASE, receivables=[300, 305, 1000], inventory=[90000, 90000, 90000], payables=[10, 10, 10], cogs=[100, 100, 100])
    assert set(run_calc(tmp_path, items)["ratios"]["DIO (days, on COGS)"].values()) == {"n/a"}
