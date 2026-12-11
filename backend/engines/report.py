"""Section report cards and the rule-based verdict (docs/dashboard-review.md sections 4.2 and 4.3).

Pure functions. Each section builder turns what the readers already produce into items in the one flag format (engines/flags.py); `build`
rolls them up; `verdict` applies a fixed table to the section statuses. Nothing here reads a prospectus or the network.

Not investment advice: the verdict says what the app's own rules conclude, with the flags behind it and what would change it. In India,
telling the public to apply or avoid generally needs SEBI registration, so the page shows the verdict in personal mode only (see main.py).
"""
import re

from engines import flags as F
from engines.flags import CONCERN, CRITICAL, GOOD, NA, UNREAD, WATCH, item

LONG_SECTIONS = ["Financials", "Valuation", "Peers", "Risks", "Governance", "News"]
LISTING_SECTIONS = ["Demand", "Technicals"]

# checklist item id -> section. debt_equity and roe are judged by our own cut-offs below (the skill's checks 4 and 5), not twice.
CHECK_SECTION = {
    "profitability": "Financials", "revenue_growth": "Financials", "ebitda_trend": "Financials", "margin_gap": "Financials",
    "other_income": "Financials", "net_debt_ebitda": "Financials", "interest_cover": "Financials", "roe": "Financials", "roce": "Financials",
    "dso": "Financials", "receivables_share": "Financials", "cfo_pat": "Financials", "free_cash_flow": "Financials", "cash_tax": "Financials",
    "litigation": "Governance", "sebi_actions": "Governance", "wilful_defaulter": "Governance", "auditor_remarks": "Governance",
    "promoter_holding": "Governance", "use_of_proceeds": "Governance",
}
# a Red on these is Critical: it caps the long-term view at Avoid whatever else is true
CRITICAL_IF_RED = {"litigation", "sebi_actions", "wilful_defaulter", "auditor_remarks", "use_of_proceeds"}
SKIP_CHECKS = {"debt_equity"}          # replaced by the borrowings-to-net-worth check
NOT_BUILT = [("Risks", "Industry outlook", "The industry section is not read yet, so no outlook flag is given.")]


def _first_pct(text):
    m = re.search(r"(\d+(?:\.\d+)?)\s*%", text or "")
    return float(m.group(1)) if m else None


def _page(e):
    return f"page {e[0]['page']}" if e else None


def _tiered(value, watch, concern):
    return CONCERN if value >= concern else WATCH if value >= watch else GOOD


# ---------------------------------------------------------------- sections

def financials(analysis, fin, T):
    out = []
    if (fin or {}).get("lender"):
        # a lender is judged on profit, growth, return, bad loans, capital and leverage (engines/lender_checks.py), not on the checks built for manufacturers
        return list((fin or {}).get("lender_checks") or [item("Financial statements", None, "Needs the restated statements", UNREAD, None,
                                                               "The lender checks could not be built from this prospectus.")])
    items = ((analysis or {}).get("checklist") or {}).get("items") or []
    by = {i["id"]: i for i in items}
    for i in items:
        sec = CHECK_SECTION.get(i["id"])
        if sec != "Financials" or i["id"] in SKIP_CHECKS:
            continue
        if i.get("kind") in ("read", "info"):
            continue
        st = F.from_colour(i.get("colour"))
        out.append(item(i["title"], i.get("value_text"), f"Green: {i.get('green')} / Amber: {i.get('amber')} / Red: {i.get('red')}",
                        st, f"{i['period']} statements" if i.get("period") else None, i.get("reason") if st == UNREAD else None))
    if not (fin or {}).get("available") and not out:
        out.append(item("Financial statements", None, "Needs the restated statements", UNREAD, None,
                        (fin or {}).get("reason") or "The statements could not be read."))
        return out
    de = by.get("debt_equity")
    if de and de.get("value") is not None:
        v = de["value"]
        out.append(item("Borrowings against net worth", f"{v:.2f}x",
                        f"Watch above {T['debt_to_networth_watch']:g}x, Concern above {T['debt_to_networth_concern']:g}x",
                        CONCERN if v > T["debt_to_networth_concern"] else WATCH if v > T["debt_to_networth_watch"] else GOOD, de.get("period")))
    elif de:
        out.append(item("Borrowings against net worth", None, None, UNREAD, None, de.get("reason")))
    perf = (fin or {}).get("performance") or {}
    pm = next((r for r in perf.get("rows", []) if r["key"] == "pat_margin"), None)
    years = ((fin or {}).get("statements") or {}).get("years") or []
    if pm and years and years[-1] in pm["values"]:
        v = pm["values"][years[-1]]
        out.append(item("Net profit margin", f"{v}%", f"Concern below {T['pat_margin_min']:g}%",
                        CONCERN if v < T["pat_margin_min"] else GOOD, f"{years[-1]} statements"))
    for fl in perf.get("flags", []):
        out.append(item(fl["text"], None, "Rule of thumb, see the Financials tab", WATCH, "statements"))
    return out


