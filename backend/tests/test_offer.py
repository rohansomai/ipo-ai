"""The offer reader. Each case is a wording from a real prospectus (Dec 2026 issues)."""
from analysis import offer as O

CAPITAL = ("CAPITAL STRUCTURE\nA AUTHORISED SHARE CAPITAL(1) 90,000,000 Equity Shares of face value ₹ 2 each 180,000,000 -\n"
           "B ISSUED, SUBSCRIBED AND PAID-UP CAPITAL BEFORE THE OFFER 52,298,600 Equity Shares of face value of ₹ 2 each 104,597,200 -\n"
           "C PRESENT OFFER Offer of up to [●] Equity Shares of face value ₹ 2 each aggregating up to ₹ [●] million(2) [●] [●]\n"
           "of which Fresh Issue of up to [●] Equity Shares of face value ₹ 2 each aggregating up to ₹ 1,920.00 million(2) [●] [●]\n"
           "Offer for Sale of up to 8,835,382 Equity Shares of face value ₹ 2 each aggregating up to ₹ [●] million(3) [●] [●]\n"
           "D ISSUED, SUBSCRIBED AND PAID-UP CAPITAL AFTER THE OFFER [●] Equity Shares")
PATTERN = ("Table I - Summary of Shareholding Pattern\n(A) Promoters and Promoter Group 4 33,155,985 - - 33,155,985 63.40 "
           "33,155,985 - 33,155,985 63.40\n(B) Public 110 19,142,615 - 19,142,615 36.60")


def test_structure_mixes_rupees_and_shares():
    s = O.read_structure(["cover", CAPITAL])
    assert s["shares_before"] == 52_298_600 and s["page"] == 2
    assert s["fresh"]["rupees"] == 1.92e9 and s["fresh"]["shares"] is None
    assert s["ofs"]["shares"] == 8_835_382 and s["ofs"]["rupees"] is None


def test_a_pure_fresh_issue_and_lakh_numbering():
    page = ("AUTHORIZED SHARE CAPITAL 8,00,00,000 Equity Shares\nISSUED, SUBSCRIBED AND PAID-UP SHARE CAPITAL BEFORE THE ISSUE (1) "
            "6,90,41,200 Equity Shares of face value of ₹ 10/- each 6,904.12\nC. PRESENT ISSUE Fresh Issue of up to 2,70,00,000 Equity "
            "Shares of face value of ₹ 10/- each aggregating up to ₹ [●] Lakhs")
    s = O.read_structure([page])
    assert s["shares_before"] == 69_041_200 and s["fresh"]["shares"] == 27_000_000 and s["ofs"]["shares"] == 0


def test_promoter_stake_wrapped_row_nil_row_and_no_promoter():
    assert O.read_promoter_stake(["x", PATTERN])[:2] == (63.40, 2)
    wrapped = "(A) Promoter\ns and \nPromoter \nGroup \n6 11,172,164,1\n67 \n0 0 11,172,164,167 74.07 11,172,164,1"
    assert O.read_promoter_stake(["x", wrapped])[0] == 74.07
    assert O.read_promoter_stake(["OUR COMPANY DOES NOT HAVE AN IDENTIFIABLE PROMOTER."])[0] == 0


def test_promoter_stake_after_the_ipo_is_a_range_unless_it_decides():
    data = {"shares_before": 52_298_600, "promoter_pct": 63.40, "promoter_page": 2, "promoter_quote": "(A) ...",
            "structure_page": 1, "fresh": {"shares": None, "rupees": 1.92e9, "text": "Fresh Issue"},
            "ofs": {"shares": 8_835_382, "rupees": None, "text": "Offer for Sale"}}
    split, hold = O.price_items(data, 181, 191)
    assert hold["colour"] == "Green" and hold["value_text"] == "39% to 53% after the IPO (63.4% before)"
    assert split["value_text"].startswith("47% sold by existing owners")
    _, low = O.price_items(dict(data, promoter_pct=25.48), 181, 191)
    assert low["colour"] == "Amber"
    _, mid = O.price_items(dict(data, promoter_pct=45), 181, 191)
    assert mid["colour"] is None and "Depends on" in mid["reason"]
    _, nob = O.price_items(data, None, None)                 # rupee amounts need the band
    assert nob["colour"] is None and nob["value_text"] == "63.4% before the IPO"


def test_objects_table_split_over_two_pages():
    p1 = ("Requirement of funds\n(in ₹ million)\nSr. No. Particulars Estimated amount\n"
          "1. Repayment/ prepayment, in full or in part, of certain outstanding borrowings\n3,750.00\n")
    p2 = ("121\nSr. No. Particulars Amount proposed to be funded from the Net Proceeds (1)\n"
          "and accrued interest thereon availed by our Company\n2. Proposed Greenfield Project(2)(3) 3,179.13\n"
          "3. General corporate purposes(1) [●]\nTotal Net Proceeds (1) [●]")
    rows, unit = O.objects_table(p1 + "\n" + p2)
    assert unit == "million"
    assert rows == [("Repayment/ prepayment, in full or in part, of certain outstanding borrowings", 3750.0),
                    ("Proposed Greenfield Project(2)(3)", 3179.13), ("General corporate purposes(1)", None)]


def test_use_of_proceeds_colours():
    table = ("Particulars Amount\nFunding the incremental working capital requirements of our Company 12,000.00\n"
             "General Corporate Purposes (1)(2) []\nGrand Total [●]")
    pages = ["cover"] * 12 + [table]
    r = O.check_use_of_proceeds(pages, {"fresh": {"shares": 1, "rupees": None}})
    assert r["colour"] == "Green" and r["value_text"].startswith("working capital 100%")
    acq = pages + ["The amount for unidentified acquisitions shall not exceed 25% of the Gross Proceeds."]
    assert O.check_use_of_proceeds(acq, {"fresh": {"shares": 1, "rupees": None}})["colour"] == "Amber"
    rel = pages + ["We propose to repay the unsecured loans availed from our Promoters out of the Net Proceeds."]
    assert O.check_use_of_proceeds(rel, {"fresh": {"shares": 1, "rupees": None}})["colour"] == "Red"
    ofs_only = O.check_use_of_proceeds(pages, {"fresh": {"shares": 0.0, "rupees": 0.0}, "ofs": {"text": "Offer for Sale"}, "page": 3})
    assert ofs_only["colour"] is None and ofs_only["value_text"] == "No fresh issue"
