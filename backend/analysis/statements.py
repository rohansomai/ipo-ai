"""Finding the three restated statements in a prospectus and reading them into facts. Pure functions.

Input is a list of page texts (index 0 = PDF page 1). Output is facts in the shape skills/scripts/verify.py and
calc.py already read, plus plain warnings. Nothing is guessed: a statement whose periods cannot be read produces
no facts and a warning.
"""
import re
from datetime import date

from analysis.numbers import clean_label, is_number, parse_row
from analysis import labels

MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november",
     "december"], 1)}
_MON = "|".join(MONTHS)
_ORD = r"(?:st|nd|rd|th)?"
DATE = re.compile(r"\b(\d{1,2})" + _ORD + r"\s+(" + _MON + r"),?\s+(\d{4})\b", re.I)         # 31 March 2026, 30th June, 2026
DATE_NUM = re.compile(r"(?<![\d.])(\d{1,2})[-/.](\d{1,2})[-/.](20\d{2})(?!\d)")                      # 31-03-2026
DATE_US = re.compile(r"\b(" + _MON + r")\s+(\d{1,2})" + _ORD + r",?\s*(\d{4})\b", re.I)       # March 31, 2026 / March 31 2026
MORE_YEARS = re.compile(r"\s*(?:,|and)?\s*(20\d{2})\b")   # "March 31 2026 2025 2024": the same day in more years (.match at a position)
# A statement's title starts a line ("Annexure I : Restated ...", "SUMMARY OF RESTATED ..."), so a sentence that only
# mentions a statement (a glossary, the auditor's report) is not taken for one.
_TITLE = r"^[ \t]*(?:annexure[ \t]*[-–:]?[ \t]*[ivx\d]+[ \t]*[-–:]?[ \t]*)?(?:summary[ \t]+of[ \t]+(?:the[ \t]+)?)?restated[\w \t]*statements?\s+of\s+"
HEAD = {   # what a statement page says near its top
    "pl": re.compile(_TITLE + r"profit\s+(?:and|&)\s+loss", re.I | re.M),
    "bs": re.compile(_TITLE + r"assets\s+(?:and|&)\s+liabilities", re.I | re.M),
    "cf": re.compile(_TITLE + r"cash\s+flows?", re.I | re.M),
}
# when no page carries a title (some prospectuses print it as an image), the rows give the statement away
CONTENT = {
    "bs": [r"^\s*total\s+assets", r"property,?\s+plant", r"total\s+(?:equity|liabilities)"],
    "pl": [r"^\s*revenue\s+from\s+operations", r"^\s*total\s+(?:income|revenue)", r"profit\s*(?:/\s*\(loss\))?\s+before\s+tax"],
    "cf": [r"operating\s+activities", r"investing\s+activities", r"financing\s+activities"],
}
UNIT = re.compile(r"(?:₹|rs\.?|inr|(?:indian\s+)?rupees)\s*(?:in\s+)?(million|millions|mn|lakhs?|lacs?|crores?|cr|billion|thousand)s?", re.I)
UNIT_NAME = {"million": "₹ million", "millions": "₹ million", "mn": "₹ million", "lakh": "₹ lakh", "lakhs": "₹ lakh",
             "lac": "₹ lakh", "lacs": "₹ lakh", "crore": "₹ crore", "crores": "₹ crore", "cr": "₹ crore",
             "billion": "₹ billion", "thousand": "₹ thousand"}
MIN_NUMBER_LINES = 8


def period_of(d: date):
    """(label, months) for a period ending on d, assuming a 31 March financial year: 31 Mar 2026 -> FY26, 12;
    30 Jun 2026 -> '3M Jun-26', 3."""
    if d.month == 3:
        return f"FY{d.year % 100:02d}", 12
    months = (d.month - 3) % 12
    return f"{months}M {d.strftime('%b')}-{d.year % 100:02d}", months