def valuation(fin, analysis, T):
    v = (fin or {}).get("valuation") or {}
    out = []
    if not v.get("available"):
        out.append(item("Value at the price band", None, None, UNREAD, None, v.get("reason") or "No valuation yet."))
    else:
        pe, pv = v.get("pe"), v.get("peers") or {}
        if pe is None:
            out.append(item("P/E against the prospectus' peers", None, None, UNREAD, None, "No profit per share, so there is no P/E."))
        elif pv.get("status") == "ok" and pv.get("premium_pct") is not None:
            pr = pv["premium_pct"]
            out.append(item("P/E against the prospectus' peers", f"{pe:g}x, {pr:+d}% against their {pv.get('mid_kind') or 'average'}",
                            f"Watch above +{T['peer_pe_premium_watch']:g}%, Concern above +{T['peer_pe_premium_concern']:g}%",
                            _tiered(pr, T["peer_pe_premium_watch"], T["peer_pe_premium_concern"]), f"page {pv.get('page')}"))
        elif pv.get("status") in ("none", "unread"):
            out.append(item("P/E with no peers to compare", f"{pe:g}x", f"Concern above {T['pe_no_peers_concern']:g}x when there are no peers",
                            CONCERN if pe > T["pe_no_peers_concern"] else GOOD, None, pv.get("note")))
        w = v.get("waca") or {}
        ratios = [(r["value"] / v["price"], r) for r in w.get("rows", []) if r.get("value") and v.get("price")]
        if ratios:
            low, row = min(ratios, key=lambda x: x[0])
            out.append(item("What insiders paid recently", f"₹{row['value']:g} ({low:.0%} of the top of the band)",
                            f"Watch when under {T['waca_floor_ratio']:.0%} of the top of the band",
                            WATCH if low < T["waca_floor_ratio"] else GOOD, f"page {w.get('page')}"))
        else:
            out.append(item("What insiders paid recently", None, None, UNREAD, None, "Not read or no transactions stated."))
    split = next((i for i in ((analysis or {}).get("checklist") or {}).get("items", []) if i["id"] == "offer_split"), None)
    if split and split.get("value_text"):
        vt = split["value_text"]
        share = 100.0 if vt.startswith("All sold") else 0.0 if vt.startswith("All new") else _first_pct(vt)
        if share is not None:
            out.append(item("Share of the issue that is an offer for sale", f"{share:g}%", f"Watch above {T['ofs_share_watch']:g}%",
                            WATCH if share > T["ofs_share_watch"] else GOOD, _page(split.get("evidence"))))
    else:
        out.append(item("Share of the issue that is an offer for sale", None, None, UNREAD, None, "Not read or price band not out."))
    return out


def peers(fin, T):
    v = (fin or {}).get("valuation") or {}
    pt = v.get("peer_table") or {}
    if pt.get("status") != "ok":
        return [item("Peer table", None, None, UNREAD, None, "The prospectus' peer table could not be read or names no listed peer.")]
    out = [item("Listed peers named", f"{pt['named']}", "Watch when fewer than 3", GOOD if pt["named"] >= 3 else WATCH, f"page {pt['page']}")]
    pr = pt.get("pe_vs_median_pct")
    if pr is not None:
        out.append(item("P/E against the peer median", f"{pr:+d}%", f"Watch above +{T['peer_pe_premium_watch']:g}%, Concern above +{T['peer_pe_premium_concern']:g}%",
                        _tiered(pr, T["peer_pe_premium_watch"], T["peer_pe_premium_concern"]), f"page {pt['page']}"))
    else:
        out.append(item("P/E against the peer median", None, None, UNREAD, None, "The issue or the peers have no usable P/E."))
    rk = (pt.get("rank") or {}).get("ronw")
    if rk:
        below = rk["rank"] > (rk["of"] + 1) / 2
        out.append(item("Return on net worth against peers", f"{rk['rank']} of {rk['of']} (1 = highest)", "Watch when in the lower half",
                        WATCH if below else GOOD, f"page {pt['page']}"))
    return out


