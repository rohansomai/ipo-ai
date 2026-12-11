"""The offer itself, read from the prospectus by fixed rules (no AI).

Read when the prospectus is analysed (read_offer):
  - shares in issue before the offer, the fresh issue and the offer for sale, each as shares or rupees, whichever the
    prospectus states (a red herring prospectus leaves the other blank: [●]),
  - the promoter group's stake before the offer (SEBI's shareholding pattern table, row (A)),
  - the objects table: what the fresh money will be spent on.
Judged when the checklist is shown (price_items), because turning rupees into shares needs the price band, which is
often announced after the prospectus: the fresh / OFS split and the promoter stake after the offer."""
import re
from analysis.industry import business_sentences

from analysis.textchecks import _NEG, _flat, _quote, sentences

_UNIT = {"million": 1e6, "lakh": 1e5, "lakhs": 1e5, "crore": 1e7, "crores": 1e7}
_BLANK = r"\[\s*[^\]\d\s]?\s*\]"                 # [●], [•], [] or a private-use glyph
_NUM = r"\d[\d,]*(?:\.\d+)?"
_AMOUNT = rf"(?:₹|Rs\.?|INR)\s*(?P<amt>{_BLANK}|{_NUM})\s*(?P<unit>million|lakhs?|crores?)?"


def _num(t):
    return None if t is None or "[" in t else float(t.replace(",", ""))


def _part(text, kind):
    """{'shares', 'rupees'} for e.g. 'Fresh Issue of up to X Equity Shares ... aggregating up to ₹ Y million'.
    A blank ([●]) is None. Returns None when the phrase is not there."""
    m = re.search(rf"{kind}\s+of\s+(?:up\s*to\s+)?(?P<sh>{_BLANK}|{_NUM})\s+(?:fully\s+paid[- ]up\s+)?Equity\s+Shares"
                  rf".{{0,220}}?aggregating\s+(?:up\s*to\s+)?{_AMOUNT}", text, re.I)
    if not m:
        return None
    amt = _num(m["amt"])
    unit = _UNIT.get((m["unit"] or "").lower())
    return {"shares": _num(m["sh"]), "rupees": amt * unit if amt is not None and unit else None, "text": m.group(0)}


_NONE = {"shares": 0.0, "rupees": 0.0, "text": None}


def _capital_page(pages):
    for i, t in enumerate(pages):
        if re.search(r"authori[sz]ed\s+(?:equity\s+)?share\s+capital", t, re.I) and re.search(r"present\s+(?:offer|issue)", t, re.I):
            return i
    return None


def read_structure(pages):
    """Shares before the offer and the two parts of the offer, from the capital structure table (cover page as fallback)."""
    out = {"shares_before": None, "fresh": None, "ofs": None, "page": None}
    i = _capital_page(pages)
    sources = ([(i, _flat(pages[i]))] if i is not None else []) + [(k, _flat(pages[k])) for k in range(min(4, len(pages)))]
    for k, text in sources:
        if out["shares_before"] is None:
            m = re.search(rf"paid[- ]up\s+(?:equity\s+)?(?:share\s+)?capital.{{0,160}}?(?P<t>{_NUM})\s+(?:fully\s+paid[- ]up\s+)?Equity\s+Shares",
                          text, re.I)
            if m and _num(m["t"]) and _num(m["t"]) >= 1e5:
                out["shares_before"] = _num(m["t"])
        p = re.search(r"present\s+(offer|issue)", text, re.I)
        body = text[p.end():] if p else text
        end = re.search(r"(?:paid[- ]up\s+(?:share\s+)?capital\s+after|securities\s+premium)", body, re.I)
        body = body[: end.start()] if end else body[:3000]
        fresh, ofs = _part(body, r"Fresh\s+Issue"), _part(body, r"Offer\s+for\s+Sale")
        if fresh is None and ofs is None and p and p.group(1).lower() == "issue":
            fresh = _part(body, r"Issue")                                     # 'PRESENT ISSUE Issue of ... ': all new shares
        if fresh is None and ofs is None:
            continue
        if fresh is None and not re.search(r"fresh\s+issue", body, re.I):
            fresh = dict(_NONE)
        if ofs is None and not re.search(r"offer\s+for\s+sale", body, re.I):
            ofs = dict(_NONE)
        if fresh is not None and ofs is not None:
            out.update(fresh=fresh, ofs=ofs, page=k + 1)
            break
    return out


_PROMOTER_ROW = re.compile(r"\(A\)\s*Promoter\s*s?\s*(?:&|and)\s*Promoter\s*Group", re.I)
_PCT_CELL = re.compile(r"(?<![\d,.])(\d{1,3}(?:\.\d{1,2})?)\s*%|(?<![\d,.])(\d{1,3}\.\d{2})(?![\d,])")


def read_promoter_stake(pages):
    """(percent before the offer, page, quote) from row (A) of SEBI's shareholding pattern table.
    0 when the row is Nil, or when the cover says the company has no identifiable promoter."""
    for i, t in enumerate(pages[:4]):
        m = re.search(r"does\s+not\s+have\s+an?\s+identifiable\s+promoter", _flat(t), re.I)
        if m:
            return 0.0, i + 1, _flat(t)[max(0, m.start() - 60): m.end()]
    for i, t in enumerate(pages):
        text = _flat(t)
        m = _PROMOTER_ROW.search(text)
        if not m:
            continue
        row = text[m.end(): m.end() + 300]
        row = row[: re.search(r"\(B\)", row).start()] if re.search(r"\(B\)", row) else row
        if re.match(r"\s*(Nil|-)(\s+(Nil|-|0)){3,}", row, re.I):
            return 0.0, i + 1, text[m.start(): m.start() + 120]
        c = _PCT_CELL.search(row)
        if c:
            v = float(c.group(1) or c.group(2))
            if 0 < v <= 100:
                return v, i + 1, text[m.start(): m.start() + c.end() + (m.end() - m.start())]
    return None, None, None


# ---- objects of the offer ------------------------------------------------------------------------------------------

_AMT_END = re.compile(rf"(?<![\w.,])(?P<amt>\d{{1,3}}(?:,\d{{2,3}})+(?:\.\d{{1,2}})?|\d+\.\d{{2}}|(?!(?:19|20)\d\d\b)\d{{3,}}|{_BLANK})"
                      r"\s*(?:\(\d\)|[*#^$@]|\s)*$")
