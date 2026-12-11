"""Risk readers added in Phase 8b (docs/dashboard-review.md, step B). Pure functions over page texts, rules only, no AI.

Four readers, each returning {'status': 'read' | 'unread', ...} with the page and the quote the figure came from:
  - related_parties: the "Summary of Related Party Transactions" section: loans given to related parties, loans taken from them, and the
    printed 10% statement. (A "largest share of revenue" figure was tried and dropped: on 5 of 17 prospectuses it picked up a footnote or a
    subsidiary's equity conversion, and a wrong figure is worse than none.)
  - supplier_concentration: "top five suppliers ... X% of purchases" in prose, the way customer shares are read
  - litigation_by_party: the SEBI summary litigation table kept row by row with the aggregate amount, in rupees crore
  - approvals: pending or expired approvals named in the "Government and Other Approvals" section
A reader that cannot find or line up its source says so; it never fills a figure in.
"""
import re

from analysis.textchecks import (_HOW_MANY, _PCT, _is_index_page, _quote, _table_on, sentences, litigation_table)  # noqa: F401

_FLAT = lambda t: re.sub(r"\s+", " ", t)                       # noqa: E731
_HEADING = re.compile(r"^\s*(?:Page\s*\|\s*\d+\s*)?(?:\d+\s+)?(?P<h>[A-Z][A-Z ,&\-’']{12,90})\s*$", re.M)


def _section(pages, title_rx, max_pages=4):
    """(first page number, text) of a section: the first page whose opening carries the heading (not the contents or a cross reference), plus
    following pages until another capitalised heading opens a page. None when the heading is not found."""
    for i, t in enumerate(pages):
        if _is_index_page(t) or not re.search(title_rx, t[:500]):
            continue
        parts = [t]
        for j in range(i + 1, min(i + max_pages, len(pages))):
            head = _FLAT(pages[j][:300])
            if re.search(r"^\s*(?:Page\s*\|\s*\d+\s*)?(?:\d+\s+)?[A-Z][A-Z ,&\-’']{14,}\b", head) and not re.search(title_rx, head):
                break
            parts.append(pages[j])
        return i + 1, "\n".join(parts)
    return None


# ---------------------------------------------------------------- related-party transactions
_RPT = r"SUMMARY\s+OF\s+RELATED\s+PARTY\s+TRANSACTIONS"
_REVENUE_PCT = re.compile(r"%\s*of\s*(?:the\s*)?(?:total\s*)?revenue|as\s+a\s+(?:percentage|%)\s+of\s+(?:the\s+)?(?:total\s+)?revenue|"
                          r"%\s*of\s*(?:the\s*)?(?:total\s*)?sales", re.I)
_PCT_CELL = re.compile(r"(?<![\d.,])\(?(\d{1,3}(?:\.\d{1,2})?)\)?\s?%")
_TEN = re.compile(r"[^.]{0,260}\b(?:more\s+than|exceed\w*|in\s+excess\s+of)\s+10\s?%[^.]{0,200}\.", re.I)
_LOAN_GIVEN = re.compile(r"\b(?:loans?|advances?)\s+(?:given|granted|advanced|extended|made)\b|\b(?:given|granted)\s+(?:loans?|advances?)\b|"
                         r"\bloans?\s+and\s+advances\s+given\b", re.I)
_LOAN_TAKEN = re.compile(r"\b(?:loans?|advances?)\s+(?:taken|received|availed|borrowed)\b|\bunsecured\s+loans?\s+from\b", re.I)
_UNIT = re.compile(r"\((?:₹|Rs\.?)\s*(?:in\s+)?(million|crores?|lakhs?|thousands?)", re.I)


def related_parties(pages):
    sec = _section(pages, _RPT)
    if not sec:
        return {"status": "unread", "why": "The related party summary section was not found."}
    page, text = sec
    flat = _FLAT(text)
    out = {"status": "read", "page": page, "unit": (_UNIT.search(flat).group(1).lower() if _UNIT.search(flat) else None),
           "loans_given": None, "loans_taken": None, "statement": None, "pct_printed": bool(_REVENUE_PCT.search(flat))}
    ten = _TEN.search(flat)
    if ten:
        out["statement"] = {"quote": _quote(ten.group(0)), "none_over_10": bool(re.search(r"\b(?:none|no)\b|\bnot\b", ten.group(0), re.I))}
    body = flat.replace(ten.group(0), " ") if ten else flat
    for key, rx in (("loans_given", _LOAN_GIVEN), ("loans_taken", _LOAN_TAKEN)):
        m = rx.search(body)
        if m:
            a = max(0, m.start() - 90)
            while 0 < a < m.start() and body[a - 1].isalnum():          # start at a whole word, not in the middle of one
                a += 1
            out[key] = {"quote": _quote(body[a: m.end() + 140]), "page": page}
    return out