def _net_worth_cr(fin):
    stm = (fin or {}).get("statements") or {}
    year = stm.get("latest_year")
    for g in stm.get("groups", []):
        for r in g["rows"]:
            if r["key"] == "net_worth" and year in r["values"]:
                return r["values"][year]
    return None


def _supplier_status(n, pct, T):
    k = "top1" if n == 1 else "top5" if n <= 5 else "top10"
    return _tiered(pct, T[f"supplier_{k}_watch"], T[f"supplier_{k}_concern"])


def risk_extra_items(x, fin, T):
    """Related parties, suppliers, litigation amounts and approvals (analysis/risk_extra.py). A reading that is missing is Not readable."""
    x = x or {}
    out = []
    rp = x.get("related_parties") or {}
    if rp.get("status") != "read":
        out += [item("Related-party transactions", None, None, UNREAD, None, rp.get("why") or "Not read yet for this prospectus."),
                item("Loans between the company and related parties", None, None, UNREAD, None, rp.get("why") or "Not read yet for this prospectus.")]
    else:
        st = rp.get("statement")
        if st:
            out.append(item("Related-party transactions over 10%", "None over 10%" if st["none_over_10"] else "Some are over 10%",
                            "The prospectus' own statement; Concern if it says some are over 10%", GOOD if st["none_over_10"] else CONCERN, f"page {rp['page']}", st["quote"]))
        else:
            out.append(item("Related-party transactions over 10%", None, None, UNREAD, f"page {rp['page']}",
                            "The prospectus prints no statement on the 10% test, and the share-of-revenue columns are laid out too differently to compare by code. Read the page."))
        lg, lt = rp.get("loans_given"), rp.get("loans_taken")
        if lg or lt:
            which = " and ".join(w for w, v in (("given to", lg), ("taken from", lt)) if v)
            q = (lg or lt)["quote"]
            out.append(item("Loans between the company and related parties", f"Loans {which} related parties appear", "Any such line is a Watch; the page says who and how much",
                            WATCH, f"page {rp['page']}", q))
        else:
            out.append(item("Loans between the company and related parties", "No loan lines in the summary", "Any loan line is a Watch", GOOD, f"page {rp['page']}"))
    sp = x.get("suppliers") or {}
    if sp.get("status") == "read":
        groups = sorted(sp["groups"].items(), key=lambda kv: int(kv[0]))
        status = max((_supplier_status(int(n), g["pct"], T) for n, g in groups), key=lambda s_: F.ORDER[s_])
        text = ", ".join(("largest supplier" if n == "1" else f"top {n} suppliers") + f" {g['pct']:g}%" for n, g in groups)
        out.append(item("Supplier concentration", text, "Watch / Concern from 25% / 40% for the largest, 50% / 75% for the top 5, 60% / 85% for the top 10",
                        status, f"page {groups[0][1]['page']}", groups[0][1]["quote"]))
    else:
        out.append(item("Supplier concentration", None, None, UNREAD, None, sp.get("why") or "Not read yet for this prospectus."))
    lit = x.get("litigation") or {}
    if lit.get("status") == "read" and not lit.get("unread"):
        rows = [r for r in lit["rows"] if r["party"] in ("company", "subsidiaries", "promoters", "directors")]
        if rows and all(r["amount_cr"] is not None for r in rows):
            top = max(rows, key=lambda r: r["amount_cr"])
            nw = _net_worth_cr(fin)
            if nw and nw > 0:
                pct = round(top["amount_cr"] / nw * 100, 1)
                out.append(item("Money at stake in cases against one party", f"₹{top['amount_cr']:g} crore against the {top['party']} ({pct:g}% of net worth)",
                                f"Watch from {T['litigation_watch']:g}%, Concern from {T['litigation_concern']:g}% of net worth (the largest single party, so one case is not counted twice)",
                                _tiered(pct, T["litigation_watch"], T["litigation_concern"]), f"page {lit['page']}"))
            else:
                out.append(item("Money at stake in cases against one party", None, None, UNREAD, f"page {lit['page']}", "Net worth could not be read to compare against."))
        else:
            out.append(item("Money at stake in cases against one party", None, None, UNREAD, f"page {lit['page']}", "The amount column has no stated unit or a non-numeric cell."))
    else:
        out.append(item("Money at stake in cases against one party", None, None, UNREAD, None,
                        lit.get("why") or "Some rows of the litigation table could not be lined up with its columns, so no total is given."))
    ap = x.get("approvals") or {}
    if ap.get("status") == "read" and ap.get("pending"):
        out.append(item("Approvals pending or expired", f"{len(ap['pending'])} statement(s)", "Any pending or expired approval stated is a Watch", WATCH, f"page {ap['page']}", ap["pending"][0]["quote"]))
    elif ap.get("status") == "read" and ap.get("none_stated"):
        out.append(item("Approvals pending or expired", "The prospectus says there are none", None, GOOD, f"page {ap['page']}", ap["none_stated"]["quote"]))
    else:
        listed = [k for k, v in (ap.get("categories") or {}).items() if v.get("state") == "listed"]
        why = (ap.get("why") or (f"The prospectus lists approvals under \"{listed[0]}\" (page {ap.get('page')}); the number and size are not read here. Read the list."
                                 if listed else "The section was read but states neither pending approvals nor that there are none in a form code can tell. Read it."))
        out.append(item("Approvals pending or expired", None, None, UNREAD, None, why))
    return out


