from analysis import risk_extra as R
from analysis import textchecks as T
from engines import flags as F
from engines import report as RP

# the table as printed on page 44 of the Atomberg prospectus: "N/A" cells, comma amounts, an "@" mark
ATOM = """Name of Entity Criminal proceedings Tax proceedings Statutory or regulatory proceedings Disciplinary actions by the SEBI or Stock Exchanges against our Promoter Material civil litigations Aggregate amount involved (in ₹ million)*
Company
By the Company 5 N/A N/A N/A 2 1,173.03@
Against the Company Nil 8 Nil N/A 1 3,947.90
Promoters
By the Promoters Nil N/A N/A N/A Nil Nil
Against the Promoters Nil Nil Nil Nil 1 9.28
Directors (other than Promoters)
By the Directors Nil N/A N/A N/A Nil Nil
Against the Directors Nil Nil Nil N/A Nil Nil
criminal proceedings aggregate"""

# Lalbaba page 55: an extra "Other matters" column and footnote numbers glued to cells
LAL = """Category of individuals / entities Criminal proceedings Tax proceedings Statutory or regulatory proceedings(1) Disciplinary actions by SEBI or Stock Exchanges against our Promoter Material civil litigation(2) Other matters(3) Aggregate amount involved (₹ in million)(4)
Company
By the Company 3 NA NA NA Nil 1 4.61
Against the Company Nil 7 Nil NA Nil Nil 68.17(5)(6)
Directors
By our Directors Nil Nil NA NA Nil Nil(3) Nil
Against our Directors 6 Nil Nil NA Nil Nil Nil
Promoters(7)
By our Promoters Nil Nil NA NA Nil Nil Nil
Against our Promoters Nil Nil Nil Nil Nil Nil Nil
criminal proceedings aggregate"""

# Encube page 46: a blank cell, so a row has one cell fewer than the header has columns: must stay unread
ENC = """Particulars Criminal proceedings Tax proceedings Actions by Statutory or regulatory authorities Disciplinary actions including penalty imposed by SEBI or Stock Exchanges against our Promoter Material civil litigations Aggregate amount involved* (₹ in million)
Company
By our Company Nil NA N.A. N.A. Nil Nil
Against our Company Nil 41 Nil 2 1,136
Promoter
Against our Promoter Nil 2 Nil Nil 1 1
criminal proceedings aggregate"""


def test_na_with_a_slash_and_comma_amounts_are_read():
    r = R.litigation_by_party([ATOM])
    co = next(x for x in r["rows"] if x["party"] == "company")
    assert co["counts"]["tax"] == 8 and co["counts"]["civil"] == 1 and co["amount_cr"] == 394.79 and r["unit"] == "million"
    assert T.check_litigation([ATOM])["colour"] == "Green"           # this page used to come out "could not be read"


def test_other_matters_column_and_footnote_numbers():
    r = R.litigation_by_party([LAL])
    assert next(x for x in r["rows"] if x["party"] == "company")["amount_cr"] == 6.82
    item = T.check_litigation([LAL])
    assert item["colour"] == "Red" and "6 criminal against directors" in item["value_text"]


def test_a_row_with_a_missing_cell_stays_unread():
    r = R.litigation_by_party([ENC])
    assert r["status"] != "read" or "against company" in r["unread"] or not any(x["party"] == "company" for x in r["rows"])
    assert T.check_litigation([ENC])["colour"] is None


RPT = """SUMMARY OF RELATED PARTY TRANSACTIONS
A summary of the related party transactions is below: (₹ in million)
Loan taken Ashok Kumar Tandon Key Managerial personnel Nil Nil 60.00 Nil Nil
Note: None of the aforementioned related party transactions constitute more than 10% of the total value of transactions of a similar nature in the respective period/fiscal."""


def test_related_party_statement_and_loans():
    r = R.related_parties([RPT])
    assert r["status"] == "read" and r["statement"]["none_over_10"] and r["loans_taken"] and not r["loans_given"] and r["unit"] == "million"
    assert R.related_parties(["nothing here"])["status"] == "unread"


