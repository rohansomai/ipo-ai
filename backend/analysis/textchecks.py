"""Checklist items that need reading text, done with rules only (no AI). Pure functions over page texts.

Each check returns a dict: {id, colour (Green/Amber/Red or None), value_text, reason, evidence: [{page, quote}]}.
A check that cannot judge returns colour None and points at the pages to read ("Read this page"). Nothing is guessed:
a table row whose cells do not line up with the header is reported as unread, never filled in.
"""
import re

# ---------------------------------------------------------------- shared helpers
_SENT_END = re.compile(r"(?<=[.;:])\s+(?=[A-Z(“\"])")


def _flat(text):
    return re.sub(r"\s+", " ", text).strip()


def sentences(text):
    return [s for s in _SENT_END.split(_flat(text)) if s]


def _quote(s, limit=320):
    s = _flat(s)
    return s if len(s) <= limit else s[:limit].rsplit(" ", 1)[0] + " …"


def _is_index_page(text):
    """The table of contents and the glossary name every topic: they are never the evidence."""
    head = text[:1500].lower()
    return bool(re.search(r"table of contents|definitions and abbreviations|conventional and general terms|"
                          r"company[- ]related terms|industry[- ]related terms|\bterm\s+description\b|abbreviations", head)) or text.count("....") > 8


# ---------------------------------------------------------------- litigation
_ENTITY = (r"(?P<ent>Company|Subsidiar(?:y|ies)|Promoters?|Directors?|KMPs?|Key\s+Managerial\s+Personnel|SMPs?|"
           r"Senior\s+Management(?:\s+Personnel)?|Group\s+Compan(?:y|ies))")
_ROW = re.compile(r"\b(?P<dir>By|Against)\s+(?:our\s+|the\s+)?" + _ENTITY + r"\b", re.I)
_NA = re.compile(r"\b(?:Not\s+applicable|N\.\s?A\.?|N\s?/\s?A|NA)(?![\w.])|(?<![\w\d])-(?![\w\d])", re.I)
_NQ = re.compile(r"\bNot\s+quantifiable\b", re.I)
_CELL = re.compile(r"^(?:Nil|NA|NQ|\d[\d,]*(?:\.\d+)?)$", re.I)
_COLUMNS = [("criminal", r"criminal"), ("tax", r"\btax\b"), ("regulatory", r"statutory|regulatory"),
            ("disciplinary", r"disciplinary"), ("civil", r"material\s+civil|civil\s+litigation|other\s+material"),
            ("other", r"other\s+matters"),
            ("amount", r"aggregate")]
_GROUP = {"company": "company", "subsidiar": "subsidiaries", "promoter": "promoters", "director": "directors",
          "kmp": "kmp", "key": "kmp", "smp": "smp", "senior": "smp", "group": "group companies"}


def _entity(name):
    n = name.lower()
    return next(v for k, v in _GROUP.items() if n.startswith(k))


_MARKS = "#@&^$%*!~+†‡"


def _cell(t):
    if t.lower() in ("nil", "na", "nq"):
        return {"nil": 0, "na": None, "nq": None}[t.lower()]
    return float(t.replace(",", ""))


def _cells_after(body, start, end):
    """The value cells that follow a row label, up to the next label or the first word after the values."""
    cells = []
    for tok in body[start:end].split():
        t = re.sub(r"(?:\(\d{1,2}\))+$", "", tok.strip(_MARKS))      # footnote numbers such as 68.17(5)(6) or Nil(3)
        if not _CELL.match(t):
            if cells:                           # a word after the values: the row is over
                break
            continue                            # a word before the values: the rest of a wrapped label
        cells.append(_cell(t))
    return cells