def risks(analysis, fin, risk, T):
    out = []
    items = ((analysis or {}).get("checklist") or {}).get("items") or []
    cc = next((i for i in items if i["id"] == "customer_concentration"), None)
    if cc:
        pct = _first_pct(cc.get("value_text"))
        if pct is not None:
            out.append(item("Customer concentration", cc["value_text"], f"Watch from {T['customer_top_watch']:g}%, Concern from {T['customer_top_concern']:g}%",
                            _tiered(pct, T["customer_top_watch"], T["customer_top_concern"]), _page(cc.get("evidence"))))
        else:
            out.append(item("Customer concentration", cc.get("value_text"), None, F.from_colour(cc.get("colour")), _page(cc.get("evidence")), cc.get("reason")))
    val = (fin or {}).get("valuation") or {}
    cl = val.get("contingent") or {}
    if cl.get("status") == "none":
        out.append(item("Contingent liabilities", "None stated", None, GOOD, f"page {cl.get('page')}"))
    elif cl.get("status") == "ok" and cl.get("pct_net_worth") is not None:
        out.append(item("Contingent liabilities", f"₹{cl['total_cr']:g} crore, {cl['pct_net_worth']:g}% of net worth",
                        f"Watch from {T['contingent_watch']:g}%, Concern from {T['contingent_concern']:g}% of net worth",
                        _tiered(cl["pct_net_worth"], T["contingent_watch"], T["contingent_concern"]), f"page {cl.get('page')}"))
    else:
        out.append(item("Contingent liabilities", None, None, UNREAD, None, "Not read, or net worth missing."))
    pl = val.get("pledge") or {}
    st = pl.get("status")
    out.append(item("Promoter shares pledged", "None" if st == "none" else "Pledged" if st == "present" else None, "Any pledge is a Concern",
                    GOOD if st == "none" else CONCERN if st == "present" else UNREAD, f"page {pl.get('page')}" if pl.get("page") else None,
                    "The prospectus says there is a pledge but with conditions; read the page." if st == "qualified" else None))
    es = val.get("esop") or {}
    if es.get("status") == "ok" and es.get("pct_of_shares") is not None:
        out.append(item("Unexercised employee options", f"{es['pct_of_shares']:g}% of shares", f"Watch above {T['esop_watch']:g}%",
                        WATCH if es["pct_of_shares"] > T["esop_watch"] else GOOD, f"page {es.get('page')}"))
    elif es.get("status") == "none":
        out.append(item("Unexercised employee options", "None", None, GOOD, f"page {es.get('page')}"))
    if not (risk or {}).get("available"):
        out.append(item("Risk factors section", None, None, UNREAD, None, (risk or {}).get("reason") or "Not read yet."))
    out += risk_extra_items((risk or {}).get("extra"), fin, T)
    for sec, name, why in NOT_BUILT:
        if sec == "Risks":
            out.append(item(name, None, None, UNREAD, None, why))
    return out


def governance(analysis, T, risk=None):
    out = []
    for i in ((analysis or {}).get("checklist") or {}).get("items") or []:
        if CHECK_SECTION.get(i["id"]) != "Governance" or i.get("kind") in ("read", "info"):
            continue
        st = F.from_colour(i.get("colour"))
        if st == CONCERN and i["id"] in CRITICAL_IF_RED:
            st = CRITICAL
        out.append(item(i["title"], i.get("value_text"), f"Red: {i.get('red')}" if i.get("red") else None, st, _page(i.get("evidence")),
                        i.get("reason") if st == UNREAD or st == CRITICAL else None))
    out.append(board_item(((risk or {}).get("extra") or {}).get("board"), T))
    return [x for x in out if x] or [item("Governance checks", None, None, UNREAD, None, "The prospectus text checks have not run yet.")]