# ---------------------------------------------------------------- supplier concentration
_SUPP = re.compile(r"(?P<from>\bfrom\s+(?:our\s+|the\s+)?)?\b(?:top\s+(?P<n>one|three|five|ten|twenty|1|3|5|10|20)|"
                   r"(?P<one>(?:single\s+)?largest))\s+(?:suppliers?|vendors?)\b", re.I)
_SVERB = re.compile(r"purchas|procur|sourc|contribut|account|constitut|compris|represent|supplied|deriv", re.I)
_NOT_OWN = re.compile(r"\bParticulars\b|\btotal\s+expenses\b|\bcustomers?\b|\bimports?\b|\bexports?\b|\bindustry\b|\bglobal(?:ly)?\b|\bcountr(?:y|ies)\b|\bmarket\b", re.I)
_SDERIVE = re.compile(r"purchas|procur|sourc|deriv", re.I)


def supplier_shares(sentence):
    """(group size, first share) pairs in one prose sentence, read the way customer shares are: 'we purchased 52.54% from our largest supplier'
    puts the share before the phrase, 'our top 10 suppliers accounted for 60%' after it. Flattened tables (many shares, no verb) are skipped."""
    pcts = [(m.start(), float(m.group(1))) for m in _PCT.finditer(sentence) if float(m.group(1)) <= 100]
    # prose about this company's own purchases only: a flattened table, a customer table that runs into a supplier heading, and industry text
    # about which country supplies the world ("Japan is the largest supplier of imports") are all skipped
    if len(pcts) > 8 or len(sentence) > 480 or not _SVERB.search(sentence) or _NOT_OWN.search(sentence):
        return []
    phrases = list(_SUPP.finditer(sentence))
    out = []
    for k, ph in enumerate(phrases):
        n = _HOW_MANY[(ph.group("n") or "largest").lower()]
        prev_end = phrases[k - 1].end() if k else -1
        nxt = phrases[k + 1] if k + 1 < len(phrases) else None
        before = [v for pos, v in pcts if prev_end < pos < ph.start()]
        if ph.group("from") and before and _SDERIVE.search(sentence[max(prev_end, 0):ph.start()]):
            cand = before
        else:
            cand = [v for pos, v in pcts if ph.end() < pos < (nxt.start() if nxt else len(sentence))]
        if cand:
            out.append((n, cand[0]))
    return out


_TROW = re.compile(r"\bTop\s*(1|one|3|three|5|five|10|ten)(?:\s*suppliers?)?\s+((?:\(?[\d,]+(?:\.\d+)?\)?\s*%?[#*^]?(?:\s+|$)){2,12})", re.I)
_PAIRED = re.compile(r"\bamount\b|\bprocured\b|\bpurchased?\b|₹\s*in\s*million|\bin\s+(?:rs|₹)", re.I)
_EXPENSE_BASIS = re.compile(r"(?:ten|top\s+10|five|top\s+5)\s+largest\s+suppliers[^.]{0,260}?(?:percentage|%)\s+of\s+(?:our\s+)?total\s+expenses", re.I)


