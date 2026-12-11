"""Plan my money (plan section 17): a budget and the user's own demat accounts -> which applications to make.

Pure functions, no database, no AI. Nothing here is stored: the caller passes the budget and the accounts in and gets a
plan out. Every line says what it rests on, and the plan can be "skip this week".
"""
from math import prod

LAKH = 100_000
STYLES = ("safer", "balanced", "hunter")
COMING_SOON_DAYS = 7
DEFAULT_RESERVE_PCT = 25          # kept back for IPOs opening within a week
DEFAULT_CAP_PCT = 40              # most of the budget one IPO may take
SQUARE = {"retail": "Retail", "snii": "Small NII", "bnii": "Big NII", "shareholder": "Shareholder quota", "employee": "Employee quota"}


def _mid(lo, hi):
    return (lo + hi) / 2


def _chance_words(p):
    if p >= 0.995:
        return "almost certain"
    if p < 0.005:
        return "under 1 in 100"
    return f"about 1 in {round(1 / p)}"


def eligibility(ipo, style, cfg):
    """(ok, reason_if_not). Styles decide how much quality is needed; mandatory checks always apply."""
    sig = ipo["signal"]
    if sig["failed_gates"]:
        g = next(g for g in sig["gates"] if g["result"] == "fail")
        return False, "Fails your mandatory checks: " + g["meaning"]
    if sig["code"] == "cannot_judge" or sig["quality"] is None:
        return False, sig["why"]
    q = sig["quality"]
    bar = {"safer": cfg["quality_threshold"], "balanced": cfg["quality_floor"], "hunter": 0}[style]
    if q < bar:
        return False, (f"Checklist quality is {q}%, below the {bar}% the {style.title()} style needs.")
    return True, None


