"""Allotment-odds engine (plan section 6). Pure functions, no database, no network.

Everything here is an ESTIMATE. NSE publishes shares bid, not the number of applications, so the number of
applications N is derived from an assumed average lots per application. The assumption ranges below are
placeholders until Phase 4 calibrates them against real basis-of-allotment documents; the output shows the
assumptions it used so the user can see what the range rests on.
"""
from math import floor

NII_FLOOR = 200_000            # NII applications are those worth more than Rs 2 lakh
SNII_CEIL = 1_000_000          # small NII: up to Rs 10 lakh; above that is big NII
# Average lots per application assumed, as (low, high) multiples of the smallest bid in the category
# (retail's smallest bid is 1 lot). Low average = more applicants = lower odds.
ASSUME = {"retail": (1.1, 1.6), "snii": (1.0, 2.0), "bnii": (1.0, 4.0), "shareholder": (1.1, 1.6)}


def min_nii_lots(lot, price):
    """Smallest number of lots whose value is above Rs 2 lakh. This is also what every NII lottery winner receives."""
    return int(NII_FLOOR // (lot * price)) + 1


def max_snii_lots(lot, price):
    """Largest small-NII bid: value up to Rs 10 lakh."""
    return int(SNII_CEIL // (lot * price))


def lottery_p(offered, min_lots, lot, applications):
    """Chance of a win in a lottery of min_lots-sized allotments: min(1, winners / applications)."""
    winners = floor(offered / (min_lots * lot))
    if applications <= 0:
        return 1.0
    return min(1.0, winners / applications)


def at_least_one(p, accounts):
    """Chance that at least one of `accounts` separate PANs wins."""
    return 1 - (1 - p) ** accounts


def _half_up(x):
    return int(x + 0.5)


def ratio_text(p_low, p_high):
    """The same per-application chance as plain counting: 'about 1 in 4' or '6 to 7 in every 10'. One application, however many are made
    (more accounts are simply more tries; this line never changes with them). Chances up to 50% read as 1 in N, above that as N in every 10."""
    if p_low is None or p_high is None or p_high <= 0:
        return None
    if p_low >= 0.995:
        return "Every application gets shares"
    if p_high <= 0.5:
        lo, hi = _half_up(1 / p_high), _half_up(1 / max(p_low, 1e-9))
        return f"About 1 in {lo} applications gets shares" if lo == hi else f"About 1 in {lo} to 1 in {hi} applications gets shares"
    lo, hi = _half_up(10 * p_low), _half_up(10 * p_high)
    if hi >= 10:
        return "Almost every application gets shares" if lo >= 10 else f"About {lo} to nearly 10 in every 10 applications get shares"
    return f"About {lo} in every 10 applications get shares" if lo == hi else f"About {lo} to {hi} in every 10 applications get shares"


def _result(category, offered, bid, lot, price, bid_lots, min_lots, assume_mult):
    """One category. bid_lots = the smallest bid in it (what we price the odds for); min_lots = what a lottery
    winner receives."""
    x = bid / offered if offered and bid is not None else None
    base = {"category": category, "offered": offered, "bid": bid, "subscription_x": x, "lots_applied": bid_lots,
            "amount_blocked": round(bid_lots * lot * price), "min_lots": min_lots, "estimated": True}
    if x is None:
        return {**base, "kind": "unknown", "p_low": None, "p_high": None, "note": "No bidding data yet."}
    if x <= 1:
        return {**base, "kind": "full", "p_low": 1.0, "p_high": 1.0, "lots_expected": bid_lots,
                "note": "Not oversubscribed: every valid application is allotted in full."}
    avg_lo, avg_hi = (m * bid_lots for m in assume_mult)
    apps_most, apps_fewest = bid / (avg_lo * lot), bid / (avg_hi * lot)     # fewer lots per application = more applicants
    out = {**base, "assumed_avg_lots": [avg_lo, avg_hi], "applications_est": [round(apps_fewest), round(apps_most)]}
    if bid_lots / x >= min_lots:
        # proportionate share already meets the minimum: no lottery, everyone gets about 1/x of what they bid
        return {**out, "kind": "proportional", "p_low": 1.0, "p_high": 1.0, "lots_expected": round(bid_lots / x, 1),
                "note": f"Allotment is proportionate: about {round(100 / x)}% of the lots you apply for."}
    note = "Lottery: each winner gets the minimum allotment."
    if category != "retail":
        note += " Bigger bidders may take part of the shares, so your real odds can be a bit lower."
    return {**out, "kind": "lottery", "p_low": lottery_p(offered, min_lots, lot, apps_most),
            "p_high": lottery_p(offered, min_lots, lot, apps_fewest), "lots_expected": min_lots, "note": note,
            "winners": floor(offered / (min_lots * lot))}


def _employee(offered, bid, lot, price):
    """Employee quota: allotted in proportion to each bid, with a draw for anyone whose share comes to less than a lot.
    A 1-lot bid therefore has about a 1-in-x chance, where x is how many times the quota is subscribed. No assumption
    about application sizes is needed."""
    x = bid / offered if offered and bid is not None else None
    base = {"category": "employee", "offered": offered, "bid": bid, "subscription_x": x, "lots_applied": 1,
            "amount_blocked": round(lot * price), "min_lots": 1, "estimated": True}
    discount = " Employees often get a discount per share, announced with the price band; the amount shown is at full price."
    if x is None:
        return {**base, "kind": "unknown", "p_low": None, "p_high": None, "note": "No bidding data yet."}
    if x <= 1:
        return {**base, "kind": "full", "p_low": 1.0, "p_high": 1.0, "lots_expected": 1,
                "note": "Not oversubscribed: every valid application is allotted in full." + discount}
    return {**base, "kind": "proportional", "p_low": 1 / x, "p_high": 1 / x, "lots_expected": 1,
            "note": (f"Allotted in proportion to what each employee bid. A 1-lot bid gets its lot in a draw with about a 1 in "
                     f"{x:.1f} chance; a bigger bid gets about {round(100 / x)}% of its lots." + discount)}


def compute_odds(sub, lot, price, accounts=1):
    """sub: {'retail': (offered, bid), 'snii': ..., 'bnii': ..., 'shareholder': ..., 'employee': ...} in shares.
    Returns one entry per category present, each with odds for 1 account and for `accounts` accounts, and the money
    blocked per try. Shareholder and employee quotas exist only when the prospectus reserves them."""
    m = min_nii_lots(lot, price)
    # category -> (smallest bid in lots, lots a lottery winner receives). A big-NII winner still receives only m lots.
    specs = {"retail": (1, 1), "snii": (m, m), "bnii": (max_snii_lots(lot, price) + 1, m), "shareholder": (1, 1)}
    out = []
    for cat in ("retail", "snii", "bnii", "shareholder", "employee"):
        if sub.get(cat) is None:
            continue
        offered, bid = sub[cat]
        if cat == "employee":
            r = _employee(offered, bid, lot, price)
        else:
            r = _result(cat, offered, bid, lot, price, *specs[cat], ASSUME[cat])
        if cat == "shareholder" and r["p_low"] is not None:
            r["note"] += " This is a separate draw from Retail: an eligible account can apply in both."
        if r["p_low"] is not None:
            r["one_in"] = ratio_text(r["p_low"], r["p_high"])
            r["p_accounts_low"] = at_least_one(r["p_low"], accounts)
            r["p_accounts_high"] = at_least_one(r["p_high"], accounts)
            r["accounts"] = accounts
        out.append(r)
    retail = next((r for r in out if r["category"] == "retail" and r["p_low"] is not None), None)
    for r in out:
        if r["category"] == "shareholder" and r["p_low"] is not None and retail:
            # the same accounts applying in both Retail and Shareholder: two separate draws each
            r["with_retail_low"] = 1 - ((1 - r["p_low"]) * (1 - retail["p_low"])) ** accounts
            r["with_retail_high"] = 1 - ((1 - r["p_high"]) * (1 - retail["p_high"])) ** accounts
    return out
