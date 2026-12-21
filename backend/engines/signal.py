"""Rule signal (plan section 7): your rules applied to the checklist and the live demand, with every rule that fired.

Pure functions, no database. Thresholds are defaults; data/settings.json (if present) overrides any of them.
Not investment advice: the output says which of the user's rules a company meets, never "buy".

Rules from the plan that this engine cannot apply yet, and says so in `not_checked`:
  - market trend (Nifty 5/20-day, average listing return of recent IPOs): needs the history data of Phase 4
  - valuation against peers: needs the peer P/E data, not collected
GMP (grey market premium) is never an input here. It is shown as an unofficial, information-only panel (engines/gmp.py).
"""
import json
from pathlib import Path

DEFAULTS = {
    "quality_threshold": 60,        # checklist score, percent, for "meets your long-term rules"
    "quality_floor": 40,            # lower floor used by the Balanced style
    "strong_retail_x": 2.0,         # tracker rule: retail subscribed more than this ...
    "strong_qib_x": 1.0,            # ... and institutions more than this = strong demand
}
SETTINGS_FILE = Path(__file__).resolve().parents[2] / "data" / "settings.json"

# gate item -> what a Red on it means, in plain words
GATES = {
    "profitability": "The company lost money in its latest full year.",
    "revenue_growth": "Revenue is not growing over the years shown.",
    "auditor_remarks": "The auditor qualified the accounts or doubts the company can carry on.",
    "litigation": "There is a criminal, regulatory or SEBI case against a promoter or director.",
    "wilful_defaulter": "A promoter or director has been named a wilful defaulter.",
    "use_of_proceeds": "Part of the money repays loans from the promoters or their related parties.",
}
MANDATORY = ("profitability",)       # without a readable answer here no signal is given


def settings():
    out = dict(DEFAULTS)
    try:
        out.update({k: v for k, v in json.loads(SETTINGS_FILE.read_text(encoding="utf-8")).items() if k in DEFAULTS})
    except (OSError, ValueError):
        pass
    return out


LIMITS = {"quality_threshold": (0, 100), "quality_floor": (0, 100), "strong_retail_x": (0, 100), "strong_qib_x": (0, 100)}


def validate(new):
    """Returns (clean dict, error text). Only known keys, numbers inside their limits, floor never above the long-term bar."""
    clean = {}
    for k, v in (new or {}).items():
        if k not in LIMITS:
            return None, f"Unknown setting: {k}"
        try:
            v = float(v)
        except (TypeError, ValueError):
            return None, f"{k} must be a number"
        lo, hi = LIMITS[k]
        if not lo <= v <= hi:
            return None, f"{k} must be between {lo} and {hi}"
        clean[k] = v
    merged = {**DEFAULTS, **clean}
    if merged["quality_floor"] > merged["quality_threshold"]:
        return None, "The Balanced floor cannot be above the long-term bar"
    return clean, None


def save_settings(clean):
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps(clean, indent=2), encoding="utf-8")


def demand(sub):
    """{'qib_x','nii_x','retail_x'} from the subscription rows {key: {shares_offered, shares_bid}} (None when unknown)."""
    def x(key):
        r = (sub or {}).get(key) or {}
        o, b = r.get("shares_offered"), r.get("shares_bid")
        return b / o if o and b is not None else None
    return {"qib_x": x("qib"), "nii_x": x("nii"), "retail_x": x("retail")}