def litigation_table(text):
    """Rows of the SEBI summary litigation table on one page: {(direction, entity): {column: value}}, the column order,
    and the rows that were found but could not be read. The header is read from just above the first real row, so a
    paragraph above the table that also says "criminal proceedings" does not set the column order."""
    body = _NQ.sub(" NQ ", _NA.sub(" NA ", text))
    matches = list(_ROW.finditer(body))
    spans = [(m, m.end(), matches[k + 1].start() if k + 1 < len(matches) else len(body)) for k, m in enumerate(matches)]
    first, cols = None, []
    for k, (m, a, b) in enumerate(spans):        # the first row with cells that sits under a litigation header
        if len(_cells_after(body, a, b)) < 4:
            continue
        header = body[max(0, m.start() - 2500): m.start()]
        found = []
        for name, pat in _COLUMNS:
            last = None
            for hit in re.finditer(pat, header, re.I):
                last = hit
            if last:
                found.append((last.start(), name))
        cols = [n for _, n in sorted(found)]
        if len(cols) >= 5 and "criminal" in cols:
            first = k
            break
    if first is None:
        return None
    rows, unread = {}, []
    for m, a, b in spans[first:]:
        cells = _cells_after(body, a, b)
        key = (m.group("dir").lower(), _entity(m.group("ent")))
        if len(cells) == len(cols):
            rows.setdefault(key, dict(zip(cols, cells)))
        else:
            unread.append(key)
    return {"columns": cols, "rows": rows, "unread": [u for u in unread if u not in rows]}


def _table_on(pages, i):
    """The table starting on page i, read on with the next page when it runs over (the next page's rows only add)."""
    tab = litigation_table(pages[i])
    if tab and i + 1 < len(pages):
        more = litigation_table(pages[i] + "\n" + pages[i + 1])
        if more and more["columns"] == tab["columns"]:
            for k, v in more["rows"].items():
                tab["rows"].setdefault(k, v)
    return tab


def _count(rows, entities, columns):
    out = {}
    for ent in entities:
        r = rows.get(("against", ent)) or {}
        for c in columns:
            if r.get(c):
                out[(ent, c)] = int(r[c])
    return out


_WORD = {"criminal": "criminal", "tax": "tax", "regulatory": "regulatory", "disciplinary": "SEBI/exchange",
         "civil": "civil"}


def _describe(counts):
    return ", ".join(f"{n} {_WORD[c]} against {e}" for (e, c), n in counts.items())


def check_litigation(pages):
    """Plan rule: any criminal, regulatory or SEBI case against a promoter or director is Red; criminal or regulatory
    cases against the company or its subsidiaries are Amber; tax and civil cases are listed but do not colour."""
    item = {"id": "litigation", "colour": None, "value_text": None, "reason": None, "evidence": []}
    for i, t in enumerate(pages):
        if not re.search(r"criminal\s+proceedings", t, re.I) or not re.search(r"aggregate", t, re.I):
            continue
        tab = _table_on(pages, i)
        if not tab or not tab["rows"]:
            continue
        rows, page = tab["rows"], i + 1
        item["evidence"] = [{"page": page, "quote": "Summary of outstanding litigation table"}]
        needed = [("against", e) for e in ("company", "promoters", "directors")]
        missing = [f"{d} {e}" for d, e in needed if (d, e) not in rows]
        people = _count(rows, ("promoters", "directors"), ("criminal", "regulatory", "disciplinary"))
        firm = _count(rows, ("company", "subsidiaries"), ("criminal", "regulatory"))
        other = _count(rows, ("company", "subsidiaries", "promoters", "directors"), ("tax", "civil"))
        if people:
            item["colour"], item["value_text"] = "Red", _describe(people)
        elif missing:
            item["reason"] = (f"The summary table is on page {page}, but the rows for cases against the "
                              f"{' and '.join(m.split(' ', 1)[1] for m in missing)} could not be read. Read this page.")
            return item
        elif firm:
            item["colour"], item["value_text"] = "Amber", _describe(firm)
        else:
            item["colour"], item["value_text"] = "Green", "No criminal or regulatory cases against the company, promoters or directors"
        if other:
            item["reason"] = "Also pending (do not change the colour): " + _describe(other) + "."
        return item
    pg = find_pages(pages, [r"outstanding\s+litigation", r"criminal\s+proceedings"], 2)
    item["evidence"] = pg
    item["reason"] = "The summary litigation table could not be read. Read this page."
    return item


