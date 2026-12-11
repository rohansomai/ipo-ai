"""Turns the figures read from the offer document into what a person looks at before applying: a statement table in
rupees crore, growth, the key ratios and, when the share count can be trusted, what the price band values the company at.

Pure functions: facts and ratios in, plain dicts out. No judgement of "good" or "bad" is made here; the checklist does that."""
import re

from engines import flags as flags_mod

TO_RUPEES = {"₹ thousand": 1e3, "₹ lakh": 1e5, "₹ million": 1e6, "₹ crore": 1e7, "₹ billion": 1e9}
CRORE = 1e7

# metrics read as several parts on the page (for example current and non-current borrowings): shown as their sum
SUMMED = {"total_debt_part": "borrowings", "capex_part": "capex"}
SINGLE = ["revenue", "other_income", "pbt", "pbt_pre", "pat", "finance_cost", "depreciation", "net_worth", "total_assets", "cash", "cfo",
          "employee_cost", "other_expenses", "tax", "receivables", "inventory"]

# (label, name the calc module uses, what it means in one line)
RATIO_GROUPS = [
    ("Profitability", [
        ("EBITDA margin", "EBITDA margin", "Operating profit as a share of sales."),
        ("Net profit margin", "PAT margin", "Profit after tax as a share of sales."),
        ("Return on equity", "ROE (year-end equity)", "Profit earned on shareholders' money."),
        ("Return on capital", "ROCE (EBIT / (net worth + debt), year-end)", "Operating profit earned on all the money put in."),
    ]),
    ("Debt", [
        ("Debt to equity", "Debt / equity", "Borrowings for every ₹1 of shareholders' money."),
        ("Interest cover", "Interest cover", "How many times operating profit covers the interest bill."),
        ("Net debt to EBITDA", "Net debt / EBITDA", "Years of operating profit needed to repay net borrowings."),
    ]),
    ("Cash and efficiency", [
        ("Cash from operations vs profit", "CFO / PAT", "Close to 1x or more means profit is turning into cash."),
        ("Days to collect from customers", "DSO (days, period-adjusted)", "Fewer days means customers pay faster."),
        ("Cash conversion cycle", "Cash conversion cycle", "Days money is tied up between paying suppliers and being paid."),
    ]),
]


def _factor(unit):
    f = TO_RUPEES.get(unit or "")
    return f / CRORE if f else None


def _is_year(p):
    return bool(re.fullmatch(r"FY\d{2,4}", p))


def _series(facts, unit_factor):
    """{metric: {period: crore}} from verified facts only; part metrics are summed."""
    out = {}
    for f in facts:
        if not f.get("verified") or f.get("value") is None:
            continue
        m = SUMMED.get(f["metric"], f["metric"])
        if m not in SUMMED.values() and m not in SINGLE:
            continue
        v = f["value"] * unit_factor
        d = out.setdefault(m, {})
        if m in SUMMED.values():
            d[f["period"]] = d.get(f["period"], 0.0) + v
        else:
            d.setdefault(f["period"], v)
    return out


def _growth(vals, years):
    """Year-on-year change between consecutive full years; None when either side is missing or the base is not positive."""
    out = {}
    for a, b in zip(years, years[1:]):
        x, y = vals.get(a), vals.get(b)
        out[b] = None if x is None or y is None or x <= 0 else round((y / x - 1) * 100, 1)
    return out