_SUB = re.compile(r"^(?:[a-z]\.|\([a-z]{1,4}\)|\(?[ivx]{1,4}\))\s", re.I)
# column headings, units, page numbers and a header repeated on the next page
_HEADER = re.compile(r"^(?:\(?\s*(?:₹|rs\.?|in\s)[^)]*\)?|amount.*|estimated.*|sr\.?\s*no\.?|s\.\s*no\.?|no\.?|sr\.?|"
                     r"(?:page\s*\|?\s*)?\d{1,4}|.*\bparticulars\b.*)$", re.I)
_GCP = re.compile(r"general\s+corporate\s+purposes?", re.I)
_KINDS = [("debt", r"re-?\s?pay|pre-?\s?pay|redemption"), ("acquisition", r"acquisition|inorganic"),
          ("capex", r"capital\s+expenditure|capex|machinery|equipment|setting\s+up|construction|facility|plant|project|expansion"),
          ("working capital", r"working\s+capital"), ("subsidiary", r"subsidiar")]


def objects_table(text):
    """Rows of the 'Particulars | Amount' table that ends with general corporate purposes:
    [(label, amount or None)], with the amount unit, or None when there is no such table here."""
    lines = [l.strip() for l in text.splitlines()]
    gcp = next((k for k, l in enumerate(lines) if _GCP.search(l) and (
        _AMT_END.search(l) or (k + 1 < len(lines) and re.match(r"(?:net\s+proceeds|total)", lines[k + 1], re.I)))), None)
    if gcp is None:
        return None
    heads = [k for k in range(gcp - 1, max(-1, gcp - 80), -1) if re.search(r"\bparticulars\b", lines[k], re.I)]
    if not heads:
        return None

    def first(k):
        return next((l for l in lines[k + 1: gcp + 1] if l and not _HEADER.match(l)), "")
    # a table split over two pages repeats its header: start after the header the numbering starts under
    head = next((k for k in heads if re.match(r"1\.?\s", first(k))), heads[0])
    around = " ".join(lines[max(0, head - 4): head + 3]).lower()
    unit = next((u for u in ("million", "lakh", "crore") if u in around), None)
    rows, acc = [], []
    for l in lines[head + 1: gcp + 1]:
        if not l or _HEADER.match(l):
            continue
        if re.match(r"\d{1,2}\.\s", l):
            acc = []                                     # a numbered row starts: drop the tail of the row before it
        m = _AMT_END.search(l)
        acc.append(l[: m.start()].strip() if m else l)
        if m:
            label = re.sub(r"^\d+\.?\s*", "", " ".join(a for a in acc if a)).strip(" :;")
            if label and not _SUB.match(label):
                rows.append((label, _num(m["amt"])))
            acc = []
    named = [r for r in rows if not _GCP.search(r[0])]
    return (rows, unit) if named else None


def _kind(label):
    return next((k for k, rx in _KINDS if re.search(rx, label, re.I)), "other")


_RELATED_LOAN = re.compile(r"(?:repay|prepay)\w*\b.{0,160}?\b(?:availed|obtained|taken|borrowed|received)\s+(?:from|by)\s+(?:our\s+|the\s+)?"
                           r"(?:promoters?|directors?|related\s+part(?:y|ies)|group\s+compan(?:y|ies)|promoter\s+group)", re.I)


_SINGLE_ROW = re.compile(r"Estimated\s+deployment\s+of\s+the\s+Net\s+Proceeds\s+in\s+(?:Fiscal|Financial\s+Year|FY)\s*\d{4}(?:-\d{2})?\s*(?:\d{1,2}\.\s*)?"
                         r"(?P<label>[A-Z][^\[\n]{12,420}?)\s*(?P<a>\[●\]|\d[\d,]*(?:\.\d+)?)\s+(?P<b>\[●\]|\d[\d,]*(?:\.\d+)?)\s*(?=\S)", re.S)


def single_object(pages, chapter):
    """A fresh issue with ONE object, as the lenders print it: a table of 'Particulars | Amount ... | Estimated deployment ...' with a single
    numbered row whose amounts are still [●] (fixed once the price is). Read only when the chapter's table has exactly one row, the row is
    not 'general corporate purposes', and it names no loan to insiders or unidentified acquisition (those are the Red and Amber cases)."""
    if chapter is None:
        return None
    for j in range(chapter, min(chapter + 6, len(pages))):
        flat = re.sub(r"\s+", " ", pages[j])
        m = _SINGLE_ROW.search(flat)
        if not m:
            continue
        label = m.group("label").strip(" :;")
        label = re.sub(r"^\d{1,2}\.\s*", "", label)
        after = flat[m.end(): m.end() + 40]
        if re.match(r"\s*2\.\s", after) or _GCP.search(label) or len(label) < 15:
            return None                                     # more than one row, or a shape we do not know: leave it unread
        value = "One object: " + (label if len(label) <= 140 else label[:137].rsplit(" ", 1)[0] + "...") + "; amount fixed once the price is set"
        ev = [{"page": j + 1, "quote": _quote(f"{label} {m.group('a')} {m.group('b')}", 400)}]
        if re.search(r"promoter|director|related\s+part|group\s+compan", label, re.I) and re.search(r"repay|prepay|loan|borrow", label, re.I):
            return {"id": "use_of_proceeds", "colour": "Red", "value_text": value,
                    "reason": "The single object repays loans from the promoters or their related parties: the money goes back to insiders, not into the business.", "evidence": ev}
        if re.search(r"unidentified|inorganic", label, re.I):
            return {"id": "use_of_proceeds", "colour": "Amber", "value_text": value,
                    "reason": "The single object is acquisitions not yet identified: you cannot see what it will buy.", "evidence": ev}
        return {"id": "use_of_proceeds", "colour": "Green", "value_text": value,
                "reason": "The prospectus names one specific object (for a lender, adding to its capital so it can lend more). The amount is not printed yet.",
                "evidence": ev}
    return None