def board_item(b, T):
    """Independent directors as a share of the board. Below one third is Concern; below one half is Watch (that is enough only when the
    chairman is not an executive or linked to the promoters, which the page says). Unreadable sentences stay Not readable."""
    name = "Independent directors on the board"
    if not b or b.get("status") != "read":
        return item(name, None, None, UNREAD, f"page {b['page']}" if b and b.get("page") else None, (b or {}).get("why") or "Not read yet for this prospectus.")
    pct = round(b["independent"] / b["total"] * 100, 1)
    st = CONCERN if pct < T["board_indep_concern"] - 1e-9 else WATCH if pct < T["board_indep_watch"] - 1e-9 else GOOD
    return item(name, f"{b['independent']} of {b['total']} ({pct:g}%)", f"Concern below {T['board_indep_concern']:g}%, Watch below {T['board_indep_watch']:g}%", st, f"page {b['page']}", b["quote"])


def demand(tech, state, T):
    rows = {d["key"]: d for d in (tech or {}).get("demand", [])}
    closed = state.get("status") in ("closed", "listed") or state.get("last_day")
    names = [("qib", "Institutional (QIB) subscription at the close", T["qib_close_min_x"]),
             ("retail", "Retail subscription at the close", T["retail_close_min_x"])]
    out = []
    for key, name, floor in names:
        d = rows.get(key) or {}
        x = d.get("x")
        if state.get("status") == "upcoming" or x is None:
            out.append(item(name, None, f"Concern below {floor:g}x", UNREAD, None, "Bidding has not started." if state.get("status") == "upcoming" else "No bidding figures."))
        elif not closed:
            out.append(item(name, f"{x:.2f}x so far", f"Concern below {floor:g}x", UNREAD, None, "Judged on the final figures, after the last day."))
        else:
            out.append(item(name, f"{x:.2f}x", f"Concern below {floor:g}x", CONCERN if x < floor else GOOD, "NSE bids"))
    r = rows.get("retail") or {}
    if closed and r.get("x") is not None and r.get("better_than") is not None:
        bt = r["better_than"]
        out.append(item("Retail demand against past issues", f"higher than {round(bt * 100)}% of {r['n']} issues", "Watch when below 25%",
                        WATCH if bt < 0.25 else GOOD, "NSE history"))
    return out


def technicals(tech, price, state, T):
    out = []
    m = (tech or {}).get("market")
    if m:
        out.append(item("Nifty trend", f"{m['label']} (5 days {m['change_5d_pct']:+.1f}%, 20 days {m['change_20d_pct']:+.1f}%)", "Watch when falling",
                        WATCH if m["label"] == "falling" else GOOD, f"Nifty to {m['as_of']}"))
        if m.get("recent_n"):
            out.append(item("Recent listings", f"opened {m['recent_listing_pct']:+.1f}% on average (last {m['recent_n']})", "Watch when below the issue price",
                            WATCH if m["recent_listing_pct"] < 0 else GOOD, "NSE and Yahoo"))
    else:
        out.append(item("Nifty trend", None, None, UNREAD, None, "Not enough index history."))
    if state.get("status") == "listed":
        p = (price or {}).get("summary") if (price or {}).get("available") else None
        if p and p.get("vs_issue_pct") is not None:
            v = p["vs_issue_pct"]
            out.append(item("Price against the issue price", f"{v:+.1f}%", f"Watch below 0%, Concern below {T['price_concern_pct']:g}%",
                            CONCERN if v < T["price_concern_pct"] else WATCH if v < 0 else GOOD, "Yahoo Finance, delayed"))
        else:
            out.append(item("Price against the issue price", None, None, UNREAD, None, (price or {}).get("reason") or "No price history."))
        if p and p.get("sma50") is not None:
            out.append(item("Price against the 50-day average", f"{p['vs_sma50_pct']:+.1f}%", "Watch when below it",
                            WATCH if p["vs_sma50_pct"] < 0 else GOOD, "Yahoo Finance, delayed"))
    return out


