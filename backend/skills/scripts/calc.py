#!/usr/bin/env python3
"""
calc.py - every ratio the IPO skills report is computed here, in code, never by the model.

Usage:
  python calc.py figures.json      -> prints markdown tables, writes figures.results.json

figures.json shape. All money in ONE unit exactly as printed in the RHP. Oldest period first.
{
  "company": "Example Ltd",
  "unit": "₹ million",
  "sector": "general",                  # general | bank_nbfc | insurance | amc | broker
  "years":  ["FY24", "FY25", "FY26", "6M Sep-26"],
  "months": [12, 12, 12, 6],            # length of each period; stub periods are never annualised
  "items": {
    "revenue": [], "other_income": [], "total_income": [],
    "cogs": [],            # a number, or a list of parts summed in code, e.g. [[mat, purch, inv_chg, direct], ...]. Materials consumed + purchases + change in inventory + direct/manufacturing expenses
    "employee_cost": [], "other_expenses": [], "total_expenses": [],
    "sga": [],             # optional; falls back to other_expenses
    "ebitda": [],          # optional; derived as PBT + finance cost + depreciation - other income
    "depreciation": [], "finance_cost": [], "pbt": [], "tax": [], "pat": [],
    "cfo": [], "capex": [], "dividends_paid": [], "dividends_to_promoters": [],
    "receivables": [], "inventory": [], "payables": [],
    "total_assets": [], "current_assets": [], "net_ppe": [], "cwip": [],
    "net_worth": [], "total_debt": [], "cash": [],
    "liquid_investments": [],   # current investments / treasury book, for the EV-with-investments view
    "contingent_liabilities": [], "rpt_revenue": [], "rpt_purchases": [], "eps_diluted": []
  },
  "litigation": {"Company - quantified total": 0, "Promoters - quantified total": 0},   # same unit, latest period
  "offer": {
    "price_floor": 0, "price_cap": 0,            # ₹ per share; 0 = price band pending
    "shares_pre_issue": 0, "fresh_issue_shares": 0, "ofs_shares": 0,
    "fresh_issue_amount": 0, "gcp_amount": 0,    # same unit as items
    "unit_divisor": 1e6, "unit_label": "₹ million",   # ₹ per item unit: 1e6 million, 1e5 lakh, 1e7 crore
    "promoter_pct_pre": 0, "promoter_pct_post": 0,
    "sellers": {"Seller A": {"shares_held": 0, "shares_sold": 0, "is_promoter": true}},
    "waca": {"Seller A": 12.5},                  # ₹ per share as printed
    "pre_ipo_prices": {"Series F (Mar-26)": 410.0},
    "peers": {"Peer A": {"pe": 30, "ev_ebitda": 18, "pb": 5, "ev_sales": 3}}
  }
}
Rules: a value the document states as nil is 0. A value you could not find is left out. Nothing is guessed.

Facts mode (preferred): put every figure in work/facts.json (see verify.py), run verify.py, then keep "items" empty
or partial here. calc.py fills items from facts.json in the same folder: metric = item name, period = one of "years".
Several facts with metric "<item>_part" for the same period are added up in code (e.g. cogs_part -> cogs).
Extra items read by the deeper checks: lease_liabilities (book value), other_debt_like (deferred payment liabilities,
debt-like advances, guarantees given for others), interest_capitalised, interest_paid, lease_payments, current_tax,
deferred_tax (P&L charge, credit negative), deferred_tax_assets, exports (revenue from outside India),
restatement_pat_effect (restated minus audited PAT), receivables_over_6m, receivables_provision.
lease_liabilities means the Ind AS 116 book liability only. Companies on AS 19 (many SME filers) disclose
undiscounted lease commitments instead: do not enter those here, since rent is already in EBITDA; report them in words.
Related-party amounts: use figures excluding GST where the note gives them, and say so if it does not.
"""
import json, os, re, sys, statistics as st


def get(items, k, i):
    v = items.get(k)
    if not v or i >= len(v) or v[i] is None or v[i] == "":
        return None
    if isinstance(v[i], list):          # parts to be summed in code, e.g. COGS components
        parts = [float(x) for x in v[i] if x is not None]
        return sum(parts) if parts else None
    return float(v[i])


def div(a, b):
    if a is None or b is None or b == 0:
        return None
    return a / b


def fmt(v, kind):
    if v is None:
        return "n/a"
    if isinstance(v, str):
        return v
    return {"%": f"{v*100:.1f}%", "x": f"{v:.2f}x", "d": f"{v:.0f} days", "pp": f"{v*100:+.1f} pp"}.get(kind, f"{v:,.2f}")


