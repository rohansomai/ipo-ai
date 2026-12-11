"""Phase 7: peer P/E summary, lender KPIs, and a statement header that stacks months over years. Wordings are from real prospectuses."""
from analysis import offer as O, statements as S
from engines import financials as F


def test_peer_summary_with_average():
    page = ("D. Industry Peer Group P/E ratio\nWe have considered listed companies.\nParticulars P/E Ratio\nHighest 51.55\nLowest 36.06\nAverage 43.81\n"
            "Notes:\n1. The industry high and low ...")
    p = O.read_peers(["cover", page])
    assert (p["found"], p["page"], p["high"], p["low"], p["mid"], p["mid_kind"]) == (True, 2, 51.55, 36.06, 43.81, "average")


def test_peer_summary_with_composite_and_a_second_column():
    page = "4. Industry Peer Group P/E Ratio:\nParticulars P/E Ratio\nHighest 42.72\nLowest 9.33\nIndustry Composite 23.53\n"
    assert O.read_peers([page])["mid_kind"] == "composite"
    two = "3. Industry peer group P/E and P/B ratio\nParticulars P/E ratio P/B ratio\nHighest 75.29 6.07\nLowest 11.44 1.72\nAverage 31.17 3.35\n"
    p = O.read_peers([two])
    assert (p["high"], p["low"], p["mid"]) == (75.29, 11.44, 31.17)       # the P/E column, not the P/B one


def test_no_comparable_peer_is_recorded_as_such():
    page = "3. Industry Peer Group P/E ratio\nThere are no listed companies in India or globally whose business model is comparable with ours."
    p = O.read_peers([page])
    assert p["none_comparable"] and not p["found"]
    other = "6. Comparison with listed industry peers\nThere are no listed companies in India or globally which operate in a similar business model as ours."
    assert O.read_peers([other])["none_comparable"]


def test_peer_view_places_the_pe_against_the_range():
    peers = {"found": True, "page": 9, "high": 51.55, "low": 36.06, "mid": 43.81, "mid_kind": "average", "quote": "q"}
    v = F.peer_view(peers, 17.5)
    assert v["position"] == "below the lowest peer" and v["premium_pct"] == -60
    assert F.peer_view(peers, 40.0)["position"] == "inside the peer range"
    assert F.peer_view({"none_comparable": True, "page": 3}, 20)["status"] == "none"
    assert F.peer_view({}, 20)["status"] == "unread"


LENDER = ("Particulars As at September 30, 2026 As at September 30, 2025 As at March 31, 2026 As at March 31, 2025 As at March 31, 2024\n"
          "Gross NPA Ratio (1) 1.93% 2.17% 2.10% 2.08% 2.14%\nNet NPA Ratio(2) 0.64% 0.82% 0.77% 0.73% 0.85%\n"
          "CRAR – Tier I capital (1) 23.99% 24.98% 24.90% 25.28% 29.83%\nCRAR(3) 23.99% 25.29% 24.90% 25.73% 30.44%\n"
          "AUM(3) (₹ in million) 180,994.22 138,025.06 158,809.86 125,850.74 90,387.45\n")


def test_lender_rows_are_read_with_their_values_and_footnotes_dropped():
    k = O.read_lender_kpis([LENDER])
    assert k["gnpa"]["values"] == [1.93, 2.17, 2.10, 2.08, 2.14] and k["nnpa"]["values"][0] == 0.64
    assert k["crar"]["values"][1] == 25.29                                   # the CRAR row, not the Tier I row below it
    assert k["aum"]["values"][0] == 180994.22 and k["aum"]["unit"] == "₹ million"
    assert k["gnpa"]["periods"][2] == "Latest full year"


def test_a_rupee_amount_row_is_not_taken_for_a_ratio():
    page = ("Gross Stage 3 Loans (in ₹ million) 974.82 703.56 631.32 931.74 446.18\n"
            "Gross Stage 3 Loans ratio (in %) 1.56% 1.79% 1.20% 2.90% 1.95%\n")
    assert O.read_lender_kpis([page])["gnpa"]["values"][0] == 1.56


