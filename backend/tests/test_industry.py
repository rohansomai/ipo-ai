from analysis import industry as I


def test_lenders_are_tagged_by_the_analysis_flag_and_nobody_else_is():
    assert I.industry_tag("Veritas Finance Limited", [], "", lender=True)["tag"] == "Banks and lenders"
    # boilerplate about banks and loans in a manufacturer's prospectus must not make it a lender
    t = I.industry_tag("Milestone Gears Limited", ["Bharat Forge Ltd", "Happy Forgings Ltd"], "We manufacture precision gears for tractors. Our lenders are banks.")
    assert t["tag"] == "Capital goods and engineering"


def test_peer_names_and_the_business_sentences_decide_the_tag():
    assert I.industry_tag("Encube Ethicals Limited", ["Lupin Limited", "Gland Pharma Limited"], "We are a pharma formulation company.")["tag"] == "Pharma and healthcare"
    pages = ["x"] * 12 + ["We are an Indian maker of baby diapers and wipes. Unrelated sentence about loans and banks."]
    sents = I.business_sentences(pages, first=10, last=20)
    assert "baby diapers" in sents and "loans" not in sents
    assert I.industry_tag("Swara Baby Products Limited", [], sents)["tag"] == "Other" or I.industry_tag("Swara Baby Products Limited", [], sents)["tag"] == "Consumer and retail"


def test_nothing_clear_is_other():
    assert I.industry_tag("Acme Limited", [], "")["tag"] == "Other"
