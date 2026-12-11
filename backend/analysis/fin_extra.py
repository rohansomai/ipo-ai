"""Financials readers added in Phase 7d (docs/dashboard-review.md, step C). Pure functions over page texts, rules only, no AI.

  - kpi_table: the company's own "Key Performance Indicators" table from Basis for Offer Price, row by row as printed, with its unit and
    the period columns it states. The peer comparison tables that follow it are not read.
  - management_reasons: what the Management's Discussion says about each year-on-year change ("revenue from operations increased 37.33%
    ... primarily on account of ..."), as a short quote with its page. Nothing is summarised or reworded.
A reader that cannot line its source up says so; it never fills a figure in.
"""
import re

from analysis.textchecks import _is_index_page, _quote, sentences

_FLAT = lambda t: re.sub(r"\s+", " ", t)                       # noqa: E731

# ---------------------------------------------------------------- KPI table
_NUM = r"\(?-?\d[\d,]*(?:\.\d+)?\)?%?\*?(?:\([a-z]\))?"
_TAIL = re.compile(rf"((?:(?<!\S){_NUM}(?:\s+|$)|(?<!\S)(?:NA|N\.A\.|Nil|-)(?:\s+|$)){{3,6}})$", re.I)
_UNIT = re.compile(r"\s*\((In\s+(?:Millions?|Crores?|Lakhs?)|%|Days?|₹[^)]*|Times|x)\)\s*$|\s+(%|Days|Times|x)$", re.I)
_PERIOD_HEAD = re.compile(r"As\s+at\s+and\s+for|for\s+the\s+(?:three|six|nine|year|period)", re.I)


def _cells(tail):
    out = []
    for tok in tail.split():
        t = re.sub(r"\([a-z]\)$", "", tok).strip("*")
        if t.lower() in ("na", "n.a.", "nil", "-"):
            out.append(None)
            continue
        neg = t.startswith("(") and t.rstrip("%").endswith(")")
        t = t.strip("()").rstrip("%").replace(",", "")
        try:
            v = float(t)
        except ValueError:
            return None
        out.append(-v if neg else v)
    return out


def kpi_table(pages):
    """Rows of the company's KPI table. {'status','page','periods_printed','rows':[{'n','label','unit','values','as_printed'}]}.
    The table is the first one whose header names 'Key Performance Indicators' and the periods ('As at and for ...') and that is not a
    peer comparison (no 'Our Company' column). Rows are lines that start with a serial number and end in 3 to 6 figures; wrapped labels and
    rows that do not line up are left out, so a short table is shown short."""
    for i, t in enumerate(pages):
        if _is_index_page(t):
            continue
        flat = _FLAT(t)
        if not re.search(r"Key\s+Performance\s+Indicators", flat) or not _PERIOD_HEAD.search(flat) or not re.search(r"\bUnits?\b", flat):
            continue
        if re.search(r"Our\s+Compan\s*y", flat):               # a peer comparison page, not the company's own table
            continue
        rows, seen, stop = [], set(), False
        for j in (i - 1, i, i + 1):
            if j < 0 or j >= len(pages) or stop:
                continue
            for raw in pages[j].split("\n"):
                line = _FLAT(raw).strip()
                if len(rows) >= 3 and re.match(r"^(?:Operational|Non-?financial)\s+(?:Measures|KPIs?)\b", line, re.I):
                    stop = True                    # the numbering starts again at 1 below this line: a different table
                    break
                m = re.match(r"^(\d{1,2})\s+(.*?)\s+((?:" + _NUM + r"|NA|N\.A\.|Nil|-)(?:\s+(?:" + _NUM + r"|NA|N\.A\.|Nil|-)){2,5})$", line, re.I)
                if not m or int(m.group(1)) in seen:
                    continue
                vals = _cells(m.group(3))
                label = re.sub(r"\s*(?:\(\d+\)|\*)+\s*", " ", m.group(2)).strip()
                um = _UNIT.search(label)
                unit = (um.group(1) or um.group(2)) if um else None
                if um:
                    label = label[:um.start()].strip()
                label = re.sub(r"\s*\(\d+\)\s*", " ", label).strip()
                if vals is None or not label or not re.search(r"[A-Za-z]{3}", label):
                    continue
                seen.add(int(m.group(1)))
                rows.append({"n": int(m.group(1)), "label": label[:90], "unit": unit, "values": vals, "as_printed": line[:170]})
        if rows:                                           # every row of one table has the same number of period columns; one that differs was misread (a wrapped number)
            modal = max({len(r["values"]) for r in rows}, key=lambda c: sum(len(r["values"]) == c for r in rows))
            rows = [r for r in rows if len(r["values"]) == modal]
        rows.sort(key=lambda r: r["n"])
        if len(rows) >= 3:
            heads = re.findall(r"(?:three|six|nine)\s+months?\s+period\s+ended\s+\w+\s+\d+,\s*\d{4}|(?:year|period)\s+ended\s+(?:on\s+)?\w+\s+\d+,\s*\d{4}", flat, re.I)
            return {"status": "read", "page": i + 1, "periods_printed": heads[:len(rows[0]["values"])], "rows": rows}
    alt = kpi_table_units(pages)
    if alt:
        return alt
    where = next((i + 1 for i, t in enumerate(pages) if not _is_index_page(t) and re.search(r"Key\s+Performance\s+Indicators", _FLAT(t)) and re.search(r"\bUnits?\b", _FLAT(t))
                  and re.search(r"Revenue\s+from\s+Operations", _FLAT(t), re.I)), None)
    return {"status": "unread", "page": where, "why": "The company's KPI table is laid out in a way code cannot line up (wrapped labels or columns), so no figures are given." + (f" It is on or near page {where}." if where else "")}


