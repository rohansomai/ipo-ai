import random

from engines import flags as F
from engines import report as R

T = F.thresholds()
OPEN_CLOSED = {"status": "closed", "last_day": True}


def it(status, name="x"):
    return F.item(name, None, None, status)


def sec(name, statuses):
    items = [it(s, f"{name}{k}") for k, s in enumerate(statuses)]
    return {"name": name, "view": "long" if name in R.LONG_SECTIONS else "listing", **F.summarize(items), "items": items}


def all_sections(long_status=(F.GOOD,) * 10, demand=(F.GOOD, F.GOOD), tech=(F.GOOD, F.GOOD)):
    secs = [sec(n, long_status) for n in R.LONG_SECTIONS]
    return secs + [sec("Demand", demand), sec("Technicals", tech)]


def test_summary_is_worst_of_with_counts_and_not_readable_is_not_a_flag():
    s = F.summarize([it(F.GOOD), it(F.WATCH), it(F.UNREAD), it(F.GOOD)])
    assert s["status"] == F.WATCH and s["counts"][F.UNREAD] == 1 and s["coverage"] == 75
    assert F.summarize([it(F.UNREAD)])["status"] is None
    assert F.line(s["counts"]) == "1 Watch, 2 Good, 1 not readable"


def test_golden_verdicts():
    v = R.verdict(all_sections(), OPEN_CLOSED)
    assert v["headline"] == "Apply (long term)" and v["confidence"] == "High"
    watch4 = R.verdict(all_sections(long_status=(F.WATCH,) * 1 + (F.GOOD,) * 9), OPEN_CLOSED)       # 6 sections x 1 Watch = 6 Watch
    assert watch4["long_term"]["view"] == "Wait"
    one_concern = [sec(n, (F.GOOD,) * 10) for n in R.LONG_SECTIONS]
    one_concern[0] = sec("Financials", (F.CONCERN,) + (F.GOOD,) * 9)
    secs = one_concern + [sec("Demand", (F.GOOD, F.GOOD)), sec("Technicals", (F.GOOD, F.GOOD))]
    v = R.verdict(secs, OPEN_CLOSED)
    assert v["long_term"]["view"] == "Wait" and v["headline"] == "Apply (listing only)"       # strong demand rescues only the listing view
    assert any("Financials" in c for c in v["what_would_change_it"])


def test_critical_caps_at_avoid_even_with_strong_demand():
    secs = all_sections()
    secs[4] = sec("Governance", (F.CRITICAL,) + (F.GOOD,) * 9)
    assert R.verdict(secs, OPEN_CLOSED)["headline"] == "Avoid"


def test_low_coverage_cannot_judge_and_listing_waits_for_the_close():
    v = R.verdict(all_sections(long_status=(F.UNREAD,) * 6 + (F.GOOD,) * 4), OPEN_CLOSED)
    assert v["headline"] == "Cannot judge" and v["confidence"] == "Low" and v["what_would_change_it"]
    v = R.verdict(all_sections(), {"status": "open", "last_day": False})
    assert v["listing"]["view"] == "Cannot judge" and v["headline"] == "Apply (long term)"


def test_worse_inputs_never_improve_the_verdict():
    rank = {"Apply (long term)": 3, "Apply (listing only)": 2, "Wait": 1, "Avoid": 0}
    order = [F.GOOD, F.WATCH, F.CONCERN, F.CRITICAL]
    rng = random.Random(7)
    for _ in range(300):
        secs = all_sections(long_status=tuple(rng.choice(order[:3]) for _ in range(10)),
                            demand=(rng.choice(order[:3]), rng.choice(order[:3])), tech=(rng.choice(order[:3]), rng.choice(order[:3])))
        before = R.verdict(secs, OPEN_CLOSED)["headline"]
        s = rng.randrange(8)
        k = rng.randrange(len(secs[s]["items"]))
        worse = [dict(x) for x in secs]
        items = [dict(i) for i in worse[s]["items"]]
        cur = order.index(items[k]["status"])
        if cur == 3:
            continue
        items[k]["status"] = order[cur + 1]
        worse[s] = {**worse[s], "items": items, **F.summarize(items)}
        after = R.verdict(worse, OPEN_CLOSED)["headline"]
        if before != "Cannot judge" and after != "Cannot judge":
            assert rank[after] <= rank[before]


def test_thresholds_are_read_from_one_place_and_overridable(tmp_path, monkeypatch):
    p = tmp_path / "settings.json"
    p.write_text('{"thresholds": {"qib_close_min_x": 9, "nonsense": 1}}')
    monkeypatch.setattr(F, "SETTINGS_FILE", p)
    t = F.thresholds()
    assert t["qib_close_min_x"] == 9 and "nonsense" not in t and t["retail_close_min_x"] == 2.0


def test_demand_is_judged_only_on_final_figures():
    tech = {"demand": [{"key": "qib", "x": 3.0}, {"key": "retail", "x": 3.0, "better_than": 0.5, "n": 300}]}
    live = R.demand(tech, {"status": "open", "last_day": False}, T)
    assert all(i["status"] == F.UNREAD for i in live)
    done = R.demand(tech, OPEN_CLOSED, T)
    assert [i["status"] for i in done] == [F.CONCERN, F.GOOD, F.GOOD]          # 3x QIB is under the 5x bar, retail 3x passes 2x


def test_skill_checks_4_5_6_7_become_flags():
    analysis = {"checklist": {"items": [{"id": "debt_equity", "title": "d", "value": 1.8, "period": "FY26"},
                                        {"id": "offer_split", "title": "o", "value_text": "85% sold by existing owners", "evidence": [{"page": 9}]}]}}
    fin = {"available": True, "performance": {"rows": [{"key": "pat_margin", "values": {"FY26": 2.0}}], "flags": []},
           "statements": {"years": ["FY26"]},
           "valuation": {"available": True, "pe": 30, "price": 100, "peers": {"status": "ok", "premium_pct": 30, "page": 5},
                         "waca": {"rows": [{"value": 40}], "page": 7}}}
    f = {i["name"]: i["status"] for i in R.financials(analysis, fin, T)}
    assert f["Borrowings against net worth"] == F.CONCERN and f["Net profit margin"] == F.CONCERN
    v = {i["name"]: i["status"] for i in R.valuation(fin, analysis, T)}
    assert v["Share of the issue that is an offer for sale"] == F.WATCH and v["What insiders paid recently"] == F.WATCH
    assert v["P/E against the prospectus' peers"] == F.CONCERN


def test_lists_split_right_look_wrong():
    secs = [sec("Financials", (F.GOOD, F.WATCH, F.CONCERN, F.CRITICAL, F.UNREAD))]
    out = R.lists(secs)
    assert out["right_total"] == 1 and len(out["look"]) == 1 and [e["status"] for e in out["wrong"]] == [F.CRITICAL, F.CONCERN]