KNOWN = {"revenue", "other_income", "total_income", "cogs", "employee_cost", "other_expenses", "total_expenses", "sga",
         "ebitda", "depreciation", "finance_cost", "pbt", "pbt_pre", "tax", "pat", "cfo", "capex", "dividends_paid",
         "dividends_to_promoters", "receivables", "inventory", "payables", "total_assets", "current_assets", "net_ppe",
         "cwip", "net_worth", "total_debt", "cash", "liquid_investments", "contingent_liabilities", "rpt_revenue",
         "rpt_purchases", "eps_diluted", "lease_liabilities", "other_debt_like", "interest_capitalised", "interest_paid",
         "lease_payments", "current_tax", "deferred_tax", "deferred_tax_assets", "exports",
         "restatement_pat_effect", "receivables_over_6m", "receivables_provision"}
UNIT_DIVISOR = {"million": 1e6, "mn": 1e6, "lakh": 1e5, "lac": 1e5, "crore": 1e7, "cr": 1e7, "thousand": 1e3, "billion": 1e9}


def unit_divisor(unit):
    u = (unit or "").lower()
    for k, v in UNIT_DIVISOR.items():
        if re.search(r"\b" + k + r"s?\b", u):
            return v
    return None


def load_facts(data, figures_path):
    """Fill items from facts.json (verified figures). Explicit items in figures.json win."""
    fp = os.path.join(os.path.dirname(os.path.abspath(figures_path)), data.get("facts_file", "facts.json"))
    if not os.path.exists(fp):
        return 0
    facts = json.load(open(fp))
    years = data["years"]
    items = data.setdefault("items", {})
    acc, conflicts, seen = {}, set(), set()
    for f in facts:
        m, per, v = f.get("metric") or "", f.get("period"), f.get("value")
        if v is None:
            continue
        base = m[:-5] if m.endswith("_part") else m
        if per not in years:
            if base in KNOWN:
                print(f"WARN: fact {m} {per} ignored: period not in years {years}")
            continue
        if base.startswith("note_"):
            continue
        if base not in KNOWN:
            print(f"WARN: fact '{m}' ignored: not a calc.py item name (see the list at the top of calc.py)")
            continue
        key = (m, per, round(float(v), 6), str(f.get("page")))
        if m.endswith("_part") and key in seen:
            print(f"WARN: duplicate part {m} {per} = {v} (p.{f.get('page')}) counted once")
            continue
        seen.add(key)
        acc.setdefault(base, [None] * len(years))
        i = years.index(per)
        if m.endswith("_part"):
            acc[base][i] = (acc[base][i] or 0) + float(v)
        elif acc[base][i] is not None and abs(acc[base][i] - float(v)) > 1e-9:
            conflicts.add((base, per))
        else:
            acc[base][i] = float(v)
    for base, per in sorted(conflicts):
        acc[base][years.index(per)] = None
        print(f"CONFLICT: {base} {per} has two different values in facts.json; left blank until you fix it")
    for k, v in acc.items():
        if not items.get(k) or all(x is None for x in items[k]):
            items[k] = v
    return len(facts)


class Data:
    def __init__(self, d):
        self.items, self.years = d["items"], d["years"]
        self.unit = d.get("unit")
        self.months = d.get("months") or [12] * len(self.years)
        if not d.get("items").get("sga") and d["items"].get("other_expenses"):
            self.items["sga"] = d["items"]["other_expenses"]
        self.n = len(self.years)

    def g(self, k, i):
        return get(self.items, k, i)

    def full(self, i):
        return i < len(self.months) and self.months[i] == 12

    def prev_full(self, i):
        """Previous 12-month period, for growth. None if this or the previous is a stub."""
        return i - 1 if i > 0 and self.full(i) and self.full(i - 1) else None

    def days(self, i):
        return (self.months[i] if i < len(self.months) else 12) * 365 / 12

    def avg(self, k, i):
        if i == 0:
            return None
        a, b = self.g(k, i), self.g(k, i - 1)
        return None if a is None or b is None else (a + b) / 2

    def ebitda(self, i):
        e = self.g("ebitda", i)
        if e is not None:
            return e
        p, f, d = self.g("pbt_pre", i), self.g("finance_cost", i), self.g("depreciation", i)
        if p is None:
            p = self.g("pbt", i)                       # no one-off line printed: profit before tax is already before one-offs
        return None if None in (p, f, d) else p + f + d - (self.g("other_income", i) or 0)