_KU = r"(?:₹\s*(?:in\s*)?(?:million|crore|lakh)s?|in\s*%|%|times|x|number|days|ratio|nos?\.?|₹)"
_KROW_A = re.compile(rf"^(?P<label>[A-Za-z][A-Za-z0-9 ()&/,.'’%:\-]{{2,100}}?)\s+(?P<unit>{_KU})\s+(?P<nums>(?:{_NUM}|NA|N\.A\.|Nil|-)(?:\s+(?:{_NUM}|NA|N\.A\.|Nil|-)){{2,5}})$", re.I)
_KROW_B = re.compile(rf"^(?P<unit>{_KU})\s+(?P<nums>(?:{_NUM}|NA|N\.A\.|Nil|-)(?:\s+(?:{_NUM}|NA|N\.A\.|Nil|-)){{2,5}})$", re.I)
_KHEAD = re.compile(r"(?:three|six|nine)\s+months?\s+(?:period\s+)?ended\s+\w+\s+\d+,\s*\d{4}|(?:fiscal|financial\s+year|fy)\s*(?:20)?\d{2}(?!\d)|(?:year|period)\s+ended\s+(?:on\s+)?\w+\s+\d+,\s*\d{4}", re.I)


def kpi_table_units(pages):
    """The other KPI layout: no serial numbers, a 'Units' column between the label and the figures ('Revenue from Operations ₹ in million 2,198.25
    5,674.99 4,508.61 3,771.93'), labels that may wrap onto the line above. Rows are kept only when they have the same number of figures as the
    table's other rows, and the table is shown only when the header names exactly that many periods."""
    for i, t in enumerate(pages):
        if _is_index_page(t) or not re.search(r"Particulars?\s+Units?|KPIs?\s+Units?|Key\s+Performance\s+Indicators?\s+Units?", _FLAT(t), re.I):
            continue
        if re.search(r"Our\s+Compan\s*y|Listed\s+Peers", _FLAT(t)):                  # a peer comparison
            continue
        if not any(re.search(r"Key\s+Performance\s+Indicators", _FLAT(pages[j])) for j in (i - 1, i, i + 1) if 0 <= j < len(pages)):
            continue                                                                   # some other 'Particulars / Units' table (Swara p319: subsidiaries)
        lines = [_FLAT(x).strip() for j in (i, i + 1) if j < len(pages) for x in pages[j].split("\n")]
        start = next((k for k, ln in enumerate(lines) if re.search(r"Particulars?|KPIs?", ln) and re.search(r"Units?", ln, re.I)), 0)
        head = " ".join(lines[start:start + 8])
        heads = [re.sub(r"\s+", " ", h) for h in _KHEAD.findall(head)]
        rows, buf = [], []
        for ln in lines[start + 1:]:
            m = _KROW_A.match(ln)
            label = None
            if m:
                label, unit, tail = m.group("label"), m.group("unit"), m.group("nums")
            else:
                mb = _KROW_B.match(ln)
                if mb and buf:
                    label, unit, tail = " ".join(buf), mb.group("unit"), mb.group("nums")
            if label is not None:
                vals = _cells(tail)
                label = re.sub(r"\s*(?:\(\d+\)|\*)+\s*", " ", label).strip()
                label = re.sub(r"(?<=[A-Za-z%])\d{1,2}$", "", label).strip()           # a footnote number glued to the label ("Margin7")
                label = re.sub(r"\s*%$", "", label).strip() if re.search(r"[A-Za-z]{3}.*%$", label) and unit.strip() == "%" else label
                if vals is not None and re.search(r"[A-Za-z]{3}", label):
                    rows.append({"n": len(rows) + 1, "label": label[:90], "unit": unit.strip(), "values": vals, "as_printed": ((" ".join(buf) + " ") if not m and buf else "") + ln[:150]})
                buf = []
            elif re.search(r"\d", ln) and not re.match(r"^\(?\d+\)", ln):
                buf = []
            elif len(ln) <= 90 and not re.match(r"^(?:Financial|Operational|Non-?financial)\s+KPIs?$", ln, re.I):
                buf = (buf + [ln])[-3:]
            else:
                buf = []
            if re.match(r"^(?:Notes?|Explanation|Comparison)\b", ln, re.I) and len(rows) >= 3:
                break
        if not rows:
            continue
        modal = max({len(r["values"]) for r in rows}, key=lambda c: sum(len(r["values"]) == c for r in rows))
        rows = [r for r in rows if len(r["values"]) == modal]
        if len(rows) >= 3 and len(heads) == modal:
            for k, r in enumerate(rows, 1):
                r["n"] = k
            return {"status": "read", "page": i + 1, "periods_printed": heads, "rows": rows}
    return None