def news_items(news):
    if not news or not news.get("available"):
        return [item("Headlines in the last 12 months", None, None, UNREAD, None, (news or {}).get("reason") or "No headlines collected yet.")]
    out = []
    for f in news.get("flags", []):
        out.append(item(f"Headline matches '{f['term']}'", f["title"], "A clear term in a headline", CONCERN if f.get("severity") == "concern" else WATCH,
                        f"{f['source']} {f['date']}", f.get("url")))
    if not out:
        out.append(item("Headlines in the last 12 months", f"{news['count']} read, none with a clear warning term", "Clear terms only, no sentiment score", GOOD,
                        f"feed read {news.get('fetched_at', '')[:10]}"))
    return out


# ---------------------------------------------------------------- roll-up

def not_applicable(raw, fin, analysis):
    """Turns questions that do not exist for this company into 'Not applicable', so they neither count as unread nor hide a real gap: a lender
    has no customers or suppliers to depend on, and a company with no named promoter has no promoter holding or pledge to check. Only items
    that could not be read are changed; a figure that was read stays as it is."""
    lender = bool((fin or {}).get("lender"))
    items = ((analysis or {}).get("checklist") or {}).get("items") or []
    ph = next((i for i in items if i["id"] == "promoter_holding"), None)
    no_promoter = bool(ph and "no named promoter" in (ph.get("reason") or "").lower())
    why = {}
    if lender:
        why.update({"Customer concentration": "A lender's customers are many small borrowers, so there is no customer to depend on.",
                    "Supplier concentration": "A lender's raw material is money, not goods from suppliers."})
    if no_promoter:
        why.update({"Promoter shares pledged": "The company has no named promoter, so no promoter shares can be pledged.",
                    "How much will the promoters still own?": "The company has no named promoter; it is run by professional managers."})
    for its in raw.values():
        for i in its:
            if i["name"] in why and i["status"] == UNREAD:
                i.update(status=NA, value=None, note=why[i["name"]])
    return raw


def build(analysis, fin, risk, tech, price, news, state, T=None):
    T = T or F.thresholds()
    raw = {"Financials": financials(analysis, fin, T), "Valuation": valuation(fin, analysis, T), "Peers": peers(fin, T),
           "Risks": risks(analysis, fin, risk, T), "Governance": governance(analysis, T, risk), "Demand": demand(tech, state, T),
           "Technicals": technicals(tech, price, state, T), "News": news_items(news)}
    not_applicable(raw, fin, analysis)
    sections = []
    for name in F.SECTIONS:
        its = raw[name]
        s = F.summarize(its)
        sections.append({"name": name, "view": "long" if name in LONG_SECTIONS else "listing", **s, "line": F.line(s["counts"]), "items": its})
    return sections


def lists(sections, limit=5):
    """What looks right / needs a look / looks wrong, each entry carrying its section and where it came from."""
    right, look, wrong = [], [], []
    for s in sections:
        for i in s["items"]:
            e = {"section": s["name"], **i}
            (right if i["status"] == GOOD else look if i["status"] == WATCH else wrong if i["status"] in (CONCERN, CRITICAL) else [] ).append(e)
    wrong.sort(key=lambda e: 0 if e["status"] == CRITICAL else 1)
    return {"right": right[:limit], "right_total": len(right), "look": look, "wrong": wrong}


# ---------------------------------------------------------------- verdict

HEADLINE_RANK = {"Apply (long term)": 3, "Apply (listing only)": 2, "Wait": 1, "Avoid": 0}


def _long_view(sections, T):
    sel = [s for s in sections if s["name"] in LONG_SECTIONS]
    items = [i for s in sel for i in s["items"]]
    summ = F.summarize(items)
    c = summ["counts"]
    if summ["coverage"] < T["min_coverage"]:
        return {"view": "Cannot judge", "why": f"Only {summ['coverage']}% of the long-term checks could be read (the bar is {T['min_coverage']:g}%).", **summ}
    if c[CRITICAL]:
        return {"view": "Avoid", "why": "A critical flag caps the long-term view at Avoid whatever else is true.", "capped": True, **summ}
    if c[CONCERN] >= 2:
        return {"view": "Avoid", "why": f"{c[CONCERN]} Concern flags (2 or more = Avoid).", **summ}
    if c[CONCERN] == 1 or c[WATCH] >= T["watch_for_wait"]:
        return {"view": "Wait", "why": ("1 Concern flag." if c[CONCERN] == 1 else f"{c[WATCH]} Watch flags (4 or more = Wait)."), **summ}
    return {"view": "Apply", "why": f"No Concern flags and {c[WATCH]} Watch flags (up to 3 = Apply).", **summ}