def per_year(D, sector):
    fin = sector in ("bank_nbfc", "insurance", "amc", "broker")
    rows = {}
    g = D.g

    def add(name, kind, fn, needs, note=""):
        vals = []
        for i in range(D.n):
            try:
                vals.append(fn(i))
            except Exception:
                vals.append(None)
        missing = [x for x in needs if not D.items.get(x)]
        rows[name] = {"kind": kind, "values": vals, "missing": missing, "note": note}

    def growth(k):
        def f(i):
            p = D.prev_full(i)
            return None if p is None else div(g(k, i), g(k, p)) - 1
        return f

    add("Revenue growth (12-month periods only)", "%", growth("revenue"), ["revenue"])
    add("EBITDA margin (company EBITDA if given, else PBT + finance cost + D&A - other income)", "%",
        lambda i: div(D.ebitda(i), g("revenue", i)), ["revenue"])
    add("PAT margin", "%", lambda i: div(g("pat", i), g("revenue", i)), ["pat", "revenue"])
    add("Other income / PBT", "%", lambda i: div(g("other_income", i), g("pbt", i)), ["other_income", "pbt"])
    add("Effective tax rate", "%", lambda i: div(g("tax", i), g("pbt", i)), ["tax", "pbt"],
        "statutory about 25.2% (new regime) or 34.9% (old)")
    add("ROE (average equity)", "%", lambda i: div(g("pat", i), D.avg("net_worth", i)) if D.full(i) else None,
        ["pat", "net_worth"], "full years only")
    add("ROE (year-end equity)", "%", lambda i: div(g("pat", i), g("net_worth", i)) if D.full(i) else None,
        ["pat", "net_worth"], "full years only")
    if not fin:
        ebit = lambda i: g("pbt", i) + g("finance_cost", i)
        add("ROCE (EBIT / (net worth + debt), year-end)", "%",
            lambda i: div(ebit(i), g("net_worth", i) + g("total_debt", i)) if D.full(i) else None,
            ["pbt", "finance_cost", "net_worth", "total_debt"], "RHPs may define capital employed differently; compare with the printed RoCE")
        add("ROCE excl. cash and other income", "%",
            lambda i: div(ebit(i) - (g("other_income", i) or 0),
                          g("net_worth", i) + g("total_debt", i) - (g("cash", i) or 0)) if D.full(i) else None,
            ["pbt", "finance_cost", "net_worth", "total_debt", "cash"])
        add("Debt / equity", "x", lambda i: div(g("total_debt", i), g("net_worth", i)), ["total_debt", "net_worth"])
        adj = lambda i: (g("total_debt", i) or 0) + (g("lease_liabilities", i) or 0) + (g("other_debt_like", i) or 0) - (g("cash", i) or 0)
        add("Net debt, reported basis (borrowings - cash)", "n", lambda i: g("total_debt", i) - g("cash", i), ["total_debt", "cash"])
        add("Net debt incl. leases and debt-like items", "n",
            lambda i: adj(i) if (g("lease_liabilities", i) is not None or g("other_debt_like", i) is not None) else None,
            ["lease_liabilities"], "Red if more than 2x the reported basis, or above 3x EBITDA")
        add("Adjusted net debt / EBITDA", "x",
            lambda i: div(adj(i), D.ebitda(i)) if D.full(i) and g("lease_liabilities", i) is not None else None, ["lease_liabilities"])
        add("Net debt / EBITDA", "x", lambda i: div(g("total_debt", i) - (g("cash", i) or 0), D.ebitda(i)) if D.full(i) else None,
            ["total_debt", "cash"])
        add("Interest cover (EBIT / finance cost)", "x", lambda i: div(ebit(i), g("finance_cost", i)), ["pbt", "finance_cost"])
        add("DSO (days, period-adjusted)", "d", lambda i: div(g("receivables", i), g("revenue", i)) * D.days(i),
            ["receivables", "revenue"])
        # Sanity guards (Phase 7a): cost of goods can never be zero or negative, and stock or supplier credit older than four
        # years means a line was missed, so such values are never stored (they print as n/a) rather than hidden later.
        def cogs(i):
            c = g("cogs", i)
            return c if c is not None and c > 0 else None

        def sane_days(v):
            return v if v is not None and 0 <= v <= 1460 else None

        add("DIO (days, on COGS)", "d", lambda i: sane_days(div(g("inventory", i), cogs(i)) * D.days(i)), ["inventory", "cogs"])
        add("DPO (days, on COGS)", "d", lambda i: sane_days(div(g("payables", i), cogs(i)) * D.days(i)), ["payables", "cogs"])
        def ccc(i):
            dio = sane_days(div(g("inventory", i), cogs(i)) * D.days(i))
            dpo = sane_days(div(g("payables", i), cogs(i)) * D.days(i))
            if dio is None or dpo is None:
                return None
            return div(g("receivables", i), g("revenue", i)) * D.days(i) + dio - dpo

        add("Cash conversion cycle", "d", ccc, ["receivables", "inventory", "payables", "cogs"])
        add("Receivables growth minus revenue growth", "pp",
            lambda i: (div(g("receivables", i), g("receivables", D.prev_full(i))) -
                       div(g("revenue", i), g("revenue", D.prev_full(i)))) if D.prev_full(i) is not None else None,
            ["receivables", "revenue"])
        add("Trade receivables / revenue", "%", lambda i: div(g("receivables", i), g("revenue", i)) if D.full(i) else None,
            ["receivables", "revenue"], "checklist ideal below 15%")
        add("DSO on average receivables", "d",
            lambda i: div(D.avg("receivables", i), g("revenue", i)) * D.days(i), ["receivables", "revenue"],
            "if closing DSO is above 1.3x this, the year-end balance jumped")
        add("Interest capitalised / total interest", "%",
            lambda i: div(g("interest_capitalised", i), (g("finance_cost", i) or 0) + (g("interest_capitalised", i) or 0)),
            ["interest_capitalised"], "Amber above 30%, Red above 50%")
        add("Cash left after capex and interest (and lease payments if given)", "n",
            lambda i: g("cfo", i) - g("capex", i) - g("interest_paid", i) - (g("lease_payments", i) or 0),
            ["cfo", "capex", "interest_paid"], "Red if negative two years in three; lease payments included when given")
        add("Exports / revenue", "%", lambda i: div(g("exports", i), g("revenue", i)), ["exports", "revenue"],
            "currency exposure; check hedging policy")
        add("Asset turnover (revenue / net PPE)", "x", lambda i: div(g("revenue", i), g("net_ppe", i)) if D.full(i) else None,
            ["revenue", "net_ppe"])
        add("CWIP / net PPE", "%", lambda i: div(g("cwip", i), g("net_ppe", i)), ["cwip", "net_ppe"])
    else:
        rows["Working-capital, ROCE and leverage ratios"] = {"kind": "", "values": ["not applicable (financial company)"] * D.n,
                                                             "missing": [], "note": "use the sector checks in SKILL.md"}
    add("CFO / PAT", "x", lambda i: div(g("cfo", i), g("pat", i)), ["cfo", "pat"])
    add("Cash and equivalents / PAT", "x", lambda i: div(g("cash", i), g("pat", i)), ["cash", "pat"],
        "a persistent gap vs CFO/PAT points to accrual-heavy profit")
    add("Company EBITDA margin with other income stripped out", "%",
        lambda i: div(g("ebitda", i) - (g("other_income", i) or 0), g("revenue", i)) if g("ebitda", i) is not None else None,
        ["ebitda", "other_income"], "use only if the company's EBITDA definition includes other income")
    add("Current (cash) tax / PBT", "%", lambda i: div(g("current_tax", i), g("pbt", i)), ["current_tax", "pbt"],
        "Red below 5% with no stated reason")
    add("Deferred tax credit / PAT", "%",
        lambda i: div(-g("deferred_tax", i), g("pat", i)) if g("deferred_tax", i) is not None and g("deferred_tax", i) < 0 else 0.0 if g("deferred_tax", i) is not None else None,
        ["deferred_tax", "pat"], "profit boosted by recognising deferred tax assets")
    add("CFO / EBITDA", "x", lambda i: div(g("cfo", i), D.ebitda(i)), ["cfo"])
    add("Free cash flow (CFO - capex)", "n", lambda i: g("cfo", i) - g("capex", i), ["cfo", "capex"])
    add("Accruals (PAT - CFO) / average total assets", "%",
        lambda i: div(g("pat", i) - g("cfo", i), D.avg("total_assets", i)), ["pat", "cfo", "total_assets"])
    add("Contingent liabilities / net worth", "%", lambda i: div(g("contingent_liabilities", i), g("net_worth", i)),
        ["contingent_liabilities", "net_worth"])
    add("Related-party sales / revenue", "%", lambda i: div(g("rpt_revenue", i), g("revenue", i)), ["rpt_revenue", "revenue"])

    def tot_exp(i):
        t = g("total_expenses", i)
        if t is not None:
            return t
        parts = [g(k, i) for k in ("cogs", "employee_cost", "other_expenses", "finance_cost", "depreciation")]
        return sum(x for x in parts if x is not None) or None
    add("Related-party purchases / total expenses", "%", lambda i: div(g("rpt_purchases", i), tot_exp(i)),
        ["rpt_purchases"], "operating related-party dealings only; dividends to promoters are reported separately")
    add("Net worth change", "%", lambda i: div(g("net_worth", i), g("net_worth", i - 1)) - 1 if i else None, ["net_worth"])
    add("Restatement effect / restated PAT", "%", lambda i: div(g("restatement_pat_effect", i), g("pat", i)),
        ["restatement_pat_effect", "pat"], "Amber above 5%, Red above 20%")
    add("Receivables older than 6 months / total receivables", "%",
        lambda i: div(g("receivables_over_6m", i), g("receivables", i)), ["receivables_over_6m", "receivables"])
    add("Provision / receivables older than 6 months", "%",
        lambda i: div(g("receivables_provision", i), g("receivables_over_6m", i)), ["receivables_provision", "receivables_over_6m"],
        "Amber below 50%")
    add("Dividends paid / PAT", "%", lambda i: div(g("dividends_paid", i), g("pat", i)), ["dividends_paid", "pat"])
    add("Dividends to promoters / PAT", "%", lambda i: div(g("dividends_to_promoters", i), g("pat", i)),
        ["dividends_to_promoters", "pat"])
    return rows