def build_statements(facts, unit, periods):
    k = _factor(unit)
    if not k:
        return None
    s = _series(facts, k)
    if not s.get("revenue") and not s.get("pat"):
        return None
    periods = [p for p in periods if any(p in v for v in s.values())]
    years = [p for p in periods if _is_year(p)]
    ebitda = {}
    for p in periods:
        parts = [s.get("pbt_pre", {}).get(p, s.get("pbt", {}).get(p)), s.get("finance_cost", {}).get(p), s.get("depreciation", {}).get(p)]
        if None not in parts:
            ebitda[p] = parts[0] + parts[1] + parts[2] - s.get("other_income", {}).get(p, 0.0)
    s["ebitda"] = ebitda
    fcf = {p: s["cfo"][p] - s["capex"][p] for p in periods if p in s.get("cfo", {}) and p in s.get("capex", {})}
    s["fcf"] = fcf
    spec = [
        ("Profit and loss", [("revenue", "Revenue", True), ("ebitda", "EBITDA", True), ("pat", "Profit after tax", True)]),
        ("Balance sheet", [("net_worth", "Net worth", False), ("total_assets", "Total assets", False),
                           ("borrowings", "Borrowings", False), ("cash", "Cash", False)]),
        ("Cash flow", [("cfo", "Cash from operations", False), ("capex", "Capital spending", False), ("fcf", "Free cash flow", False)]),
    ]
    groups = []
    for title, rows in spec:
        out = []
        for key, label, growth in rows:
            vals = s.get(key)
            if not vals:
                continue
            out.append({"key": key, "label": label, "values": {p: round(vals[p], 2) for p in periods if p in vals},
                        "growth": _growth(vals, years) if growth else None})
        if out:
            groups.append({"title": title, "rows": out})
    cagr = None
    rev = s.get("revenue", {})
    if len(years) >= 2 and rev.get(years[0]) and rev.get(years[-1]) and rev[years[0]] > 0 and rev[years[-1]] > 0:
        n = len(years) - 1
        cagr = round(((rev[years[-1]] / rev[years[0]]) ** (1 / n) - 1) * 100, 1)
    return {"unit": "₹ crore", "periods": periods, "years": years, "groups": groups, "revenue_cagr": cagr,
            "latest_year": years[-1] if years else None, "series": s}


def _days(text):
    m = re.match(r"\s*(-?\d+(?:\.\d+)?)\s*days", text or "")
    return float(m.group(1)) if m else None


def build_ratios(ratios, periods):
    groups = []
    for title, rows in RATIO_GROUPS:
        out = []
        for label, name, hint in rows:
            key = next((n for n in ratios if n == name or n.startswith(name)), None)
            vals = ratios.get(key) if key else None
            if name == "Cash conversion cycle" and vals and any(_days(v) is not None and abs(_days(v)) > 730 for v in vals.values()):
                continue                              # more than two years means the inventory or payables lines were misread
            if vals and any(v not in (None, "n/a") for v in vals.values()):
                out.append({"label": label, "hint": hint, "values": {p: vals.get(p, "n/a") for p in periods}})
        if out:
            groups.append({"title": title, "rows": out})
    return groups


_FV = re.compile(r"face\s+value\s+of\s+(?:₹|Rs\.?)\s*(\d+(?:\.\d+)?)", re.I)


EPS_TOLERANCE = 0.05            # within this the worked-out EPS "matches" the printed one (weighted-average share count explains it)
EPS_HIDE_ABOVE = 0.25           # beyond this the share count or the profit is taken to be misread and nothing is shown


def eps_check(pat_cr, before, printed, year):
    """Compare profit / shares before the IPO with the EPS the prospectus prints for the same year.
    status: 'ok' (within 5%), 'differs' (5 to 25%: usually shares issued after the year end, since the prospectus divides by the
    average share count over the year), 'failed' (more than 25%: something was misread), 'unchecked' (no printed EPS or no profit)."""
    own = pat_cr * CRORE / before if pat_cr is not None and before else None
    out = {"status": "unchecked", "own_eps": None if own is None else round(own, 2), "printed_basic": None, "printed_diluted": None,
           "gap_pct": None, "page": None, "quote": None}
    p = printed or {}
    m = re.fullmatch(r"FY(\d{2})", year or "")
    if not m or p.get("eps_diluted") is None or p.get("eps_year") != 2000 + int(m.group(1)):
        out["why"] = "The prospectus' own EPS table was not found for this year."
        return out
    basic, dil = p.get("eps_basic"), p["eps_diluted"]
    out.update(printed_basic=basic, printed_diluted=dil, page=p.get("eps_page"), quote=p.get("eps_quote"))
    if own is None:
        out["why"] = "The profit or the share count before the IPO is missing, so it cannot be compared."
        return out
    gaps = [abs(own - x) / abs(x) for x in (dil, basic) if x not in (None, 0)]
    if not gaps:
        out["why"] = "The printed EPS is zero, so it cannot be compared."
        return out
    best = min(gaps)
    out["gap_pct"] = round((own / dil - 1) * 100, 1) if dil else None
    out["status"] = "ok" if best <= EPS_TOLERANCE else "differs" if best <= EPS_HIDE_ABOVE else "failed"
    return out