def supplier_tables(pages):
    """Supplier shares printed as a table row ('Top 3 suppliers 733.07 27.88 1,943.22 25.97 ...'), the way the cut-off shares for customers are
    often printed. The first column is the period the table lists first (the latest). A table is read only when (1) the header says whether each
    period has an amount and a share (paired) or a share alone, (2) every share is 100 or less, and (3) the shares rise or stay level from the
    top 1 to the top 3, top 5 and top 10 rows, which a mis-lined row almost never does. Anything else is left unread."""
    for i, t in enumerate(pages):
        if _is_index_page(t) or not re.search(r"\bTop\s*(?:1|one|3|three|5|five|10|ten)\s*suppliers?", t, re.I):
            continue
        flat = _FLAT(t)
        rows = {}
        for m in _TROW.finditer(flat):
            n = _HOW_MANY[m.group(1).lower()]
            if n in rows:
                continue
            head = flat[max(0, m.start() - 900): m.start()]
            nums = [float(x.replace(",", "")) for x in re.findall(r"[\d,]+(?:\.\d+)?", m.group(2))]
            paired = bool(_PAIRED.search(head))
            if paired and (len(nums) % 2 or len(nums) < 2):
                continue
            pct = nums[1] if paired else nums[0]
            if pct > 100:
                continue
            rows[n] = {"pct": pct, "page": i + 1, "quote": _quote(m.group(0).strip()), "paired": paired}
        if rows and len({r["paired"] for r in rows.values()}) == 1:
            ordered = [rows[n]["pct"] for n in sorted(rows)]
            if all(a <= b + 1e-9 for a, b in zip(ordered, ordered[1:])):
                return {n: {k: v for k, v in r.items() if k != "paired"} for n, r in rows.items()}
    return {}


def supplier_concentration(pages):
    first = {}
    for i, t in enumerate(pages):
        if _is_index_page(t) or not _SUPP.search(t):
            continue
        for s in sentences(t):
            for n, pct in supplier_shares(s):
                first.setdefault(n, {"pct": pct, "page": i + 1, "quote": _quote(s)})
    if not first:
        first = supplier_tables(pages)
    if not first:
        for i, t in enumerate(pages):
            if not _is_index_page(t) and _EXPENSE_BASIS.search(_FLAT(t)):
                return {"status": "unread", "why": f"The prospectus (page {i + 1}) gives the share of its ten largest suppliers against total expenses, not purchases, "
                                                   "so it cannot be compared with the purchase cut-offs."}
        return {"status": "unread", "why": "The prospectus does not state a supplier share in a form code can read."}
    return {"status": "read", "groups": {str(n): v for n, v in sorted(first.items())}}


# ---------------------------------------------------------------- litigation by party, with rupees
_LUNIT = re.compile(r"(?:₹|Rs\.?)\s*(?:in\s+)?(million|crores?|lakhs?)", re.I)
_TO_CRORE = {"million": 0.1, "crore": 1.0, "crores": 1.0, "lakh": 0.01, "lakhs": 0.01}
PARTIES = ("company", "subsidiaries", "promoters", "directors", "kmp", "smp", "group companies")


def litigation_by_party(pages):
    for i, t in enumerate(pages):
        if _is_index_page(t) or not re.search(r"criminal\s+proceedings", t, re.I) or not re.search(r"aggregate", t, re.I):
            continue
        tab = _table_on(pages, i)
        if not tab or not tab["rows"] or "amount" not in tab["columns"]:
            continue
        flat = _FLAT(t)
        head = flat[: max(flat.lower().find("criminal"), 0) + 1500]
        um = _LUNIT.search(head) or _LUNIT.search(flat)
        k = _TO_CRORE.get(um.group(1).lower()) if um else None
        rows = []
        for party in PARTIES:
            r = tab["rows"].get(("against", party))
            if r is None:
                continue
            counts = {c: (int(r[c]) if r.get(c) is not None else None) for c in ("criminal", "tax", "regulatory", "disciplinary", "civil", "other") if c in r}
            amt = r.get("amount")
            rows.append({"party": party, "counts": counts, "amount_cr": round(amt * k, 2) if amt is not None and k else None,
                         "amount_printed": amt})
        if not rows:
            continue
        return {"status": "read", "page": i + 1, "unit": um.group(1).lower() if um else None, "rows": rows, "unread": [f"{d} {e}" for d, e in tab["unread"]]}
    return {"status": "unread", "why": "The summary litigation table with amounts was not found."}


# ---------------------------------------------------------------- approvals
_ASOF = re.compile(r"\bAs\s+(?:on|of)\s+(?:the\s+)?date\b", re.I)
_POS = re.compile(r"\b(?:has|have|is|are)\s+(?:yet\s+to\s+(?:be\s+)?(?:receive|obtain|apply)\w*|applied\s+for\b[^.]{0,120}\b(?:pending|not\s+(?:yet\s+)?(?:received|granted))|"
                  r"made\s+(?:an\s+)?applications?\b[^.]{0,120}\bpending)|applications?\s+(?:is|are)\s+pending|\bhas\s+expired\b|\bhave\s+expired\b", re.I)