# Flag rules applied in code to the latest full year. Same rules as the "Flag rulebook" in SKILL.md.
# (red_if, amber_if) take the value; None = no rule. Lenders and other financial companies skip the marked rows.
FLAGS = {
    "CFO / PAT": (lambda v: v < 0.5, lambda v: v < 0.8, True),
    "Other income / PBT": (lambda v: v > 0.25, lambda v: v > 0.10, False),
    "Contingent liabilities / net worth": (lambda v: v > 0.50, lambda v: v > 0.15, False),
    "Related-party sales / revenue": (lambda v: v > 0.25, lambda v: v > 0.10, False),
    "Dividends paid / PAT": (None, lambda v: v > 1.0, False),
    "Dividends to promoters / PAT": (None, lambda v: v > 1.0, False),
    "Interest capitalised / total interest": (lambda v: v > 0.50, lambda v: v > 0.30, True),
    "Current (cash) tax / PBT": (None, lambda v: v < 0.05, False),
    "Adjusted net debt / EBITDA": (lambda v: v > 3, lambda v: v > 2, True),
    "Debt / equity": (lambda v: v > 3, lambda v: v > 2, True),
    "Interest cover (EBIT / finance cost)": (lambda v: v < 2, lambda v: v < 3, True),
    "Cash left after capex and interest (and lease payments if given)": (None, lambda v: v < 0, True),
    "Free cash flow (CFO - capex)": (None, lambda v: v < 0, True),
    "Restatement effect / restated PAT": (lambda v: abs(v) > 0.20, lambda v: abs(v) > 0.05, False),
    "Provision / receivables older than 6 months": (None, lambda v: v < 0.5, False),
}