def check_use_of_proceeds(pages, structure):
    fresh = structure.get("fresh")
    if fresh is not None and fresh["shares"] == 0 and fresh["rupees"] == 0:
        return {"id": "use_of_proceeds", "colour": None, "value_text": "No fresh issue",
                "reason": "The whole offer is existing shareholders selling: the company raises no money, so there is nothing to spend.",
                "evidence": [{"page": structure["page"], "quote": _quote(structure["ofs"]["text"] or "")}] if structure.get("page") else []}
    found = None
    for i, t in enumerate(pages):
        if i < 10:
            continue                                     # cover and contents pages
        tab = objects_table(pages[i - 1] + "\n" + t)       # the table may start on the page before
        if tab:
            found = (i, tab)
            break
    if not found:
        chapter = next((k for k, t in enumerate(pages) if k > 30 and re.search(r"net\s+proceeds", t, re.I)
                        and re.search(r"^\s*objects\s+of\s+the\s+(?:offer|issue)\s*$", t, re.I | re.M)), None)
        one = single_object(pages, chapter)
        if one:
            return one
        return {"id": "use_of_proceeds", "colour": None, "value_text": None,
                "reason": "The table of objects (what the money is for) could not be read by code.",
                "evidence": [{"page": chapter + 1, "quote": _quote(re.split(r"(?i)objects\s+of\s+the\s+(?:offer|issue)", pages[chapter], 1)[-1])}]
                if chapter is not None else []}
    i, (rows, unit) = found
    named = [(l, a) for l, a in rows if not _GCP.search(l)]
    total = sum(a for _, a in named if a)
    by = {}
    for l, a in named:
        by[_kind(l)] = by.get(_kind(l), 0) + (a or 0)
    parts = ", ".join(f"{k} {v / total:.0%}" for k, v in sorted(by.items(), key=lambda kv: -kv[1]) if v) if total else ""
    scale = _UNIT.get((unit or "") + ("s" if unit == "lakh" else ""), None) or _UNIT.get(unit or "", None)
    crore = f" of ₹{total * scale / 1e7:,.0f} crore named" if total and scale else ""
    value = f"{parts}{crore}; general corporate purposes not yet fixed" if parts else None
    window = "\n".join(pages[i: i + 25])
    related = [s for s in sentences(window) if _RELATED_LOAN.search(s) and not _NEG.search(s)]
    labels_related = [l for l, _ in named if re.search(r"promoter|director|related\s+part", l, re.I) and by.get("debt") and _kind(l) == "debt"]
    unidentified = any(re.search(r"unidentified|inorganic", l, re.I) for l, _ in rows) or bool(
        re.search(r"unidentified\s+acquisitions?", window, re.I))
    ev = [{"page": i + 1, "quote": _quote("; ".join(f"{l}: {'[●]' if a is None else f'{a:,.2f}'}" for l, a in rows), 400)}]
    if labels_related or related:
        quote = labels_related[0] if labels_related else related[0]
        page = i + 1 if labels_related else i + 1 + next(k for k, p in enumerate(pages[i: i + 25]) if _flat(quote)[:60] in _flat(p))
        return {"id": "use_of_proceeds", "colour": "Red", "value_text": value,
                "reason": "Part of the money repays loans from the promoters or their related parties: it goes back to insiders, not into the business.",
                "evidence": ev + [{"page": page, "quote": _quote(quote)}]}
    if unidentified:
        return {"id": "use_of_proceeds", "colour": "Amber", "value_text": value,
                "reason": "Part of the money is for acquisitions not yet identified: you cannot see what it will buy.", "evidence": ev}
    return {"id": "use_of_proceeds", "colour": "Green", "value_text": value,
            "reason": "Every named object is specific (debt, a plant, working capital and so on). General corporate purposes are capped at 25% by SEBI.",
            "evidence": ev}


# ---- per-share figures the prospectus prints itself ("Basis for Offer Price") -----------------------------------------
# Used only as a cross-check on the share count the valuation relies on (Phase 7a): the printed EPS is the number the peer
# table's P/E is built on, so a P/E that disagrees with it is not comparable and must not be shown.

_NUMC = r"\(?-?\d[\d,]*\.\d+\)?"
_YROW = re.compile(rf"^(?:(?:for the )?(?:financial )?year ended |as (?:on|at) )?(?:march 31, |31 march |fiscal (?:year )?|fy ?|financial year )"
                   rf"(?P<y>20\d\d)(?:-(?P<y2>\d{{2}}))?(?!\d)(?:\s*\((?:standalone|consolidated)\))?[^\d(\-]{{0,30}}?(?P<a>{_NUMC})(?:\s+(?P<b>{_NUMC}))?", re.I)
_SECTION = [("eps", re.compile(r"earnings?\s+per|\beps\b", re.I)), ("ronw", re.compile(r"return\s+on\s+net\s*worth|\bronw\b", re.I)),
            ("nav", re.compile(r"net\s+asset\s+value|\bnav\b", re.I)),
            ("pe", re.compile(r"price\s*(?:/|to)\s*earning|\bp\s*/\s*e\b", re.I))]


def _signed(t):
    if t is None:
        return None
    neg = t.startswith("(") or t.startswith("-")
    v = float(t.strip("()-").replace(",", ""))
    return -v if neg else v


def read_basis(pages):
    """{'eps_basic', 'eps_diluted', 'eps_year', 'eps_page', 'eps_quote', 'nav', 'nav_year', 'nav_page', 'nav_quote'} for the latest
    twelve-month year printed in the Basis for Offer Price tables. Missing parts are None."""
    cands = {"eps": [], "nav": []}
    for pn, text in enumerate(pages, 1):
        if not text or "Weighted" not in text or not re.search(r"basic\s+(?:(?:and|&)\s+diluted\s+)?(?:eps|earnings?)", text, re.I):
            continue
        if not re.search(r"\bBasic\b", text) or not re.search(r"\bDiluted\b", text, re.I):
            continue
        section = None
        for raw in text.split("\n"):
            line = re.sub(r"\s+", " ", raw).strip()
            for name, rx in _SECTION:
                if rx.search(line) and not _YROW.match(line):
                    section = name
            m = _YROW.match(line)
            if not m or section not in cands:
                continue
            year = 2000 + int(m["y2"]) if m["y2"] else int(m["y"])
            a, b = _signed(m["a"]), _signed(m["b"])
            if section == "eps":
                cands["eps"].append((year, pn, line, a, b if b is not None else a))
            elif section == "nav" and b is None:
                cands["nav"].append((year, pn, line, a, None))
    out = {"eps_basic": None, "eps_diluted": None, "eps_year": None, "eps_page": None, "eps_quote": None,
           "nav": None, "nav_year": None, "nav_page": None, "nav_quote": None}
    if cands["eps"]:
        year, pn, line, a, b = max(cands["eps"], key=lambda c: (c[0], -c[1]))
        out.update(eps_basic=a, eps_diluted=b, eps_year=year, eps_page=pn, eps_quote=line[:160])
    if cands["nav"]:
        year, pn, line, a, _ = max(cands["nav"], key=lambda c: (c[0], -c[1]))
        out.update(nav=a, nav_year=year, nav_page=pn, nav_quote=line[:160])
    return out