def header_periods(text):
    """Periods named by the column header: the dates before the first data row, in column order."""
    lines = text.splitlines()
    head = []
    for ln in lines[:30]:
        if parse_row(ln, 3) and not re.search(_MON, ln, re.I) and not re.fullmatch(r"\s*(?:20\d{2}\s*)+", ln):   # first real data row: header is over
            break                                                  # ("March 31 2026 2025 2024" is still header)
        head.append(ln)
    head_text = "\n".join(head)
    stacked = _stacked_dates(head_text)          # 'As at September 30, As at March 31,' over '2026 2025 2026 2025 2024'
    if stacked:
        return [period_of(d) for d in stacked]
    found = []
    for rx, y, mo, d in ((DATE, 3, 2, 1), (DATE_US, 3, 1, 2), (DATE_NUM, 3, 2, 1)):
        for m in rx.finditer(head_text):
            month = int(m.group(mo)) if rx is DATE_NUM else MONTHS[m.group(mo).lower()]
            found.append((m.start(), int(m.group(y)), month, int(m.group(d))))
            # bare years after a date: "March 31 2026 2025 2024" counts down from the date and means the same day in
            # each year; "June 30, 2026 2026 2025 2024" starts again at the date's year and means financial years
            pos, years = m.end(), []
            while (more := MORE_YEARS.match(head_text, pos)):
                years.append((more.start(1), int(more.group(1))))
                pos = more.end()
            if years and years[0][1] == int(m.group(y)):
                found += [(at, yr, 3, 31) for at, yr in years]
            elif years and years[0][1] < int(m.group(y)):
                found += [(at, yr, month, int(m.group(d))) for at, yr in years]
    dates = []
    for _, y, mo, d in sorted(found):
        try:
            dates.append(date(y, mo, d))
        except ValueError:
            pass
    return [period_of(d) for d in dates]


def _stacked_dates(head_text):
    """'As at September 30, As at March 31,' on one line and '2026 2025 2026 2025 2024' on the next: each day-and-month owns the
    run of years that counts down before the next one starts (2026 2025 | 2026 2025 2024)."""
    days = [(MONTHS[m.group(1).lower()], int(m.group(2))) for m in re.finditer(r"\b(" + _MON + r")[ \t]+(\d{1,2})[ \t]*,?(?![ \t]*\d{4})", head_text, re.I)]
    years = [int(y) for ln in head_text.splitlines() if re.fullmatch(r"\s*(?:20\d{2}\s*)+", ln) for y in re.findall(r"20\d{2}", ln)]
    if len(days) < 2 or len(years) < len(days):
        return []
    runs = [[years[0]]]
    for y in years[1:]:
        (runs[-1].append(y) if y < runs[-1][-1] else runs.append([y]))
    if len(runs) != len(days):
        return []
    out = []
    for (mo, d), run in zip(days, runs):
        for y in run:
            try:
                out.append(date(y, mo, d))
            except ValueError:
                return []
    return out


def detect_unit(text):
    m = UNIT.search(text[:1500])
    return UNIT_NAME.get(m.group(1).lower()) if m else None


def number_lines(text):
    return sum(1 for ln in text.splitlines() if len(ln.split()) > 3 and sum(is_number(t) for t in ln.split()) >= 3)


# A lender's prospectus names its own regulation on page after page; other companies mention NBFCs a dozen times at most
# (as their own lenders). Lenders need different checks (bad loans, capital adequacy), so the general checklist is withheld.
_LENDER = re.compile(r"\bNBFCs?\b|non[- ]banking financial compan|housing finance compan|small finance bank|banking regulation act", re.I)
LENDER_MENTIONS = 60


def detect_sector(pages):
    return "bank_nbfc" if len(_LENDER.findall("\n".join(pages))) >= LENDER_MENTIONS else "general"


def _looks_like(text, kind):
    return all(re.search(p, text, re.I | re.M) for p in CONTENT[kind])