# ---------------------------------------------------------------- management's reasons
_MDA = r"MANAGEMENT[’']?S\s+DISCUSSION\s+AND\s+ANALYSIS\s+OF\s+FINANCIAL\s+CONDITION"
_ITEMS = [("total_income", r"Total\s+income"), ("revenue", r"Revenue\s+from\s+operations"), ("other_income", r"Other\s+income"), ("materials", r"Cost\s+of\s+(?:raw\s+)?materials?"),
          ("employee", r"Employee\s+benefits?\s+expenses?"), ("finance", r"Finance\s+costs?"), ("other_expenses", r"Other\s+expenses"),
          ("total_expenses", r"Total\s+expenses"), ("pbt", r"Profit\s+before\s+tax"), ("profit", r"(?:Restated\s+)?(?:Profit|Loss)\s+for\s+the\s+(?:year|period)|(?:Restated\s+)?profit\s+after\s+tax"),
          ("depreciation", r"Depreciation")]
_MOVE = re.compile(r"\b(increased|decreased|grew|declined|rose|fell|reduced)\b\s+(?:by\s+)?(?:(?:₹\s*[\d,.]+\s*(?:million|crore|lakhs?)\s*,?\s*or\s*)?(\d[\d,]*(?:\.\d+)?)\s*%)?", re.I)
_REASON = re.compile(r"\b(?:primarily|mainly|largely|principally|partly)?\s*(?:due\s+to|on\s+account\s+of|owing\s+to|attributable\s+to|as\s+a\s+result\s+of|because\s+of)\b", re.I)
_PERIODS = re.compile(r"(?:Fiscal|Financial\s+Year|FY)\s*(\d{4}|\d{2})\s+to\s+(?:₹.{0,40}?\s+in\s+)?(?:Fiscal|Financial\s+Year|FY)\s*(\d{4}|\d{2})|"
                      r"(three|six|nine)\s+months?\s+(?:period\s+)?ended\s+(\w+\s+\d+,?\s*\d{4})\s+to\s+[^.]{0,60}?(?:three|six|nine)\s+months?\s+(?:period\s+)?ended\s+(\w+\s+\d+,?\s*\d{4})", re.I)