_PEER_HEAD = re.compile(r"industry\s+peer\s+group\*?\s*(?:p\s*/\s*e)", re.I)
_PEER_NONE = re.compile(r"(?:no|not|do not perceive any|none)[^.]{0,80}listed (?:compan|peer)|not possible to provide an industry comparison|no listed compan", re.I)
_PEER_ROW = lambda label: re.compile(rf"{label}[^\d\n]{{0,30}}?({_NUM})", re.I)       # noqa: E731


def read_peers(pages):
    """The prospectus' own summary of listed peers' P/E: highest, lowest and average (or composite / median).
    Returns {"found": False, "none_comparable": bool} when absent. Peers are chosen by the company, so this is shown as 'the
    prospectus' peers' and never as a sector median."""
    for n, raw in enumerate(pages, 1):
        text = re.sub(r"[ \t]+", " ", raw)
        m = _PEER_HEAD.search(text)
        if not m:
            continue
        window = text[m.end():m.end() + 1400] + " " + re.sub(r"[ \t]+", " ", pages[n] if n < len(pages) else "")[:900]
        window = window[:1800]
        hi, lo = _PEER_ROW("highest").search(window), _PEER_ROW("lowest").search(window)
        av = re.search(rf"(?:average|median|(?:industry )?composite)[^\d\n]{{0,30}}?({_NUM})", window, re.I)
        if hi and lo:
            kind = re.search(r"average|median|composite", av.group(0), re.I).group(0).lower() if av else None
            return {"found": True, "none_comparable": False, "page": n, "high": _num(hi.group(1)), "low": _num(lo.group(1)),
                    "mid": _num(av.group(1)) if av else None, "mid_kind": kind,
                    "quote": re.sub(r"\s+", " ", window[:260]).strip()}
        if _PEER_NONE.search(window[:700]):
            return {"found": False, "none_comparable": True, "page": n,
                    "quote": re.sub(r"\s+", " ", window[:300]).strip()}
    for n, raw in enumerate(pages, 1):                       # no summary table: the comparison section may say there is nobody to compare with
        text = re.sub(r"[ \t]+", " ", raw)
        m = re.search(r"comparison (?:of accounting ratios )?with listed industry peers\s*(.{0,250})", text, re.I | re.S)
        if m and _PEER_NONE.search(m.group(1)):
            return {"found": False, "none_comparable": True, "page": n, "quote": re.sub(r"\s+", " ", m.group(1)).strip()}
    return {"found": False, "none_comparable": False}


# ---- lender KPIs: printed rows with one value per reporting date --------------------------------------------------------
def _loose(*words):
    """Regex that finds the words even when the PDF broke them across lines ('Retur n on Net Worth')."""
    return "|".join(r"\s*".join(re.escape(c) for c in w) for w in words)


_PT_COLS = [("revenue", _loose("revenue", "totalincome", "turnover") + r"|\bsales\b"), ("fv", _loose("facevalue", "f.v.")),
            ("price", _loose("closingprice", "closingmarketprice", "marketprice", "shareprice") + r"|\bcmp\b"),
            ("pe", r"p\s*/\s*e\b|" + _loose("price/earnings")), ("pb", r"p\s*/\s*b\b|" + _loose("price/book")),
            ("eps", r"(?<![a-z])eps(?![a-z])|" + _loose("earningspershare")), ("ronw", r"ronw|" + _loose("returnonnetworth")),
            ("nav", r"\bnav\b|" + _loose("netassetvalue", "bookvalue")), ("pat", r"\bpat\b|" + _loose("profitaftertax")), ("mcap_rev", _loose("marketcapitalisation", "marketcapitalization")),
            ("networth", r"(?<!on\s)(?<!ronw\s)\bnet\s*worth\b(?!\s*\()")]
_PT_TOK = r"(?:\(?-?\d[\d,]*(?:\.\d+)?[x%]?\)?[x%]?|N\.?\s?A\.?|nil|-|\[\s*[●•]?\s*\])[*#^@$]*"
_PT_UNIT = [(re.compile(r"₹?\s*(?:in\s*)?lakhs?", re.I), 1e5), (re.compile(r"₹?\s*(?:in\s*)?crores?", re.I), 1e7), (re.compile(r"₹?\s*(?:in\s*)?millions?", re.I), 1e6)]


def _pt_val(tok):
    t = tok.strip("*#^@$ ")
    if re.fullmatch(r"N\.?\s?A\.?|nil|-+|\[\s*[●•]?\s*\]", t, re.I):
        return None
    neg = t.startswith("(") and t.endswith(")")
    v = _num(t.strip("()x%"))
    return -v if neg and v is not None else v


def read_peer_table(pages):
    """The prospectus' table 'Comparison of accounting ratios with listed industry peers': one row per company with revenue, face value, price,
    P/E, EPS, RoNW and net asset value as printed. Column order is taken from the header, so tables that put the columns in another
    order still read; a table that does not give exactly the columns we know is left unread rather than guessed."""
    for n, raw in enumerate(pages, 1):
        if n < 60:
            continue
        for head_m in re.finditer(r"(?i)name\s+of\s+(?:the\s+)?(?:company|peer)|(?m:^\s*companies\s*$)|\bparticulars\b[^\n]{0,60}(?:standalone|consolidated|face)", raw):
            got = _peer_table_at(pages, n, raw, head_m)
            if got:
                return got
    return {"found": False}


def _peer_name(s):
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"(?i)^.*?(?:in\s+(?:million|lakhs?|crores?)|basis|per\s+(?:equity\s+)?share|\(\s*\u20b9[^)]*)\)\s*", "", s)
    s = re.sub(r"(?i)\b(?:consolidat\s*ed|standalon\s*e)\b", "", s)
    s = re.sub(r"(?<=[a-z]) s\b", "s", s)
    s = re.sub(r"(?i)^(?:listed\s+(?:industry\s+)?peers?|peers?(?:\s+group)?)\s+", "", s.strip())
    return re.sub(r"\s+", " ", s).strip()


def _peer_ok(rec):
    """price / P/E should be the diluted EPS (a column mix-up shows here); None when a figure is missing."""
    p, pe, eps = rec.get("price"), rec.get("pe"), rec.get("eps_diluted")
    if not (p and pe and eps) or pe <= 0 or eps <= 0:
        return None
    return abs(p / pe - eps) / eps <= 0.06