def check_sebi_actions(pages):
    """From the same table: disciplinary actions by SEBI or the exchanges against the promoters (last five years)."""
    item = {"id": "sebi_actions", "colour": None, "value_text": None, "reason": None, "evidence": []}
    for i, t in enumerate(pages):
        if not re.search(r"disciplinary", t, re.I) or not re.search(r"criminal\s+proceedings", t, re.I):
            continue
        tab = _table_on(pages, i)
        if not tab or "disciplinary" not in tab["columns"]:
            continue
        r = tab["rows"].get(("against", "promoters"))
        if r is None:
            continue
        item["evidence"] = [{"page": i + 1, "quote": "Summary of outstanding litigation table, column on SEBI and stock exchange actions"}]
        n = r.get("disciplinary")
        if n:
            item["colour"], item["value_text"] = "Red", f"{int(n)} action(s) against the promoters"
        else:
            item["colour"], item["value_text"] = "Green", "None in the last five years"
        return item
    item["reason"] = "The SEBI column of the litigation table could not be read. Read this page."
    item["evidence"] = find_pages(pages, [r"disciplinary\s+action", r"securities\s+and\s+exchange\s+board"], 2)
    return item


# ---------------------------------------------------------------- customer concentration
_HOW_MANY = {"one": 1, "single": 1, "largest": 1, "1": 1, "three": 3, "3": 3, "five": 5, "5": 5, "ten": 10, "10": 10,
             "twenty": 20, "20": 20}
_CUST = re.compile(r"(?P<from>\bfrom\s+(?:our\s+|the\s+)?)?\b(?:top\s+(?P<n>one|three|five|ten|twenty|1|3|5|10|20)|"
                   r"(?P<one>(?:single\s+)?largest))\s+(?:customers?|clients?|buyers?)\b", re.I)
_PCT = re.compile(r"(?<![\d.,])(\d{1,3}(?:\.\d{1,2})?)\s*%")


_VERB = re.compile(r"contribut|deriv|generat|account|constitut|compris|represent|earn", re.I)
_DERIVE = re.compile(r"deriv|generat|earn", re.I)


def customer_shares(sentence):
    """(group size, first share) pairs in one sentence. A share belongs to the customer phrase it comes before when the
    wording is "we derive 91.37% ... from our top 5 customers", otherwise to the phrase it follows ("our top 10
    customers contributed 60.35%")."""
    pcts = [(m.start(), float(m.group(1))) for m in _PCT.finditer(sentence) if float(m.group(1)) <= 100]
    # prose only: a flattened table ("Customer 13 115.85 3.59% ... Total revenue from top 10 customers 2,347.48 72.69%")
    # has many shares and no verb, and its rows cannot be paired with their headings from text
    if len(pcts) > 8 or not _VERB.search(sentence):
        return []
    phrases = list(_CUST.finditer(sentence))
    out = []

    def derives(ph, prev_end):
        """'we derive 91.37% ... from our top 5 customers': the share comes first."""
        return bool(ph.group("from")) and any(prev_end < pos < ph.start() for pos, _ in pcts) and \
            bool(_DERIVE.search(sentence[max(prev_end, 0):ph.start()]))

    for k, ph in enumerate(phrases):
        n = _HOW_MANY[(ph.group("n") or "largest").lower()]
        prev_end = phrases[k - 1].end() if k else -1
        nxt = phrases[k + 1] if k + 1 < len(phrases) else None
        if derives(ph, prev_end):
            cand = [v for pos, v in pcts if prev_end < pos < ph.start()]
        elif nxt is not None and derives(nxt, ph.end()):
            cand = []                                  # the shares after this phrase belong to the next one
        else:
            cand = [v for pos, v in pcts if ph.end() < pos < (nxt.start() if nxt else len(sentence))]
        if cand and not re.search(r"\b(suppliers?|vendors?)\b", sentence[ph.end():ph.end() + 40], re.I):
            out.append((n, cand[0]))
    return out


def check_customers(pages):
    """Plan rule: one customer > 20% or top 10 > 60% is Amber; top 5 (or fewer) > 50% is Red. Uses the first share the
    prospectus states for each group size, which is its latest period in the usual 'latest first' wording."""
    item = {"id": "customer_concentration", "colour": None, "value_text": None, "reason": None, "evidence": []}
    first = {}
    for i, t in enumerate(pages):
        if _is_index_page(t) or not _CUST.search(t):
            continue
        for s in sentences(t):
            for n, pct in customer_shares(s):
                first.setdefault(n, (pct, i + 1, _quote(s)))
    if not first:
        item["evidence"] = find_pages(pages, [r"top\s+\w+\s+customers", r"customer\s+concentration", r"largest\s+customer"], 2)
        item["reason"] = "The prospectus does not state a customer share in a form code can read. Read this page."
        return item
    return colour_customers(item, first)