def flag(name, values, D, sector):
    rule = FLAGS.get(name)
    if not rule:
        return ""
    red, amber, skip_fin = rule
    if skip_fin and sector in ("bank_nbfc", "insurance"):
        return "Not applicable"
    full = [i for i in range(D.n) if D.full(i) and isinstance(values[i], (int, float))]
    if not full:
        return ""
    def colour(v):
        if v < 0 and name in ("Contingent liabilities / net worth", "Debt / equity"):
            return "No colour (net worth is negative: ask hard questions)"
        if red and red(v):
            return "Red"
        if amber and amber(v):
            return "Amber"
        return "Green"
    out = colour(values[full[-1]])
    stubs = [i for i in range(D.n) if not D.full(i) and isinstance(values[i], (int, float)) and i > full[-1]]
    if stubs and name not in ("Free cash flow (CFO - capex)", "Cash left after capex and interest (and lease payments if given)"):
        out += f" / stub: {colour(values[stubs[-1]])}"
    return out


def cagr(D, series):
    idx = [i for i in range(D.n) if D.full(i) and series[i] is not None]
    if len(idx) < 2:
        return None
    a, b = series[idx[0]], series[idx[-1]]
    if a is None or b is None or a <= 0 or b <= 0:
        return None
    return (b / a) ** (1 / (idx[-1] - idx[0])) - 1


def beneish(D):
    need = ["revenue", "cogs", "receivables", "current_assets", "net_ppe", "depreciation", "sga",
            "total_assets", "total_debt", "pat", "cfo"]
    full = [i for i in range(D.n) if D.full(i)]
    if len(full) < 2:
        return None, "needs two full years"
    t, p = full[-1], full[-2]
    miss = [k for k in need if D.g(k, t) is None or D.g(k, p) is None]
    if miss:
        return None, "missing " + ", ".join(miss)
    g = D.g
    dsri = (g("receivables", t) / g("revenue", t)) / (g("receivables", p) / g("revenue", p))
    gm = lambda i: (g("revenue", i) - g("cogs", i)) / g("revenue", i)
    gmi = gm(p) / gm(t)
    aq = lambda i: 1 - (g("current_assets", i) + g("net_ppe", i)) / g("total_assets", i)
    aqi = aq(t) / aq(p) if aq(p) else 1
    sgi = g("revenue", t) / g("revenue", p)
    dep = lambda i: g("depreciation", i) / (g("depreciation", i) + g("net_ppe", i))
    depi = dep(p) / dep(t)
    sgai = (g("sga", t) / g("revenue", t)) / (g("sga", p) / g("revenue", p))
    lev = lambda i: g("total_debt", i) / g("total_assets", i)
    lvgi = lev(t) / lev(p) if lev(p) else 1
    tata = (g("pat", t) - g("cfo", t)) / g("total_assets", t)
    m = (-4.84 + 0.92 * dsri + 0.528 * gmi + 0.404 * aqi + 0.892 * sgi + 0.115 * depi
         - 0.172 * sgai + 4.679 * tata - 0.327 * lvgi)
    return m, dict(DSRI=dsri, GMI=gmi, AQI=aqi, SGI=sgi, DEPI=depi, SGAI=sgai, LVGI=lvgi, TATA=tata)


