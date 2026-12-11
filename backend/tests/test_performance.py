from engines import financials as F


def _stmts(**series):
    periods = ["FY24", "FY25", "FY26", "3M Jun-25", "3M Jun-26"]
    s = dict(series)
    return {"periods": periods, "years": ["FY24", "FY25", "FY26"], "series": s, "revenue_cagr": 50.0}


def test_margins_and_summary():
    s = _stmts(revenue={"FY24": 100, "FY25": 150, "FY26": 225, "3M Jun-25": 40, "3M Jun-26": 60},
               ebitda={"FY24": 10, "FY25": 18, "FY26": 36}, pat={"FY24": 4, "FY25": 9, "FY26": 20, "3M Jun-25": 2, "3M Jun-26": 4})
    p = F.performance_view(s)
    em = next(r for r in p["rows"] if r["key"] == "ebitda_margin")["values"]
    assert em == {"FY24": 10.0, "FY25": 12.0, "FY26": 16.0}
    assert "50.0% a year" in p["summary"] and "rose from 10.0% to 16.0%" in p["summary"]
    assert p["stub"]["later"] == "3M Jun-26" and p["stub"]["revenue"] == 50.0
    assert p["flags"] == []


def test_flags_fire_with_the_figure():
    s = _stmts(revenue={"FY24": 100, "FY25": 100, "FY26": 110}, pbt={"FY24": 5, "FY25": 5, "FY26": 6},
               ebitda={"FY24": 20, "FY25": 20, "FY26": 10}, pat={"FY24": 4, "FY25": 4, "FY26": 20},
               receivables={"FY25": 10, "FY26": 20}, other_income={"FY26": 3}, cfo={"FY25": 1, "FY26": 2})
    ids = {f["id"] for f in F.performance_view(s)["flags"]}
    assert {"margin_drop", "profit_spike", "receivables", "other_income", "cash_conv"} <= ids


def test_lender_and_loss_cases():
    assert F.performance_view(_stmts(revenue={"FY24": 1}), lender=True) is None
    s = _stmts(revenue={"FY24": 100, "FY25": 120, "FY26": 150}, pbt={"FY26": -10}, finance_cost={"FY26": 5})
    f = next(x for x in F.performance_view(s)["flags"] if x["id"] == "interest_cover")
    assert "negative" in f["text"]
