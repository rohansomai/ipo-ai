"""Rule-based text checks. Each case is a wording seen in a real prospectus (Dec 2026 issues)."""
from analysis import textchecks as T

HEADER = ("A summary of outstanding litigation proceedings involving our Company is given below. Criminal proceedings "
          "and tax proceedings are pending.\n"
          "Category Criminal\nProceedings\nTax\nproceedings\nStatutory or\nRegulatory\nproceedings\nDisciplinary actions by the "
          "SEBI or stock exchanges against our Promoters\nMaterial civil\nlitigations\nAggregate amount\ninvolved (₹ in million)\n")


def lit(rows):
    return T.check_litigation(["cover", HEADER + rows])


def test_litigation_reads_wrapped_labels_and_footnote_marks():
    r = lit("Company\nBy our Company 1 Nil Nil Not applicable 1 23.50\nAgainst our\nCompany\nNil 11^ 1 Not applicable 2 154.78$^\n"
            "Directors#\nAgainst our\nDirectors\n4 Nil Nil Not applicable Nil 30.00\nPromoter\nAgainst our\nPromoter\n"
            "Nil 2 1 Nil Nil 13.25\n")
    assert r["colour"] == "Red" and r["value_text"] == "1 regulatory against promoters, 4 criminal against directors"
    assert "11 tax against company" in r["reason"] and r["evidence"][0]["page"] == 2


def test_the_paragraph_above_the_table_does_not_set_the_column_order():
    # the intro says "criminal ... tax" too; the tax count of 3 must not be read as criminal
    r = lit("Against the Company Nil 3 Nil NA Nil 119.75\nAgainst the Promoters Nil 3 Nil Nil Nil 13.06\n"
            "Against the Directors Nil Nil Nil NA Nil Nil\n")
    assert r["colour"] == "Green" and "3 tax against promoters" in r["reason"]


def test_a_row_with_a_blank_cell_is_not_guessed():
    r = lit("By our Company Nil NA NA NA Nil Nil\nAgainst our Company Nil 41 Nil 2 1,136\nAgainst our Directors 4$ Nil Nil Nil Nil\n"
            "Against our Promoter Nil 2 Nil Nil 1 1\n")
    assert r["colour"] is None and "company and directors could not be read" in r["reason"]


def test_a_table_running_onto_the_next_page_is_read_on():
    first = HEADER + "Against Company Nil 4 Nil NA Nil 1.52\n"
    second = "Directors\nAgainst\nDirectors\n5 Nil Nil NA Nil Nil\nPromoters\nAgainst\nPromoters\n2 16 3 Nil 1 166.81\n"
    r = T.check_litigation([first, second])
    assert r["colour"] == "Red" and "5 criminal against directors" in r["value_text"]
    assert T.check_sebi_actions([first, second])["colour"] == "Green"


def test_customer_share_wordings():
    s = T.customer_shares
    assert s("Our top 10 customers contributed 91.48%, 92.96% and 94.43% of our revenue.") == [(10, 91.48)]
    assert s("We generated 15.32%, 15.65% of our revenue from operations, respectively, from our top 10 customers.") == [(10, 15.32)]
    # the 91.37% belongs to the top 5, not to the largest customer named first
    assert s("We are dependent on our single largest customer namely HZL and further we derive 91.37%, 79.30% of our "
             "revenue from our top 5 customers.") == [(5, 91.37)]
    # a flattened table has no verb and many shares: skipped rather than mis-paired
    assert s("Customer 13 115.85 3.59% Customer 6 99.96 3.10% Total Revenue from top 10 customers 2,347.48 72.69%") == []
    assert s("Fiscal 2026 % of revenue from our top 5 customers comprised 45.0%") == [(5, 45.0)]


def test_customer_colours():
    page = "Revenue from top five customers comprised 55.80% of revenue. Our top 10 customers contributed 72.69% of revenue."
    r = T.check_customers([page])
    assert r["colour"] == "Red" and r["value_text"] == "top 5 customers 55.8%, top 10 customers 72.69%"
    assert T.check_customers(["Our top 10 customers contributed 21.53% of revenue."])["colour"] == "Green"
    assert T.check_customers(["Nothing about buyers here."])["colour"] is None


def test_auditor_change_stated_with_except_counts():
    r = T.check_auditor(["Changes in Auditors. Except as disclosed below, there has been no change in our statutory auditors "
                         "in the three years preceding the date of this Red Herring Prospectus."])
    assert r["colour"] == "Amber"
    g = T.check_auditor(["There has been no change in our statutory auditors in the three years preceding the date. "
                         "Our Statutory Auditors have included certain emphasis of matters in their report."])
    assert g["colour"] == "Green" and "emphasis of matter" in g["reason"]
    assert T.check_auditor(["The auditor's report includes an emphasis of matter on material uncertainty related to "
                            "going concern."])["colour"] == "Red"


def test_wilful_defaulter_definitions_do_not_count():
    gloss = ("Wilful Defaulter As defined under Regulation 2(1)(lll) of SEBI ICDR Regulations, which means a person or an "
             "issuer who or which is categorized as a wilful defaulter by any bank.")
    assert T.check_defaulter([gloss])["colour"] is None
    assert T.check_defaulter(["None of our Directors have been identified as Wilful Defaulters or Fraudulent Borrowers."])["colour"] == "Green"
    red = T.check_defaulter(["In the past, one of our Promoters was classified as a large wilful defaulter in the list "
                             "published by TransUnion CIBIL Limited."])
    assert red["colour"] == "Red" and red["evidence"][0]["page"] == 1


def test_read_only_items_point_at_pages_and_skip_the_glossary():
    pages = ["Term Description CAGR Compound annual growth rate", "The industry grew at a CAGR of 12% as per the industry report.",
             "Nothing"]
    r = T.check_read_only(pages, "industry_growth")
    assert r["colour"] is None and [e["page"] for e in r["evidence"]] == [2]


def test_ai_quote_must_be_on_the_page_word_for_word():
    from analysis import ai_reader as A
    page = "In the global cardiology market, we face competition from established international MedTech\ncompanies, including Medtronic, Abbott and Boston Scientific."
    assert A.verified("In the global cardiology market, we face competition from established international MedTech companies, including Medtronic", page)
    assert not A.verified("We face competition from Medtronic, Abbott and many other large global companies in cardiology", page)   # paraphrase
    assert not A.verified("Medtronic", page)                                                                                        # too short
