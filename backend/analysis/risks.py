"""Risk factors (Phase 8a): the numbered list of risks the prospectus itself prints, with page, group and category.

Risk headings are printed in bold and run into the body text, so plain text cannot tell them apart; the font can.
Only the Risk Factors chapter pages are opened with pdfplumber. Facts, not judgement: the category comes from keyword
rules and "specific" means the risk names a figure, a customer, a law or a plant of this company, not a general worry.
"""
import re

_SEP = r"\s*[\u2013\u2014\-:\ufffd]\s*"
_START = re.compile(r"SECTION\s+II" + _SEP + r"RISK\s+FACTORS?", re.I)
_END = re.compile(r"SECTION\s+III" + _SEP + r"\w", re.I)
_PREFIX = re.compile(r"^(?:(?:internal|external)\s+risks?(?:\s+factors)?|risks?\s+(?:related|relating|in\s+relation)\s+to\s+[^.]{3,60}?(?=\s+\d{1,3}\.\s|\s+(?-i:We|Our|The|If|Any|Failure|Changes)\b))\s*", re.I)
_GROUP = re.compile(r"^(?:\w+\s+)?(?:internal|external)\s+risks?|^risks?\s+(?:related|relating|associated|in relation)\b|"
                    r"^(?:risks?\s+)?(?:related|relating)\s+to\b|^risks?\s+(?:specific|pertaining)\b|^(?:internal|external)\b.*\brisks?\b", re.I)
_AMT = re.compile(r"(?:₹|\bRs\.?)\s*\d[\d,]*(?:\.\d+)?(?:\s*(?:million|crore|lakh|billion))?|\d+(?:\.\d+)?\s*%")

# category rules, first match wins; checked on the heading text
CATEGORIES = [
    ("Issue and shares", r"\b(equity shares?|the offer|offer price|price band|trading market|dividends?|lock-?in|stock exchanges?|"
                         r"sale of (?:our )?equity|pre-?emptive|issue price)\b"),
    ("Legal and regulatory", r"\b(litigation|proceedings|legal|regulat\w+|licen[cs]es?|approvals?|permits?|laws?|compliance|"
                             r"penalt\w+|tax(?:es|ation)?|notices?|court|authorit(?:y|ies)|SEBI|environmental|intellectual property|"
                             r"trademarks?|patents?|safety standards)\b"),
    ("Promoters and governance", r"\b(promoters?|promoter group|related part(?:y|ies)|directors?|key managerial|senior management|"
                                 r"key management|management team|independent|auditors?|qualified|group compan(?:y|ies)|"
                                 r"conflicts? of interest|pledge|encumbr\w+)\b"),
    ("Financial", r"\b(indebtedness|borrowings?|debt|loans?|working capital|cash flows?|negative|contingent|liabilit\w+|"
                  r"capital expenditure|funding|financial covenants?|net worth|losses|interest rates?)\b"),
    ("Business and operations", r"\b(customers?|suppliers?|raw materials?|plants?|facilit\w+|manufactur\w+|products?|operations|"
                                r"employees?|workforce|labour|technology|cyber|contracts?|brand|distribut\w+|orders?|capacity)\b"),
    ("Financial", r"\b(insurance|credit|receivables|currency|foreign exchange|profitab\w+|financial (?:condition|results))\b"),
    ("Industry and economy", r"\b(industry|economy|economic|inflation|pandemic|natural|geopolitical|war|competition|competitors?|"
                             r"demand for|global|monsoon|climate|market conditions|cyclical|seasonal\w*)\b"),
    ("Business and operations", r"."),
]
_GENERIC = re.compile(r"\b(natural disasters?|pandemic|epidemic|terror\w+|geopolitical|inflation|economic (?:conditions|slowdown)|"
                      r"indian economy|political|global|financial markets?|changes in (?:laws|tax)|acts of god|force majeure|"
                      r"the industry in which we operate|general)\b", re.I)


# two bold blocks run together when one heading is followed at once by a group title or the next numbered heading
_SPLIT = re.compile(r"(?<=[.?])\s+(?=(?:internal|external)\s+risk|risks?\s+(?:related|relating|in\s+relation)|\d{1,3}\.\s+[A-Z])", re.I)


_NAMED = re.compile(r"\b(our (?:top|largest|single|key|major) |certain (?:customers|suppliers|products)|key customers|"
                    r"one of our|manufacturing facilit|our (?:plant|facility|subsidiary|promoter)s?\b|[A-Z]{3,}\b)")