def colour_customers(item, first):
    """first: {group size: (percent, page, quote)}. The plan's thresholds, applied by code."""
    colour, why = "Green", []
    for n, (pct, page, q) in sorted(first.items()):
        item["evidence"].append({"page": page, "quote": q})
        why.append(("largest customer" if n == 1 else f"top {n} customers") + f" {pct:g}%")
        if 1 < n <= 5 and pct > 50:
            colour = "Red"
        elif (n == 1 and pct > 20) or (n >= 10 and pct > 60):
            colour = "Red" if colour == "Red" else "Amber"
    item["colour"], item["value_text"] = colour, ", ".join(why)
    return item


# ---------------------------------------------------------------- auditor remarks
_NEG = re.compile(r"\b(no|not|nil|none|neither|nor|without|never)\b", re.I)
_OPINION = re.compile(r"qualified\s+opinion|adverse\s+opinion|disclaimer\s+of\s+opinion", re.I)
_EOM = re.compile(r"emphasis\s+of\s+matter", re.I)
_GOING_CONCERN = re.compile(r"going\s+concern|material\s+uncertaint", re.I)
_CHANGE = re.compile(r"change[sd]?\s+(?:in|of)\s+(?:the\s+)?(?:our\s+)?(?:statutory\s+)?auditors?", re.I)
_DEFINITION = re.compile(r"\bmeans\b|\bas\s+defined\b|\bshall\s+have\s+the\s+meaning|\ba\s+(?:company|person)\s+or\s+(?:a\s+)?person\b|"
                         r"\b(?:a|any)\s+person\s+(?:or\s+an\s+issuer\s+)?who\b", re.I)


def _near(s, m):
    """The words around a match for quoting: from the clause start (at most 90 characters back) to 220 after."""
    start = max(0, m.start() - 90)
    cut = max(s.rfind(". ", start, m.start()), s.rfind(": ", start, m.start()))
    start = cut + 2 if cut >= 0 else (s.find(" ", start) + 1 if start else 0)
    return s[start: m.end() + 220]


def _hits(pages, rx):
    """(page, sentence, match window) for every sentence that matches, skipping index pages and definitions."""
    for i, t in enumerate(pages):
        if _is_index_page(t) or not rx.search(t):
            continue
        for s in sentences(t):
            m = rx.search(s)
            if m and not _DEFINITION.search(s[max(0, m.start() - 200): m.end() + 120]):
                yield i + 1, s, s[max(0, m.start() - 160): m.end() + 200], _near(s, m)


def _split(pages, rx):
    """Sentences that state the thing, and sentences that deny it ('there has been no change', 'none ... declared').
    'Except as stated below, there has been no change' states it."""
    pos, neg = [], []
    for page, s, window, near in _hits(pages, rx):
        denied = _NEG.search(window) and not re.search(r"\bexcept\b", window, re.I)
        (neg if denied else pos).append((page, near))
    return pos, neg


def _ev(pairs, n=1):
    return [{"page": p, "quote": _quote(w)} for p, w in pairs[:n]]


def check_auditor(pages):
    """Plan rule: a qualified or adverse opinion, a disclaimer, or a going-concern doubt is Red; a change of auditor in
    the last three years is Amber (read the reason). A routine emphasis of matter is listed but does not colour. A
    sentence that denies the thing ('there are no qualifications') does not count."""
    item = {"id": "auditor_remarks", "colour": None, "value_text": None, "reason": None, "evidence": []}
    op, op_no = _split(pages, _OPINION)
    eom, eom_no = _split(pages, _EOM)
    ch, ch_no = _split(pages, _CHANGE)
    gc = [(p, w) for p, w in eom if _GOING_CONCERN.search(w)]
    if op or gc:
        item["colour"] = "Red"
        item["value_text"] = "Qualified or adverse opinion, or disclaimer" if op else "Auditor flags doubt about the company continuing"
        item["evidence"] = _ev(op or gc, 2)
    elif ch:
        item["colour"], item["value_text"] = "Amber", "Auditor changed in the last three years"
        item["evidence"] = _ev(ch)
        item["reason"] = "Read the quoted lines for the reason: a firm ending its term is routine, a resignation mid-term is not."
    elif ch_no or op_no:
        item["colour"], item["value_text"] = "Green", "No qualified opinion and no change of auditor"
        item["evidence"] = _ev(ch_no) + _ev(op_no)
    else:
        item["reason"] = "The prospectus says nothing code can read about the auditor. Read the auditor's report."
        item["evidence"] = find_pages(pages, [r"examination\s+report", r"statutory\s+auditors?"], 2)
        return item
    if eom and not gc:
        item["evidence"] += _ev(eom)
        item["reason"] = ((item["reason"] + " ") if item["reason"] else "") + \
            "The auditor also added an emphasis of matter (a highlighted note, not a qualification): worth a read."
    return item


