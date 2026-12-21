"""The heavy part of an analysis, run as its own process so a 700-page PDF never competes with the web server.

    python -X utf8 -m analysis.worker <pdf> <work_dir> <company name>

Reads the PDF (page text cached in work_dir), finds and reads the three restated statements, writes facts.json and
figures.json in the format skills/scripts/verify.py and calc.py read, runs both, and writes result.json:
  {basis, unit, periods, pages, warnings, facts: [... each with verified/verify_msg], results: <calc output>}
It makes no network calls and reads nothing but the PDF.
"""
import contextlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "skills", "scripts")


@contextlib.contextmanager
def _timed(timings, name):
    """Adds the seconds spent inside the block to timings[name] (shown on the pipeline page)."""
    t = time.perf_counter()
    try:
        yield
    finally:
        timings[name] = round(timings.get(name, 0) + time.perf_counter() - t, 2)


def _load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(SCRIPTS, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def period_sort_key(label):
    """Annual periods oldest first, then stub periods oldest first: FY24, FY25, FY26, 3M Jun-25, 3M Jun-26."""
    m = re.fullmatch(r"FY(\d{2})", label)
    if m:
        return (0, int(m.group(1)), 0)
    m = re.fullmatch(r"(\d+)M (\w{3})-(\d{2})", label)
    months = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
    return (1, int(m.group(3)), months.index(m.group(2).lower())) if m else (2, 0, 0)


def run(pdf, work, company):
    from analysis import statements as S, textchecks
    os.makedirs(work, exist_ok=True)
    timings = {}
    fp = _load("find_pages")
    with _timed(timings, "pages"):
        pages = fp.load_pages(pdf, cache_dir=work)
    with _timed(timings, "locate"):
        loc, basis = S.locate(pages)
        sector = S.detect_sector(pages)
    with _timed(timings, "text_checks"):
        text_checks = textchecks.run_all(pages)
    try:                                                      # Phase 8a: the printed risk factors, read from the bold headings
        from analysis import risks
        with _timed(timings, "risks"):
            text_checks.append({"id": "risk_factors", "colour": None, "value_text": None, "reason": None, "evidence": [],
                                "data": risks.read_risk_factors(pdf, pages)})
    except Exception as e:                                    # never let the risk reader stop the statements being read
        text_checks.append({"id": "risk_factors", "colour": None, "value_text": None, "reason": str(e)[:200], "evidence": [],
                            "data": {"status": "unread"}})
    try:                                                      # Phase 8b: related parties, suppliers, litigation amounts, approvals
        from analysis import risk_extra
        with _timed(timings, "risk_extra"):
            text_checks.append({"id": "risk_extra", "colour": None, "value_text": None, "reason": None, "evidence": [], "data": risk_extra.read_all(pages)})
    except Exception as e:                                    # never let this reader stop the statements being read
        text_checks.append({"id": "risk_extra", "colour": None, "value_text": None, "reason": str(e)[:200], "evidence": [], "data": {}})
    try:                                                      # Phase 7d: company KPI table and management's reasons
        from analysis import fin_extra
        with _timed(timings, "fin_extra"):
            text_checks.append({"id": "fin_extra", "colour": None, "value_text": None, "reason": None, "evidence": [], "data": fin_extra.read_all(pages)})
    except Exception as e:
        text_checks.append({"id": "fin_extra", "colour": None, "value_text": None, "reason": str(e)[:200], "evidence": [], "data": {}})
    warnings, facts, periods = [], [], {}
    unit = None
    bs_periods = None
    for kind in ("bs", "pl", "cf"):
        if kind not in loc:
            warnings.append(f"{kind}: statement not found")
            continue
        if unit is None:
            unit = S.detect_unit(pages[loc[kind][0] - 1])
        with _timed(timings, "statements"):
            f, per, w = S.read_statement(kind, pages, loc[kind], unit, bs_periods)
        if kind == "bs":
            bs_periods = per
        facts += f
        warnings += w
        for label, months in per:
            periods[label] = months
    years = sorted(periods, key=period_sort_key)
    figures = {"company": company, "unit": unit or "", "sector": sector, "years": years,
               "months": [periods[y] for y in years], "items": {}}
    json.dump(facts, open(os.path.join(work, "facts.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(figures, open(os.path.join(work, "figures.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    env = dict(os.environ, PYTHONUTF8="1")
    with _timed(timings, "verify"):
        v = subprocess.run([sys.executable, "-X", "utf8", os.path.join(SCRIPTS, "verify.py"), work], capture_output=True,
                           text=True, encoding="utf-8", env=env, timeout=300)
    # a fact counts as checked only if the checker ran to the end over every fact (exit 0 = all pass, 1 = some FAIL)
    done = re.search(r"^(\d+) facts checked:", v.stdout, re.M)
    if v.returncode not in (0, 1) or not done or int(done.group(1)) != len(facts):
        raise RuntimeError("verify.py did not finish checking the figures: " + (v.stderr or v.stdout)[-300:])
    status = {}
    for line in v.stdout.splitlines():
        m = re.match(r"(FAIL|WARN) #(\d+) ", line)
        if m:
            status[int(m.group(2)) - 1] = (m.group(1), line)
    for i, f in enumerate(facts):
        s = status.get(i)
        f["verified"] = 0 if s and s[0] == "FAIL" else 1
        f["verify_msg"] = s[1] if s else "quote found on the cited page"
    # calc.py reads facts.json: from here on it holds only the figures that were found on their page
    with open(os.path.join(work, "facts.json"), "w", encoding="utf-8") as fh:
        json.dump([f for f in facts if f["verified"]], fh, ensure_ascii=False, indent=1)
    results = None
    if years:
        with _timed(timings, "calc"):
            c = subprocess.run([sys.executable, "-X", "utf8", os.path.join(SCRIPTS, "calc.py"), os.path.join(work, "figures.json")],
                               capture_output=True, text=True, encoding="utf-8", env=env, timeout=300)
        rp = os.path.join(work, "figures.results.json")
        if os.path.exists(rp):
            results = json.load(open(rp, encoding="utf-8"))
        else:
            warnings.append("calc.py produced no results: " + (c.stderr or c.stdout)[-300:])
        warnings += [ln for ln in c.stdout.splitlines() if ln.startswith("WARN")]
    out = {"basis": basis, "unit": unit, "periods": years, "pages": loc, "warnings": warnings, "facts": facts,
           "results": results, "page_count": len(pages), "sector": sector, "text_checks": text_checks, "timings": timings}
    json.dump(out, open(os.path.join(work, "result.json"), "w", encoding="utf-8"), ensure_ascii=False)
    return out


if __name__ == "__main__":
    sys.path.insert(0, os.path.join(HERE, ".."))
    r = run(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "")
    print(json.dumps({"facts": len(r["facts"]), "periods": r["periods"], "warnings": len(r["warnings"])}))