def test_supplier_prose_is_read_and_tables_and_industry_text_are_not():
    prose = "In the three months ended June 30, 2026 and Fiscal 2026, the cost of raw materials purchased from our top three suppliers accounted for 79.73%, 80.00% and 78.07% of our total purchases, respectively."
    assert R.supplier_shares(prose) == [(3, 79.73)]
    assert R.supplier_shares("Purchases from our largest supplier accounted for 19.01%, 28.63% and top 10 suppliers accounted for 73.16%, 68.00%.") == [(1, 19.01), (10, 73.16)]
    assert R.supplier_shares("Japan is the largest supplier, contributing 41.04% of total imports, followed by Germany at 21.73%.") == []
    assert R.supplier_shares("Revenue from Top Five Customers 4,681.09 98.06% Supplier Concentration The table below shows top ten suppliers 76.19%") == []


def test_approvals_tell_a_statement_from_a_heading():
    sec = ("GOVERNMENT AND OTHER APPROVALS\nWe have disclosed below, where applicable, approvals that (a) have been applied for but not yet received.\n"
           "As on the date of this Red Herring Prospectus, our Company is yet to receive the updated manufacturing licence.\n")
    r = R.approvals([sec])
    assert len(r["pending"]) == 1 and "yet to receive" in r["pending"][0]["quote"]
    none = "GOVERNMENT AND OTHER APPROVALS\nAs of the date of this Red Herring Prospectus, there are no Material Approvals that have expired. "
    assert R.approvals([none])["none_stated"] and not R.approvals([none])["pending"]
    assert R.approvals(["nothing"])["status"] == "unread"


def test_report_items_flag_and_never_guess():
    T_ = F.thresholds()
    x = {"related_parties": {"status": "read", "page": 9, "statement": {"none_over_10": False, "quote": "q"}, "loans_given": {"quote": "l", "page": 9}, "loans_taken": None},
         "suppliers": {"status": "read", "groups": {"1": {"pct": 52.5, "page": 3, "quote": "q"}}},
         "litigation": {"status": "read", "page": 5, "unit": "million", "unread": [], "rows": [{"party": "company", "amount_cr": 30.0, "counts": {}}]},
         "approvals": {"status": "read", "page": 7, "pending": [{"quote": "p", "page": 7}], "none_stated": None}}
    fin = {"statements": {"latest_year": "FY26", "groups": [{"rows": [{"key": "net_worth", "values": {"FY26": 100.0}}]}]}}
    got = {i["name"]: i["status"] for i in RP.risk_extra_items(x, fin, T_)}
    assert got["Related-party transactions over 10%"] == F.CONCERN and got["Loans between the company and related parties"] == F.WATCH
    assert got["Supplier concentration"] == F.CONCERN                          # 52.5% from one supplier is above the 40% line
    assert got["Money at stake in cases against one party"] == F.CONCERN        # 30 crore on a net worth of 100 crore is above the 25% line
    assert got["Approvals pending or expired"] == F.WATCH
    empty = {i["status"] for i in RP.risk_extra_items(None, None, T_)}
    assert empty == {F.UNREAD}


def test_board_counts_read_only_when_the_sentence_is_clear():
    ok = "Our Board comprises six Directors including two Executive Directors, one Non-Executive Director and three Independent Directors (including one woman Independent Director)."
    r = R.board([ok])
    assert (r["status"], r["total"], r["independent"]) == ("read", 6, 3)
    num = "we have seven Directors on our Board, comprising two Whole-Time Directors, one Non-Executive Director and four Independent Directors, including two-women Independent Directors."
    assert R.board([num])["independent"] == 4
    # a single independent director named outside brackets (the chairman) makes the count unsafe: stays unread
    veritas = "Board has seven Directors comprising our Chairman and Non-Executive Independent Director, Managing Director, four other Non-Executive Directors including two Non-Executive Independent Directors."
    assert R.board([veritas])["status"] == "unread"
    assert R.board(["nothing here"])["status"] == "unread"