def _peer_table_at(pages, n, raw, head_m):
    region = raw[head_m.start():]
    skip = head_m.end() - head_m.start()
    first_num = re.search(r"\d[\d,]*\.\d{2}|\[\s*[●•]?\s*\]|\bN\.?A\.?\b", region[skip:])
    if not first_num or first_num.start() > 1600:
        return None
    hdr_at = skip + first_num.start()
    header = re.sub(r"\s+", " ", region[:hdr_at])
    need = {k: rx for k, rx in _PT_COLS}
    if not all(re.search(need[k], header, re.I) for k in ("fv", "pe", "ronw")):
        return None
    found = []
    for key, rx in _PT_COLS:
        for m in re.finditer(rx, header, re.I):
            if key == "networth" and re.search(r"(?:return\s*on|ronw)\s*$", header[max(0, m.start() - 14):m.start()], re.I):
                continue
            found.append((m.start(), key))
            break
    cols = []
    for _, key in sorted(found):
        if key == "eps":
            both = re.search(_loose("basic"), header, re.I) and re.search(_loose("diluted"), header, re.I) and not re.search(r"basic\s*(?:&|and|/)\s*diluted", header, re.I)
            cols += ["eps_basic", "eps_diluted"] if both else ["eps_diluted"]
        else:
            cols.append(key)
    if len(cols) < 5:
        return None
    body = region[skip:] + "\n" + (pages[n] if n < len(pages) else "")
    stop = re.search(r"(?im)^\s*(?:notes?\b|source\b|\*+\s*(?:as|source|the|closing|all|bhagya)\b)", body[hdr_at - skip + 40:])
    body = re.sub(r"\s+", " ", body[: hdr_at - skip + 40 + stop.start()] if stop else body[:5000])
    has_label = bool(re.search(r"(?i)listed\s+(?:industry\s+)?peers?|peer\s+group|\bpeers\b", body))
    row = re.compile(rf"(?P<name>[A-Za-z][A-Za-z&'’.()\- ]*?[A-Za-z.)])[*#^@]*\s+(?:(?P<basis>Standalone|Consolidated)\s+)?(?P<nums>(?:{_PT_TOK}\s+){{{len(cols) - 1}}}{_PT_TOK})(?=\s|$)")
    rows, company = [], None
    for m in row.finditer(body):
        name = _peer_name(m["name"])
        vals = [_pt_val(x) for x in re.findall(_PT_TOK, m["nums"])]
        if len(vals) != len(cols):
            continue
        rec = dict(zip(cols, vals))
        rec["name"] = name
        rec["basis"] = (m["basis"] or "").lower() or None
        if company is None and not rows and (re.match(r"(?i)(?:our\s+)?company\b|our\s+company", name) or has_label):
            company = rec
        elif not re.match(r"(?i)our\s+company", name):
            rows.append(rec)
    if not rows:
        return None
    for r in rows:
        r["check"] = _peer_ok(r)
    unit = next((u for rx, u in _PT_UNIT if rx.search(header)), None)
    months = "January February March April May June July August September October November December".split()
    dm = re.search(r"(" + "|".join(_loose(x.lower()) for x in months) + r")\s*(\d{1,2}),?\s*(\d{4})", header, re.I)
    price_date = re.sub(r"\s+", "", dm.group(1)).capitalize() + f" {dm.group(2)}, {dm.group(3)}" if dm else None
    return {"found": True, "page": n, "columns": cols, "unit": unit, "price_date": price_date,
            "company": company, "peers": rows}


_LENDER = [
    ("gnpa", "Gross NPA", "%", r"gross\s+(?:npa|non[- ]performing assets?)(?:\s+ratio)?|gnpa|gross stage 3(?: loans?| assets?)?(?: ratio)?|gross carrying amount\s*[–-]\s*loans\s*[–-]\s*stage 3"),
    ("nnpa", "Net NPA", "%", r"net\s+(?:npa|non[- ]performing assets?)(?:\s+ratio)?|nnpa|net stage 3(?: loans?| assets?)?(?: ratio)?|net carrying amount\s*[–-]\s*loans\s*[–-]\s*stage 3"),
    ("crar", "Capital adequacy (CRAR)", "%", r"capital adequacy ratio|crar|capital to risk[- ]weighted assets? ratio"),
    ("aum", "Assets under management", "₹ million", r"(?:total )?aum|assets under management|loans\s*\(aum\)"),
    ("nim", "Net interest margin", "%", r"net interest margin|nim"),
    ("cti", "Cost to income", "%", r"cost[- ]to[- ]income(?: ratio)?"),
]
_LNUM = r"(?!\(\d{1,2}\)(?:\s|$))\(?-?[\d,]+(?:\.\d+)?\)?\s*%?"
_DATE = re.compile(r"(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),?\s*(\d{4})")


def read_lender_kpis(pages):
    """Rows like 'Gross NPA Ratio (1) 1.93% 2.17% 2.10% ...' with the reporting dates found just above them. The lender's own wording
    is kept (Stage 3 for NPA at some lenders). The first page with a row of 3 or more values wins."""
    out = {}
    for key, label, unit, rx in _LENDER:
        row = re.compile(rf"^(?:total )?(?:{rx})(?:\s|\(\d+\)|\((?:%|in [^)]*|₹[^)]*)\)|\*)*((?:{_LNUM}\s*){{3,}})$", re.I)
        for n, raw in enumerate(pages, 1):
            lines = [re.sub(r"\s+", " ", ln).strip() for ln in raw.split("\n")]
            for i, l in enumerate(lines):
                m = row.match(l)
                if not m or len(l) > 170:
                    continue
                if (unit == "%") != (l.count("%") >= 3 or "(in %)" in l):
                    continue                    # a percentage metric needs percentages (not the rupee amount row); AUM needs none
                vals = [_signed(v.replace("%", "").strip()) if v.strip().startswith("(") else _num(v.replace("%", "").strip())
                        for v in re.findall(_LNUM, m.group(1))]
                vals = [v for v in vals if v is not None]
                if len(vals) < 3:
                    continue
                # the prospectus lists the latest period first, then the same period a year earlier, then full years latest first
                names = ["Latest period", "Same period a year earlier", "Latest full year", "A year before", "Two years before"]
                out[key] = {"label": label, "unit": unit, "as_printed": l[:120], "page": n, "values": vals,
                            "periods": names if len(vals) == 5 else None}
                break
            if key in out:
                break
    _lender_siblings(pages, out)
    return out


