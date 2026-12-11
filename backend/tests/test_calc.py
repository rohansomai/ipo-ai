"""Regression tests for the merged skills/scripts/calc.py (synthetic numbers, not a real company).

They pin the behaviour of the three variants that shipped in the five skill zips:
  - forensic: interest capitalised is Amber above 30%, Red above 50%
  - risk: ratios with negative net worth get no colour instead of a false Green
  - the shared Flag rulebook colours (CFO/PAT, other income / PBT) stay the same
"""
import json
import subprocess
import sys
from pathlib import Path

CALC = Path(__file__).resolve().parents[1] / "skills" / "scripts" / "calc.py"


def run_calc(tmp_path, items, extra=None):
    data = {
        "company": "Synthetic Ltd", "unit": "₹ million", "sector": "general",
        "years": ["FY24", "FY25", "FY26"], "months": [12, 12, 12], "items": items,
    }
    data.update(extra or {})
    fig = tmp_path / "figures.json"
    fig.write_text(json.dumps(data), encoding="utf-8")
    proc = subprocess.run([sys.executable, "-I", "-X", "utf8", str(CALC), str(fig)],
                          capture_output=True, text=True, encoding="utf-8")
    assert proc.returncode == 0, proc.stderr
    return json.loads((tmp_path / "figures.results.json").read_text(encoding="utf-8"))


BASE = {
    "revenue": [1000, 1200, 1500], "pat": [100, 120, 150], "pbt": [130, 160, 200],
    "other_income": [5, 6, 7], "cfo": [30, 40, 50], "net_worth": [500, 600, 700],
    "total_debt": [100, 100, 100],
}


def test_cfo_pat_red_when_cash_trails_profit(tmp_path):
    res = run_calc(tmp_path, BASE)  # CFO/PAT = 0.33x in FY26
    assert res["flags"]["CFO / PAT"].startswith("Red")


def test_interest_capitalised_amber_then_red(tmp_path):
    amber = dict(BASE, finance_cost=[60, 60, 60], interest_capitalised=[0, 0, 40])  # 40 of 100 = 40%
    red = dict(BASE, finance_cost=[60, 60, 40], interest_capitalised=[0, 0, 60])    # 60 of 100 = 60%
    assert run_calc(tmp_path, amber)["flags"]["Interest capitalised / total interest"].startswith("Amber")
    sub = tmp_path / "r"
    sub.mkdir()
    assert run_calc(sub, red)["flags"]["Interest capitalised / total interest"].startswith("Red")


def test_negative_net_worth_has_no_colour(tmp_path):
    items = dict(BASE, net_worth=[-50, -40, -30], contingent_liabilities=[10, 10, 10])
    flags = run_calc(tmp_path, items)["flags"]
    assert flags["Debt / equity"].startswith("No colour")
    assert flags["Contingent liabilities / net worth"].startswith("No colour")
