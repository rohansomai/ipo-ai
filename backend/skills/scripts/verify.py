#!/usr/bin/env python3
"""
verify.py - check every fact you read against the page it cites. Deterministic. Run it before calc.py.

Usage:  python verify.py work/            (reads work/facts.json and the page text cached by find_pages.py)
Exit code 1 if any FAIL. Fix or drop every FAIL; read every WARN.

facts.json is a list. One entry per figure, per period:
  {"metric": "revenue", "period": "FY26", "value": 43894.88, "unit": "₹ million",
   "page": 333, "quote": "Total revenue from operations 43,894.88 35,977.57 26,905.58", "col": 1}
- page   PDF page where the quoted words are printed (find_pages.py shows it in every slice header)
- quote  exact words from that page, 6 to 15 words, including the row label. "..." may skip words.
- col    when the quote holds several numbers (one per period), which one is this fact: 1 = first number
         after the row label, 2 = second, and so on; a "-" counts as a column. Check the column headers: RHPs
         often put the latest period first. Tip: quote just the label and one number with "..." between them
         ("Revenue from operations ... 2,210.01") and no col is needed, as long as the column is clear to you.
- metric names starting "note_" are story facts: checked here, ignored by calc.py.
- value  the number as printed; negative for bracketed figures. Nil = 0 with a quote that says nil, none or "-".
         Yes/no facts: value null plus "value_text".
- metric the calc.py item name; "_part" suffix for lines that code should add up (e.g. "cogs_part").

Checks (same spirit as the IPO Dashboard skill's verify_quotes.py):
  1. The whole quote (spacing, commas, quote marks ignored) must be on the cited page, in the default text or the
     --layout text. First 40 characters only = WARN. Not found = FAIL (with the neighbouring page if it is there).
     A second pass glues digits that PDF extraction split ("7 ,823" -> "7,823").
  2. The value must be in the quote or within 80 characters of it. Zero matches nil, none, "-" or "0".
     Small numbers may be written as words ("five").
  3. If the quote holds more than one number, "col" is required and must point at this value. Else WARN / FAIL.
  4. A negative value needs "(" or a minus sign right next to the number, or a loss / outflow word. Else WARN.
"""
import json, os, re, sys

WINDOW = 80
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
         "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20}
NUM = re.compile(r"\(?-?\d[\d,]*\.?\d*\)?")


def light(s, join=False):
    s = str(s).lower().replace("’", "'").replace("“", '"').replace("”", '"')
    s = re.sub(r"[–−—]", "-", s)
    if join:
        s = re.sub(r"(?<=\d)\s+(?=,\d{3})", "", s)
        s = re.sub(r"(?<![\w.,])(\d)\s(?=\d{1,3}[,.]\d)", r"\1", s)
    s = re.sub(r"(?<=\d),(?=\d)", "", s)
    return re.sub(r"\s+", " ", s)


def seg_span(text, page, partial, start=0, join=False):
    chars = [c for c in light(text, join) if not c.isspace()]
    if partial:
        chars = chars[:40]
    if not chars:
        return None
    m = re.compile(r"\s*".join(re.escape(c) for c in chars)).search(page, start)
    return m.span() if m else None


def quote_span(q, page, partial=False, join=False):
    first = last = None
    pos = 0
    for seg in re.split(r"\.{3,}|…", q):
        if not seg.strip():
            continue
        sp = seg_span(seg, page, partial, pos, join)
        if not sp:
            return None
        first = sp[0] if first is None else first
        last = pos = sp[1]
    return (first, last) if first is not None else None


def forms(v):
    a = abs(float(v))
    out = set()
    if a == int(a):
        out.add(str(int(a)))
    for n in (1, 2, 3, 4):
        s = f"{a:.{n}f}"
        out.add(s)
        out.add(s.rstrip("0").rstrip("."))
    return {f for f in out if f}


def value_near(v, page, span):
    lo, hi = max(0, span[0] - WINDOW), min(len(page), span[1] + WINDOW)
    zone = page[lo:hi]
    if float(v) == 0 and re.search(r"\bnil\b|\bnone\b|(?<![\w-])-(?![\w-])|\bno \w+", zone):
        return True, zone
    for f in forms(v):
        if re.search(r"(?<![\d.])" + re.escape(f) + r"(?![\d])", zone):
            return True, zone
    for w, n in WORDS.items():
        if abs(float(v)) == n and re.search(r"\b" + w + r"\b", zone):
            return True, zone
    return False, zone