def _year(y):
    y = int(y)
    return y if y > 100 else 2000 + y


def management_reasons(pages):
    """For each line item and each comparison the discussion makes, the sentence that says what moved and why, as printed.
    Result: {'status','pages':[first,last],'rows':[{'item','change','pct','from','to','reason','page','quote'}]}. A sentence with a movement
    but no stated reason is kept with reason None, so the page shows 'no reason given' instead of an invented one."""
    starts = [i for i, t in enumerate(pages) if not _is_index_page(t) and re.search(_MDA, _FLAT(t[:260]), re.I) and t.count("....") < 5]
    if not starts:
        return {"status": "unread", "why": "The Management's Discussion section was not found."}
    best = max((_mda_from(pages, i) for i in starts), key=lambda r: len(r[0]))       # a cross-reference page also carries the heading
    rows, start, last = best
    if not rows:
        return {"status": "unread", "why": "No year-on-year movement sentences were found in the discussion."}
    return {"status": "read", "pages": [start + 1, last + 1], "rows": rows}


def _mda_from(pages, start):
    rows, seen = [], set()
    last = start
    for i in range(start, min(start + 40, len(pages))):
        for s in sentences(pages[i]):
            if len(s) > 900 or s.count("%") > 6:                  # a flattened table
                continue
            item = next((k for k, rx in _ITEMS if re.search(rf"^.{{0,70}}?(?<![\w])(?:Total\s+)?(?:{rx})\s*(?:\(\w+\))?\s*(?:for\s+[^,]{{0,40}},\s*)?(?:has\s+|have\s+)?(?:increased|decreased|grew|declined|rose|fell|reduced)\b", s[:200], re.I)), None)
            mv = _MOVE.search(s)
            if not item or not mv or re.search(r"\bsegment\b", s, re.I):
                continue
            per = _PERIODS.search(s)
            frm, to = ((_year(per.group(1)), _year(per.group(2))) if per and per.group(1) else (None, None))
            key = (item, s[:70])
            if key in seen:
                continue
            seen.add(key)
            rm = _REASON.search(s, mv.end())
            reason = (_quote(s[rm.end():].strip(" :,"), 420) if rm else None) or None
            rows.append({"item": item, "change": mv.group(1).lower(), "pct": float(mv.group(2).replace(",", "")) if mv.group(2) else None,
                         "reason": reason, "page": i + 1, "quote": _quote(s, 520)})
            last = i
    return rows, start, last


# ---------------------------------------------------------------- per-share series (Basis for Offer Price)
_YR = re.compile(r"^(?:(?:for the )?(?:financial )?year ended |as (?:on|at) )?(?:march 31, |31 march |fiscal (?:year )?|fy ?|financial year )"
                 r"(20\d\d)(?:-\d{2})?(?!\d)(?:\s*\((?:standalone|consolidated)\))?\*?\s+(\(?-?\d[\d,]*\.\d+\)?)(?:\s+(\(?-?\d[\d,]*\.\d+\)?))?(?:\s+\d)?\s*$", re.I)


def _sv(t):
    if t is None:
        return None
    return -float(t.strip("()-").replace(",", "")) if t.startswith(("(", "-")) else float(t.strip("()").replace(",", ""))


def _pg(i, raw, t, pages):
    """1-based page that holds this raw line: the page being scanned, or one of the next two."""
    if raw in t:
        return i + 1
    return next((j + 1 for j in (i + 1, i + 2) if j < len(pages) and raw in pages[j]), i + 1)