# ---------------------------------------------------------------- wilful defaulter
_WD = re.compile(r"wilful\s+defaulters?|fraudulent\s+borrowers?", re.I)


def check_defaulter(pages):
    """A company, promoter or director declared a wilful defaulter or fraudulent borrower is Red. Only sentences that
    say someone was or was not declared one count; glossary definitions do not."""
    item = {"id": "wilful_defaulter", "colour": None, "value_text": None, "reason": None, "evidence": []}
    pos, neg = [], []
    for page, s, window, near in _hits(pages, _WD):
        if not re.search(r"identified|declared|categori[sz]ed|classified|listed", window, re.I):
            continue
        (neg if _NEG.search(window) else pos).append((page, near))
    if pos:
        item["colour"], item["value_text"] = "Red", "Declared a wilful defaulter or fraudulent borrower"
        item["evidence"] = _ev(pos, 2)
        item["reason"] = "Read the quoted lines: the prospectus may explain when this happened and whether it was resolved."
    elif neg:
        item["colour"], item["value_text"] = "Green", "None of the company, promoters or directors"
        item["evidence"] = _ev(neg)
    else:
        item["reason"] = "No statement about wilful defaulters was found. Read this page."
        item["evidence"] = find_pages(pages, [r"wilful\s+defaulter"], 2)
    return item


# ---------------------------------------------------------------- "read this page" items
READ_ONLY = {
    "key_management": [r"key\s+managerial\s+personnel", r"succession", r"depend\w*\s+on\s+(?:our\s+)?(?:promoters?|key)"],
    "industry_growth": [r"\bCAGR\b", r"industry\s+report", r"market\s+size"],
    "market_position": [r"market\s+share", r"(?:largest|leading|top\s+\w+)\s+(?:player|compan\w+|manufacturer)"],
    "competition": [r"\bcompetitors?\b", r"\bcompetition\b", r"\bcompetitive\s+(?:landscape|strengths?)"],
    "government_policy": [r"government\s+(?:policy|policies|regulations?)", r"\bsubsid\w+", r"\bincentives?\b"],
    "moat": [r"entry\s+barriers?|barriers?\s+to\s+entry", r"\blicen[cs]es?\b", r"\bpatents?\b"],
    "volume_vs_price": [r"\bvolumes?\b", r"realis\w+|realiz\w+", r"price\s+increase"],
}


def find_pages(pages, patterns, n=2):
    """The n pages that mention the patterns most (index and glossary pages skipped), each with one quoted line."""
    rx = [re.compile(p, re.I) for p in patterns]
    scored = []
    for i, t in enumerate(pages):
        if _is_index_page(t):
            continue
        hits = sum(len(r.findall(t)) for r in rx)
        kinds = sum(1 for r in rx if r.search(t))
        if hits:
            scored.append((kinds, hits, -i))
    out = []
    for kinds, hits, neg_i in sorted(scored, reverse=True)[:n]:
        i = -neg_i
        line = next((s for s in sentences(pages[i]) if any(r.search(s) for r in rx)), "")
        out.append({"page": i + 1, "quote": _quote(line)})
    return sorted(out, key=lambda e: e["page"])


def check_read_only(pages, item_id):
    ev = find_pages(pages, READ_ONLY[item_id], 2)
    return {"id": item_id, "colour": None, "value_text": None, "evidence": ev,
            "reason": "Code does not judge this one. Read the pages below." if ev else "No page found that discusses this."}


def run_all(pages):
    out = [check_litigation(pages), check_sebi_actions(pages), check_defaulter(pages), check_customers(pages),
           check_auditor(pages)]
    out += [check_read_only(pages, k) for k in READ_ONLY]
    from analysis import offer                              # imports this module's helpers
    return out + offer.read_offer(pages)
