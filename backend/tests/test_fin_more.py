"""Phase 7e readers: per-share series, printed gross profit, revenue splits that add up, the Units-column KPI layout, wrapped statement rows,
total profit under an 'Attributable to' split, one-off items kept out of EBITDA, the returns split, and lender rows that need the company's own page."""
from analysis import fin_extra as X
from analysis import offer as O
from analysis import statements as S
from engines import financials as F

# ---- statements: Lalbaba p93 (blank line between a wrapped label and its numbers) and Encube p336 (total under "Attributable to") ----
LAL = """SUMMARY OF RESTATED CONSOLIDATED STATEMENT OF PROFIT AND LOSS
(₹ in million)
Particulars Note
For the period/year ended
June 30,
2026
March 31,
2026
March 31,
2025
March 31,
2024
Revenue from Operations 38 2,203.59 10,937.25 7,716.07 5,995.01
Other Income 39 11.47 42.29 18.44 9.39
(iv) Share of profit / (loss) of Associates and Joint
Ventures

(29.91) (60.67) (0.20) 3.04
(v) Restated Profit /(Loss) before Tax (iii + iv)

207.19 975.75 566.02 372.40
Total Tax Expenses
60.26 262.19 141.60 106.32
(vii) Restated Profit / (Loss) after Tax (v - vi)

146.93 713.56 424.42 266.08
(x) Restated Profit for the period / year attributable
to:

-Owners of the company

124.17 593.43 408.30 266.08
-Non controlling interest

22.76 120.13 16.12 -
"""


def _got(page, unit="₹ million"):
    facts, periods, _ = S.read_statement("pl", [page], [1], unit, [("3M Jun-26", 3), ("FY26", 12), ("FY25", 12), ("FY24", 12)])
    return {(f["metric"], f["period"]): f["value"] for f in facts}


def test_blank_line_between_wrapped_label_and_numbers_keeps_the_label():
    g = _got(LAL)
    assert g[("pbt", "FY26")] == 975.75 and g[("tax", "FY25")] == 141.60


def test_profit_is_the_total_not_the_owners_share():
    g = _got(LAL)
    assert g[("pat", "FY26")] == 713.56 and g[("pat", "3M Jun-26")] == 146.93      # not 593.43 / 124.17 (owners only)


ENC = """Restated Consolidated Statement of Profit and Loss
(₹ in million)
March 31, 2026 March 31, 2025 March 31, 2024
Revenue from operations 18,487 14,000 11,000
Restated Profit before Tax 5,902 3,342 2,081
Restated Profit for the year
Attributable to:
Equity holders of the parent 4,370 2,500 1,561
Non-controlling interests (3) (4) 0
4,367 2,496 1,561
"""


def test_total_under_attributable_to_is_read_when_the_two_shares_add_up():
    facts, _, _ = S.read_statement("pl", [ENC], [1], "₹ million")
    got = {(f["metric"], f["period"]): f["value"] for f in facts}
    assert got[("pat", "FY26")] == 4367 and got[("pat", "FY25")] == 2496


def test_total_that_does_not_equal_the_two_shares_is_not_read():
    bad = ENC.replace("4,367 2,496 1,561", "4,999 2,496 1,561")
    facts, _, _ = S.read_statement("pl", [bad], [1], "₹ million")
    assert not [f for f in facts if f["metric"] == "pat" and f["period"] == "FY26"]


INTEGRIS = """Restated Consolidated Statement of Profit and Loss
(All amounts in ₹ millions)
June 30, 2026 June 30, 2025 March 31, 2026
Total income 7,440.30 5,089.27 26,567.62
Restated profit before exceptional items and tax 618.56 417.82 1,841.12
Exceptional items 33 12.72 (2,362.18) (1,695.01)
Restated profit before tax for the period/year 605.84 2,780.00 3,536.13
"""


def test_profit_before_one_off_items_is_kept_apart_from_profit_before_tax():
    facts, _, _ = S.read_statement("pl", [INTEGRIS], [1], "₹ million")
    g = {(f["metric"], f["period"]): f["value"] for f in facts}
    assert g[("pbt_pre", "3M Jun-25")] == 417.82 and g[("pbt", "3M Jun-25")] == 2780.00


def test_ebitda_is_built_from_profit_before_the_one_off_line():
    series = {"revenue": {"FY26": 100.0}, "pbt": {"FY26": 60.0}, "pbt_pre": {"FY26": 10.0}, "finance_cost": {"FY26": 2.0},
              "depreciation": {"FY26": 3.0}, "other_income": {"FY26": 1.0}, "pat": {"FY26": 5.0}}
    facts = [{"metric": m, "period": "FY26", "value": v[ "FY26"], "verified": True, "unit": "₹ crore"} for m, v in series.items()]
    st = F.build_statements(facts, "₹ crore", ["FY26"])
    assert st["series"]["ebitda"]["FY26"] == 14.0                      # 10 + 2 + 3 - 1, not 64