def options_for(ipo, acct, funds_left):
    """Every application this account could make in this IPO: (default options, alternatives)."""
    cats = {c["category"]: c for c in ipo["categories"]}
    lot_amt = ipo["lot_amount"]
    sym = ipo["symbol"]
    default, alt = [], []

    def opt(cat, lots, amount, c, note="", extra=None):
        lo, hi = c["p_low"], c["p_high"]
        p = _mid(lo, hi)
        o = {"symbol": sym, "account": acct["name"], "category": cat, "lots": lots, "amount": round(amount),
             "p_low": lo, "p_high": hi, "p_mid": p, "per_lakh": p / (amount / LAKH) if amount else 0, "note": note,
             "lots_if_win": c.get("min_lots", lots) if cat in ("snii", "bnii") else lots,
             "provisional": bool(c.get("provisional")), "subscription_x": c.get("subscription_x")}
        o.update(extra or {})
        return o

    r = cats.get("retail")
    if r and r.get("p_low") is not None:
        lots, note = 1, ""
        if r["kind"] == "full" and not r.get("provisional"):
            lots = max(1, min(int(LAKH * 2 // lot_amt), int(funds_left // lot_amt)))
            note = "Retail was not oversubscribed at the close, so extra lots are allotted too." if lots > 1 else ""
        elif r["kind"] == "full":
            note = "Not oversubscribed so far; this can change by the close, so one lot only."
        default.append(opt("retail", lots, lots * lot_amt, r, note))
    if "shareholder" in cats and sym in acct.get("shareholder_of", []) and cats["shareholder"]["p_low"] is not None:
        default.append(opt("shareholder", 1, lot_amt, cats["shareholder"], "A separate draw from Retail: this account can apply in both."))
    if "employee" in cats and sym in acct.get("employee_of", []) and cats["employee"]["p_low"] is not None:
        default.append(opt("employee", 1, lot_amt, cats["employee"], "Employee quota; any discount is announced with the price band."))
    for key, note in (("snii", "Smallest bid above ₹2 lakh. A win pays only the minimum NII allotment."),
                      ("bnii", "Net banking only, and over ₹10 lakh is blocked. A win pays only the minimum NII allotment, so the chance per rupee blocked is low.")):
        c = cats.get(key)
        if c and c.get("p_low") is not None and c["amount_blocked"] <= funds_left:
            alt.append(opt(key, c["lots_applied"], c["amount_blocked"], c, note))
    return default, alt


def build_plan(budget, accounts, style, ipos, cfg, reserve_pct=DEFAULT_RESERVE_PCT, cap_pct=DEFAULT_CAP_PCT):
    """ipos: dicts with symbol, name, status ('open'|'upcoming'), days_to_open, signal, lot_amount, categories, timetable.
    accounts: [{name, funds, shareholder_of: [symbols], employee_of: [symbols]}]."""
    style = style if style in STYLES else "safer"
    open_ipos = [i for i in ipos if i["status"] == "open"]
    soon = [i for i in ipos if i["status"] == "upcoming" and i.get("days_to_open") is not None and 0 <= i["days_to_open"] <= COMING_SOON_DAYS]
    lines, skipped, alternatives = [], [], []
    plan = {"style": style, "budget": budget, "lines": lines, "skipped": skipped, "alternatives": alternatives,
            "coming_soon": [{"symbol": i["symbol"], "name": i["name"], "days_to_open": i["days_to_open"],
                             "quality": i["signal"]["quality"]} for i in soon]}
    funds = {a["name"]: float(a.get("funds") or 0) for a in accounts}
    cheapest = min((i["lot_amount"] for i in open_ipos if i.get("lot_amount")), default=None)
    if not accounts:
        plan.update(verdict="skip", message="Add at least one demat account to plan.")
        return plan
    if cheapest is None or budget < cheapest or max(funds.values(), default=0) < cheapest:
        plan.update(verdict="skip", message="Skip this week: " + (
            "no IPO is open for bidding right now." if cheapest is None else
            f"your budget or free funds are below the cost of one lot (₹{cheapest:,.0f})."))
        return plan

    reserve = budget * reserve_pct / 100 if soon else 0
    spendable = budget - reserve
    cap = budget * cap_pct / 100
    plan.update(reserve=round(reserve), spendable=round(spendable), cap_per_ipo=round(cap))

    ok = []
    for i in open_ipos:
        good, why = eligibility(i, style, cfg)
        (ok if good else skipped).append(i if good else {"symbol": i["symbol"], "name": i["name"], "reason": why})
    # priority: Safer and Balanced put quality first; Hunter puts strong demand and chance first
    if style == "hunter":
        ok.sort(key=lambda i: (not i["signal"]["strong_demand"], -(i["signal"]["demand"]["retail_x"] or 0)))
    else:
        ok.sort(key=lambda i: -(i["signal"]["quality"] or 0))

    used_total = 0.0
    for i in ok:
        used_ipo = 0.0
        cap_i = max(cap, i["lot_amount"])          # a cap may never rule out even one lot
        picked = []
        for a in accounts:
            default, alt = options_for(i, a, funds[a["name"]])
            alternatives.extend(alt)
            for o in sorted(default, key=lambda o: -o["per_lakh"]):
                if o["amount"] > funds[a["name"]] or used_total + o["amount"] > spendable or used_ipo + o["amount"] > cap_i:
                    if o["lots"] > 1 and o["category"] == "retail":          # extra lots do not fit: fall back to one lot
                        one = dict(o, lots=1, amount=round(i["lot_amount"]), note="")
                        one["per_lakh"] = one["p_mid"] / (one["amount"] / LAKH)
                        if one["amount"] <= funds[a["name"]] and used_total + one["amount"] <= spendable and used_ipo + one["amount"] <= cap_i:
                            o = one
                        else:
                            continue
                    else:
                        continue
                funds[a["name"]] -= o["amount"]
                used_total += o["amount"]
                used_ipo += o["amount"]
                x = o["subscription_x"]
                o["why"] = (f"{SQUARE[o['category']]} subscribed {x:.1f}x: {_chance_words(o['p_mid'])} per account "
                            f"({o['p_low'] * 100:.0f}-{o['p_high'] * 100:.0f}%). " if x else "") + \
                           f"Quality {i['signal']['quality']}%." + (" " + o["note"] if o["note"] else "")
                o["name"] = i["name"]
                picked.append(o)
        if picked:
            lines.extend(picked)
        else:
            skipped.append({"symbol": i["symbol"], "name": i["name"],
                            "reason": "It passes your rules, but the budget, the per-IPO cap or the accounts' free funds left no room."})
    # alternatives only for IPOs in the plan's eligible set, and never ones already taken as default lines
    taken = {(o["symbol"], o["account"], o["category"]) for o in lines}
    alternatives[:] = [o for o in alternatives if (o["symbol"], o["account"], o["category"]) not in taken]
    for o in alternatives:
        o["name"] = next(i["name"] for i in ok if i["symbol"] == o["symbol"])

    if not lines:
        plan.update(verdict="skip", message="Skip this week: no IPO passes your rules with room in the budget.")
        return plan
    notes = []
    if any(i["signal"]["code"] == "wait" for i in ok if any(o["symbol"] == i["symbol"] for o in lines)):
        notes.append("Some of these IPOs are still taking bids. Demand changes a lot on the closing day, so re-check this plan on the last day.")
    if any(_unsure(o) for o in lines):
        notes.append("Lines that look undersubscribed so far are left out of the overall chance: that can change by the close.")
    plan.update(verdict="plan", summary=summarise(lines, budget), timeline=timeline(lines, ok), notes=notes)
    return plan


def _unsure(o):
    """A Retail line that looks undersubscribed only because bidding is still open: its 100% can fall by the close."""
    return o["provisional"] and o["p_low"] >= 0.995


def summarise(lines, budget):
    sure = [o for o in lines if not _unsure(o)]
    lo = (1 - prod(1 - o["p_low"] for o in sure)) if sure else None
    hi = (1 - prod(1 - o["p_high"] for o in sure)) if sure else None
    mid = (1 - prod(1 - o["p_mid"] for o in sure)) if sure else None
    blocked = sum(o["amount"] for o in lines)
    return {"blocked": blocked, "budget": budget, "blocked_pct": round(100 * blocked / budget) if budget else None,
            "chance_any_low": lo, "chance_any_high": hi, "chance_any_mid": mid,
            "wins_worst": sum(o["p_low"] for o in lines), "wins_typical": sum(o["p_mid"] for o in lines),
            "wins_best": sum(o["p_high"] for o in lines),
            "expected_lots": round(sum(o["p_mid"] * o["lots_if_win"] for o in lines), 2),
            "pay_if_all_win": sum(o["lots_if_win"] * (o["amount"] / o["lots"]) for o in lines),
            "unsure_lines": len(lines) - len(sure), "lines": len(lines), "accounts": len({o["account"] for o in lines}), "ipos": len({o["symbol"] for o in lines})}


def timeline(lines, ipos):
    by = {i["symbol"]: i for i in ipos}
    out = []
    for sym in dict.fromkeys(o["symbol"] for o in lines):
        t = by[sym].get("timetable") or {}
        out.append({"symbol": sym, "name": by[sym]["name"], "blocked": sum(o["amount"] for o in lines if o["symbol"] == sym),
                    "apply_by": by[sym].get("close_date"), "allotment": t.get("allotment"), "refund": t.get("refund"),
                    "listing": t.get("listing"), "estimate": True})
    return sorted(out, key=lambda r: r["apply_by"] or "")


HOW_TO_APPLY = [
    "Open your broker's app (any SEBI-registered broker with UPI IPO bidding) and go to IPO.",
    "Pick the IPO and the category named on the line (Retail, Shareholder, Employee).",
    "Enter the number of lots shown and choose Cut-off price, so your bid is valid at whatever the final price is.",
    "Enter the UPI ID linked to the bank account with the free funds, and approve the mandate request in your UPI app before the cut-off (5 pm on the closing day).",
    "Your money is blocked, not spent. If you win, the cost of the lots is taken; otherwise the block is released after allotment.",
    "Each person applies only from their own demat account, with their own bank account and money.",
]
DISCLAIMER = ("Suggested from your rules and the analysis. It is not a recommendation to invest, and a listing gain is never "
              "guaranteed. Spare money only: a stock can list below its issue price.")