_NONE = re.compile(r"\b(?:there\s+are|there\s+is)\s+no\b[^.]{0,200}\b(?:expired|applied\s+for|pending|yet\s+to|not\s+been\s+obtained)|\bno\s+material\s+approvals?\b[^.]{0,200}\b(?:expired|pending|applied|yet)|"
                   r"\bhas\s+(?:obtained|received)\s+all\b[^.]{0,120}\bapprovals", re.I)


def approvals(pages):
    """Pending or expired approvals the prospectus states for itself ('our Company is yet to receive ...'), and the sentence that says there
    are none. Definitions of the headings ('approvals that (a) have been applied for ...') and lists of headings are not statements."""
    sec = _section(pages, r"GOVERNMENT\s+AND\s+(?:OTHER|STATUTORY)\s+APPROVALS|GOVERNMENT\s+APPROVALS|LICENSING\s+AND\s+APPROVALS", max_pages=6)
    if not sec:
        return {"status": "unread", "why": "The approvals section was not found."}
    page, text = sec
    pending, none = [], None
    cats = approval_categories(text)
    for s in sentences(text):
        if (re.search(r"\((?:[a-d]|i{1,3}|iv)\)", s) or re.search(r"\bwe\s+have\s+disclosed\b|\bsee\s+[“\"]|\bmay\s+(?:have\s+)?(?:expired?|expire)\b|"
                      r"ordinary\s+course|\bunless\s+otherwise\s+stated|\btrademarks?\b", s, re.I)
                or re.match(r"\s*(?:\d+\.?\s*)?(?:Licen[cs]es?|Approvals?|Material)\b[^.]{0,40}\bwhich\b", s, re.I)):
            continue
        if _NONE.search(s) and not re.search(r"\bexcept\b", s, re.I):
            none = none or {"quote": _quote(s), "page": page}
        elif _POS.search(s) and (_ASOF.search(s) or re.search(r"\b(?:our\s+)?Compan(?:y|ies)\b|\bSubsidiar", s)):
            pending.append({"quote": _quote(s), "page": page})
    if not pending and not none and cats and all(v["state"] == "none" for v in cats.values()) and len(cats) == 3:
        none = {"quote": _quote(" | ".join(v["quote"] for v in cats.values())), "page": page}
    return {"status": "read", "page": page, "pending": pending[:6], "none_stated": none, "categories": cats}


# The three headings every prospectus uses for pending approvals, in the words they use. A heading counts as "none" only when the text right after it
# says Nil or "there are no ..."; 'Except as disclosed below' means a list follows (state 'listed': the count is not read here), anything else is unclear.
_CATS = {
    "applied, not received": re.compile(r"(?:approvals?|licen[cs]es?|applications?)[^.]{0,80}?applied\s+for(?:,?\s*including\s+renewal\s+applications,?)?\s*(?:but|and)?\s*(?:have\s+)?not\s+(?:yet\s+)?(?:been\s+)?received|"
                                       r"applied\s+(?:for,?\s*)?but\s+(?:which\s+)?(?:have\s+)?not\s+(?:yet\s+)?(?:been\s+)?received", re.I),
    "expired, renewal not applied": re.compile(r"(?:approvals?|licen[cs]es?)[^.]{0,60}?expired\s+and\s+(?:the\s+)?renewals?[^.]{0,40}?(?:yet\s+)?to\s+be\s+applied|"
                                               r"expired[^.]{0,60}?renewal\s+(?:applications?\s+)?(?:is\s+|are\s+)?(?:yet\s+)?to\s+be\s+applied", re.I),
    "required, not obtained": re.compile(r"(?:approvals?|licen[cs]es?)[^.]{0,60}?required\s+(?:but|which\s+have)\s+not\s+(?:yet\s+)?(?:been\s+)?obtained\s+or\s+applied", re.I),
}
_NIL = re.compile(r"^[\s:;,\-–—)]*(?:Nil\b|NIL\b|None\b)")
_THERE_NO = re.compile(r"^[^.]{0,200}?\b(?:there\s+are|there\s+is)\s+no\b", re.I)