def test_board_flag_levels():
    T_ = F.thresholds()
    b = lambda ind, tot: {"status": "read", "page": 3, "total": tot, "independent": ind, "quote": "q"}      # noqa: E731
    assert RP.board_item(b(3, 9), T_)["status"] == F.WATCH             # exactly one third: not below the floor, below half
    assert RP.board_item(b(2, 9), T_)["status"] == F.CONCERN
    assert RP.board_item(b(3, 6), T_)["status"] == F.GOOD
    assert RP.board_item({"status": "unread", "why": "x"}, T_)["status"] == F.UNREAD


DIRS = """OUR MANAGEMENT
Board of Directors
Ashok Kumar Tandon

Designation: Chairman-cum-Executive Director

Date of birth: March 26, 1946

Age: 80 years

Aman Tandon

Designation: Managing Director

Age: 52 years

Biresh Kumar Thakur

Designation: Independent Director

Age: 63 years
"""


def test_directors_listed_and_a_partial_list_is_not_shown():
    r = R.directors([DIRS])
    assert r["status"] == "read" and [(p["name"], p["age"]) for p in r["people"]][0] == ("Ashok Kumar Tandon", 80) and len(r["people"]) == 3
    # the board sentence says six, the table gave three: read_all drops the list rather than show half the board
    sentence = "we have six Directors on our Board, of whom three are Independent Directors including one woman Independent Director."
    assert R.read_all([DIRS, sentence])["directors"]["status"] == "unread"


# ---- suppliers printed as a table (Gujarat Victory p. 33, Foodlink p. 44, Mehta Hitech p. 50 layouts) ----
SUP_PAIRED = """Particulars Three-month period ended June 30, 2026 Fiscal 2026 Amount of raw material (in ₹ million) % of cost of material consumed Amount of raw material (in ₹ million) % of cost of material consumed
Top 1 supplier 284.59 10.82 955.49 12.77
Top 3
suppliers
733.07 27.88 1,943.22 25.97
Top 5
suppliers
1,056.08 40.17 2,633.28 35.20
Top 10
suppliers
1,483.53 56.42 3,632.29# 48.55
*The top ten suppliers are not identical."""
SUP_PCT_ONLY = """Particulars Top Suppliers as a percentage (%) of Cost of material consumed As at June 30, 2026 Fiscal 2026 Fiscal 2025
Top 1 supplier 10.82 12.78 17.27
Top 3 suppliers 27.88 25.98 36.83
Top 5 suppliers 40.17 35.20 49.07 """
SUP_FOODLINK = """Raw materials procured (in ₹ million) As a % of total cost of materials consumed
Top 3
suppliers
31.16 8.36% 88.84 8.18%
Top 5
suppliers
45.64 12.25% 131.09 12.08%
Top 10
suppliers
73.81 19.80% 209.31 19.28%"""
SUP_BAD_ORDER = """Raw material purchased (in ₹ million) As a % of raw material purchased
Top 3 suppliers 148.42 40.00% 648.89 26.95%
Top 5 suppliers 190.42 30.38% 819.7 34.05%"""


def test_supplier_table_paired_columns_read_the_share_not_the_amount_and_the_first_period():
    g = R.supplier_tables(["x " * 50, SUP_PAIRED])
    assert {k: v["pct"] for k, v in g.items()} == {1: 10.82, 3: 27.88, 5: 40.17, 10: 56.42}
    assert g[3]["page"] == 2


def test_supplier_table_with_shares_only_and_with_percent_signs():
    assert {k: v["pct"] for k, v in R.supplier_tables([SUP_PCT_ONLY]).items()} == {1: 10.82, 3: 27.88, 5: 40.17}
    assert {k: v["pct"] for k, v in R.supplier_tables([SUP_FOODLINK]).items()} == {3: 8.36, 5: 12.25, 10: 19.8}


def test_supplier_table_where_a_larger_group_has_a_smaller_share_stays_unread():
    assert R.supplier_tables([SUP_BAD_ORDER]) == {}


def test_supplier_share_against_total_expenses_is_unread_with_the_reason():
    page = "Contribution of ten largest suppliers (₹ in million) 2,364.84 Contribution of ten largest suppliers, as a percentage of total expenses (%) 22.39% 22.73%"
    r = R.supplier_concentration([page])
    assert r["status"] == "unread" and "total expenses" in r["why"]