def peer_view(peers, pe):
    """Where our prospectus-basis P/E sits against the P/E range the prospectus prints for its chosen listed peers. The company picks
    its peers, so this is 'the prospectus' peers', not a sector median."""
    p = peers or {}
    if p.get("none_comparable"):
        return {"status": "none", "page": p.get("page"), "quote": p.get("quote"),
                "note": "The prospectus says there are no comparable listed companies, so there is no peer P/E to compare with."}
    if not p.get("found"):
        return {"status": "unread", "note": "The prospectus' peer P/E summary could not be read."}
    out = {"status": "ok", "page": p["page"], "high": p["high"], "low": p["low"], "mid": p.get("mid"), "mid_kind": p.get("mid_kind"),
           "quote": p.get("quote"), "position": None, "premium_pct": None}
    if pe is not None:
        out["position"] = "above the highest peer" if pe > p["high"] else "below the lowest peer" if pe < p["low"] else "inside the peer range"
        if p.get("mid"):
            out["premium_pct"] = round((pe / p["mid"] - 1) * 100)
    return out


def waca_view(waca, price):
    """What insiders and earlier investors paid, against the top of the band. Values are per share in rupees; 'na' = the prospectus says
    there were no such transactions. When there were none in 18 months the prospectus gives the last five transactions instead."""
    w = waca or {}
    if not w:
        return {"status": "unread"}
    rows = []
    for key, label in (("primary", "New shares issued in the last 18 months"), ("secondary", "Shares bought or sold by promoters and big holders in the last 18 months"),
                       ("last5", "Last five transactions (3 years)"), ("last5_primary", "Last five new issues (3 years)"),
                       ("last5_secondary", "Last five sales between holders (3 years)")):
        v = w.get(key)
        if v in (None, "none"):
            continue
        rows.append({"label": label, "value": None if v == "na" else v, "times_at_cap": round(price / v, 1) if price and v not in ("na", 0) else None})
    return {"status": "ok" if rows else "unread", "page": w.get("page"), "rows": rows}


def contingent_view(cl, net_worth_cr):
    """Contingent liabilities (claims and guarantees that are not on the balance sheet) against last year's net worth. All in rupees crore."""
    c = cl or {}
    if c.get("status") != "read":
        return {"status": "unread"}
    total = c.get("total_cr") or 0
    return {"status": "ok" if total else "none", "page": c.get("page"), "total_cr": total, "total_printed": c.get("total_printed"),
            "items": c.get("items") or [], "pct_net_worth": round(total / net_worth_cr * 100, 1) if net_worth_cr and net_worth_cr > 0 else None}


def esop_view(esop, shares_before):
    """Employee options still to be exercised, as a share of the shares that exist before the IPO (the dilution if all were exercised)."""
    e = esop or {}
    st = e.get("status")
    if st == "read" and e.get("outstanding"):
        return {"status": "ok", "page": e["page"], "options": round(e["outstanding"]), "kind": e.get("kind"),
                "pct_of_shares": round(e["outstanding"] / shares_before * 100, 1) if shares_before else None}
    if st in ("none", "multiple"):
        return {"status": st, "page": e.get("page"), "schemes": e.get("schemes")}
    return {"status": "unread"}


def _median(xs):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    m = len(xs) // 2
    return xs[m] if len(xs) % 2 else round((xs[m - 1] + xs[m]) / 2, 2)


def _rank(value, others):
    """1 = highest. Returns (rank, of) over the issue plus the peers that have the figure; None when the issue has none."""
    vals = [x for x in others if x is not None]
    if value is None or not vals:
        return None
    return {"rank": 1 + sum(1 for x in vals if x > value), "of": len(vals) + 1}