def compute_signal(items, sub, state, cfg=None, market=None, ranks=None, peer_context=None):
    """items: checklist items (dicts with id, title, colour, group). sub: subscription rows or None.
    state: {'status': 'upcoming'|'open'|'closed'|'listed', 'last_day': bool (today is the closing day or later)}."""
    cfg = cfg or settings()
    by = {i["id"]: i for i in items}
    gates = []
    for gid, meaning in GATES.items():
        it = by.get(gid)
        col = it.get("colour") if it else None
        gates.append({"id": gid, "title": it["title"] if it else gid, "result": "fail" if col == "Red" else "pass" if col else "unknown",
                      "meaning": meaning if col == "Red" else None})
    failed = [g for g in gates if g["result"] == "fail"]
    unknown = [g for g in gates if g["result"] == "unknown"]
    judged = [i for i in items if i.get("colour") in ("Green", "Amber", "Red")]
    pts = sum({"Green": 2, "Amber": 1, "Red": 0}[i["colour"]] for i in judged)
    quality = round(100 * pts / (2 * len(judged))) if judged and not state.get("partial") else None
    d = demand(sub)
    strong = d["retail_x"] is not None and d["qib_x"] is not None and d["retail_x"] > cfg["strong_retail_x"] and d["qib_x"] > cfg["strong_qib_x"]

    fired = []
    for g in failed:
        fired.append(f"Mandatory check failed: {g['meaning']}")
    for g in unknown:
        fired.append(f"Could not check: {g['title']}.")
    if quality is not None:
        fired.append(f"Checklist quality {quality}% (your long-term bar is {cfg['quality_threshold']}%).")
    if d["retail_x"] is not None:
        fired.append(f"Retail subscribed {d['retail_x']:.2f}x, institutions {d['qib_x']:.2f}x" if d["qib_x"] is not None
                     else f"Retail subscribed {d['retail_x']:.2f}x.")
        fired.append("Demand counts as strong (retail above %gx and institutions above %gx)." % (cfg["strong_retail_x"], cfg["strong_qib_x"])
                     if strong else "Demand is not strong by your rule (retail above %gx and institutions above %gx)."
                     % (cfg["strong_retail_x"], cfg["strong_qib_x"]))
    if market:
        fired.append(f"Market: the Nifty is {market['label']} (5 trading days {market['change_5d_pct']:+.1f}%, 20 days {market['change_20d_pct']:+.1f}%). "
                     + (f"The last {market['recent_n']} listings opened {market['recent_listing_pct']:+.1f}% from the issue price on average. " if market.get("recent_n") else "")
                     + "Shown for context; it does not change the answer.")
    for k, r in (ranks or {}).items():
        if r is not None and d.get(k + "_x") is not None:
            fired.append(f"{'Retail' if k == 'retail' else 'Institutions'} demand of {d[k + '_x']:.2f}x is higher than {round(r * 100)}% of past mainboard issues at the close.")
    pc = peer_context or {}
    if pc.get("line"):
        fired.append(pc["line"])
    mandatory_unknown = [g for g in unknown if g["id"] in MANDATORY]

    def out(code, label, why):
        return {"code": code, "label": label, "why": why, "gates": gates, "failed_gates": [g["id"] for g in failed],
                "quality": quality, "demand": d, "strong_demand": strong, "fired": fired, "settings": cfg,
                "market": market,
                "not_checked": (["Market trend: needs Nifty history"] if not market else [])
                + ([] if pc.get("line") else [f"Valuation against peers: {pc.get('gap') or 'the peer comparison is not available yet'}"])}

    if failed:
        return out("skip", "Skip: fails your mandatory checks", "One or more mandatory checks failed.")
    if state.get("partial") == "lender":
        return out("cannot_judge", "Cannot judge: lender",
                   "This is a lender (NBFC or bank). Its profit and quality checks are not built yet, so no signal is given. The text checks above still apply.")
    if mandatory_unknown or quality is None:
        return out("cannot_judge", "Cannot judge", "The profit check could not be read, so no signal is given. Read the prospectus.")
    if state["status"] == "upcoming":
        return out("not_open", "Not open yet", "Bidding has not started. The checklist above is available now.")
    if state["status"] == "open" and not state["last_day"]:
        return out("wait", "Wait for the last day",
                   "Demand changes a lot on the closing day. Your rules are applied once the last day's figures are in.")
    if quality >= cfg["quality_threshold"]:
        return out("long_term", "Meets your long-term rules", "Mandatory checks pass and quality is at or above your bar.")
    if strong:
        return out("listing_only", "Meets your listing-gain rules only",
                   "Mandatory checks pass and demand is strong, but quality is below your long-term bar.")
    return out("skip", "Skip: weak demand and quality below your bar", "Mandatory checks pass but neither quality nor demand meets your rules.")