def test_returns_split_multiplies_back_to_return_on_equity():
    s = {"periods": ["FY25", "FY26", "3M Jun-26"], "years": ["FY25", "FY26"], "revenue_cagr": None,
         "series": {"revenue": {"FY25": 100.0, "FY26": 150.0, "3M Jun-26": 40.0}, "pat": {"FY25": 10.0, "FY26": 15.0, "3M Jun-26": 4.0},
                    "total_assets": {"FY25": 200.0, "FY26": 300.0, "3M Jun-26": 310.0}, "net_worth": {"FY25": 50.0, "FY26": 75.0, "3M Jun-26": 80.0}}}
    rows = {r["key"]: r["values"] for r in F.performance_view(s)["rows"]}
    assert rows["ret_margin"] == {"FY25": 10.0, "FY26": 10.0} and "3M Jun-26" not in rows["ret_roe"]    # part-years are not annualised
    assert rows["ret_roe"]["FY26"] == 20.0
    assert round(rows["ret_margin"]["FY26"] / 100 * rows["ret_turnover"]["FY26"] * rows["ret_leverage"]["FY26"] * 100, 1) == 20.0


def test_returns_split_needs_positive_net_worth():
    s = {"periods": ["FY26"], "years": ["FY26"], "revenue_cagr": None,
         "series": {"revenue": {"FY26": 100.0}, "pat": {"FY26": 5.0}, "total_assets": {"FY26": 200.0}, "net_worth": {"FY26": -10.0}}}
    assert not [r for r in F.performance_view(s)["rows"] if r["key"].startswith("ret_")]


# ---- per share ----
EPS_FY = """Quantitative factors
1. Basic and diluted earnings per share (“EPS”):
Particulars Basic EPS (in ₹) Diluted EPS (in ₹) Weight
Fiscal 2026 3.72 3.72 3
Fiscal 2025 2.45 2.45 2
Fiscal 2024 0.75 0.75 1
Weighted Average 2.80 2.80
Period ended June 30, 2026* 1.84 1.84
"""
EPS_MAR = """Financial Year/ Period Ended Basic EPS (in ₹) Diluted EPS (in ₹) Weight
A. Basic and Diluted Earnings Per Share (“EPS”)
March 31, 2026 27.16 27.03 3
March 31, 2025 5.82 5.73 2
March 31, 2024 (1.38) (1.38) 1
Weighted Average 15.29 15.20 -
June 30, 2026* 3.82 3.81
"""


def test_per_share_reads_each_full_year_and_skips_the_part_year():
    r = X.per_share([EPS_FY])
    assert [(e["year"], e["basic"], e["diluted"]) for e in r["eps"]] == [("FY24", 0.75, 0.75), ("FY25", 2.45, 2.45), ("FY26", 3.72, 3.72)]
    m = X.per_share([EPS_MAR])
    assert [(e["year"], e["basic"], e["diluted"]) for e in m["eps"]][0] == ("FY24", -1.38, -1.38) and m["eps"][2]["diluted"] == 27.03


def test_per_share_with_one_year_only_stays_unread():
    one = "Basic EPS Diluted EPS Weight\nEarnings per share\nFiscal 2026 3.72 3.72 3\nWeighted Average 3.72"
    assert X.per_share([one])["status"] == "unread"


# ---- gross profit as printed, kept only where its revenue matches the statements ----
GP = """Key Performance Indicators
As at and for Fiscal 2026
Revenue from
Operations1 10,937.25 31,858.20 43,772.66
Gross Profit2 4,042.70 8,647.90 10,460.41
Gross Profit Margin %3 36.96% 27.14% 23.90%
2. Gross Profit is calculated as revenue from operations as reduced by Cost of Materials Consumed and Change in Inventories. 3. other
"""


def test_gross_profit_line_with_a_wrapped_revenue_label_is_found_and_matched_to_the_statements():
    lines = X.gross_profit_lines([GP])
    assert lines and lines[0]["gross"][0] == 4042.70 and "calculated as revenue" in lines[0]["definition"]
    v = F.gross_profit_view(lines, {"FY26": 1093.725})                 # crore
    assert list(v["values"]) == ["FY26"] and v["values"]["FY26"]["value"] == 404.27 and v["margin"]["FY26"] == 37.0