def approval_categories(text):
    """{category: {state: 'none' | 'listed' | 'unclear', quote}} for the three standard approval headings found in the section."""
    flat = _FLAT(text)
    out = {}
    for name, rx in _CATS.items():
        states = []
        for m in rx.finditer(flat):
            after = flat[m.end(): m.end() + 260]
            if _NIL.match(after) or re.match(r"^[^.]{0,60}\bNil\b", after[:70]):
                states.append("none")
            elif re.search(r"\bexcept\b", after[:240], re.I) or re.search(r"\bexcept\s+as\s+disclosed\s+below\b", flat[max(0, m.start() - 20): m.end() + 200], re.I):
                states.append("listed")            # 'except as disclosed below, there are no ...': a list follows, so it is not a "none"
            elif _THERE_NO.match(after):
                states.append("none")
            else:
                states.append("unclear")
        if states:
            # a heading that appears twice (once in an introduction, once as the real heading): an explicit Nil beside any use counts, but a list beside any use wins
            state = "listed" if "listed" in states else "none" if "none" in states else "unclear"
            m0 = rx.search(flat)
            out[name] = {"state": state, "quote": _quote(flat[m0.start(): m0.end() + 90])}
    # one sentence that names all three at once: 'there are no: (i) ... required ...; (ii) ... expired ...; and (iii) ... not been received'
    one = re.search(r"\bthere\s+are\s+no\s*:?\s*\(i\)[^.]{0,900}?\(iii\)[^.]{0,300}\.", flat, re.I)
    if one and not re.search(r"\bexcept\b", flat[max(0, one.start() - 80): one.start() + 20], re.I) and len(out) == 3:
        q = _quote(one.group(0))
        out = {k: {"state": "none", "quote": q} for k in out}
    return out


_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13}
_N = r"(?:(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen)(?:\s*\(\d+\))?|(\d{1,2}))"
_BOARD = re.compile(rf"\b(?:Board(?:\s+of\s+Directors)?|we\s+have)\s+(?:currently\s+)?(?:comprises?|consists?|has|have|of)?\s*(?:of\s+)?{_N}\s+Directors?\b([^.]{{0,420}}\.)", re.I)
_INDEP = re.compile(rf"{_N}\s+(?:\w+[\s,-]+){{0,3}}?Independent\s+Directors\b", re.I)


def _num(m):
    return _WORDS[m.group(1).lower()] if m.group(1) else int(m.group(2))


def board(pages):
    """Size of the board and how many are independent, from the sentence that says so ('Our Board comprises six Directors ... three
    Independent Directors'). Read only when that sentence gives the independent number once and in the plural; a sentence that also names a
    single independent director elsewhere (the chairman, say) is left unread, because the count would be a guess. Parenthetical remarks
    ('including one woman Independent Director') are not extra directors."""
    for i, t in enumerate(pages):
        if _is_index_page(t):
            continue
        flat = re.sub(r"\s+", " ", t)
        for m in _BOARD.finditer(flat):
            total = _num(m)
            body = re.sub(r"(?i)non[-\s]+independent", "NONIND", re.sub(r"\([^)]*\)", "", m.group(0)))   # 'non-independent' directors are not independent
            body = re.sub(r",?\s+(?:including|which\s+includes|of\s+which)\s+(?:one|two|three|four|five)[\s-]+wom[ae]n[^.,]*", "", body, flags=re.I)
            if not re.search(r"Independent", body, re.I):
                continue
            plural = list(_INDEP.finditer(body))
            singles = [x for x in re.finditer(r"Independent\s+Director\b(?!s)", body, re.I)]
            if len(plural) != 1 or singles or not 3 <= total <= 15:
                return _board_listed(pages) or {"status": "unread", "page": i + 1, "why": "The board sentence names independent directors in a way code cannot count safely."}
            ind = _num(plural[0])
            if ind > total:
                continue
            return {"status": "read", "page": i + 1, "total": total, "independent": ind, "quote": _quote(m.group(0), 360)}
    alt = _board_listed(pages)
    if alt:
        return alt
    return {"status": "unread", "why": "No sentence giving the size of the board and its independent directors was found."}