# Net interest income and return on equity. (Credit cost and return on assets are printed only for the industry peers, never for the company.) The industry chapter prints the same labels for other lenders (InCred p225 lists Credila,
# Avanse and Auxilo), so a row counts only when it sits on a page that also prints the company's own net interest margin row (the values already
# read above), and when it has exactly the five period columns. Anything else stays unread.
_SIBLINGS = [("nii", "Net interest income", "₹ million", r"net\s+interest\s+income(?:\s+on\s+loans)?"),
             ("roe", "Return on equity", "%", r"return\s+on\s+equity(?:\s*\(\s*[“\"]?ro[e]?[”\"]?\s*\))?|roe")]


def _lender_siblings(pages, out):
    nim = (out.get("nim") or {}).get("values")
    if not nim or len(nim) < 5:
        return
    nim_row = re.compile(r"^(?:\d{1,2}\s+)?net\s+interest\s+margin(?:\s|\(\d+\)|\([A-Z]\s*=\s*[^)]*\)|\((?:%|in [^)]*)\)|\*|%|\d{1,2}\s+percentage)*((?:" + _LNUM + r"\s*){3,})$", re.I)
    for key, label, unit, rx in _SIBLINGS:
        row = re.compile(rf"^(?:\d{{1,2}}\s+)?(?:{rx})(?:\s|\(\d+\)|\([A-Z]\s*=\s*[^)]*\)|\((?:%|in [^)]*|₹[^)]*)\)|\*)*((?:{_LNUM}\s*){{3,}})$", re.I)
        for n, raw in enumerate(pages, 1):
            lines = [re.sub(r"\s+", " ", ln).strip() for ln in raw.split("\n")]
            near = lines + [re.sub(r"\s+", " ", ln).strip() for j in (n - 2, n) if 0 <= j < len(pages) for ln in pages[j].split("\n")]   # the page before and after
            vals_nim = []
            for l in near:
                m = nim_row.match(l)
                if m:
                    vals_nim.append([_signed(v.replace("%", "").strip()) if v.strip().startswith("(") else _num(v.replace("%", "").strip())
                                     for v in re.findall(_LNUM, m.group(1))])
            if not any(len(v) >= 5 and v[:5] == nim[:5] for v in vals_nim):
                continue
            for l in lines:
                m = row.match(l)
                if not m or len(l) > 170 or (unit == "%") != (l.count("%") >= 3 or "(in %)" in l):
                    continue
                vals = [_signed(v.replace("%", "").strip()) if v.strip().startswith("(") else _num(v.replace("%", "").strip()) for v in re.findall(_LNUM, m.group(1))]
                if len(vals) == 5 and None not in vals:
                    out[key] = {"label": label, "unit": unit, "as_printed": l[:120], "page": n, "values": vals,
                                "periods": ["Latest period", "Same period a year earlier", "Latest full year", "A year before", "Two years before"]}
                    break
            if key in out:
                break


_CELL = r"(?:\[\s*[●•]?\s*\]|N\.?\s?A\.?)(?:\s*times)?"
_WACA_CELLS = re.compile(rf"(?P<val>N\.?\s?A\.?|Not\s+applicable|Nil|(?<![\(\d.,])\d[\d,]*(?:\.\d+)?)\s*[#*@^]*\s*{_CELL}[#*@^\s]*{_CELL}", re.I)


def read_waca(pages):
    """The weighted average cost of acquisition (WACA) table. Each row ends in two cells (Floor Price, Cap Price: '[●] [●]' or
    'N.A. N.A.'), so the value is the token just before them. Rows are classified by their words: primary issuances, secondary
    transactions, or the fallback 'last five transactions in three years' used when there were none in 18 months. Value 'na' means the
    prospectus says there were none; {} means no table was found."""
    for n, raw in enumerate(pages, 1):
        text = re.sub(r"\s+", " ", raw)
        head = re.search(r"weighted average cost of acquisition|\bWACA\b", text, re.I)
        for head in re.finditer(r"(?:past|types? of)[ a-z/()]*transactions?\s*(?:\(\w\))?\s*(?:weighted average cost|waca)", text, re.I):
            if not re.search(r"cap price", text[head.start():head.start() + 500], re.I):
                continue
            seg = text[head.end():head.end() + 2500]
            out = {"page": n, "primary": "none", "secondary": "none", "last5": "none", "last5_primary": "none", "last5_secondary": "none"}
            pos, rows = 0, 0
            for m in _WACA_CELLS.finditer(seg):
                label = seg[pos:m.start()].lower()
                if len(label) > 330 or rows >= 4:
                    break
                pos = m.end()
                t = m.group("val")
                v = "na" if re.match(r"n|not|nil", t, re.I) else _num(t)
                has_p, has_s = "primary" in label, "secondary" in label
                five = bool(re.search(r"last (?:five|5)|five primary|5 primary", label))
                key = (("last5_primary" if has_p and not has_s else "last5_secondary" if has_s and not has_p else "last5") if five
                       else "last5" if has_p and has_s else "secondary" if has_s else "primary" if has_p else None)
                if key:
                    out[key] = v
                    rows += 1
            if rows:
                out["quote"] = seg[:320].strip()
                return out
    return {}


_NEG = re.compile(r"none of the[^.]{0,140}?(?:pledged|encumbered|encumbrance)|\bno (?:pledge|encumbrance)|(?:are|have|has|is) not (?:been )?(?:pledged|encumbered)", re.I)
_QUALIFIED = re.compile(r"\bexcept\b|other than|save as|apart from", re.I)


def read_pledge(pages):
    """Promoter shares pledged or encumbered: 'none' when the prospectus says so in a sentence about the promoter, 'present' when a
    sentence about the promoter's pledge carries no denial (the page and sentence are kept for the reader to check)."""
    first_pos = None
    for n, raw in enumerate(pages, 1):
        text = re.sub(r"\s+", " ", raw)
        for m in re.finditer(r"[^.]{0,260}\b(?:pledged|pledge of|encumbered|encumbrance|non-disposal undertaking)\b[^.]{0,200}\.", text, re.I):
            sent = m.group(0).strip()
            if not re.search(r"promoter", sent, re.I) or re.search(r"risk|may |could |would |should |minimum promoter", sent, re.I):
                continue
            if _NEG.search(sent) and not _QUALIFIED.search(sent):
                return {"status": "none", "page": n, "quote": sent[:300]}
            if _NEG.search(sent):
                first_pos = first_pos or {"status": "qualified", "page": n, "quote": sent[:300]}
                continue
            if first_pos is None and re.search(r"\d", sent) and not re.search(r"pledged shares are not being considered", sent, re.I):
                first_pos = {"status": "present", "page": n, "quote": sent[:300]}
    return first_pos or {"status": "unread"}


