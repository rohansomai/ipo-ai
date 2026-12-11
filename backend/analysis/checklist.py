"""Turn calc.py's ratios and the stored facts into checklist rows and a score. Pure functions plus one catalog loader.

Score: Green 2, Amber 1, Red 0; items that could not be judged (missing data, not applicable) are excluded and
reported as such. A failed gate item is surfaced separately so the signal engine can act on it later.
"""
import json
import re
from pathlib import Path

CATALOG_PATH = Path(__file__).with_name("catalog.json")
POINTS = {"Green": 2, "Amber": 1, "Red": 0}
TOTAL_TRACKER_METRICS = 45            # the tracker's own list (plan.md section 4)
_cache = None


def catalog():
    global _cache
    if _cache is None:
        _cache = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))["items"]
    return _cache


def parse_value(text):
    """calc.py's formatted strings back to numbers: '22.5%' -> 0.225, '1.20x' -> 1.2, '45 days' -> 45, '+3.0 pp' -> 0.03."""
    if text is None:
        return None
    t = text.strip().replace(",", "")
    m = re.fullmatch(r"([+-]?\d+(?:\.\d+)?)\s*(%|x|days|pp)?", t)
    if not m:
        return None
    v = float(m.group(1))
    return v / 100 if m.group(2) in ("%", "pp") else v


def _colour(rule, value):
    kind = rule["kind"]
    if kind == "higher_better":
        return "Green" if value >= rule["green"] else "Amber" if value >= rule["amber"] else "Red"
    if kind == "lower_better":
        return "Green" if value <= rule["green"] else "Amber" if value <= rule["amber"] else "Red"
    return None


def _full_years(ratios):
    return sorted(p for p in next(iter(ratios.values()), {}) if re.fullmatch(r"FY\d{2}", p))


def _latest_value(ratios, name):
    by = ratios.get(name) or {}
    for p in reversed(_full_years(ratios)):
        v = parse_value(by.get(p))
        if v is not None:
            return p, v
    return None, None


def evaluate(results, facts, text=None):
    """results: calc.py's figures.results.json (dict); facts: list of dicts with metric/period/value/verified.
    Returns {'items': [...], 'score': {...}}. Each item carries its colour, the value, the period and plain text."""
    ratios = (results or {}).get("ratios") or {}
    flags = (results or {}).get("flags") or {}
    out = []
    for c in catalog():
        item = {"id": c["id"], "group": c["group"], "gate": bool(c.get("gate")), "title": c["title"], "what": c["what"],
                "why": c["why"], "green": c["green"], "amber": c["amber"], "red": c["red"], "caveat": c.get("caveat"),
                "format": c.get("format"), "colour": None, "value": None, "value_text": None, "period": None, "reason": None}
        rule = c["rule"]
        name = (c.get("source") or {}).get("ratio")
        if rule["kind"] in ("text", "read", "info"):
            t = (text or {}).get(c["id"])
            item["kind"], item["evidence"] = rule["kind"], (t or {}).get("evidence") or []
            if t is None:
                item["reason"] = "Not read yet for this prospectus."
            else:
                item.update(colour=t.get("colour") if t.get("colour") in POINTS else None, value_text=t.get("value_text"),
                            reason=t.get("reason"))
        elif c["id"] == "profitability":
            pats = {f["period"]: f["value"] for f in facts if f["metric"] == "pat" and f["verified"] and re.fullmatch(r"FY\d{2}", f["period"])}
            years = sorted(pats)[-3:]
            if len(years) < 2:
                item["reason"] = "Profit figures for the last full years could not be read."
            else:
                item["value_text"] = ", ".join(f"{y}: {pats[y]:,.2f}" for y in years)
                item["period"] = years[-1]
                item["colour"] = "Red" if pats[years[-1]] <= 0 else "Green" if all(pats[y] > 0 for y in years) else "Amber"
        elif c["id"] in ("ebitda_trend", "margin_gap"):
            ebitda = {p: parse_value(v) for p, v in (ratios.get("EBITDA margin (company EBITDA if given, else PBT + finance cost + D&A - other income)") or {}).items()}
            pat = {p: parse_value(v) for p, v in (ratios.get("PAT margin") or {}).items()}
            years = [y for y in _full_years(ratios) if ebitda.get(y) is not None]
            if c["id"] == "ebitda_trend" and len(years) >= 2:
                d = ebitda[years[-1]] - ebitda[years[-2]]
                item.update(value=d, value_text=f"{d * 100:+.1f} pp", period=years[-1], colour="Amber" if d > rule["amber_pp"] else "Green")
            elif c["id"] == "margin_gap" and years and pat.get(years[-1]) is not None:
                d = ebitda[years[-1]] - pat[years[-1]]
                item.update(value=d, value_text=f"{d * 100:.1f} pp", period=years[-1], colour="Amber" if d > rule["amber_pp"] else "Green")
            else:
                item["reason"] = "Not enough years of margins to compare."
        else:
            period, value = _latest_value(ratios, name)
            if value is None:
                item["reason"] = "Could not be worked out from the figures found."
            else:
                item.update(value=value, period=period, value_text=ratios[name][period])
                if rule["kind"] == "calc_flag":
                    f = (flags.get(name) or "").split(" / ")[0].strip()
                    item["colour"] = f if f in POINTS else None
                    if item["colour"] is None:
                        item["reason"] = f or "No colour for this company type."
                else:
                    item["colour"] = _colour(rule, value)
        out.append(item)
    return rescore(out)


def rescore(out):
    """Score a list of checklist items (all of them, or a subset such as the text checks for a lender)."""
    judged = [i for i in out if i["colour"] in POINTS]
    earned = sum(POINTS[i["colour"]] for i in judged)
    possible = 2 * len(judged)
    counts = {k: sum(1 for i in judged if i["colour"] == k) for k in POINTS}
    gates = [i["id"] for i in out if i["gate"] and i["colour"] == "Red"]
    return {"items": out, "score": {"earned": earned, "possible": possible, "percent": round(100 * earned / possible) if possible else None,
                                    "counts": counts, "judged": len(judged), "of_tracker": TOTAL_TRACKER_METRICS,
                                    "failed_gates": gates}}