def per_share(pages):
    """Earnings per share (basic and diluted) and net asset value per share for each full year, as the Basis for Offer Price tables print them.
    A year row is read only when it is the whole line: year, one or two decimals, and at most a weight. Part-year rows are left out (not annualised).
    Needs at least two years of EPS; the rows come from one table on one page, so the years share a share count basis (bonus and splits restated)."""
    for i, t in enumerate(pages):
        if _is_index_page(t) or "Weight" not in t:
            continue
        eps, nav, section = {}, {}, None
        for raw in t.split("\n") + [x for j in (i + 1, i + 2) if j < len(pages) for x in pages[j].split("\n")]:
            line = _FLAT(raw).strip()
            if re.search(r"earnings?\s+per|\beps\b", line, re.I) and not _YR.match(line):
                section = "eps" if section != "nav_done" else section
            elif re.search(r"net\s+asset\s+value|\bnav\b", line, re.I) and not _YR.match(line):
                section = "nav"
            elif re.search(r"return\s+on\s+net\s*worth|\bronw\b|price\s*(?:/|to)\s*earning|\bp\s*/\s*e\b", line, re.I) and not _YR.match(line):
                section = None
            m = _YR.match(line)
            if m and section == "eps" and len(eps) < 5:
                y = int(m.group(1))
                a, b = _sv(m.group(2)), _sv(m.group(3)) if m.group(3) else None
                eps.setdefault(y, {"year": f"FY{y % 100:02d}", "basic": a, "diluted": b if b is not None else a, "page": _pg(i, raw, t, pages), "quote": line[:120]})
            elif m and section == "nav" and not m.group(3) and len(nav) < 5:
                y = int(m.group(1))
                nav.setdefault(y, {"year": f"FY{y % 100:02d}", "value": _sv(m.group(2)), "page": _pg(i, raw, t, pages), "quote": line[:120]})
        if len(eps) >= 2:
            return {"status": "read", "eps": [eps[y] for y in sorted(eps)], "nav": [nav[y] for y in sorted(nav)] if len(nav) >= 2 else [],
                    "note": "As printed in the Basis for Offer Price. Part-year figures are not shown because they are not annualised."}
    return {"status": "unread", "why": "The earnings per share table is not laid out as one row per year in a way code can read."}


# ---------------------------------------------------------------- gross profit as the company prints it
def gross_profit_lines(pages):
    """Candidate rows from KPI tables: a 'Revenue from operations' line and a 'Gross profit' line that follows it within eight lines with the
    same number of figures, and the margin line if there is one. Which period each column is stays open here: the caller keeps a column only when
    its revenue equals the revenue of one period in the statements (engines.financials.gross_profit_view)."""
    out = []
    num = r"((?:\(?-?\d[\d,]*(?:\.\d+)?\)?%?\*?\s+){2,12})"
    for i, t in enumerate(pages):
        if _is_index_page(t) or not re.search(r"Gross\s+Profit", t, re.I):
            continue
        lines = [_FLAT(x).strip() for x in t.split("\n")]
        for k in range(len(lines) - 1):
            if re.fullmatch(r"Revenue\s+from", lines[k], re.I):               # the label wrapped: "Revenue from" / "Operations1 10,937.25 ..."
                lines[k], lines[k + 1] = "", "Revenue from " + lines[k + 1]
        dm = re.search(r"Gross\s+Profit\s+(?:is|means)\s+[^.]{0,300}", _FLAT(t), re.I)
        definition = dm.group(0).strip() if dm else None
        for k, ln in enumerate(lines):
            m = re.match(r"^Revenue\s+from\s+operations\s*(?:\(\d{1,2}\)|\d{1,2})?\s+" + num + r"$", ln + " ", re.I)
            if not m:
                continue
            rev = _cells(m.group(1))
            for ln2 in lines[k + 1:k + 9]:
                g = re.match(r"^Gross\s+Profit\s*(?:\(\d{1,2}\)|\d{1,2})?\s+" + num + r"$", ln2 + " ", re.I)
                if g:
                    gp = _cells(g.group(1))
                    if rev and gp and len(rev) == len(gp):
                        out.append({"page": i + 1, "revenue": rev, "gross": gp, "quote": ln2[:160], "definition": definition})
                    break
    return out


# ---------------------------------------------------------------- revenue split (product, segment, geography), checked by arithmetic
_SPLIT_ROW = re.compile(r"^(?P<label>[A-Za-z][A-Za-z&,'’()/\-\. ]{1,70}?)\*?\^?\s+(?P<nums>(?:\(?-?[\d,]+(?:\.\d+)?\)?%?[*#^]?\s+){2,12})$")
_SPLIT_TOTAL = re.compile(r"^(?:total|revenue from operations|net revenue|total revenue)\b", re.I)
_SPLIT_SKIP = re.compile(r"\b(?:particulars|fiscal|period|year|months?|ended|as at|%|per cent|growth|margin|ratio|days|number of|no\. of|employees|customers|suppliers|capacity|utili[sz]ation)\b", re.I)