def locate(pages):
    """{'pl': [pages], 'bs': [...], 'cf': [...]} as 1-based PDF page numbers. Takes the first page whose top matches
    the statement title and that holds enough numbers, preferring a 'consolidated' one, plus continuation pages."""
    out, basis = {}, {}
    for kind, pat in HEAD.items():
        cands = []
        for i, t in enumerate(pages):
            top = t[:700]
            if pat.search(top) and number_lines(t) >= MIN_NUMBER_LINES:
                # the audited statements come first-class; "Summary of ..." tables in the early chapters are second best
                summary = 1 if re.search(r"summary\s+of", top, re.I) else 0
                annexure = 0 if re.search(r"annexure", top, re.I) else 1
                cands.append((summary, 0 if re.search(r"consolidated", top, re.I) else 1, annexure, i))
        if not cands:
            # no titled page: take the first page whose rows are this statement's and whose columns have dates
            cands = [(0, 0 if re.search(r"consolidated", t[:700], re.I) else 1, 0, i) for i, t in enumerate(pages)
                     if _looks_like(t, kind) and number_lines(t) >= MIN_NUMBER_LINES and header_periods(t)][:1]
        if not cands:
            continue
        cands.sort()
        start = cands[0][3]
        span = [start + 1]
        # a statement may run onto the next page(s) without a new title
        for j in range(start + 1, min(start + 3, len(pages))):
            nxt = pages[j]
            if any(p.search(nxt[:700]) for p in HEAD.values()) or re.search(r"^\s*annexure", nxt[:400], re.I | re.M):
                break
            if any(_looks_like(nxt, k) for k in CONTENT if k != kind):    # an untitled next statement
                break
            if number_lines(nxt) < MIN_NUMBER_LINES:
                break
            span.append(j + 1)
        out[kind] = span
        basis[kind] = "consolidated" if cands[0][1] == 0 else "standalone"
    return out, basis


def _quote(line):
    return re.sub(r"\s+", " ", line).strip()


_VERIFY_NUMBERS = None


