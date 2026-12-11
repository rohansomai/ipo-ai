"""One flag format for every section (docs/dashboard-review.md section 4.1), and the one place every cut-off is written down.

A section hands in a list of items; each item has a status. A section's status is the worst of its items (never an average) with the counts,
and its coverage says how much of what was expected could be read. "Not readable" is its own status: it is never Good and never a flag, it
only lowers coverage, and so confidence.

Every threshold here is our own rule of thumb, not an industry standard. The page, the verdict and the tests all read these numbers, and
data/settings.json may override any of them under the key "thresholds".
"""
import json
from pathlib import Path

GOOD, WATCH, CONCERN, CRITICAL, UNREAD = "Good", "Watch", "Concern", "Critical", "Not readable"
NA = "Not applicable"            # the question does not exist for this company (a lender has no suppliers); shown, never counted as read or unread
ORDER = {GOOD: 0, WATCH: 1, CONCERN: 2, CRITICAL: 3}
SECTIONS = ["Financials", "Valuation", "Peers", "Risks", "Governance", "Demand", "Technicals", "News"]

# cut-offs: where they follow the IPO Guru skill's published checks, the key says so
THRESHOLDS = {
    "ebitda_drop_pp": 2.0,            # EBITDA margin down this many points in the latest year (skill check 3: 2; we used 3 before)
    "pat_margin_min": 3.0,            # % : below = Concern (skill check 4)
    "ronw_min": 10.0,                 # % : below = Concern (skill check 4)
    "debt_to_networth_watch": 1.0,    # borrowings / net worth (times): above = Watch
    "debt_to_networth_concern": 1.5,  # above = Concern (skill check 5)
    "qib_close_min_x": 5.0,           # QIB subscription at the close, times: below = Concern (skill check 6)
    "retail_close_min_x": 2.0,        # retail subscription at the close, times: below = Concern (skill check 6)
    "ofs_share_watch": 70.0,          # % of the issue that is an offer for sale: above = Watch (skill check 7)
    "waca_floor_ratio": 0.5,          # pre-IPO buys below this share of the cap price = Watch (skill check 7)
    "peer_pe_premium_watch": 10.0,    # % above the peer P/E: Watch
    "peer_pe_premium_concern": 25.0,  # % above the peer P/E: Concern (skill check 1)
    "pe_no_peers_concern": 50.0,      # P/E above this with no peers to compare = Concern (skill check 1)
    "contingent_watch": 10.0,         # contingent liabilities, % of net worth
    "contingent_concern": 25.0,       # skill check 15
    "customer_top_watch": 25.0,       # % of sales from the top customers (skill check 10)
    "customer_top_concern": 60.0,
    "supplier_top1_watch": 25.0,      # % of purchases from the largest supplier (skill check 11, our cut-offs)
    "supplier_top1_concern": 40.0,
    "supplier_top5_watch": 50.0,      # top 2 to 5 suppliers
    "supplier_top5_concern": 75.0,
    "supplier_top10_watch": 60.0,     # top 10 and above; raw-material buying is naturally more concentrated than selling
    "supplier_top10_concern": 85.0,
    "litigation_watch": 10.0,         # largest amount against one party, % of net worth
    "litigation_concern": 25.0,
    "board_indep_concern": 33.3,      # independent directors as % of the board: below one third is below the listing-rule floor (SEBI LODR)
    "board_indep_watch": 50.0,        # below half: enough only if the chairman is a non-executive not linked to the promoters, which the page says
    "esop_watch": 5.0,                # % of shares under unexercised employee options
    "price_concern_pct": -20.0,       # listed issues: price this % below the issue price = Concern (below 0 = Watch)
    "lender_growth_watch": 10.0,      # lenders: revenue growth a year below this = Watch, below 0 = Concern
    "lender_roe_watch": 10.0,         # lenders: return on net worth below this = Watch
    "lender_roe_concern": 6.0,
    "lender_gnpa_watch": 3.0,         # lenders: gross NPA % above this = Watch
    "lender_gnpa_concern": 5.0,
    "lender_nnpa_watch": 1.5,         # net NPA %
    "lender_nnpa_concern": 3.0,
    "lender_crar_watch": 20.0,        # capital adequacy % below this = Watch (the NBFC floor is 15)
    "lender_crar_concern": 15.0,
    "lender_lev_watch": 5.0,          # borrowings / net worth, times
    "lender_lev_concern": 7.0,
    "min_coverage": 70.0,             # % of expected items readable: below this a view is "Cannot judge"
    "watch_for_wait": 4,              # long-term view: this many Watch items (with no Concern) = Wait
}
SETTINGS_FILE = Path(__file__).resolve().parents[2] / "data" / "settings.json"


def thresholds():
    out = dict(THRESHOLDS)
    try:
        over = json.loads(SETTINGS_FILE.read_text(encoding="utf-8")).get("thresholds") or {}
        out.update({k: float(v) for k, v in over.items() if k in THRESHOLDS})
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return out


def item(name, value=None, rule=None, status=UNREAD, source=None, note=None):
    """One checked fact. `rule` is the cut-off in words, printed beside the result; `source` says where it is from (a page, a feed, the app)."""
    return {"name": name, "value": value, "rule": rule, "status": status, "source": source, "note": note}


def from_colour(colour):
    return {"Green": GOOD, "Amber": WATCH, "Red": CONCERN}.get(colour, UNREAD)


def summarize(items):
    """{'status', 'counts', 'coverage'}: status is the worst readable item; None when nothing could be read. coverage is the percent readable."""
    items = [i for i in items if i["status"] != NA]
    counts = {s: 0 for s in (GOOD, WATCH, CONCERN, CRITICAL, UNREAD)}
    for i in items:
        counts[i["status"] if i["status"] in counts else UNREAD] += 1
    readable = [i for i in items if i["status"] in ORDER]
    status = max((i["status"] for i in readable), key=lambda s: ORDER[s]) if readable else None
    return {"status": status, "counts": counts, "readable": len(readable), "expected": len(items),
            "coverage": round(100 * len(readable) / len(items)) if items else 0}


def line(counts):
    """'2 Concern, 6 Watch, 31 Good, 2 not readable' for the section chips."""
    parts = [f"{counts[s]} {s if s != UNREAD else 'not readable'}" for s in (CRITICAL, CONCERN, WATCH, GOOD, UNREAD) if counts.get(s)]
    return ", ".join(parts) or "nothing checked"