_CL_UNIT = [(re.compile(r"in\s+lakhs?|lakhs", re.I), 1e5), (re.compile(r"in\s+crores?|crores?", re.I), 1e7),
            (re.compile(r"in\s+millions?|million", re.I), 1e6)]
_CL_LINE = re.compile(rf"^\s*(?P<label>[A-Za-z(][^\n]*?[A-Za-z)*#^\]])\s*(?:\(?[ivx]+\)\s*)?[:\-]?\s+(?P<val>{_NUM}|Nil|-+)(?:\s+(?:{_NUM}|Nil|-+)%?){{0,5}}\s*$")
_CL_BAD = re.compile(r"\b(?:january|february|march|april|may|june|july|august|september|october|november|december|fiscal|page|year|period|ended|as at|as of)\b|[\u201c\u201d\"]", re.I)


def _short(s, n=120):
    s = re.sub(r"\s+", " ", s).strip(" :-")
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + "…"


def read_contingent(pages):
    """Contingent liabilities from the 'CONTINGENT LIABILITIES' section (all capitals, followed by a table): each line's latest-period
    amount and the printed total (or the sum of the lines when no total is printed). Amounts are stored in rupees crore."""
    for n, raw in enumerate(pages, 1):
        m = re.search(r"(?m)^[ \t]*(?:SUMMARY OF |DETAILS OF )?CONTINGENT LIABILIT(?:Y|IES)[ \t]*$", raw)
        if not m:
            continue
        body = re.sub(r"(\d),\s+(\d{3})", r"\1,\2", raw[m.end(): m.end() + 3500])
        if not re.search(r"particulars", body, re.I):
            continue
        head = body[:600]
        unit = next((u for rx, u in _CL_UNIT if rx.search(head)), None)
        if unit is None:
            continue
        items, total, pending = [], None, []
        for line in body.split("\n"):
            s = re.sub(r"^(?:[-\u2022]|\d{1,2}\.)\s+", "", line.strip())
            if re.match(r"(?:total\s+net\s*worth|as a percentage|%\s+of|\*|note|for further)", s, re.I):
                if items or total is not None:
                    break
                continue
            t = re.match(rf"^(?:total\b[^\d\n]*?)(?P<v>{_NUM}|-+)\s*(?:{_NUM}|-+|\s)*$", s, re.I)
            if t and (items or total is not None or t["v"].strip("-")):
                total = _num(t["v"]) if re.match(r"\d", t["v"]) else 0.0
                break
            if re.match(rf"^(?:{_NUM}|Nil|-+)(?:\s+(?:{_NUM}|Nil|-+)){{0,5}}$", s) and re.match(r"\d", s):
                v = _num(s.split()[0])
                if pending:                                        # amount on its own line under a wrapped label
                    items.append({"label": _short(" ".join(pending)), "cr": (v or 0.0) * unit / 1e7})
                    pending = []
                elif items:                                        # unlabelled row under the items: the total
                    total = v
                    break
                continue
            lm = _CL_LINE.match(s)
            if lm and not _CL_BAD.search(lm["label"]) and not re.match(r"(?:particulars|total|\(?\u20b9|\(?rs|the |a summary|set forth|following|below|summary|our |derived|per ind|s\.\s*no|sr)", lm["label"].strip(), re.I):
                lab = " ".join(pending[-1:]) + " " + lm["label"] if pending and re.match(r"(?:and|or|\()", lm["label"].strip()) else lm["label"]
                v = _num(lm["val"]) if re.match(r"\d", lm["val"]) else 0.0
                items.append({"label": _short(re.sub(r"\[[^\]]*\]?|[*#^]+", " ", lab)), "cr": (v or 0.0) * unit / 1e7})
                pending = []
            elif s and not _CL_BAD.search(s) and not re.match(r"(?:particulars|as (?:at|of|on)|contingent|\(?\u20b9|\(?rs|the |a summary|set forth|\(?in )", s, re.I):
                pending = (pending + [s])[-3:]
        if not items and total is None:
            continue
        printed = total is not None
        tot_cr = total * unit / 1e7 if printed else sum(i["cr"] for i in items)
        return {"status": "read", "page": n, "items": [{"label": i["label"], "cr": round(i["cr"], 2)} for i in items if i["cr"]],
                "total_cr": round(tot_cr, 2), "total_printed": printed}
    return {"status": "unread"}


_ESOP_ROW = re.compile(r"(?:total\s+(?:number\s+of\s+)?options\s+outstanding(?:\s+in\s+force)?(?!\s*\(?[^\n]{0,40}beginning)|options\s+outstanding\s*\(including[^)]*\)(?!\s*as at))"
                       rf"(?:\s*\([^)]{{0,40}}\))?[^\d\n]{{0,25}}?\s*(?P<a>{_NUM})(?P<rest>(?:[ \t\n]+{_NUM}){{0,4}})", re.I)
_ESOP_ARISE = re.compile(rf"equity\s+shares[^.]{{0,60}}that\s+would\s+arise[^\d]{{0,160}}?(?P<a>{_NUM})", re.I)


def read_esop(pages):
    """Employee stock options still to be exercised: the 'options outstanding' row of the ESOP table (latest column), else the shares that
    would arise from options granted. The reader keeps the page so the figure can be checked against it."""
    found = []
    for n, raw in enumerate(pages, 1):
        if not re.search(r"esop|esos|employee stock option|stock option scheme", raw, re.I):
            continue
        flat = re.sub(r"[ \t]+", " ", raw)
        m = _ESOP_ROW.search(flat)
        if m:
            a, more = _num(m["a"]), [_num(x) for x in m["rest"].split()]
            b = more[0] if more else None
            if a is not None and a < 1000 and more and more[-1] >= 1000:
                a, b = more[-1], None                                          # Atomberg: small first cells, the total is the last
            if a is not None and b and a >= 1000 and b > a * 1.2 and re.search(r"resultant number of equity shares", flat, re.I):
                a = b                                                          # Fibe: options, then the shares they convert into
            if a is not None and a >= 1000:
                found.append({"status": "read", "page": n, "outstanding": a, "kind": "outstanding"})
    if len(found) > 1:                                                         # one table per scheme: adding them up would be a guess
        return {"status": "multiple", "page": found[0]["page"], "schemes": len(found)}
    if found:
        return found[0]
    for n, raw in enumerate(pages, 1):
        m = _ESOP_ARISE.search(re.sub(r"[ \t]+", " ", raw))
        if m and _num(m["a"]) and _num(m["a"]) >= 1000:
            return {"status": "read", "page": n, "outstanding": _num(m["a"]), "kind": "arising"}
    for n, raw in enumerate(pages, 1):
        m = re.search(r"(?:does|do)\s+not\s+(?:currently\s+)?have\s+(?:any|an)\s+(?:active\s+)?employee\s+stock\s+option\s+(?:scheme|plan)", re.sub(r"\s+", " ", raw), re.I)
        if m:
            return {"status": "none", "page": n}
    return {"status": "unread"}