def _listing_view(sections, state, T):
    sel = [s for s in sections if s["name"] in LISTING_SECTIONS]
    items = [i for s in sel for i in s["items"]]
    summ = F.summarize(items)
    c = summ["counts"]
    closed = state.get("status") in ("closed", "listed") or state.get("last_day")
    if not closed:
        return {"view": "Cannot judge", "why": "The listing view is worked out from the final demand, after the last day of bidding.", **summ}
    if summ["coverage"] < T["min_coverage"]:
        return {"view": "Cannot judge", "why": f"Only {summ['coverage']}% of the demand and market checks could be read.", **summ}
    if c[CONCERN] or c[CRITICAL]:
        return {"view": "Weak", "why": f"{c[CONCERN]} Concern flag(s) in demand or market.", **summ}
    if c[WATCH] >= 2:
        return {"view": "Mixed", "why": f"{c[WATCH]} Watch flags in demand or market.", **summ}
    return {"view": "Supportive", "why": "Demand met the bar and the market gave no warning.", **summ}


def headline(long_v, listing_v):
    if long_v["view"] == "Cannot judge":
        return "Cannot judge"
    if long_v["view"] == "Apply":
        return "Apply (long term)"
    if long_v.get("capped"):
        return "Avoid"
    if listing_v["view"] == "Supportive":
        return "Apply (listing only)"
    return "Wait" if long_v["view"] == "Wait" else "Avoid"


def verdict(sections, state, T=None):
    T = T or F.thresholds()
    lv, gv = _long_view(sections, T), _listing_view(sections, state, T)
    head = headline(lv, gv)
    drivers = [{"section": s["name"], **i} for s in sections if s["view"] == "long" for i in s["items"] if i["status"] in (CONCERN, CRITICAL)]
    if lv["view"] == "Wait" and "Watch" in lv["why"]:
        drivers += [{"section": s["name"], **i} for s in sections if s["view"] == "long" for i in s["items"] if i["status"] == WATCH]
    change = []
    if head != "Cannot judge":
        def with_good(picks):
            return [dict(x, items=[dict(y, status=GOOD) if (x["name"], k) in picks else y for k, y in enumerate(x["items"])]) for x in sections]

        def result(picks):
            t = with_good(picks)
            return headline(_long_view(t, T), _listing_view(t, state, T))
        flagged = [(s["name"], k, i) for s in sections for k, i in enumerate(s["items"]) if i["status"] in (WATCH, CONCERN, CRITICAL)]
        for name, k, i in flagged:
            new = result({(name, k)})
            if new != head:
                change.append(f"If \"{i['name']}\" ({name}) were Good, the headline would move from {head} to {new}.")
        if not change:                       # no single flag decides it: clear the worst ones one by one until the headline moves
            picks, names = set(), []
            for name, k, i in sorted(flagged, key=lambda f: -F.ORDER[f[2]["status"]]):
                picks.add((name, k))
                names.append(f"\"{i['name']}\" ({name})")
                new = result(picks)
                if new != head:
                    change.append(f"It takes all of these being Good to move the headline from {head} to {new}: " + "; ".join(names) + ".")
                    break
    else:
        unread = [f"{s['name']}: {i['name']}" for s in sections if s["view"] == "long" for i in s["items"] if i["status"] == UNREAD]
        if unread:
            change.append("It needs more of these to be readable: " + "; ".join(unread[:8]) + ".")
    conf = "High" if lv["coverage"] >= 90 else "Medium" if lv["coverage"] >= T["min_coverage"] else "Low"
    return {"headline": head, "long_term": lv, "listing": gv, "confidence": conf, "drivers": drivers, "what_would_change_it": change[:8],
            "label": "Rule-based verdict from the app's rules, not investment advice.",
            "table": ["Any Critical flag in a long-term section = Avoid.",
                      "Long term: 0 Concern and up to 3 Watch = Apply; 1 Concern or 4+ Watch = Wait; 2+ Concern = Avoid.",
                      f"Under {T['min_coverage']:g}% of checks readable = Cannot judge.",
                      "Headline: Apply (long term) when the long-term view is Apply; Apply (listing only) when it is not but demand and market are Supportive and nothing is Critical; otherwise Wait or Avoid."]}


_SIGNAL_FAMILY = {"long_term": "long", "listing_only": "listing", "skip": "hold", "wait": "hold", "cannot_judge": "cannot"}
_HEAD_FAMILY = {"Apply (long term)": "long", "Apply (listing only)": "listing", "Wait": "hold", "Avoid": "hold", "Cannot judge": "cannot"}