def offer_calcs(D, offer):
    out = {}
    if not offer:
        return out
    g = D.g
    pre = offer.get("shares_pre_issue") or 0
    fresh = offer.get("fresh_issue_shares") or 0
    ofs = offer.get("ofs_shares") or 0
    post = pre + fresh if pre else None
    if fresh or ofs:
        out["OFS share of total offer (by shares)"] = fmt(div(ofs, fresh + ofs), "%")
        if pre:
            out["Offer size / pre-issue shares"] = fmt(div(fresh + ofs, pre), "%")
    if offer.get("fresh_issue_amount"):
        if offer.get("gcp_amount") is not None:
            out["General corporate purposes / fresh issue"] = fmt(div(offer["gcp_amount"], offer["fresh_issue_amount"]), "%")
    for k, lbl in (("qib_pct", "QIB"), ("nii_pct", "NII"), ("rii_pct", "Retail (RII)")):
        if offer.get(k) is not None:
            out[f"Allocation: {lbl}"] = f"{offer[k]}% of the Net Offer, as printed"
    if offer.get("free_within_6m_pct") is not None:
        out["Shares freed from lock-in within 6 months of listing"] = (f"{offer['free_within_6m_pct']}% of post-issue shares"
                                                                     f"{' (Red above 20%)' if offer['free_within_6m_pct'] > 20 else ''}")
    if offer.get("promoter_pct_pre"):
        out["Promoter holding pre-issue"] = f"{offer['promoter_pct_pre']}%"
    sellers = offer.get("sellers") or {}
    prom_sold = 0
    for who, s in sellers.items():
        held, sold = s.get("shares_held") or 0, s.get("shares_sold") or 0
        out[f"{who}: share of OFS"] = fmt(div(sold, ofs), "%")
        out[f"{who}: share of own holding sold"] = fmt(div(sold, held), "%")
        if s.get("is_promoter"):
            prom_sold += sold
    if sellers and offer.get("promoter_pct_pre") and post:
        pre_prom_shares = offer["promoter_pct_pre"] / 100 * pre
        out["Promoter holding post-issue (derived)"] = fmt(div(pre_prom_shares - prom_sold, post), "%")

    full = [i for i in range(D.n) if D.full(i)]
    last = full[-1] if full else D.n - 1
    pat, rev, nw = g("pat", last), g("revenue", last), g("net_worth", last)
    debt, cash, inv = g("total_debt", last), g("cash", last), g("liquid_investments", last)
    e = D.ebitda(last)
    unit = offer.get("unit_divisor") or unit_divisor(D.unit)
    label = D.unit or "item unit"
    if not unit:
        out["Price-based metrics"] = f"not computed: unit '{D.unit}' not recognised; set offer.unit_divisor"
        return out
    fresh_amt = offer.get("fresh_issue_amount") or 0

    peers = offer.get("peers") or {}
    med = {}
    for m in ("pe", "ev_ebitda", "pb", "ev_sales"):
        vals = [v[m] for v in peers.values() if v.get(m) not in (None, 0)]
        if vals:
            med[m] = st.median(vals)
            out[f"Peer median {m.upper()}"] = f"{med[m]:.1f}x (n={len(vals)}, range {min(vals):.1f}-{max(vals):.1f})"

    floor, cap = offer.get("price_floor") or 0, offer.get("price_cap") or 0

    def at_price(px, tag):
        if not px or not post:
            return
        mcap = px * post / unit
        out[f"Post-issue market cap {tag}"] = f"{mcap:,.0f} {label}"
        out[f"P/E (latest full year) {tag}"] = fmt(div(mcap, pat), "x")
        if nw is not None:
            out[f"P/B (net worth + fresh money) {tag}"] = fmt(div(mcap, nw + fresh_amt), "x")
        if debt is not None and cash is not None:
            ev = mcap + debt - cash - fresh_amt
            out[f"EV/EBITDA {tag}"] = fmt(div(ev, e), "x")
            out[f"EV/Sales {tag}"] = fmt(div(ev, rev), "x")
            if inv:
                ev2 = ev - inv
                out[f"EV/EBITDA, also netting liquid investments {tag}"] = fmt(div(ev2, e), "x")

    if cap:
        at_price(floor, "@ floor")
        at_price(cap, "@ cap")
        for who, w in (offer.get("waca") or {}).items():
            out[f"Cap price / WACA - {who}"] = fmt(div(cap, w), "x")
        for rnd, p in (offer.get("pre_ipo_prices") or {}).items():
            out[f"Cap price / {rnd}"] = fmt(div(cap, p), "x")
    else:
        out["Price-dependent metrics"] = "pending price band - the rows below are illustrations, not the band"
        if med.get("pe") and pat and post:
            for lbl, mult in (("peer median P/E -25%", med["pe"] * 0.75), ("peer median P/E", med["pe"]),
                              ("peer median P/E +25%", med["pe"] * 1.25)):
                mcap = mult * pat
                px = mcap * unit / post
                out[f"Illustration at {lbl} ({mult:.1f}x)"] = f"market cap {mcap:,.0f} {label}, about ₹{px:,.0f} a share"
        for who, w in (offer.get("waca") or {}).items():
            out[f"WACA - {who}"] = f"₹{w:,.2f} a share; multiple pending price band"
    return out


