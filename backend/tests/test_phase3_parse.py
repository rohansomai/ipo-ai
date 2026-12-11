"""Phase 3 parser tests. Fixture: the real Integris statement pages (PDF pages 92, 418, 419, 421, 422).
Expected values were keyed by hand from the printed page."""
import json
from pathlib import Path

import pytest

from analysis import statements as S
from analysis.numbers import clean_label, parse_number, parse_row

RAW = json.loads((Path(__file__).parent / "fixtures" / "integris_statement_pages.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def pages():
    out = [""] * 422
    for n, t in RAW.items():
        out[int(n) - 1] = t
    return out


@pytest.fixture(scope="module")
def facts(pages):
    loc, _ = S.locate(pages)
    unit = S.detect_unit(pages[loc["pl"][0] - 1])
    allf = []
    for k in ("pl", "bs", "cf"):
        f, _, _ = S.read_statement(k, pages, loc[k], unit)
        allf += f
    return allf


def val(facts, metric, period):
    got = [f["value"] for f in facts if f["metric"] == metric and f["period"] == period]
    return got


# ---------- numbers ----------
def test_parse_number():
    assert parse_number("(154.88)") == -154.88
    assert parse_number("7,342.31") == 7342.31
    assert parse_number("-") == 0.0
    assert parse_number("4A") is None


def test_row_with_note_number_dropped():
    label, values = parse_row("Revenue from operations 24 7,342.31 4,852.54 25,786.00 19,024.66 15,533.82", 5)
    assert clean_label(label) == "revenue from operations" and values == [7342.31, 4852.54, 25786.0, 19024.66, 15533.82]


def test_row_with_bracket_negatives_and_dash():
    _, v = parse_row("(i) Investments 12 943.22 2,852.00 1,426.15 3,276.23 -", 5)
    assert v == [943.22, 2852.0, 1426.15, 3276.23, 0.0]
    _, v = parse_row("Restated profit/(loss) for the period/year 438.98 2,675.67 2,916.48 706.84 (48.84)", 5)
    assert v[-1] == -48.84


def test_short_lines_are_skipped_not_guessed():
    assert parse_row("Income", 5) is None
    assert parse_row("39", 5) is None
    assert parse_row("621.19 377.94 1,797.82 1,328.13 453.24", 5) is None      # sub-total whose label is elsewhere


def test_clean_label():
    assert clean_label("(ii) Trade receivables 13") == "trade receivables"
    assert clean_label("Share of restated (loss)/profit of an associate, net of tax 38(f)").endswith("net of tax")


# ---------- locating and reading ----------
def test_audited_annexure_pages_beat_the_summary_table(pages):
    loc, basis = S.locate(pages)
    assert loc == {"pl": [419], "bs": [418], "cf": [421]}
    assert set(basis.values()) == {"consolidated"}


def test_periods_and_unit(pages):
    assert S.header_periods(pages[418]) == [("3M Jun-26", 3), ("3M Jun-25", 3), ("FY26", 12), ("FY25", 12), ("FY24", 12)]
    assert S.detect_unit(pages[418]) == "₹ million"


def test_us_style_dates_in_a_summary_header(pages):
    got = S.header_periods(pages[91])
    assert [p for p, _ in got] == ["3M Jun-26", "3M Jun-25", "FY26", "FY25", "FY24"]


@pytest.mark.parametrize("metric,period,expected", [
    ("revenue", "FY26", 25786.00), ("revenue", "3M Jun-26", 7342.31), ("pbt", "FY26", 3536.13),
    ("pat", "FY26", 2916.48), ("pat", "FY24", -48.84), ("tax", "FY25", 438.67), ("finance_cost", "FY24", 633.98),
    ("eps_diluted", "FY26", 27.03), ("total_assets", "FY26", 41968.89), ("net_worth", "FY25", 13213.24),
    ("receivables", "FY26", 7386.05), ("cfo", "FY26", 2324.53), ("cfo", "FY24", 972.55),
])
def test_known_values(facts, metric, period, expected):
    assert val(facts, metric, period) == [expected]


def test_parts_are_kept_separately_for_calc_to_sum(facts):
    assert sorted(val(facts, "total_debt_part", "FY26")) == [3350.23, 4974.36]
    assert sorted(val(facts, "cogs_part", "FY26")) == sorted([1481.91, 13748.24, -729.61])


def test_wrapped_capex_label_is_found_and_made_positive(facts):
    assert val(facts, "capex_part", "FY26") == [1556.09]


def test_exceptional_item_pbt_is_preferred_to_pre_exceptional(facts):
    # two PBT lines exist; the one after exceptional items is the statutory PBT
    assert val(facts, "pbt", "FY26") == [3536.13] and val(facts, "pbt", "FY25") == [1145.51]


def test_every_fact_has_page_quote_and_a_col_that_points_at_its_value(facts):
    import importlib.util
    spec = importlib.util.spec_from_file_location("v", Path(__file__).parents[1] / "skills" / "scripts" / "verify.py")
    v = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(v)
    assert facts
    for f in facts:
        nums = v.numbers_in(f["quote"])
        assert abs(nums[f["col"] - 1] - abs(f["value"])) < 1e-6, f


def test_statement_arithmetic_ties(facts):
    """Subtotals recomputed from the parsed lines must match the printed totals: catches a shifted column."""
    for p in ("FY26", "FY25", "FY24", "3M Jun-26"):
        ti, te = val(facts, "total_income", p)[0], val(facts, "total_expenses", p)[0]
        assert ti == pytest.approx(val(facts, "revenue", p)[0] + val(facts, "other_income", p)[0], abs=0.02)
        assert te > 0 and ti > te
        assert val(facts, "total_assets", p)[0] > val(facts, "net_worth", p)[0]


def test_unreadable_header_extracts_nothing_and_says_so():
    f, per, warn = S.read_statement("pl", ["Restated Statement of Profit and Loss\nno dates here\nRevenue 1 2 3"], [1], "₹ million")
    assert f == [] and per == [] and "could not read the period columns" in warn[0]


# ---- layouts seen in other prospectuses (Matangi: lakhs, numeric dates, roman notes, "Nil"; Foodlink: no header) ----
MATANGI_PL = """RESTATED CONSOLIDATED STATEMENT OF PROFIT & LOSS (INCLUDING OTHER COMPREHENSIVE INCOME)
Rupees in lakhs
Particulars Annexure
For the year ended on
Consolidated Standalone
30-06-2026 31-03-2026 31-03-2025 31-03-2024
Revenue from Operations II.I 4,773.88 12,975.96 10,131.56 9,011.25
Other Income II.II 19.18 246.41 498.70 114.88
Purchase of stock-in-trade Nil Nil 47.76 Nil
Financial Charges II.VI 244.41 592.40 458.78 358.77
Depreciation & Amortisation Expenses II.VII 22.89 45.29 308.76 165.99
Current Tax II.IX 122.58 593.95 605.63 181.20 Deferred Tax 58.48 221.26 211.45 (36.35)
- Deferred tax credit / (charge) on above (3.44) (9.12) (24.11) (1.24)
"""


def test_numeric_dates_roman_notes_nil_and_merged_tax_line():
    pages = [MATANGI_PL] + ["x"] * 3
    assert S.header_periods(MATANGI_PL) == [("3M Jun-26", 3), ("FY26", 12), ("FY25", 12), ("FY24", 12)]
    assert S.detect_unit(MATANGI_PL) == "₹ lakh"
    facts, periods, warns = S.read_statement("pl", pages, [1], "₹ lakh")
    got = {(f["metric"], f["period"]): f["value"] for f in facts}
    assert got[("other_income", "FY26")] == 246.41
    assert got[("finance_cost", "FY24")] == 358.77
    assert got[("depreciation", "3M Jun-26")] == 22.89
    assert got[("current_tax", "FY25")] == 605.63        # not the deferred tax printed on the same line
    assert got[("deferred_tax", "FY25")] == 211.45       # not the OCI line "on above"
    assert got[("cogs_part", "FY26")] == 0.0              # "Nil" is zero


def test_label_cleaning_for_other_layouts():
    assert clean_label("V Profit / (Loss) for the period / year (V)") == "profit / (loss) for the period / year"
    assert clean_label("i) Long-Term Borrowings I.XIII") == "long-term borrowings"
    assert clean_label("Cash & Cash Equivalents I.VIII") == "cash and cash equivalents"
    assert clean_label("a. Capital expenditure on property") == "capital expenditure on property"


def test_missing_column_header_falls_back_to_the_balance_sheet_periods():
    page = "Annexure II\nRestated Consolidated Statement of Profit and Loss\n(All amounts are in INR million)\n" \
           "Revenue from operations 27 2,198.25 5,674.99 4,508.61 3,771.93\n"
    bs = [("6M Sep-26", 6), ("FY26", 12), ("FY25", 12), ("FY24", 12)]
    facts, periods, warns = S.read_statement("pl", [page], [1], "₹ million", bs)
    assert periods == bs and any("column header missing" in w for w in warns)
    assert {f["period"]: f["value"] for f in facts if f["metric"] == "revenue"}["FY26"] == 5674.99
    assert S.read_statement("pl", [page], [1], "₹ million")[0] == []     # no fallback given: nothing is guessed


# ---------- layouts seen in Monomark, Gujarat Victory, Encube and Travelstack (Dec 2026) ----------
def test_one_day_many_years_and_ordinal_dates():
    mono = ("RESTATED CONSOLIDATED STATEMENT OF PROFIT AND LOSS\n(₹ in lakhs)\n"
            "Particulars For the period ended on June 30, 2026 For the Fiscal Year ended on March 31 2026 2025 2024\n"
            "Revenue from operations 14,231.73 56,188.89 47,503.19 38,985.95\n")
    assert [p for p, _ in S.header_periods(mono)] == ["3M Jun-26", "FY26", "FY25", "FY24"]
    guj = ("(₹ in Millions)\nParticulars Note No. As at 30th June, 2026 As at 31st March, 2026 As at 31st March, 2025 "
           "As at 31st March, 2024\n(a) Property, Plant & Equipment 6 390.13 372.93 369.37 384.99\n")
    assert [p for p, _ in S.header_periods(guj)] == ["3M Jun-26", "FY26", "FY25", "FY24"]


def test_a_glossary_sentence_is_not_a_statement_title():
    gloss = ("Restated Financial\nInformation\nThe restated financial information of our Company comprising of restated "
             "statement of assets and liabilities as at June 30, 2026, restated statement of profit and loss\n")
    assert not S.HEAD["bs"].search(gloss[:700]) and not S.HEAD["pl"].search(gloss[:700])
    assert S.HEAD["bs"].search("Encube Ethicals Limited\nAnnexure I : Restated Consolidated Statement of Assets and Liabilities")
    assert S.HEAD["pl"].search("SUMMARY OF RESTATED STATEMENT OF PROFIT AND LOSS (₹ in million)")


def test_untitled_statements_are_found_by_their_rows():
    rows = "\n".join(f"Row {i} 1.00 2.00 3.00 4.00" for i in range(10))
    head = "(₹ in Millions)\nParticulars Note No. As at 30th June, 2026 As at 31st March, 2026 As at 31st March, 2025\n"
    bs = head + "Property, Plant & Equipment 6 1.00 2.00 3.00\n" + rows + "\nTotal Equity 1.00 2.00 3.00\nTotal Assets 1.00 2.00 3.00\n"
    pl = head.replace("As at", "For the year ended") + "Revenue from Operations 1.00 2.00 3.00\nTotal Income 1.00 2.00 3.00\n" \
        + rows + "\nProfit before tax 1.00 2.00 3.00\n"
    loc, _ = S.locate(["intro", bs, pl])
    assert loc["bs"] == [2] and loc["pl"] == [3]          # the balance sheet does not run on into the P&L page


def test_decimal_note_numbers_are_stripped():
    assert clean_label("(ii) Other financial assets 5.3A") == "other financial assets"
    assert clean_label("(iv) Bank balance other than (iii) above 9.3.2") == "bank balance other than (iii) above"


def test_lender_detection():
    assert S.detect_sector(["We are an NBFC registered with the RBI. " * 70]) == "bank_nbfc"
    assert S.detect_sector(["Our lenders include NBFCs and banks. " * 15]) == "general"


def test_bare_years_after_a_stub_date_are_financial_years():
    tmc = ("RESTATED CONSOLIDATED STATEMENT OF CASH FLOWS\n(All figures in ₹ million unless otherwise stated)\n"
           "Particulars For the three\nmonths period\nended on\nFiscals\nJune 30, 2026 2026 2025 2024\n"
           "Net profit before taxation 52.58 1,280.87 630.07 202.63\n")
    assert [p for p, _ in S.header_periods(tmc)] == ["3M Jun-26", "FY26", "FY25", "FY24"]


def test_figures_that_look_like_years_are_kept_when_written_with_a_comma():
    assert S._numbers_in("Restated Profit before Tax 3,624 2,511 5,902 3,342 2,081") == [3624, 2511, 5902, 3342, 2081]
    assert S._numbers_in("Revenue 2026 2025 100.5") == [100.5]


def test_subtotal_markers_are_stripped_from_labels():
    assert clean_label("TOTAL EQUITY (C)") == "total equity"
    assert clean_label("TOTAL ASSETS (A+B)") == "total assets"
    assert clean_label("VII RESTATED PROFIT / (LOSS) FOR THE YEAR / PERIOD (V+VI)") == "restated profit / (loss) for the year / period"
    assert clean_label("Profit/(loss)") == "profit/(loss)" and clean_label("Inventories (net)") == "inventories (net)"