def revenue_splits(pages):
    """Tables that split revenue into rows (products, segments, geography) and add up: two or more printed rows whose columns sum to the printed
    'Total' row, in every column. The sum is the check that the rows are what they look like; whether the total is the revenue of one period is
    checked against the statements by the caller. Layouts with an amount and a share side by side (stride 2) and amounts alone (stride 1) are read.
    Rows whose labels wrap onto the line above are not read, so a table with wrapped labels yields nothing."""
    out, seen = [], set()
    for i, t in enumerate(pages):
        if _is_index_page(t) or not re.search(r"revenue|sales", t, re.I):
            continue
        lines = [_FLAT(x).strip() for x in t.split("\n")]
        k = 0
        while k < len(lines):
            rows, j = [], k
            while j < len(lines):
                m = _SPLIT_ROW.match(lines[j] + " ")
                if not m or not m.group("label")[0].isupper() or re.search(r"from operations", m.group("label"), re.I) and not _SPLIT_TOTAL.match(m.group("label")) \
                        or (_SPLIT_SKIP.search(m.group("label")) and not _SPLIT_TOTAL.match(m.group("label"))):
                    break
                vals = _cells(m.group("nums"))
                if vals is None or any(v is None for v in vals):
                    break
                rows.append((m.group("label").strip(" *^"), vals, lines[j]))
                j += 1
            if len(rows) >= 3 and _SPLIT_TOTAL.match(rows[-1][0]) and not any(_SPLIT_TOTAL.match(r[0]) for r in rows[:-1]):
                body, tot = rows[:-1], rows[-1]
                n = len(tot[1])
                if all(len(r[1]) == n for r in body):
                    for stride in ((2, 1) if n % 2 == 0 else (1,)):
                        cols = range(0, n, stride)
                        ok = all(abs(sum(r[1][c] for r in body) - tot[1][c]) <= max(0.6, 0.002 * abs(tot[1][c])) for c in cols) and any(tot[1][c] for c in cols)
                        if ok and stride == 2:                                   # the share column must add up to about 100 as well
                            ok = all(abs(sum(r[1][c + 1] for r in body) - 100) <= 1.5 for c in cols)
                        if ok and all(v >= 0 for r in body for v in r[1]):
                            key = (i, tuple(r[0] for r in body))
                            if key not in seen:
                                seen.add(key)
                                head = next((x for x in reversed(lines[max(0, k - 8):k]) if re.search(r"revenue|sales", x, re.I) and len(x) <= 140), None)
                                out.append({"page": i + 1, "heading": head, "stride": stride,
                                            "rows": [{"label": r[0][:60], "values": [r[1][c] for c in cols], "quote": r[2][:150]} for r in body],
                                            "total": {"label": tot[0], "values": [tot[1][c] for c in cols], "quote": tot[2][:150]}})
                            break
            k = max(j, k + 1)
    return out[:12]


def read_all(pages):
    return {"kpi": kpi_table(pages), "reasons": management_reasons(pages), "per_share": per_share(pages), "gross_lines": gross_profit_lines(pages), "splits": revenue_splits(pages)}


def backfill(conn, data_dir):
    """Adds the fin_extra reading to the latest finished run of every issue with a cached page file, without re-running the statements."""
    import glob
    import json
    done = []
    for r in conn.execute("SELECT symbol, id FROM analysis_run WHERE status='done' AND id IN (SELECT MAX(id) FROM analysis_run WHERE status='done' GROUP BY symbol)").fetchall():
        files = glob.glob(f"{data_dir}/ipos/{r['symbol'].lower()}/work/doc*/.pages_cache.json")
        if not files:
            continue
        d = json.load(open(files[0], encoding="utf-8"))
        pages = d["pages"] if isinstance(d, dict) and "pages" in d else d
        conn.execute("INSERT OR REPLACE INTO text_check(run_id, id, colour, value_text, reason, evidence_json, data_json) VALUES(?,?,?,?,?,?,?)",
                     (r["id"], "fin_extra", None, None, None, "[]", json.dumps(read_all(pages), ensure_ascii=False)))
        done.append(r["symbol"])
    conn.commit()
    return done