def main():
    data = json.load(open(sys.argv[1]))
    nf = load_facts(data, sys.argv[1])
    if nf:
        print(f"(read {nf} facts from facts.json; run verify.py first)\n")
    D = Data(data)
    sector = data.get("sector", "general")
    rows = per_year(D, sector)
    res = {"company": data.get("company"), "unit": data.get("unit"), "years": D.years, "months": D.months,
           "ratios": {}, "flags": {}, "not_computed": {}, "extras": {}}

    print(f"## {data.get('company','')} - computed in code ({data.get('unit','unit not given')}, sector: {sector})\n")
    hdr = [f"{y} ({m}M)" if m != 12 else y for y, m in zip(D.years, D.months)]
    print("| Metric | " + " | ".join(hdr) + " | Flag (latest full year) | Note |")
    print("|---" * (D.n + 3) + "|")
    for name, r in rows.items():
        vals = [fmt(v, r["kind"]) for v in r["values"]]
        if all(v == "n/a" for v in vals) and r["missing"]:
            res["not_computed"][name] = "needs " + ", ".join(m.replace("_", " ") for m in r["missing"])
            continue
        fl = flag(name, r["values"], D, sector)
        print(f"| {name} | " + " | ".join(vals) + f" | {fl} | {r['note']} |")
        res["ratios"][name] = dict(zip(D.years, vals)); res["flags"][name] = fl
    if res["not_computed"]:
        print("\nNot computed (inputs not found): " + "; ".join(f"{k} ({v})" for k, v in res["not_computed"].items()))

    ex = res["extras"]
    ex["Revenue CAGR (full years)"] = fmt(cagr(D, [D.g("revenue", i) for i in range(D.n)]), "%")
    ex["EBITDA CAGR (full years)"] = fmt(cagr(D, [D.ebitda(i) for i in range(D.n)]), "%")
    ex["PAT CAGR (full years)"] = fmt(cagr(D, [D.g("pat", i) for i in range(D.n)]), "%")

    pm = [div(D.g("pat", i), D.g("revenue", i)) for i in range(D.n)]
    fulls = [i for i in range(D.n) if D.full(i) and pm[i] is not None]
    if len(fulls) >= 2:
        t = fulls[-1]
        prior = st.mean(pm[i] for i in fulls[:-1])
        ex[f"Window-dressing test: PAT margin {D.years[t]} vs earlier full-year average"] = (
            f"{pm[t]*100:.1f}% vs {prior*100:.1f}%: {fmt(pm[t]-prior,'pp')}, "
            f"{fmt(div(pm[t]-prior, abs(prior)), '%')} relative (flag above 30% relative)")
    stubs = [i for i in range(D.n) if not D.full(i)]
    if stubs and fulls:
        sidx, t = stubs[-1], fulls[-1]
        for name, a, b in (("PAT margin", pm[sidx], pm[t]),
                           ("CFO / PAT", div(D.g("cfo", sidx), D.g("pat", sidx)), div(D.g("cfo", t), D.g("pat", t))),
                           ("DSO (days)", div(D.g("receivables", sidx), D.g("revenue", sidx)) and div(D.g("receivables", sidx), D.g("revenue", sidx)) * D.days(sidx),
                            div(D.g("receivables", t), D.g("revenue", t)) and div(D.g("receivables", t), D.g("revenue", t)) * 365)):
            if a is not None and b is not None:
                kind = "d" if "DSO" in name else ("x" if "CFO" in name else "%")
                ex[f"Stub check: {name} {D.years[sidx]} vs {D.years[t]}"] = f"{fmt(a, kind)} vs {fmt(b, kind)}"
    for k in ("net_worth", "pat", "revenue"):
        v = [D.g(k, i) for i in fulls]
        if len(v) >= 2 and v[0] and v[-1] and abs(v[-1]) > 10 * abs(v[0]):
            ex[f"Small-base warning ({k})"] = (f"{k} grew more than 10x from {D.years[fulls[0]]}; CAGR and early-year "
                                               "returns on such a small base say little")
    cfo = [D.g("cfo", i) for i in range(D.n)]
    pat = [D.g("pat", i) for i in range(D.n)]
    pairs = [(c, p) for c, p, i in zip(cfo, pat, range(D.n)) if c is not None and p is not None and D.full(i)]
    if pairs:
        cum = div(sum(c for c, _ in pairs), sum(p for _, p in pairs))
        if cum is not None and len(pairs) >= 3 and cum < 0.7 and sector not in ("bank_nbfc", "insurance", "amc", "broker"):
            ex["Flag: cumulative CFO / PAT below 0.7x over three years"] = "Red"
        ex["Cumulative CFO / cumulative PAT (full years)"] = fmt(div(sum(c for c, _ in pairs), sum(p for _, p in pairs)), "x")

    if sector == "general":
        m, comps = beneish(D)
        ex["Beneish M-score, simplified (latest two full years)"] = (f"{m:.2f}. Indicative only: this version uses (PAT - CFO) / assets and debt / assets, so treat -1.78 as a rough line, not a test"
                                                    if m is not None else f"n/a - {comps}")
        if m is not None:
            ex["Beneish components"] = ", ".join(f"{k} {v:.2f}" for k, v in comps.items())

    if sector == "general":
        cl = [i for i in range(D.n) if D.full(i)]
        if len(cl) >= 3:
            left = [D.g("cfo", i) - D.g("capex", i) - D.g("interest_paid", i) for i in cl[-3:]
                    if None not in (D.g("cfo", i), D.g("capex", i), D.g("interest_paid", i))]
            if len(left) == 3 and sum(1 for x in left if x < 0) >= 2:
                ex["Flag: cash left after capex and interest negative two years in three"] = "Red"
        t = cl[-1] if cl else None
        if t is not None and D.g("lease_liabilities", t) is not None and D.g("total_debt", t) is not None and D.g("cash", t) is not None:
            rep_nd = D.g("total_debt", t) - D.g("cash", t)
            adj_nd = rep_nd + D.g("lease_liabilities", t) + (D.g("other_debt_like", t) or 0)
            if rep_nd > 0 and adj_nd > 2 * rep_nd:
                ex["Flag: adjusted net debt more than 2x reported"] = f"Red ({adj_nd:,.0f} vs {rep_nd:,.0f})"
            elif rep_nd <= 0 < adj_nd:
                ex["Flag: net cash on the reported basis, net debt once leases are included"] = f"Amber ({adj_nd:,.0f})"
        if t is not None and t > 0 and None not in (D.g("receivables", t), D.g("receivables", t - 1), D.g("revenue", t)):
            close = D.g("receivables", t) / D.g("revenue", t)
            avg_ = (D.g("receivables", t) + D.g("receivables", t - 1)) / 2 / D.g("revenue", t)
            if avg_ and close / avg_ > 1.3:
                ex["Flag: closing DSO above 1.3x average DSO (year-end receivables jumped)"] = "Amber"
        fcf_neg = t is not None and None not in (D.g("cfo", t), D.g("capex", t)) and D.g("cfo", t) - D.g("capex", t) < 0
        dv = div(D.g("dividends_paid", t), D.g("pat", t)) if t is not None else None
        if dv is not None and dv > 1 and fcf_neg:
            ex["Flag: dividends above PAT while free cash flow is negative"] = "Red"

    lit = data.get("litigation") or {}
    full = [i for i in range(D.n) if D.full(i)]
    if lit and full:
        t = full[-1]
        for k, v in lit.items():
            ex[f"Litigation: {k} / net worth"] = fmt(div(v, D.g("net_worth", t)), "%")
            ex[f"Litigation: {k} / PAT"] = fmt(div(v, D.g("pat", t)), "%")
        rev, nw = D.g("revenue", t), D.g("net_worth", t)
        # last three full years, absolute profit or loss; a negative net worth is left out of the test
        recent = [abs(pat[i]) for i in full[-3:] if pat[i] is not None]
        avg_pat = st.mean(recent) if recent else None
        tests = [x for x in (rev and 0.02 * rev, 0.02 * nw if nw and nw > 0 else None, avg_pat and 0.05 * avg_pat) if x]
        if tests:
            ex["ICDR materiality floor (lower of 2% turnover, 2% net worth, 5% avg PAT)"] = f"{min(tests):,.2f} {data.get('unit','')}"

    ex.update(offer_calcs(D, data.get("offer")))
    print("\n| Other metric | Value |\n|---|---|")
    for k, v in ex.items():
        print(f"| {k} | {v} |")
    out = sys.argv[1].rsplit(".", 1)[0] + ".results.json"
    json.dump(res, open(out, "w"), indent=2, ensure_ascii=False)
    print(f"\nSaved {out}")


if __name__ == "__main__":
    main()