_ORD = {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth"}


def peer_sentences(ranks, named, shown, pe, med_pe, closest):
    """Plain sentences for the top of the peers page. Rank 1 is the highest figure, so for P/E it is the most expensive. Only facts the
    table shows; no advice."""
    out = []
    r = ranks.get("revenue_cr")
    if r:
        out.append(f"On size (revenue) it is {_ORD.get(r['rank'], str(r['rank']))} of {r['of']}, counting the biggest as first.")
    r = ranks.get("ronw")
    if r:
        out.append(f"On return on net worth it is {_ORD.get(r['rank'], str(r['rank']))} of {r['of']}, counting the highest as first.")
    r = ranks.get("pe")
    if r:
        if r["rank"] == 1:
            how = "the most expensive"
        elif r["rank"] == r["of"]:
            how = "the cheapest"
        else:
            how = f"the {_ORD.get(r['rank'], str(r['rank']))} most expensive"
        gap = ""
        if pe and med_pe:
            d = round((pe / med_pe - 1) * 100)
            gap = f" ({abs(d)}% {'above' if d > 0 else 'below'} the peer median P/E of {med_pe:g}x)" if d else f" (in line with the peer median P/E of {med_pe:g}x)"
        out.append(f"On P/E it is {how} of {r['of']}{gap}.")
    if closest:
        out.append(f"The peer closest in size is {closest}.")
    out.append(f"The company named {named} listed peer{'s' if named != 1 else ''}" + (f" and we show the {shown} closest in size" if shown < named else "") + "; the company chose them, so they may flatter it.")
    return out


def peer_table_view(tbl, pe, pb, max_peers=5, prices=None):
    """The listed peers the prospectus names, one row each as printed, next to this issue. Revenue is converted to rupees crore; the issue's
    own P/E and P/B are ours (at the top of the band), everything else on its row is the prospectus' own. At most five peers are shown, the
    ones closest to this issue in revenue; how many the company named is kept."""
    t = tbl or {}
    if not t.get("found") or not t.get("peers"):
        return {"status": "unread"}
    unit = t.get("unit") or 1e6
    cr = lambda v: None if v is None else round(v * unit / 1e7, 1)             # noqa: E731
    me = t.get("company") or {}
    me_rev = cr(me.get("revenue"))
    rows = []
    for r in t["peers"]:
        rows.append({"name": r["name"], "basis": r.get("basis"), "revenue_cr": cr(r.get("revenue")), "price": r.get("price"), "fv": r.get("fv"),
                     "pe": r.get("pe"), "pb": r.get("pb"), "eps": r.get("eps_diluted"), "ronw": r.get("ronw"), "nav": r.get("nav"),
                     "check": r.get("check")})
    from collectors.peer_prices import name_norm
    for r in rows:
        lp = (prices or {}).get(name_norm(r["name"]))
        # a live price far from the printed one means the wrong company may have been matched (or a split): leave it out.
        # With no printed price there is nothing to check it against, so it is left out too (never show a guess).
        if lp and lp.get("price") and r["price"] and 0.4 <= lp["price"] / r["price"] <= 2.5:
            r["live_price"] = round(lp["price"], 2)
            r["day_pct"] = round((lp["price"] / lp["prev_close"] - 1) * 100, 1) if lp.get("prev_close") else None
            r["live_pe"] = round(lp["price"] / r["eps"], 1) if r["eps"] and r["eps"] > 0 else None
            r["since_print_pct"] = round((lp["price"] / r["price"] - 1) * 100, 1) if r["price"] else None
            r["live_time"] = lp.get("market_time")
            r["live_symbol"] = lp.get("symbol")
            r["ret_1m"], r["ret_3m"], r["vol_ratio"] = lp.get("ret_1m"), lp.get("ret_3m"), lp.get("vol_ratio")
    named = len(rows)
    if named > max_peers and me_rev:
        rows = sorted(rows, key=lambda r: abs((r["revenue_cr"] or 0) - me_rev) if r["revenue_cr"] is not None else float("inf"))[:max_peers]
    issue = {"revenue_cr": me_rev, "eps": me.get("eps_diluted"), "ronw": me.get("ronw"), "nav": me.get("nav"), "pe": pe, "pb": pb}
    med = {k: _median([r.get(k) for r in rows]) for k in ("pe", "pb", "ronw", "revenue_cr", "live_pe", "ret_1m", "ret_3m", "vol_ratio")}
    ranks = {k: _rank(issue[k], [r[k] for r in rows]) for k in ("pe", "pb", "ronw", "revenue_cr")}
    closest = min((r for r in rows if r["revenue_cr"] is not None), key=lambda r: abs(r["revenue_cr"] - me_rev), default=None) if me_rev else None
    times = [r["live_time"] for r in rows if r.get("live_time")]
    return {"status": "ok", "page": t["page"], "price_date": t.get("price_date"), "named": named, "shown": len(rows), "issue": issue,
            "live_at": max(times) if times else None, "live_count": len(times),
            "peers": rows, "median": med, "rank": ranks, "closest": closest["name"] if closest else None,
            "pe_vs_median_pct": round((pe / med["pe"] - 1) * 100) if pe and med["pe"] else None,
            "summary": peer_sentences(ranks, named, len(rows), pe, med["pe"], closest["name"] if closest else None)}


def valuation(stmts, offer_data, price, lender=False):
    """What the top of the price band values the company at. Returns {'available': False, 'reason'} whenever an input is missing or
    does not hang together, because a wrong P/E is worse than none.

    Two P/Es are given and named: on the prospectus basis (price / diluted EPS: what the prospectus' peer table uses, so comparable
    with it) and on post-IPO value (market value after the new shares / last year's profit). The share count is checked against the
    EPS the prospectus prints (see eps_check); a gap above 25% hides everything."""
    no = lambda why, **kw: {"available": False, "reason": why, **kw}     # noqa: E731
    if not price:
        return no("The price band has not been announced yet.")
    if not stmts or not stmts["latest_year"]:
        return no("The financial statements could not be read, so there is nothing to value against.")
    d = offer_data or {}
    before = d.get("shares_before")
    if not before:
        return no("The number of shares before the IPO could not be read from the prospectus.")
    fresh = d.get("fresh") or {}
    if fresh.get("shares") is not None:
        new = fresh["shares"]
    elif fresh.get("rupees") is not None:
        new = fresh["rupees"] / price
    else:
        return no("The size of the fresh issue could not be read, so the shares after the IPO are unknown.")
    fresh_cr = (fresh["rupees"] if fresh.get("rupees") is not None else new * price) / CRORE
    after = before + new
    year = stmts["latest_year"]
    s = stmts["series"]
    nw, pat, rev = s.get("net_worth", {}).get(year), s.get("pat", {}).get(year), s.get("revenue", {}).get(year)
    check = eps_check(pat, before, d.get("printed"), year)
    if check["status"] == "failed":
        return no(f"The profit per share we work out from the share count we read (₹{check['own_eps']:g}) is more than 25% away from the "
                  f"₹{check['printed_diluted']:g} the prospectus prints for {year} (page {check['page']}), so we are not showing value "
                  "ratios rather than risk a wrong one. The share count or the profit was probably misread.", check=check)
    if check["status"] == "unchecked":
        # no printed EPS to lean on: fall back on the rough test that paid-up capital cannot far exceed net worth. (It is skipped when
        # the EPS agrees: a loss-making company can have paid-up capital well above its net worth, e.g. Atomberg.)
        fv = next((float(m.group(1)) for t in (fresh.get("text"), (d.get("ofs") or {}).get("text")) if t for m in [_FV.search(t)] if m), None)
        if fv and nw and before * fv / CRORE > nw * 1.2:
            return no(f"The prospectus share count we read ({before:,.0f}) does not fit the company's net worth, so we are not showing value "
                      "ratios rather than risk a wrong one. Check the capital structure in the offer document.", check=check)
    mcap = after * price / CRORE
    eps_pre = check["printed_diluted"] if check["printed_diluted"] is not None else check["own_eps"]
    out = {"available": True, "price": price, "shares_before": before, "shares_new": round(new), "shares_after": round(after),
           "market_cap_cr": round(mcap, 0), "year": year, "page": d.get("structure_page"), "check": check,
           "pe": round(price / eps_pre, 1) if eps_pre and eps_pre > 0 else None,
           "pe_basis": ("price ÷ diluted EPS in the prospectus" if check["printed_diluted"] is not None
                        else "price ÷ profit per share before the IPO (worked out)"),
           "pe_post": round(mcap / pat, 1) if pat and pat > 0 else None,
           "pb": round(mcap / (nw + fresh_cr), 1) if nw and nw + fresh_cr > 0 else None,
           "ps": None if lender else (round(mcap / rev, 2) if rev and rev > 0 else None),
           "eps": eps_pre, "eps_post": round(pat * CRORE / after, 2) if pat is not None else None,
           "book_value_ps": round((nw + fresh_cr) * CRORE / after, 2) if nw is not None else None}
    ofs = d.get("ofs") or {}
    ofs_cr = (ofs["rupees"] if ofs.get("rupees") is not None else ofs["shares"] * price if ofs.get("shares") is not None else None)
    if ofs_cr is not None and fresh_cr + ofs_cr / CRORE > 0:
        total = fresh_cr + ofs_cr / CRORE
        out["split"] = {"fresh_cr": round(fresh_cr, 1), "ofs_cr": round(ofs_cr / CRORE, 1), "company_per_100": round(fresh_cr / total * 100),
                        "page": d.get("structure_page"), "at_cap": ofs.get("rupees") is None or fresh.get("rupees") is None}
    out["peers"] = peer_view(d.get("peers"), out["pe"])
    out["waca"] = waca_view(d.get("waca"), price)
    out["peer_table"] = peer_table_view(d.get("peer_table"), out["pe"], out["pb"])
    out["pledge"] = d.get("pledge") or {"status": "unread"}
    out["contingent"] = contingent_view(d.get("contingent"), nw)
    out["esop"] = esop_view(d.get("esop"), before)
    cap = d.get("capacity") or {}
    out["capacity"] = cap if cap.get("status") == "read" else {"status": "unread"}
    if check["status"] == "ok":
        checked = "The profit per share matches the prospectus' own table (within 5%)."
    elif check["status"] == "differs":
        checked = (f"The profit per share on today's share count (₹{check['own_eps']:g}) is {abs(check['gap_pct']):g}% "
                   f"{'below' if check['gap_pct'] < 0 else 'above'} the ₹{check['printed_diluted']:g} the prospectus prints, because the prospectus "
                   "divides by the average number of shares during the year. Market value, book value and sales ratios use today's share count.")
    else:
        checked = "Not cross-checked: the prospectus' own EPS table could not be compared."
    out["note"] = (f"At the top of the band (₹{price:g}) the company is valued at about ₹{mcap:,.0f} crore on the shares that will exist after "
                   f"the IPO. Earnings and net worth are for {year}, before the IPO money comes in (net worth adds the fresh issue). "
                   f"P/E is on the prospectus basis (the same basis as the peer table in the prospectus); the second P/E includes the new shares. "
                   f"{checked}")
    return out


# ---- Phase 7c: performance view (margins, cost shares, earnings quality, plain summary, flags) ----

def _pct(a, b):
    return round(a / b * 100, 1) if a is not None and b not in (None, 0) and b > 0 else None


def _stub_pair(periods):
    """(earlier, later) for a part-year period and the same part a year before, e.g. '3M Jun-25' and '3M Jun-26'."""
    stubs = [p for p in periods if not _is_year(p)]
    for late in reversed(stubs):
        m = re.fullmatch(r"(.*?)(\d{2})", late)
        if not m:
            continue
        early = f"{m.group(1)}{int(m.group(2)) - 1:02d}"
        if early in stubs:
            return early, late
    return None


def performance_view(stmts, lender=False):
    """What the numbers say about how the business performed: margins and cost shares by period, earnings quality
    (cash against profit, other income, tax) and a few plain flags. Facts and rules of thumb only; the thresholds
    are ours, not an industry standard, and every flag carries the figure behind it."""
    s = stmts.get("series") or {}
    periods, years = stmts["periods"], stmts["years"]
    rev, ebitda, pat, pbt = s.get("revenue", {}), s.get("ebitda", {}), s.get("pat", {}), s.get("pbt", {})
    if not rev or lender:
        return None
    rows = []

    def add(key, label, hint, fn):
        vals = {}
        for p in periods:
            try:
                v = fn(p)
            except (KeyError, TypeError, ZeroDivisionError):
                v = None
            if v is not None:
                vals[p] = v
        if vals:
            rows.append({"key": key, "label": label, "hint": hint, "values": vals})

    g = lambda m, p: s.get(m, {}).get(p)
    add("ebitda_margin", "EBITDA margin (%)", "Operating profit as a share of sales.", lambda p: _pct(g("ebitda", p), g("revenue", p)))
    add("pbt_margin", "Profit before tax margin (%)", "Profit before tax as a share of sales.", lambda p: _pct(g("pbt", p), g("revenue", p)))
    add("pat_margin", "Net profit margin (%)", "Profit after tax as a share of sales.", lambda p: _pct(g("pat", p), g("revenue", p)))
    add("employee_share", "Staff cost (% of sales)", "How much of each ₹100 of sales goes on salaries.", lambda p: _pct(g("employee_cost", p), g("revenue", p)))
    add("other_exp_share", "Other expenses (% of sales)", "Selling, rent, power and other running costs.", lambda p: _pct(g("other_expenses", p), g("revenue", p)))
    add("other_income_share", "Other income (% of profit before tax)", "A high share means profit leans on non-core income.", lambda p: _pct(g("other_income", p), g("pbt", p)))
    add("tax_rate", "Tax paid (% of profit before tax)", "Far below the usual 25% needs an explanation.", lambda p: _pct(g("tax", p), g("pbt", p)))
    add("cfo_pat", "Cash from operations ÷ profit (times)", "Below 1 means profit is not fully turning into cash.", lambda p: round(g("cfo", p) / g("pat", p), 2) if g("cfo", p) is not None and (g("pat", p) or 0) > 0 and _is_year(p) else None)

    # Where the return on equity comes from: profit margin x asset turnover x equity multiplier = return on equity. Full years only (a part-year
    # profit is not annualised), year-end balances throughout, so the three multiply back to the ROE the ratios table shows.
    nw, ta = s.get("net_worth", {}), s.get("total_assets", {})
    def _yr(fn):
        return lambda p: fn(p) if _is_year(p) else None
    if rev and pat and nw and ta:
        ok = lambda p: (nw.get(p) or 0) > 0 and (ta.get(p) or 0) > 0 and (rev.get(p) or 0) > 0 and pat.get(p) is not None
        add("ret_margin", "Return split 1: net profit margin (%)", "Profit after tax as a share of sales. Multiply the three lines of this split to get return on equity.",
            _yr(lambda p: round(pat[p] / rev[p] * 100, 2) if ok(p) else None))
        add("ret_turnover", "Return split 2: sales to total assets (times)", "How many rupees of sales each rupee of assets (year-end) produced.",
            _yr(lambda p: round(rev[p] / ta[p], 2) if ok(p) else None))
        add("ret_leverage", "Return split 3: total assets to net worth (times)", "How much of the assets are funded by borrowing and other liabilities rather than the owners' money. Higher means more leverage.",
            _yr(lambda p: round(ta[p] / nw[p], 2) if ok(p) else None))
        add("ret_roe", "Return split result: return on equity (%)", "Profit after tax over year-end net worth. The same figure as the ratios table.",
            _yr(lambda p: round(pat[p] / nw[p] * 100, 1) if ok(p) else None))

    def gr(m, a, b):
        x, y = s.get(m, {}).get(a), s.get(m, {}).get(b)
        return None if x is None or y is None or x <= 0 else round((y / x - 1) * 100, 1)

    flags = []
    L, P = (years[-1], years[-2]) if len(years) >= 2 else (None, None)
    if L:
        rg, pg = gr("revenue", P, L), gr("pat", P, L)
        if rg is not None and rg < 0:
            flags.append({"id": "rev_fall", "text": f"Revenue fell {abs(rg)}% in {L}."})
        em = next((r for r in rows if r["key"] == "ebitda_margin"), None)
        if em and L in em["values"] and P in em["values"] and em["values"][P] - em["values"][L] > flags_mod.thresholds()["ebitda_drop_pp"]:
            flags.append({"id": "margin_drop", "text": f"EBITDA margin fell from {em['values'][P]}% to {em['values'][L]}% in {L}."})
        if rg is not None and pg is not None and rg > 0 and pg > 3 * rg and pg > 30:
            flags.append({"id": "profit_spike", "text": f"Profit grew {pg}% against sales growth of {rg}% in {L}. Check what drove it."})
        rr, ir = gr("receivables", P, L), gr("inventory", P, L)
        if rg is not None and rr is not None and rr - rg > 10:
            flags.append({"id": "receivables", "text": f"Amounts owed by customers grew {rr}% against sales growth of {rg}% in {L}."})
        cp = next((r for r in rows if r["key"] == "cfo_pat"), None)
        if cp:
            last2 = [cp["values"].get(y) for y in years[-2:]]
            if len(last2) == 2 and all(v is not None and v < 0.5 for v in last2):
                flags.append({"id": "cash_conv", "text": f"Cash from operations was under half of profit in both {years[-2]} and {L}."})
        oi = next((r for r in rows if r["key"] == "other_income_share"), None)
        if oi and oi["values"].get(L) is not None and oi["values"][L] > 20:
            flags.append({"id": "other_income", "text": f"Other income is {oi['values'][L]}% of profit before tax in {L}."})
        fin, ebd = g("finance_cost", L), g("ebitda", L)
        if fin and g("pbt", L) is not None:
            cover = (g("pbt", L) + fin) / fin
            if cover < 0:
                flags.append({"id": "interest_cover", "text": f"Operating profit was negative in {L}, so the interest bill was paid from other money."})
            elif cover < 2:
                flags.append({"id": "interest_cover", "text": f"Operating profit covers interest only {round(cover, 1)} times in {L}."})
        debt, cash = g("borrowings", L), g("cash", L) or 0.0
        if debt and ebd and ebd > 0 and (debt - cash) / ebd > 4:
            flags.append({"id": "leverage", "text": f"Net borrowings are {round((debt - cash) / ebd, 1)} times EBITDA in {L}."})
    em = next((r for r in rows if r["key"] == "ebitda_margin"), None)
    sentence = None
    if len(years) >= 2 and stmts.get("revenue_cagr") is not None:
        sentence = f"Sales grew about {stmts['revenue_cagr']}% a year from {years[0]} to {years[-1]}."
        if pat.get(years[0]) and pat.get(years[-1]) and pat[years[0]] > 0 and pat[years[-1]] > 0:
            pc = round(((pat[years[-1]] / pat[years[0]]) ** (1 / (len(years) - 1)) - 1) * 100, 1)
            sentence += f" Profit after tax grew about {pc}% a year."
        elif pat.get(years[-1]) is not None and pat.get(years[0]) is not None:
            sentence += f" Profit after tax went from ₹{pat[years[0]]:,.0f} crore to ₹{pat[years[-1]]:,.0f} crore."
        if em and years[0] in em["values"] and years[-1] in em["values"]:
            a, b = em["values"][years[0]], em["values"][years[-1]]
            sentence += f" EBITDA margin {'rose' if b > a else 'fell' if b < a else 'stayed'} {'from ' + str(a) + '% to ' + str(b) + '%' if b != a else 'at ' + str(a) + '%'}."
    stub = None
    pair = _stub_pair(periods)
    if pair:
        e, l = pair
        stub = {"earlier": e, "later": l, "revenue": gr("revenue", e, l), "ebitda": gr("ebitda", e, l), "pat": gr("pat", e, l)}
        if stub["revenue"] is not None:
            sentence = (sentence or "") + f" {l} sales were {abs(stub['revenue'])}% {'higher' if stub['revenue'] >= 0 else 'lower'} than {e}."
    return {"rows": rows, "summary": sentence, "stub": stub, "flags": flags,
            "note": "Margins and shares use each period's own sales, so a part-year column is comparable with a full year only as a percentage. Flag thresholds are our own rules of thumb, not an industry standard."}


def gross_profit_view(lines, revenue_cr):
    """Gross profit as the prospectus prints it, per period. A printed column is kept only when its revenue equals one period's revenue from the
    restated statements (in million, lakh or crore: the unit that makes it match), which also tells us which period it is. Columns that match
    nothing (peer companies, other measures) are dropped. The company's own definition of gross profit is not restated here."""
    if not lines or not revenue_cr:
        return None
    out = {}
    for ln in lines:
        for k in (0.1, 0.01, 1.0, 0.0001):                      # million, lakh, crore, thousand
            hit = {}
            for rev, gp in zip(ln["revenue"], ln["gross"]):
                if rev is None or gp is None:
                    continue
                for p, r in revenue_cr.items():
                    if r and abs(rev * k - r) <= max(0.005 * abs(r), 0.02):
                        hit[p] = round(gp * k, 2)
            if hit:
                for p, v in hit.items():
                    out.setdefault(p, {"value": v, "page": ln["page"], "quote": ln["quote"], "definition": ln.get("definition")})
                break
    if not out:
        return None
    rev = revenue_cr
    return {"values": {p: v for p, v in out.items()}, "margin": {p: round(v["value"] / rev[p] * 100, 1) for p, v in out.items() if rev.get(p)},
            "note": "Gross profit as the company defines and prints it in its key performance indicators; companies define it differently, so compare it only with the same company's other years."}


def _scale_match(values, revenue_cr):
    """{column index: period} when every column's value equals one period's revenue in some unit (million, lakh, crore); else None."""
    for k in (0.1, 0.01, 1.0):
        per = []
        for v in values:
            hit = next((p for p, r in revenue_cr.items() if r and abs(v * k - r) <= max(0.001 * abs(r), 0.02)), None)
            if hit is None:
                break
            per.append(hit)
        else:
            if len(set(per)) == len(per):
                return k, per
    return None


def revenue_split_view(cands, revenue_cr, top=3):
    """Tables from the prospectus that split revenue into rows and add up (see fin_extra.revenue_splits), kept only when their total equals the
    revenue from operations of the restated statements in every column. That match also names the period of each column. Up to three tables
    (for example by product and by geography), each shown with its page; rows are labelled as printed."""
    if not cands or not revenue_cr:
        return []
    out, seen = [], set()
    for c in cands:
        m = _scale_match(c["total"]["values"], revenue_cr)
        labels = tuple(r["label"].lower() for r in c["rows"])
        if not m or labels in seen:
            continue
        k, per = m
        seen.add(labels)
        tot = {p: round(v * k, 2) for p, v in zip(per, c["total"]["values"])}
        rows = [{"label": r["label"], "values": {p: round(v * k, 2) for p, v in zip(per, r["values"])},
                 "share": {p: round(v * k / tot[p] * 100, 1) for p, v in zip(per, r["values"]) if tot[p]}, "quote": r["quote"]} for r in c["rows"]]
        out.append({"page": c["page"], "heading": c.get("heading"), "periods": per, "rows": rows, "total": tot})
    return out[:top]