_BOARD_LIST = re.compile(r"\b(?:Our\s+)?Board(?:\s+of\s+Directors)?\s+(?:comprises?|consists?)(?:\s+of)?\s+((?:\(?(?:one|two|three|four|five|six|seven|eight|nine|ten)\)?[^.,;]{3,90}?(?:,\s*|\s+and\s+))+"
                         r"\(?(?:one|two|three|four|five|six|seven|eight|nine|ten)\)?[^.,;]{3,90})\.", re.I)
_NW = r"(?:one|two|three|four|five|six|seven|eight|nine|ten|\d{1,2})"
_BOARD_CHAIR = re.compile(rf"\bBoard\s+has\s+(?P<total>{_NW})\s+Directors\s+comprising\s+our\s+Chairman\s+and\s+(?:Non-Executive\s+)?Independent\s+Director,\s*"
                          rf"(?P<mid>[^.]{{5,260}}?),\s*(?:and\s+)?(?P<other>{_NW})\s+other\s+[^.]{{0,60}}?including\s+(?P<inc>{_NW})\s+(?:Non-Executive\s+)?Independent\s+Directors", re.I)


def _nw(x):
    return _WORDS[x.lower()] if x.lower() in _WORDS else int(x)


def _board_listed(pages):
    """Two layouts the sentence reader leaves out, each counted only when the parts add up to the stated board size:
    (1) 'Our Board comprises of One Managing Director, One Joint Managing Director, ... and Three Independent Director': every item starts with
    a number, the numbers add up to the board, the independent ones are the item(s) that say Independent;
    (2) 'Our Board has seven Directors comprising our Chairman and Non-Executive Independent Director, [items], four other Non-Executive Directors
    including two Non-Executive Independent Directors': independent = the Chairman + the 'including' number, and the parts (Chairman 1, each
    comma item 1 or its stated number, the 'other' group) must add to seven. Anything that does not add up stays unread."""
    for i, t in enumerate(pages):
        if _is_index_page(t) or i < 20:
            continue
        flat = re.sub(r"\s+", " ", t)
        m = _BOARD_CHAIR.search(flat)
        if m:
            total, other, inc = _nw(m.group("total")), _nw(m.group("other")), _nw(m.group("inc"))
            parts = 1                                                  # the Chairman
            for item in re.split(r",\s*", m.group("mid")):
                lead = re.match(rf"\(?({_NW})\)?\s", item.strip(), re.I)
                parts += _nw(lead.group(1)) if lead else 1
            if parts + other == total and inc <= other:
                return {"status": "read", "page": i + 1, "total": total, "independent": 1 + inc, "quote": _quote(m.group(0), 360)}
            continue
        m = _BOARD_LIST.search(flat)
        if m:
            items = [x for x in re.split(r",\s*|\s+and\s+", m.group(1)) if x.strip()]
            counts = []
            for it in items:
                lead = re.match(r"\(?(one|two|three|four|five|six|seven|eight|nine|ten)\)?\b", it.strip(), re.I)
                if not lead:
                    counts = None
                    break
                counts.append((_WORDS[lead.group(1).lower()], bool(re.search(r"(?<!Non-)(?<!Non- )Independent", it, re.I))))
            if counts and len(counts) >= 2:
                total = sum(c for c, _ in counts)
                ind = sum(c for c, is_i in counts if is_i)
                if 3 <= total <= 15 and 0 < ind <= total:
                    return {"status": "read", "page": i + 1, "total": total, "independent": ind, "quote": _quote(m.group(0), 360)}
    return None


_DESIG = re.compile(r"^Designation\s*:\s*(.+)$", re.I)
_AGE = re.compile(r"^Age\s*:\s*(\d{2})\s*years?", re.I)