_CAP_ROW = re.compile(r"^[ \t]*(?P<label>[^\n\d]{0,60}?(?:capacity\s+)?utili[sz]ation[^\n\d]{0,30}?)(?P<vals>(?:\s*\(?\d{1,3}(?:\.\d+)?\s*%?\)?){2,6})\s*$", re.I | re.M)


def read_capacity(pages):
    """Capacity utilisation rows as printed (latest period first in the prospectuses read so far): percentages only, 0-100."""
    out = []
    for n, raw in enumerate(pages, 1):
        if not re.search(r"installed\s+capacity|capacity\s+utili", raw, re.I):
            continue
        for m in _CAP_ROW.finditer(raw):
            vals = [float(v) for v in re.findall(r"\d{1,3}(?:\.\d+)?", m["vals"])]
            if len(vals) >= 3 and all(0 < v <= 100 for v in vals) and "%" in raw[m.start(): m.end() + 80] + m["vals"]:
                out.append({"label": re.sub(r"\s+", " ", m["label"]).strip(" :(-"), "values": vals, "page": n})
        if out:
            break
    return {"status": "read", "rows": out[:6], "page": out[0]["page"]} if out else {"status": "unread"}


def read_offer(pages):
    """Everything price-independent, kept as data for price_items, plus the use-of-proceeds check."""
    s = read_structure(pages)
    pct, page, quote = read_promoter_stake(pages)
    data = {"shares_before": s["shares_before"], "fresh": s["fresh"], "ofs": s["ofs"], "structure_page": s["page"],
            "promoter_pct": pct, "promoter_page": page, "promoter_quote": quote, "printed": read_basis(pages),
            "peers": read_peers(pages), "lender_kpis": read_lender_kpis(pages), "waca": read_waca(pages), "peer_table": read_peer_table(pages), "business_text": business_sentences(pages)[:2500], "pledge": read_pledge(pages),
            "contingent": read_contingent(pages), "esop": read_esop(pages), "capacity": read_capacity(pages)}
    return [{"id": "offer_data", "colour": None, "value_text": None, "reason": None, "evidence": [], "data": data},
            check_use_of_proceeds(pages, s)]


# ---- judged with the price band --------------------------------------------------------------------------------------

def _rupees(part, price):
    if part is None:
        return None
    if part["rupees"] is not None:
        return part["rupees"]
    return part["shares"] * price if part["shares"] is not None and price else None


def _shares(part, price):
    if part is None:
        return None
    if part["shares"] is not None:
        return part["shares"]
    return part["rupees"] / price if part["rupees"] is not None and price else None


def _crore(v):
    return f"₹{v / 1e7:,.0f} crore"


def price_items(data, floor, cap):
    """The two items that need the price band. floor/cap may be None before the band is announced."""
    data = data or {}
    fresh, ofs = data.get("fresh"), data.get("ofs")
    ev = [{"page": data["structure_page"], "quote": _quote("; ".join(p["text"] for p in (fresh, ofs) if p and p.get("text")))}] \
        if data.get("structure_page") else []
    split = {"id": "offer_split", "colour": None, "value_text": None, "evidence": ev}
    f, o = _rupees(fresh, cap), _rupees(ofs, cap)
    if fresh is None or ofs is None:
        split["reason"] = "The sizes of the fresh issue and the offer for sale could not be read."
    elif f is None or o is None:
        split["reason"] = "Part of the offer is stated in shares and part in rupees; the price band is needed to compare them."
    elif f + o == 0:
        split["reason"] = "The offer sizes could not be read."
    else:
        share = o / (f + o)
        split["value_text"] = ("All new shares" if share == 0 else "All sold by existing owners" if share == 1 else
                               f"{share:.0%} sold by existing owners ({_crore(o)} of {_crore(f + o)})")
        split["reason"] = ("All of it is existing owners selling: the company itself gets nothing." if share == 1 else
                           "All of it is new shares: the money goes to the company." if share == 0 else
                           f"{_crore(f)} goes to the company; {_crore(o)} goes to the shareholders who sell."
                           + (" Valued at the top of the price band." if (fresh["rupees"] is None or ofs["rupees"] is None) else ""))
    hold = {"id": "promoter_holding", "colour": None, "value_text": None, "evidence": []}
    pct, before = data.get("promoter_pct"), data.get("shares_before")
    if data.get("promoter_page"):
        hold["evidence"].append({"page": data["promoter_page"], "quote": _quote(data.get("promoter_quote") or "")})
    hold["evidence"] += ev
    if pct is None or not before:
        hold["reason"] = "The promoter group's stake or the number of shares could not be read."
        return [split, hold]
    if pct == 0:
        hold.update(value_text="No promoter", reason="The company has no named promoter; it is run by professional managers.")
        return [split, hold]
    owned = pct / 100 * before
    new_lo, new_hi, sold_hi = _shares(fresh, cap), _shares(fresh, floor), _shares(ofs, floor)
    if new_lo is None or new_hi is None or sold_hi is None:
        hold.update(value_text=f"{pct:g}% before the IPO",
                    reason="The stake after the IPO needs the price band (to turn the rupee amounts into shares), not announced yet.")
        return [split, hold]
    hi = owned / (before + new_lo)                          # promoters sell none of the offered shares
    lo = max(0.0, owned - sold_hi) / (before + new_hi)      # every share offered for sale is theirs
    after = f"{hi:.0%}" if f"{lo:.0%}" == f"{hi:.0%}" else f"{lo:.0%} to {hi:.0%}"
    hold["value_text"] = f"{after} after the IPO ({pct:g}% before)"
    if hi < 0.30:
        hold.update(colour="Amber", reason="Promoters will own under 30% after the IPO, so they have less of their own money at stake.")
    elif lo >= 0.30:
        hold.update(colour="Green", reason="Promoters keep 30% or more after the IPO.")
    else:
        hold["reason"] = ("Depends on how many of the shares offered for sale are the promoters': the range runs from none "
                          "of them to all of them. The offer for sale table on the quoted page says who sells what.")
    return [split, hold]