def _numbers_in(quote):
    global _VERIFY_NUMBERS
    if _VERIFY_NUMBERS is None:
        import importlib.util, os
        spec = importlib.util.spec_from_file_location(
            "_verify", os.path.join(os.path.dirname(__file__), "..", "skills", "scripts", "verify.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _VERIFY_NUMBERS = mod.numbers_in
    return _VERIFY_NUMBERS(quote)


_MERGED = re.compile(r"(?<=\d|\))\s+(?=Deferred\s+tax)", re.I)


def _split_merged(lines):
    """Some layouts print two rows on one text line ("Current Tax 1 2 3 4 Deferred Tax 5 6 7 8"): split them."""
    for ln in lines:
        yield from _MERGED.split(ln)


def periods_from_summary(pages, kind, page_number):
    """When the full statement prints no column dates, take them from the summary of the same statement elsewhere in the document
    (same columns, same order): the page must look like this statement, name its dates, and have as many columns as this page."""
    def ncols_of(text):
        counts = [sum(is_number(t) for t in ln.split()) for ln in text.splitlines() if number_lines(ln) or sum(is_number(t) for t in ln.split()) >= 3]
        return max(set(counts), key=counts.count) if counts else 0
    want = ncols_of(pages[page_number - 1])
    if want < 2:
        return []
    for i, t in enumerate(pages):
        if i == page_number - 1 or not _looks_like(t, kind) or number_lines(t) < MIN_NUMBER_LINES:
            continue
        per = header_periods(t)
        if per and want - 1 <= len(per) <= want:     # a note-number column may add one
            return per
    return []


def read_statement(kind, pages, page_numbers, unit, fallback_periods=None):
    """Facts for one statement. Returns (facts, periods, warnings). Some prospectuses lose the column header of a
    statement; then the periods of the balance sheet (same columns, same order) are used and a warning says so."""
    first = pages[page_numbers[0] - 1]
    periods = header_periods(first)
    warnings = []
    if not periods and fallback_periods:
        periods = list(fallback_periods)
        warnings.append(f"{kind}: column header missing on page {page_numbers[0]}; used the balance sheet's periods")
    if not periods:
        periods = periods_from_summary(pages, kind, page_numbers[0])
        if periods:
            warnings.append(f"{kind}: column header missing on page {page_numbers[0]}; used the dates of the summary of this statement")
    if not periods:
        return [], [], [f"{kind}: could not read the period columns on page {page_numbers[0]}; nothing extracted"]
    ncols = len(periods)
    best = {}                                    # (metric) -> (priority, label, page, line, values) for single-value metrics
    parts = []                                   # accumulating metrics: (metric, page, line, values)
    def take(rule, pn, line, row_values):
        vals = [rule.sign * v for v in row_values]
        if rule.accumulate:
            parts.append((rule.metric, pn, line, vals))
        elif rule.metric not in best or rule.priority < best[rule.metric][0]:
            best[rule.metric] = (rule.priority, pn, line, vals)

    def first_rule(label):
        label = clean_label(label)
        return next((r for r in labels.RULES[kind] if r.pattern.search(label)), None)

    for pn in page_numbers:
        buf = []                                 # label text of a wrapped row whose numbers come on a later line
        block = None                             # "Restated Profit for the year / Attributable to: / owners / minority / <total>" (Encube p336)
        for line in _split_merged(pages[pn - 1].splitlines()):
            row = parse_row(line, ncols)
            if row:
                if block is not None:
                    block["rows"].append(row[1])
                rule = first_rule(row[0])
                if rule:
                    take(rule, pn, line, row[1])
                else:
                    # the label may have wrapped: "a. Capital expenditure on property, plant and equipment," / "including capital advances (1.0) ..."
                    for start in range(len(buf)):
                        label = " ".join(buf[start:] + [row[0]])
                        wrapped = first_rule(label)
                        if wrapped:
                            take(wrapped, pn, " ".join(buf[start:] + [line.strip()]), row[1])
                            break
                buf = []
                continue
            toks = line.split()
            if not toks:
                continue                         # a blank line between a wrapped label and its numbers (Lalbaba p93) must not drop the label
            if len(toks) >= ncols and all(is_number(t) for t in toks):
                # numbers on a line of their own: the label wrapped above. Try the longest tail that starts a known row.
                values = parse_row("x " + line, ncols)
                if block is not None:
                    # the total under an "Attributable to" split is the profit only if the two shares printed above it add up to it
                    if values and len(block["rows"]) == 2 and all(abs(a + b - t) <= 1.5 for a, b, t in zip(*block["rows"], values[1])):
                        take(labels.R("pat", "", priority=1), pn, block["label"] + " " + line, values[1])
                    block = None
                    buf = []
                    continue
                for start in range(len(buf)):
                    label = " ".join(buf[start:])
                    rule = first_rule(label)
                    if rule and values:
                        take(rule, pn, label + " " + line, values[1])
                        break
                buf = []
            elif toks and not any(is_number(t) for t in toks[-1:]):
                if re.match(r"^(?:restated\s+)?(?:profit|loss)[\w/() ]*\s+for\s+the\s+(?:period|year)\s*$", clean_label(line)):
                    block = {"label": line.strip(), "rows": []}
                buf = (buf + [line.strip()])[-5:]
            else:
                buf = []
    facts = []
    chosen = [(m, pn, ln, v) for m, (_, pn, ln, v) in best.items()] + parts
    for metric, pn, line, vals in chosen:
        quote = _quote(line)
        nums = _numbers_in(quote)
        for k, (label, _months) in enumerate(periods):
            col = len(nums) - ncols + k + 1
            facts.append({"metric": metric, "period": label, "value": vals[k], "unit": unit, "page": pn,
                          "quote": quote, "col": col})
    return facts, periods, warnings
