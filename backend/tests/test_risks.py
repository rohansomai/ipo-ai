from analysis import risks


def test_locate_skips_contents_page():
    pages = ["x"] * 4 + ["SECTION II – RISK FACTORS ......... 25", "y", "SECTION II: RISK FACTORS\nAn investment", "r", "SECTION III: INTRODUCTION\nThe Offer"]
    assert risks.locate(pages) == (7, 9)


def test_category_rules():
    assert risks.category("We depend on a few customers for most of our revenue.") == "Business and operations"
    assert risks.category("Our indebtedness and covenants may restrict us.") == "Financial"
    assert risks.category("Any penalty or notice from SEBI could hurt us.") == "Legal and regulatory"
    assert risks.category("The price of our Equity Shares may be volatile.") == "Issue and shares"
    assert risks.category("Our Promoters have interests that conflict.") == "Promoters and governance"


def _fake(monkeypatch, heads):
    lines = []
    for n, (grp, h) in enumerate(heads, 1):
        if grp:
            lines.append((26, grp, True))
        lines.append((26, f"{n}. {h}", True))
        lines.append((26, "Body text about the risk, quoting ₹ 5.20 million and 12.5% of revenue.", False))
    monkeypatch.setattr(risks, "_lines", lambda pdf, a, b: lines)
    return ["a"] * 4 + ["SECTION II: RISK FACTORS\nhigh degree of risk", "SECTION III: INTRODUCTION"]


def test_reads_numbered_headings_and_groups(monkeypatch):
    heads = [("Internal Risk Factors", f"Our largest customer accounted for 40% of revenue in year {i} and may leave us." ) for i in range(1, 4)]
    heads = [(("Internal Risk Factors" if i == 0 else None), h) for i, (_, h) in enumerate(heads)]
    heads += [("External Risk Factors", "Political and economic conditions in India beyond our control could harm business."),
              (None, "Changes in tax laws may adversely affect our results and the price of our shares."),
              (None, "The price of our Equity Shares may fall after listing and investors may lose money.")]
    rf = risks.read_risk_factors("x.pdf", _fake(monkeypatch, heads))
    assert rf["status"] == "read" and rf["count"] == 6 and rf["complete"] is True
    assert rf["risks"][0]["group"].lower().startswith("internal") and rf["risks"][3]["group"].lower().startswith("external")
    assert rf["risks"][0]["specific"] is True and rf["risks"][3]["generic"] is True
    assert "5.20 million" in " ".join(rf["risks"][0]["sample"])


def test_stray_numbered_list_is_dropped(monkeypatch):
    heads = [(None, f"Risk number {i} could harm our business and results of operations badly.") for i in range(1, 7)]
    pages = _fake(monkeypatch, heads)
    extra = risks._lines  # a second list restarting at 1 later in the chapter
    lines = extra("x", 1, 2) + [(40, "1. Design and Engineering Modifications: items here", True), (40, "plain", False)]
    monkeypatch.setattr(risks, "_lines", lambda pdf, a, b: lines)
    rf = risks.read_risk_factors("x.pdf", pages)
    assert rf["count"] == 6 and rf["complete"] is True


def test_unreadable_chapter():
    assert risks.read_risk_factors("x.pdf", ["nothing here"])["status"] == "unread"