def _norm(s):
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def locate(pages):
    """(first, last) 1-based pages of the Risk Factors chapter, or None. The contents page also names it, so the
    chapter start must carry the chapter's own opening sentence."""
    start = None
    for i, t in enumerate(pages):
        if start is None and _START.search(t) and not re.search(r"\.{8,}", t) and i > 3:
            start = i
        elif start is not None and i > start and _END.search(t) and not re.search(r"\.{8,}", t):
            return start + 1, i + 1
    return (start + 1, min(start + 70, len(pages))) if start is not None else None


def _lines(pdf, first, last):
    """[(page, text, is_bold)] for every text line in the page range."""
    import pdfplumber
    out = []
    with pdfplumber.open(pdf) as d:
        for n in range(first - 1, min(last, len(d.pages))):
            for ln in d.pages[n].extract_text_lines(return_chars=True):
                text = ln["text"].strip()
                chars = [c for c in ln["chars"] if c["text"].strip()]
                if not text or not chars or re.fullmatch(r"\d{1,3}", text):
                    continue                                  # blank or a page number
                bold = sum("bold" in c["fontname"].lower() for c in chars) / len(chars)
                out.append((n + 1, text, bold >= 0.85))
    return out


def _clean(s):
    s = re.sub(r"\s+", " ", s).strip()
    return re.sub(r"^\(?\d{1,3}[.)]\s+", "", s)               # a leading "12." number


def _is_heading(text):
    words = text.split()
    return (len(words) >= 7 and text.endswith((".", "?")) and not text[0].isdigit() and not text.isupper()
            and sum(w[:1].islower() for w in words) >= 3)


def category(heading, group=None):
    for name, pat in CATEGORIES:
        if re.search(pat, heading, re.I):
            if group and group.lower().startswith("external") and name in ("Business and operations", "Financial"):
                return "Industry and economy"
            return name
    return "Business and operations"


def read_risk_factors(pdf, pages):
    rng = locate(pages)
    if not rng:
        return {"status": "unread"}
    first, last = rng
    try:
        lines = _lines(pdf, first, last)
    except Exception:
        return {"status": "unread"}
    risks, group, i = [], None, 0
    while i < len(lines):
        page, text, bold = lines[i]
        if not bold:
            if risks:
                body = risks[-1]
                if len(body["_body"]) < 2500:
                    body["_body"] += " " + text
            i += 1
            continue
        j = i
        parts = []
        while j < len(lines) and lines[j][2]:
            parts.append(lines[j][1])
            j += 1
        for raw in _SPLIT.split(" ".join(parts).strip()):
            m = _PREFIX.match(raw)
            while m:                                          # "Internal Risk Factors Risks related to our business 1. We ..."
                group = m.group(0).strip().rstrip(":. ")
                raw = raw[m.end():].strip()
                m = _PREFIX.match(raw)
            block = _clean(raw)
            pn = re.match(r"\(?(\d{1,3})[.)]\s+\S", raw)
            if _is_heading(block) or (pn and len(block.split()) >= 4 and not block.isupper()):      # a printed number marks a heading
                risks.append({"page": page, "heading": block, "group": group, "_body": "", "printed": int(pn.group(1)) if pn else None})
            elif _GROUP.search(block) and len(block.split()) <= 14:
                group = block.rstrip(":. ")
        i = j
    if len(risks) < 5:
        return {"status": "unread"}
    numbered = [r for r in risks if r["printed"]]
    if len(numbered) >= 0.7 * len(risks):
        kept, last = [], 0                                   # numbered chapter: keep the run 1, 2, 3 ... and drop stray lists
        for r in numbered:
            if last < r["printed"] <= last + 4:
                kept.append(r)
                last = r["printed"]
        risks = kept
    out = []
    for n, r in enumerate(risks, 1):
        body = re.sub(r"\s+", " ", r.pop("_body")).strip()
        amounts = [m.group(0).strip() for m in _AMT.finditer(r["heading"] + " " + body[:1500])]
        out.append({"n": n, "printed": r["printed"], "page": r["page"], "heading": r["heading"], "group": r["group"],
                    "category": category(r["heading"], r["group"]),
                    "in_heading_figures": len(_AMT.findall(r["heading"])), "figures": len(amounts), "sample": amounts[:3],
                    "generic": bool(_GENERIC.search(r["heading"])), "body": body[:1200]})
        o = out[-1]
        o["specific"] = (not o["generic"]) and (o["in_heading_figures"] > 0 or o["figures"] >= 3
                                                 or bool(_NAMED.search(r["heading"])))
    nums = [r["printed"] for r in out if r["printed"]]
    top = max(nums) if nums else None
    missing = sorted(set(range(1, top + 1)) - set(nums)) if top else []
    return {"status": "read", "first_page": first, "last_page": last, "count": len(out), "printed_count": top,
            "missing_numbers": missing, "complete": bool(top) and not missing and len(out) == top, "risks": out}