def numbers_in(quote):
    """Numbers in a quote, in order. A lone dash or the word Nil counts as a nil column. Years (19xx, 20xx) are skipped."""
    # commas are kept until the year test: 2026 is a year, 2,026 is a figure
    q = re.sub(r"[–−—]", "-", str(quote))
    out = []
    for m in re.finditer(r"\(?-?\d[\d,]*\.?\d*\)?|(?<![\w-])-(?![\w\d-])|\b[Nn]il\b", q):
        t = m.group(0)
        if t == "-" or t.lower() == "nil":
            out.append(0.0); continue
        t = t.strip("()").lstrip("-").rstrip(",")
        if re.fullmatch(r"(19|20)\d{2}", t):
            continue
        try:
            out.append(float(t.replace(",", "")))
        except ValueError:
            pass
    return out


def main():
    work = sys.argv[1] if len(sys.argv) > 1 else "work"
    cache = os.path.join(work, ".pages_cache.json")
    if not os.path.exists(cache):
        sys.exit(f"No page cache in {work}. Run find_pages.py <pdf> {work} <skill> first.")
    c = json.load(open(cache))
    raw = c["pages"]
    layout = {int(k): v for k, v in (c.get("layout") or {}).items()}
    facts = json.load(open(os.path.join(work, "facts.json")))
    n_fail = n_warn = 0

    def texts(p):
        out = [light(raw[p - 1]), light(raw[p - 1], join=True)]
        if p in layout:
            out += [light(layout[p]), light(layout[p], join=True)]
        return out

    for i, f in enumerate(facts):
        tag = f"#{i+1} {f.get('metric')} {f.get('period','')} p.{f.get('page')}"
        try:
            p = int(f["page"])
            assert 1 <= p <= len(raw)
        except Exception:
            print(f"FAIL {tag}: page missing or out of range"); n_fail += 1; continue
        q = f.get("quote") or ""
        if len(q.split()) < 3:
            print(f"FAIL {tag}: quote too short to check (use 6-15 words incl. the row label)"); n_fail += 1; continue
        hit = None
        for t in texts(p):
            sp = quote_span(q, t) or quote_span(q, t, join=True)
            if sp:
                hit = (t, sp); break
        if not hit:
            for t in texts(p):
                sp = quote_span(q, t, partial=True)
                if sp:
                    print(f"WARN {tag}: only the start of the quote matched; check the rest"); n_warn += 1
                    hit = (t, sp); break
        if not hit:
            near = [pp for pp in (p - 1, p + 1) if 1 <= pp <= len(raw) and any(quote_span(q, t) for t in texts(pp))]
            hint = f" (found on p.{near[0]})" if near else ""
            print(f"FAIL {tag}: quote not on the cited page{hint}"); n_fail += 1; continue
        page, sp = hit
        v = f.get("value")
        if v is None:
            vt = light(f.get("value_text") or "")
            if not vt or vt not in page[max(0, sp[0] - WINDOW):sp[1] + WINDOW]:
                print(f"WARN {tag}: null value with no value_text near the quote"); n_warn += 1
            continue
        ok, zone = value_near(v, page, sp)
        if not ok:
            print(f"FAIL {tag}: value {v} not in or near the quote"); n_fail += 1; continue
        nums = numbers_in(q)
        if len(nums) > 1:
            col = f.get("col")
            if not col:
                print(f"WARN {tag}: the quote holds {len(nums)} numbers; add \"col\" to say which column this is"); n_warn += 1
            elif not (1 <= int(col) <= len(nums)) or abs(nums[int(col) - 1] - abs(float(v))) > 1e-6:
                got = nums[int(col) - 1] if 1 <= int(col) <= len(nums) else "none"
                print(f"FAIL {tag}: col {col} of the quote is {got}, not {v}; check the column order"); n_fail += 1; continue
        if float(v) < 0:
            a = forms(v)
            near_sign = any(re.search(r"(\(\s*" + re.escape(x) + r")|(-\s*" + re.escape(x) + r"(?![\d]))", zone) for x in a)
            if not near_sign and not re.search(r"loss|outflow|negative|used in", zone):
                print(f"WARN {tag}: negative value but no bracket or minus next to the number"); n_warn += 1
    print(f"\n{len(facts)} facts checked: {n_fail} FAIL, {n_warn} WARN")
    sys.exit(1 if n_fail else 0)


if __name__ == "__main__":
    main()