def test_header_with_months_on_one_line_and_years_on_the_next():
    page = ("SUMMARY OF RESTATED CONSOLIDATED STATEMENT OF ASSETS AND LIABILITIES\n (₹ in million)\n"
            "Particulars As at September 30, As at March 31,\n 2026 2025 2026 2025 2024\nASSETS\nCash 8,363.33 2,852.47 5,519.36 6,693.65 849.70\n")
    assert [p[0] for p in S.header_periods(page)] == ["6M Sep-26", "6M Sep-25", "FY26", "FY25", "FY24"]


def test_pat_written_as_profit_loss_after_tax_is_read():
    from analysis import labels
    from analysis.numbers import clean_label
    assert any(r.metric == "pat" for r in labels.RULES["pl"] if r.pattern.search(clean_label("(vii) Restated Profit / (Loss) after Tax (v - vi)")))


WACA = ("Past Transactions Weighted average cost of acquisition (in ₹)# Floor Price (in ₹)* Cap Price (in ₹)*\n"
        "Weighted average cost of acquisition of Primary Issuances 10.35# [●] times [●] times\n"
        "Weighted average cost of acquisition of Secondary Transactions 22.50 [●] times [●] times\n* To be updated at Prospectus stage")


def test_waca_primary_and_secondary_rows():
    w = O.read_waca([WACA])
    assert (w["primary"], w["secondary"]) == (10.35, 22.5)
    v = F.waca_view(w, 111.0)
    assert [r["times_at_cap"] for r in v["rows"]] == [10.7, 4.9]


def test_waca_none_and_fallback_rows():
    page = ("Types of transactions Weighted Average Cost of Acquisition (in ₹) Floor Price (₹ [●])* Cap Price (₹ [●])*\n"
            "Last 5 primary issuances, as disclosed in point 9 above 407.92# [●] [●]\nLast 5 secondary transactions, as disclosed in point 9 above N.A. [●] [●]")
    w = O.read_waca([page])
    assert w["last5_primary"] == 407.92 and w["last5_secondary"] == "na"
    nil = ("Past transactions Weighted average cost of acquisition (in ₹) Floor Price (in ₹) Cap Price (in ₹)\n"
           "Weighted average cost of acquisition of Primary Issuances Nil [●] [●]\nWeighted average cost of acquisition of Secondary Transactions 98.72 [●] [●]")
    assert O.read_waca([nil])["primary"] == "na"


def test_pledge_none_present_and_qualified():
    assert O.read_pledge(["None of the Equity Shares held by our Promoters are pledged."])["status"] == "none"
    present = "A portion of the 4,000,000 Equity Shares held by our Promoters has been pledged as security for borrowings by the Promoters."
    assert O.read_pledge([present])["status"] == "present"
    qual = "Except as disclosed below, none of the Equity Shares held by our Promoters are pledged."
    assert O.read_pledge([qual])["status"] == "qualified"
    mpc = "The Equity Shares forming part of the Minimum Promoters' Contribution are not pledged with any creditor."
    assert O.read_pledge([mpc])["status"] == "unread"                      # that covers only the locked-in slice, not all promoter shares


def test_contingent_liabilities_with_printed_total_and_unit():
    page = ("SUMMARY OF CONTINGENT LIABILITIES\nA summary ... is set forth below:\n(₹ in million)\nParticulars* As at September 30, 2026\n"
            "Income tax 20\nSales tax liability** 55\nCustom duty 8\nTotal contingent liabilities 83\n* note text 5")
    c = O.read_contingent([page])
    assert (c["status"], c["total_cr"], c["total_printed"]) == ("read", 8.3, True)
    assert [i["cr"] for i in c["items"]] == [2.0, 5.5, 0.8]


