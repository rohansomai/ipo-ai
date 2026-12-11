from analysis import fin_extra as F

KPI = """Key performance indicators (KPIs) as at and for the period
Sr. No. Key Performance Indicators (KPIs) Units As at and for the three months period ended June 30, 2026 As at and for the year ended March 31, 2026
5 PAT (5) (In Millions) 166.04 93.61 335.07 220.64 67.20
6 PAT Margin (6) (%) 7.25% 5.57% 4.60% 4.16% 1.26%
7 RoCE (7) (%) 5.50%* 4.41%* 14.48% 12.23% 9.04%
8 Net Debt to Equity (Times) 3.07 3.10 NA 2.40 1.90"""

# a peer comparison page: has an "Our Company" column, so it must not be read as the company's own table
PEER = """Key Performance Indicators (KPIs) Units Our Compan y Bharat Forge Ltd Sona BLW
1 Revenue from Operations (1) (In Millions) 2,291.18( a) 46,399.4 1 13,012.0 1"""

MDA = """MANAGEMENT’S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF OPERATIONS
You should read the following discussion with our restated financial information.
Revenue from operations increased by 37.33% from ₹ 5,301.69 million in Fiscal 2025 to ₹ 7,281.02 million in Fiscal 2026 on account of an increase in sale of products. Other income increased from ₹ 4.90 million in Fiscal 2025 to ₹ 20.71 million in Fiscal 2026. Revenue from external customers in our Home Appliances segment increased by 33.69% to ₹ 7,927.56 million."""


def test_kpi_table_rows_and_units():
    r = F.kpi_table([KPI])
    assert r["status"] == "read" and r["page"] == 1
    pat = next(x for x in r["rows"] if x["label"] == "PAT")
    assert pat["unit"] == "In Millions" and pat["values"][:2] == [166.04, 93.61]
    assert next(x for x in r["rows"] if x["label"].startswith("Net Debt"))["values"][2] is None      # "NA" stays empty, not zero
    assert next(x for x in r["rows"] if x["label"] == "RoCE")["values"][0] == 5.5                     # the "*" mark is dropped


def test_peer_comparison_page_stays_unread():
    assert F.kpi_table([PEER])["status"] == "unread"


def test_management_reasons_keep_reason_or_say_none():
    r = F.management_reasons([MDA])
    assert r["status"] == "read"
    by = {x["item"]: x for x in r["rows"]}
    assert by["revenue"]["pct"] == 37.33 and by["revenue"]["reason"].startswith("an increase in sale of products")
    assert by["other_income"]["reason"] is None and by["other_income"]["pct"] is None               # no reason printed, none invented
    assert len(r["rows"]) == 2                                                                        # the segment sentence is not a line item
    assert F.management_reasons(["nothing here"])["status"] == "unread"


def test_a_row_with_a_different_number_of_columns_is_dropped():
    page = KPI + "\n1 Revenue from Operations (1) (In Millions) 2,291.18 1,680.34 7,281.02 5,301.69 5,333.2 4"
    r = F.kpi_table([page])
    assert all(x["label"] != "Revenue from Operations" for x in r["rows"])       # the wrapped "5,333.24" made six cells: not shown