def compare_signal(sig, v):
    """Puts the user's own-threshold signal (engines/signal.py) beside the verdict so there is one answer with a stated difference.

    Returns None when there is nothing to compare (no signal, or bidding not open). Otherwise {label, code, agrees, note, fired}: `agrees` is True
    when both fall in the same family (long term / listing only / hold back / cannot judge), and `note` says in one or two sentences why not
    when they differ, naming the flags that drove the verdict. The verdict stays the answer; the signal is the user's own check on it."""
    if not sig or not v or sig.get("code") not in _SIGNAL_FAMILY:
        return None
    a, b = _SIGNAL_FAMILY[sig["code"]], _HEAD_FAMILY.get(v["headline"])
    if b is None:
        return None
    base = {"label": sig["label"], "code": sig["code"], "fired": sig.get("fired") or [], "why": sig.get("why")}
    if a == b:
        return {**base, "agrees": True, "note": "Your own thresholds (Settings) point the same way."}
    names = [f"{d['name']} ({d['section']})" for d in v.get("drivers", [])[:3]]
    if b == "hold":
        why = ("The verdict holds back because of: " + "; ".join(names) + ".") if names else "The verdict holds back on the long-term view."
        return {**base, "agrees": False, "note": f"Your own thresholds say “{sig['label']}”, but the verdict says {v['headline']}. {why} "
                                                 "Your thresholds look only at the health checklist and demand; the verdict also weighs valuation, peers, risks, governance and news."}
    if b == "cannot":
        return {**base, "agrees": False, "note": f"Your own thresholds say “{sig['label']}”, but the verdict cannot judge: too little of the evidence could be read."}
    return {**base, "agrees": False, "note": f"Your own thresholds say “{sig['label']}”, but the verdict says {v['headline']}: no flag in its sections reached Concern. "
                                             f"Your thresholds ask for more: {sig.get('why') or ''}".strip()}


# ---- risk severity summary --------------------------------------------------------------------------------------------------------------
# The risk picture is spread over the Risks and Governance sections. This groups those items into blocks, counts them, and names the most
# serious ones in plain words. It adds no new reading and no new cut-off: every status already comes from engines/flags.py thresholds.
RISK_BLOCKS = [
    ("Concentration", ("customer concentration", "supplier concentration")),
    ("Legal and regulatory", ("money at stake", "court cases", "litigation", "sebi", "wilful", "approvals", "regulat")),
    ("Related parties and promoters", ("related-party", "loans between", "promoter", "pledge")),
    ("Money and proceeds", ("contingent", "use of proceeds", "proceeds", "new money", "employee options", "offer for sale", "insider")),
    ("Governance and audit", ("board", "independent", "auditor", "audit")),
    ("Industry", ("industry",)),
]


def _risk_block(name):
    n = name.lower()
    for block, keys in RISK_BLOCKS:
        if any(k in n for k in keys):
            return block
    return "Other"


def risk_summary(sections, top=3):
    """Counts by block and the most serious items, from the Risks and Governance sections. Not readable items are counted, never hidden."""
    items = [dict(i, section=s["name"]) for s in sections if s["name"] in ("Risks", "Governance") for i in s["items"]]
    blocks = {}
    for i in items:
        blocks.setdefault(_risk_block(i["name"]), []).append(i)
    out_blocks = []
    for name in [b for b, _ in RISK_BLOCKS] + ["Other"]:
        its = blocks.get(name)
        if not its:
            continue
        s = F.summarize(its)
        out_blocks.append({"name": name, "status": s["status"], "counts": s["counts"], "coverage": s["coverage"], "line": F.line(s["counts"])})
    flagged = sorted((i for i in items if i["status"] in (WATCH, CONCERN, CRITICAL)), key=lambda i: -F.ORDER[i["status"]])
    plain = []
    for i in flagged[:top]:
        v = f" ({i['value']})" if i.get("value") else ""
        plain.append({"section": i["section"], "name": i["name"], "value": i.get("value"), "status": i["status"], "source": i.get("source"),
                      "sentence": f"{i['name']}{v}: {i['status']}" + (f", {i['source']}" if i.get("source") else "") + "."})
    total = F.summarize(items)
    return {"status": total["status"], "counts": total["counts"], "coverage": total["coverage"], "line": F.line(total["counts"]), "blocks": out_blocks,
            "most_serious": plain,
            "note": "Grouped from the Risks and Governance checks. The prospectus prints its risk factors in the order the company chose, not by size, so this "
                    "is our own ordering by flag level, using the cut-offs shown beside each check."}