def directors(pages):
    """The board as the 'Our Management' table prints it: for each director a name line, then 'Designation: ...' and 'Age: NN years'.
    Only directors with all three are listed; if the count differs from the board size the sentence gave, nothing is shown (a partial list
    of the board would mislead). Other directorships and pay are not read: they are laid out too differently."""
    for i, t in enumerate(pages):
        if _is_index_page(t) or not re.search(r"OUR\s+MANAGEMENT", t[:300], re.I):
            continue
        found = []
        for j in range(i, min(i + 6, len(pages))):                   # the table runs over several pages
            lines = [x for x in (re.sub(r"\s+", " ", y).strip() for y in pages[j].split("\n")) if x]
            for k, ln in enumerate(lines):
                m = _DESIG.match(ln)
                if not m or k == 0:
                    continue
                name = lines[k - 1]
                age = next((int(a.group(1)) for a in (_AGE.match(x) for x in lines[k + 1:k + 6]) if a), None)
                if age is None or not re.match(r"^(?:Mr\.|Ms\.|Mrs\.|Dr\.|Prof\.)?\s*[A-Z][A-Za-z.'\s-]{3,40}$", name) or re.search(r"Designation|Address|Occupation", name):
                    continue
                if not any(f["name"] == name for f in found):
                    found.append({"name": name, "designation": m.group(1).strip()[:90], "age": age, "page": j + 1})
        if len(found) >= 3:
            return {"status": "read", "page": i + 1, "people": found}
    return {"status": "unread", "why": "The board table is not laid out as name, designation and age in a way code can read."}


_AUD_TERM = re.compile(r"Statutory\s+Auditors?(?:\s*/\s*Peer\s+Review(?:ed)?\s+Auditors?)?\W{0,3}\s*", re.I)
_AUD_NAME = re.compile(r"(?:M/s\.?\s*)?([A-Z][^,;:]{2,90}?(?:\s\([^)]{3,80}\))?)\s*,\s*Chartered\s+Accountants", re.I)


def auditor(pages):
    """The statutory auditor firm(s) as the prospectus' own definitions page names them ('Statutory Auditors: the statutory auditors of our Company,
    namely Walker Chandiok & Co LLP, Chartered Accountants'). Name only: tenure and any change are not stated there, and the auditor-change check
    that already exists covers changes. Read only from one of the first 12 pages, where the definitions sit, and only when the firm is named in
    front of 'Chartered Accountants'."""
    for i, t in enumerate(pages[:12]):
        flat = re.sub(r"\s+", " ", t)
        if re.search(r"\.{6}", flat[:600]):
            continue
        for m in _AUD_TERM.finditer(flat):
            seg = flat[m.end(): m.end() + 330]
            ca = re.search(r"Chartered\s+Accountants", seg, re.I)
            lead = re.search(r"\b(?:namely|being)\b,?\s*(?:the\s+)?", seg[:min(150, ca.start() if ca else 150)], re.I)
            if lead:
                seg = seg[lead.end():]
            seg = re.sub(r"^(?:Together,\s*)", "", seg)
            names = []
            for n in _AUD_NAME.finditer(seg):
                nm = re.sub(r"^(?:and\s+)?(?:M/s\.?\s*)", "", n.group(1).strip()).strip()
                if 3 <= len(nm) <= 100 and not re.search(r"\b(?:Company|Board|Prospectus|Offer)\b", nm) and nm not in names:
                    names.append(nm)
                if len(names) == 2 or seg[n.end(): n.end() + 12].strip().lower().startswith(("board", "the ")):
                    break
            if names:
                return {"status": "read", "names": names, "page": i + 1, "quote": _quote(flat[m.start(): m.end() + min(len(seg), 200)])}
    return {"status": "unread", "why": "The definitions page does not name the statutory auditor in a form code can read."}


def read_all(pages):
    b, d = board(pages), directors(pages)
    if d.get("status") == "read" and not (b.get("status") == "read" and len(d["people"]) == b["total"]):
        d = {"status": "unread", "why": "The list found does not match the board size the prospectus states, so it is not shown."}
    return {"related_parties": related_parties(pages), "suppliers": supplier_concentration(pages),
            "litigation": litigation_by_party(pages), "approvals": approvals(pages), "board": b, "directors": d,
            "auditor": auditor(pages)}


def backfill(conn, data_dir):
    """Adds the risk_extra reading to the latest finished run of every issue that has a cached page file, without re-running the statements.
    Returns the symbols updated. New documents get it from the worker; this is for runs made before the reader existed."""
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
                     (r["id"], "risk_extra", None, None, None, "[]", json.dumps(read_all(pages), ensure_ascii=False)))
        done.append(r["symbol"])
    conn.commit()
    return done