def test_gross_profit_whose_revenue_matches_no_period_is_dropped():
    assert F.gross_profit_view(X.gross_profit_lines([GP]), {"FY26": 5000.0}) is None


# ---- revenue splits ----
SPLIT = """Revenue from operations by geography
Particulars Fiscal 2026 Fiscal 2025
Domestic 2,676.64 93.73 7,458.48 91.29
Exports 179.02 6.27 711.37 8.71
Total 2,855.66 100.00 8,169.85 100.00
"""
SPLIT_BAD = SPLIT.replace("Total 2,855.66 100.00 8,169.85 100.00", "Total 3,000.00 100.00 8,169.85 100.00")


def test_a_split_that_adds_up_is_read_with_amounts_not_shares():
    c = X.revenue_splits([SPLIT])
    assert len(c) == 1 and c[0]["stride"] == 2 and [r["values"] for r in c[0]["rows"]] == [[2676.64, 7458.48], [179.02, 711.37]]


def test_a_split_that_does_not_add_up_is_not_read():
    assert X.revenue_splits([SPLIT_BAD]) == []


def test_a_split_is_shown_only_when_its_total_is_the_statement_revenue():
    c = X.revenue_splits([SPLIT])
    v = F.revenue_split_view(c, {"3M Jun-26": 285.566, "FY26": 816.985})
    assert v and v[0]["periods"] == ["3M Jun-26", "FY26"] and v[0]["rows"][1]["share"]["FY26"] == 8.7
    assert F.revenue_split_view(c, {"FY26": 900.0}) == []


# ---- KPI table with a Units column ----
KPI_UNITS = """Explanation for the Key Performance Indicators:
Particulars Units Six months ended September 30, 2026# Fiscal 2026 Fiscal 2025 Fiscal 2024
Financial KPIs
Revenue from Operations ₹ in million 2,198.25 5,674.99 4,508.61 3,771.93
EBITDA(1) ₹ in million 161.54 784.33 614.49 306.30
EBITDA Margin(2) in % 7.35% 13.82% 13.63% 8.12%
Profit/ (Loss) After Tax(3) ₹ in million (161.50) 291.07 142.61 (153.52)
Revenue from Operations (From
Outside India) (6)
₹ in million 577.38 1,490.73 1,372.93
"""


def test_units_column_kpi_table_is_read_with_its_period_names_and_short_rows_are_dropped():
    r = X.kpi_table_units([KPI_UNITS])
    assert r["status"] == "read" and r["periods_printed"][0] == "Six months ended September 30, 2026" and len(r["periods_printed"]) == 4
    assert [x["label"] for x in r["rows"]] == ["Revenue from Operations", "EBITDA", "EBITDA Margin", "Profit/ (Loss) After Tax"]
    assert r["rows"][3]["values"] == [-161.5, 291.07, 142.61, -153.52]


def test_a_particulars_units_table_without_kpi_wording_stays_unread():
    other = "Subsidiaries\nParticulars Units 30 June 2026 2026 2025 2024\nNet worth ₹ million 548.20 546.58 0.01 0.03\nProfit after tax ₹ million 1.53 (13.23) (0.02) (0.02)\nRevenue ₹ million 776.87 3,104.08 2,407.27 1,838.31"
    assert X.kpi_table_units([other]) is None


# ---- lender rows: only on the company's own page ----
LEND_OWN = """Key metrics
Net Interest Income (in ₹ million) 4,795.99 3,182.32 7,348.95 5,734.84 3,477.01
Net Interest Margin (%) 8.36% 8.90% 17.38% 20.85% 19.58%
Return on Equity (RoE) (%) 9.54% 7.11% 13.23% 8.29% 10.28%
"""
LEND_PEERS = """ROA Tree for Education Loan Players
Credila Net Interest Income 4.68% 3.82% 3.35% 3.19% 3.33%
Credit Cost 0.20% 0.08% 0.21% 0.37% 0.33%
ROA 2.62% 2.16% 2.20% 2.48% 2.50%
Return on Equity 14.90% 13.80% 14.18% 12.72% 11.28%
"""


def test_lender_nii_and_roe_are_read_beside_the_companys_own_margin_row():
    out = {"nim": {"values": [8.36, 8.9, 17.38, 20.85, 19.58]}}
    O._lender_siblings([LEND_OWN], out)
    assert out["nii"]["values"][0] == 4795.99 and out["roe"]["values"][2] == 13.23


def test_lender_rows_on_a_page_of_industry_peers_are_not_read():
    out = {"nim": {"values": [8.36, 8.9, 17.38, 20.85, 19.58]}}
    O._lender_siblings([LEND_PEERS], out)
    assert "nii" not in out and "roe" not in out