def test_contingent_liabilities_with_percent_column_amount_on_next_line_and_unlabelled_total():
    atom = ("SUMMARY OF CONTINGENT LIABILITIES\n(₹ in million)\nParticulars As at September 30, 2026 Net Worth As a % of Net Worth\n"
            "Legal claim contingency 9.28 2,714.83 0.34%\nIndirect tax contingency 3,938.09 145.06%\nNotes:\n(1) text")
    c = O.read_contingent([atom])
    assert c["total_printed"] is False and round(c["total_cr"], 1) == 394.7
    fibe = ("CONTINGENT LIABILITIES\n(in ₹ million)\nParticulars As at September 30, 2026\nOutstanding corporate guarantee on behalf of subsidiary\n"
            "towards borrowing.\n37,453.63\nIn respect of subsidiary, appeal 20.16\n")
    assert O.read_contingent([fibe])["items"][0]["cr"] == 3745.36
    lakh = ("CONTINGENT LIABILITIES\n(Rs. in lakhs)\nParticulars 30-06-2026 31-03-2026\n- legal matters [see note (i)] 419.03 429.01\n"
            "- other matters Nil Nil\n 663.49 673.47\ni. A commercial suit")
    c = O.read_contingent([lakh])
    assert c["total_cr"] == 6.63 and c["total_printed"] is True and c["items"][0]["label"] == "legal matters"
    assert O.read_contingent(["Contingent liabilities are disclosed in the notes."])["status"] == "unread"


def test_contingent_view_against_net_worth():
    v = F.contingent_view({"status": "read", "page": 9, "total_cr": 50.0, "total_printed": True, "items": []}, 200.0)
    assert v["status"] == "ok" and v["pct_net_worth"] == 25.0
    assert F.contingent_view({"status": "read", "page": 9, "total_cr": 0.0, "items": []}, 200.0)["status"] == "none"


def test_esop_outstanding_none_and_several_schemes():
    row = ("ESOP Scheme\nParticulars Date of RHP FY26 FY25\nTotal number of options outstanding in force 5,883,100 10,270,176 9,869,000\n")
    e = O.read_esop([row])
    assert (e["status"], e["outstanding"], e["kind"]) == ("read", 5883100.0, "outstanding")
    assert O.read_esop(["Our Company does not have any employee stock option scheme as on the date of this Red Herring Prospectus."])["status"] == "none"
    two = ["ESOP 2016\nTotal number of options outstanding in force 153,750 1\n", "ESOS 2024\nTotal number of options outstanding in force 939,750 1\n"]
    assert O.read_esop(two)["status"] == "multiple"
    # boilerplate 'excluding ESOPs granted but not vested' is not a scheme
    assert O.read_esop(["a transaction (excluding ESOPs granted but not vested) in a single transaction"])["status"] == "unread"


def test_esop_view_dilution():
    v = F.esop_view({"status": "read", "page": 3, "outstanding": 1_000_000.0, "kind": "outstanding"}, 20_000_000)
    assert v["pct_of_shares"] == 5.0 and v["options"] == 1_000_000
    assert F.esop_view({"status": "none", "page": 4}, 1)["status"] == "none"


def test_capacity_rows_need_three_percentages():
    page = "installed capacity\nCapacity utilization (%) 45.44 72.42 67.42 53.15\nUtilization 3.0 8.0\n"
    k = O.read_capacity([page])
    assert k["status"] == "read" and len(k["rows"]) == 1 and k["rows"][0]["values"][0] == 45.44


_LAL = ("Name of Company \nFace Value \nClosing \nprice on \nNovember \n30, 2026 \nRevenue \nfrom \nOperation, \nfor Fiscal \n2026 \nEPS (₹) NAV \nP/E RoNW (%) \n"
        "(₹ Per \nEquity \nShare) \n(₹ Per \nEquity \nShare) \n(in ₹ \nmillion) Basic Diluted (₹ per share) \n"
        "Lalbaba \nEngineering Limited \n5.00 N.A. 10,937.25 5.80 5.80 23.67 N.A. 28.07% \nListed Peers \n"
        "Titagarh Rail \nSystems Limited \n2.00 749.65 31,858.20 9.12 9.11 179.53 82.29x 5.18% \n"
        "Texmaco Rail & \nEngineering Limited \n1.00 121.83 43,772.66 4.84 4.84 58.35 25.17x 7.55% \nNotes: x")


