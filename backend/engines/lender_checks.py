"""Financial checks for lenders (NBFCs and banks), in the one flag format of engines/flags.py.

The checks built for companies that make or sell things (margins, days to collect, borrowings against net worth) mislead for a lender, whose
raw material is borrowed money. A lender is judged on: is it profitable and growing, what it earns on its net worth, how many loans have gone bad
(gross and net NPA), whether its capital cushion is above the regulator's floor, and how heavily it borrows. Every cut-off is our own rule of thumb
and is printed beside the result; each can be changed in data/settings.json like the others. A figure the prospectus did not print is "Not readable".
Pure functions: facts and the lender KPI block in, items out."""
from engines.flags import CONCERN, GOOD, UNREAD, WATCH, item

# lender_kpis values run: latest period, same period a year earlier, latest full year, a year before, two years before
LATEST, FULL_YEAR = 0, 2


def _kpi(kpis, key, at):
    k = (kpis or {}).get(key)
    if not isinstance(k, dict) or not k.get("values") or len(k["values"]) <= at or k["values"][at] is None:
        return None, None
    return k["values"][at], f"page {k['page']}" if k.get("page") else "the prospectus"


def _fmt(x, d=2):
    return f"{x:,.{d}f}"


def series_of(stmts):
    """{metric: {period: value}} in rupees crore, from the statements view (engines/financials.build_statements) that the page already shows."""
    return {r["key"]: r["values"] for g in (stmts or {}).get("groups", []) for r in g.get("rows", [])}


def lender_checks(stmts, kpis, T):
    """`stmts`: the statements view (values already in rupees crore, verified facts only). Returns a list of flag items."""
    s = series_of(stmts)
    val = lambda m, y: (s.get(m) or {}).get(y)
    years, unit = (stmts or {}).get("years") or [], (stmts or {}).get("unit")
    out = []
    fy = [y for y in years if str(y).startswith("FY")][-3:]
    u = f" ({unit})" if unit else ""

    # 1. profit after tax: positive and not falling
    pats = [(y, val("pat", y)) for y in fy]
    pats = [(y, v) for y, v in pats if v is not None]
    if len(pats) >= 2:
        last, prev = pats[-1][1], pats[-2][1]
        st = CONCERN if last <= 0 else WATCH if prev > 0 and last < prev * 0.9 else GOOD
        out.append(item("Profit after tax", " → ".join(f"{y} {_fmt(v, 0)}" for y, v in pats) + u,
                        "Concern if the latest year is a loss; Watch if it fell more than 10%", st, f"{pats[-1][0]} statements"))
    else:
        out.append(item("Profit after tax", None, None, UNREAD, None, "Profit for at least two full years could not be read."))

    # 2. revenue growth over the full years shown
    revs = [(y, val("revenue", y)) for y in fy]
    revs = [(y, v) for y, v in revs if v]
    if len(revs) >= 2 and revs[0][1] > 0:
        n = len(revs) - 1
        cagr = ((revs[-1][1] / revs[0][1]) ** (1 / n) - 1) * 100
        st = CONCERN if cagr < 0 else WATCH if cagr < T["lender_growth_watch"] else GOOD
        out.append(item("Revenue growth a year", f"{cagr:+.1f}% ({revs[0][0]} to {revs[-1][0]})",
                        f"Watch below {T['lender_growth_watch']:g}%, Concern below 0%", st, "statements"))
    else:
        out.append(item("Revenue growth a year", None, None, UNREAD, None, "Revenue for at least two full years could not be read."))

    # 3. return on net worth, as printed for the latest full year
    v, src = _kpi(kpis, "roe", FULL_YEAR)
    if v is None:
        out.append(item("Return on net worth", None, None, UNREAD, None, "The prospectus' return on equity could not be read."))
    else:
        out.append(item("Return on net worth (latest full year)", f"{v:g}%", f"Watch below {T['lender_roe_watch']:g}%, Concern below {T['lender_roe_concern']:g}%",
                        CONCERN if v < T["lender_roe_concern"] else WATCH if v < T["lender_roe_watch"] else GOOD, src))

    # 4 and 5. bad loans, at the latest date printed (higher is worse)
    for key, label, wk, ck in (("gnpa", "Gross bad loans (gross NPA)", "lender_gnpa_watch", "lender_gnpa_concern"),
                               ("nnpa", "Bad loans after provisions (net NPA)", "lender_nnpa_watch", "lender_nnpa_concern")):
        v, src = _kpi(kpis, key, LATEST)
        if v is None:
            out.append(item(label, None, None, UNREAD, None, "Not printed in a form code can read."))
        else:
            out.append(item(label, f"{v:g}%", f"Watch above {T[wk]:g}%, Concern above {T[ck]:g}%",
                            CONCERN if v > T[ck] else WATCH if v > T[wk] else GOOD, src))

    # 6. capital cushion (lower is worse); the regulator's floor for an NBFC is 15%
    v, src = _kpi(kpis, "crar", LATEST)
    if v is None:
        out.append(item("Capital cushion (capital adequacy)", None, None, UNREAD, None, "Not printed in a form code can read."))
    else:
        out.append(item("Capital cushion (capital adequacy)", f"{v:g}%", f"Watch below {T['lender_crar_watch']:g}%, Concern below {T['lender_crar_concern']:g}% (the floor for an NBFC is 15%)",
                        CONCERN if v < T["lender_crar_concern"] else WATCH if v < T["lender_crar_watch"] else GOOD, src))

    # 7. how heavily it borrows: borrowings over net worth at the latest year-end
    y = fy[-1] if fy else None
    debt, nw = (val("borrowings", y), val("net_worth", y)) if y else (None, None)
    if debt is not None and nw and nw > 0:
        x = debt / nw
        out.append(item("Borrowings against net worth", f"{x:.2f}x",
                        f"Watch above {T['lender_lev_watch']:g}x, Concern above {T['lender_lev_concern']:g}x (lenders borrow far more than other companies)",
                        CONCERN if x > T["lender_lev_concern"] else WATCH if x > T["lender_lev_watch"] else GOOD, f"{y} statements"))
    else:
        out.append(item("Borrowings against net worth", None, None, UNREAD, None, "Borrowings or net worth could not be read."))
    return out
