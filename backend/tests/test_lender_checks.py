from engines import lender_checks as L
from engines import report as R
from engines.flags import CONCERN, GOOD, UNREAD, WATCH, thresholds

T = thresholds()


def _stmts(pat, rev=(100.0, 130.0, 170.0), nw=300.0, debt=600.0):
    rows = [{"key": "pat", "values": dict(zip(("FY24", "FY25", "FY26"), pat))}, {"key": "revenue", "values": dict(zip(("FY24", "FY25", "FY26"), rev))},
            {"key": "net_worth", "values": {"FY26": nw}}, {"key": "borrowings", "values": {"FY26": debt}}]
    return {"unit": "₹ crore", "years": ["FY24", "FY25", "FY26"], "groups": [{"rows": rows}]}


def _kpis(roe=12.0, gnpa=2.0, nnpa=1.0, crar=25.0):
    k = lambda v: {"values": [v, None, v], "page": 40}          # noqa: E731
    return {"roe": k(roe), "gnpa": k(gnpa), "nnpa": k(nnpa), "crar": k(crar)}


def _by(items):
    return {i["name"].split(" (")[0]: i for i in items}


def test_a_healthy_lender_is_all_good_and_every_item_is_readable():
    items = L.lender_checks(_stmts((20.0, 25.0, 30.0)), _kpis(), T)
    assert len(items) == 7 and all(i["status"] == GOOD for i in items)


def test_bad_loans_capital_leverage_and_returns_are_flagged_in_the_right_direction():
    b = _by(L.lender_checks(_stmts((20.0, 25.0, 30.0), nw=100.0, debt=800.0), _kpis(roe=5.0, gnpa=6.0, nnpa=2.0, crar=14.0), T))
    assert b["Return on net worth"]["status"] == CONCERN and b["Gross bad loans"]["status"] == CONCERN
    assert b["Bad loans after provisions"]["status"] == WATCH and b["Capital cushion"]["status"] == CONCERN
    assert b["Borrowings against net worth"]["status"] == CONCERN            # 8x
    assert _by(L.lender_checks(_stmts((20.0, 25.0, 30.0)), _kpis(crar=18.0), T))["Capital cushion"]["status"] == WATCH


def test_loss_and_falling_profit_and_shrinking_revenue():
    assert _by(L.lender_checks(_stmts((20.0, 25.0, -3.0)), _kpis(), T))["Profit after tax"]["status"] == CONCERN
    assert _by(L.lender_checks(_stmts((20.0, 30.0, 25.0)), _kpis(), T))["Profit after tax"]["status"] == WATCH
    assert _by(L.lender_checks(_stmts((20.0, 25.0, 30.0), rev=(170.0, 150.0, 120.0)), _kpis(), T))["Revenue growth a year"]["status"] == CONCERN


def test_missing_figures_are_not_readable_never_good():
    b = _by(L.lender_checks({"unit": None, "years": [], "groups": []}, {}, T))
    assert len(b) == 7 and all(i["status"] == UNREAD for i in b.values())


def test_report_uses_the_lender_checks_for_a_lender_and_not_the_manufacturer_ones():
    items = L.lender_checks(_stmts((20.0, 25.0, 30.0)), _kpis(), T)
    out = R.financials({"checklist": {"items": []}}, {"lender": True, "available": True, "lender_checks": items}, T)
    assert out == items


def test_questions_that_do_not_exist_for_the_company_are_not_applicable_and_do_not_count_as_unread():
    from engines import flags as F
    raw = {"Risks": [F.item("Customer concentration", None, None, UNREAD, None, "x"), F.item("Supplier concentration", None, None, UNREAD, None, "x"),
                     F.item("Promoter shares pledged", None, None, UNREAD, None, None), F.item("Contingent liabilities", "5%", None, GOOD, "p1")],
           "Governance": [F.item("How much will the promoters still own?", None, None, UNREAD, None, "x")]}
    analysis = {"checklist": {"items": [{"id": "promoter_holding", "reason": "The company has no named promoter; it is run by professional managers."}]}}
    R.not_applicable(raw, {"lender": True}, analysis)
    assert [i["status"] for i in raw["Risks"]] == [F.NA, F.NA, F.NA, GOOD] and raw["Governance"][0]["status"] == F.NA
    s = F.summarize(raw["Risks"])
    assert s["expected"] == 1 and s["coverage"] == 100
    # a non-lender with a promoter keeps these as unread
    raw2 = {"Risks": [F.item("Customer concentration", None, None, UNREAD, None, "x")]}
    R.not_applicable(raw2, {"lender": False}, {"checklist": {"items": []}})
    assert raw2["Risks"][0]["status"] == UNREAD
    # a figure that was read is never replaced
    raw3 = {"Risks": [F.item("Customer concentration", "40%", None, WATCH, "p3")]}
    R.not_applicable(raw3, {"lender": True}, {"checklist": {"items": []}})
    assert raw3["Risks"][0]["status"] == WATCH