def _pad(text):
    return ["x"] * 70 + [text]


def test_peer_table_columns_follow_the_header_and_issuer_row_is_separated():
    t = O.read_peer_table(_pad(_LAL))
    assert t["found"] and t["columns"] == ["fv", "price", "revenue", "eps_basic", "eps_diluted", "nav", "pe", "ronw"]
    assert t["unit"] == 1e6 and t["price_date"] == "November 30, 2026"
    assert t["company"]["revenue"] == 10937.25 and t["company"]["pe"] is None
    a, b = t["peers"]
    assert (a["name"], a["price"], a["pe"], a["ronw"], a["check"]) == ("Titagarh Rail Systems Limited", 749.65, 82.29, 5.18, True)
    assert b["name"] == "Texmaco Rail & Engineering Limited" and b["revenue"] == 43772.66


def test_peer_table_with_other_column_order_blank_price_and_bracketed_negatives():
    page = ("Name of the \ncompany \nStandalone / \nconsolidated \nTotal revenue \nfrom \noperations \nFace \nvalue \nClosing price \nas on \nNovember \n26, 2026 \n"
            "P/E ratio \n(x) \nEPS RoNW \n(%) \nNet asset \nvalue per \nshare (₹) \n(₹ in million) \nBasic (₹) \nDiluted (₹) \n"
            "Our Company Consolidated 18,487 1 [●]^ [●]^ 14.38 14.36 25.21% 64.29 \nListed industry peers \n"
            "Lupin Limited Consolidated 2,79,580 2 2,006.00 17.23 116.75 116.44 26.90% 489.98 \n"
            "Glenmark Pharmaceutical \ns Limited \nConsolidated 1,69,825 1 2,743.00 56.86 48.24 48.24 14.07% 281.99 \n"
            "OneSource Specialty \nPharma Limited \nConsolidated 14,216 1 1,546.75 NA (6.44) (6.44) (1.26%) 508.22 \nNotes: 1")
    t = O.read_peer_table(_pad(page))
    assert t["columns"][:3] == ["revenue", "fv", "price"] and t["company"]["pe"] is None and t["company"]["revenue"] == 18487.0
    assert [p["name"] for p in t["peers"]] == ["Lupin Limited", "Glenmark Pharmaceuticals Limited", "OneSource Specialty Pharma Limited"]
    assert t["peers"][0]["revenue"] == 279580.0 and t["peers"][2]["ronw"] == -1.26 and t["peers"][2]["pe"] is None


def test_peer_table_with_an_unknown_layout_is_left_unread():
    assert O.read_peer_table(_pad("Name of the company\nFace value\nP/E\n1.00 2.00 3.00\nNotes: x"))["found"] is False


def test_peer_table_view_converts_ranks_and_keeps_the_closest_five():
    peers = [{"name": f"P{i}", "revenue": 100.0 * i, "pe": 10.0 * i, "ronw": 5.0 * i, "check": True} for i in range(1, 8)]
    tbl = {"found": True, "page": 5, "unit": 1e6, "price_date": "Nov 1, 2026", "company": {"revenue": 350.0, "ronw": 12.0, "eps_diluted": 3.0}, "peers": peers}
    v = F.peer_table_view(tbl, 25.0, 2.0)
    assert v["named"] == 7 and v["shown"] == 5 and v["issue"]["revenue_cr"] == 35.0   # 350 million = 35 crore
    assert [p["name"] for p in v["peers"]] == ["P3", "P4", "P2", "P5", "P1"]
    assert v["rank"]["pe"]["of"] == 6 and v["median"]["pe"] is not None
    assert F.peer_table_view({"found": False}, 1, 1)["status"] == "unread"