# ---- approvals: the three standard headings ----
AP_NIL = """Material approvals applied but not yet received: Nil
B. Material Approvals required but not obtained or applied for: Nil
C. Material Approvals expired and renewal to be applied for: Nil"""
AP_EXCEPT = """(i) Material approvals applied for, including renewal applications, but not received As on the date of this Red Herring Prospectus, except as disclosed below, there are no material approvals applied for that have not been received by our Company. Renewal ICL Calibration
(ii) Material approvals expired and renewals yet to be applied for As on the date of this Red Herring Prospectus, there are no material approvals which have expired and for which renewal applications are yet to be applied for.
(iii) Material approvals required but not obtained or applied for As on the date of this RHP, there are no material approvals which are required but which have not been obtained or applied for."""
AP_ONE = """Pending Approvals As on date of this Red Herring Prospectus, there are no: (i) material approvals required which have not been obtained or applied for; (ii) material approvals which have expired and the renewal for which is yet to be applied for; and (iii) material approvals that our Company has applied for, but which have not been received."""


def test_all_three_headings_nil_counts_as_none_stated():
    c = R.approval_categories(AP_NIL)
    assert {v["state"] for v in c.values()} == {"none"} and len(c) == 3


def test_except_as_disclosed_below_is_a_list_not_a_none():
    c = R.approval_categories(AP_EXCEPT)
    assert c["applied, not received"]["state"] == "listed" and c["expired, renewal not applied"]["state"] == "none"


def test_one_sentence_naming_all_three_as_none():
    c = R.approval_categories(AP_ONE)
    assert len(c) == 3 and {v["state"] for v in c.values()} == {"none"}


def test_approvals_section_with_a_listed_category_is_not_reported_as_none():
    pages = ["GOVERNMENT AND OTHER APPROVALS\n" + AP_EXCEPT]
    r = R.approvals(pages)
    assert r["status"] == "read" and not r["none_stated"] and not r["pending"]
    item = [i for i in RP.risk_extra_items({"approvals": r}, None, F.thresholds()) if i["name"] == "Approvals pending or expired"][0]
    assert item["status"] == F.UNREAD and "lists approvals" in item["note"]


# ---- auditor from the definitions page ----
def test_auditor_named_after_namely_being_and_directly_and_jointly():
    one = "Statutory Auditors” The current statutory auditors of our Company, namely Walker Chandiok & Co LLP, Chartered Accountants (FRN: 001076N/N500013) “Board” or “Board of Directors” The board"
    assert R.auditor([one])["names"] == ["Walker Chandiok & Co LLP"]
    direct = "Statutory Auditor Sundaram & Srinivasan, Chartered Accountants Registered and Corporate Office The registered"
    assert R.auditor([direct])["names"] == ["Sundaram & Srinivasan"]
    joint = "Statutory Auditors Together, M/s SSKM & Associates, Chartered Accountants and M/s S R B C & CO LLP, Chartered Accountants, being the current joint statutory auditors of our Company “Board”"
    assert R.auditor([joint])["names"] == ["SSKM & Associates", "S R B C & CO LLP"]


def test_auditor_not_named_stays_unread():
    assert R.auditor(["The statutory auditors of the Company are appointed at the annual general meeting."])["status"] == "unread"


def test_risk_summary_groups_and_orders_by_severity():
    secs = [{"name": "Risks", "view": "long", "items": [F.item("Customer concentration", "top 10 customers 91%", None, F.CONCERN, "page 25"),
                                                          F.item("Approvals pending or expired", None, None, F.UNREAD),
                                                          F.item("Contingent liabilities", "₹5 crore", None, F.WATCH, "page 9")]},
            {"name": "Governance", "view": "long", "items": [F.item("Are there serious court cases against the people running it?", "none", None, F.GOOD)]}]
    s = RP.risk_summary(secs)
    assert [m["name"] for m in s["most_serious"]] == ["Customer concentration", "Contingent liabilities"]
    names = {b["name"]: b for b in s["blocks"]}
    assert names["Concentration"]["status"] == "Concern" and names["Legal and regulatory"]["counts"]["Not readable"] == 1
    assert names["Legal and regulatory"]["counts"]["Good"] == 1 and s["counts"]["Not readable"] == 1
