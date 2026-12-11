#!/usr/bin/env python3
"""
find_pages.py - find the RHP/DRHP pages a skill needs, so the model never reads 500 pages.

Usage:
  python find_pages.py <file.pdf> <out_dir> <skill or section ...>   rank and slice sections
  python find_pages.py <file.pdf> --pages 332-335                     print exact pages
  python find_pages.py <file.pdf> --pages 221 --layout                re-read a scrambled table with a second engine
  add --work <dir> to --pages/--grep if your work folder is not ./work
  python find_pages.py <file.pdf> --grep "contingent liabilities"     list pages containing a phrase

Skills: forensic, promoter, valuation, business, risk. Sections: see SECTIONS below.

How it works (deterministic, same PDF in -> same pages out):
  1. Extracts text page by page with pypdf. Any page that comes out nearly empty (tables often do)
     is re-extracted with pdfplumber or the pdftotext command, so tables are not lost.
  2. Scores each page per section. A section HEADING near the top of the page scores far more than a
     passing mention, and pages dense with numbers score more for financial statements.
  3. Writes <out_dir>/<section>.txt with the top pages only (statements also get the following page,
     since they run over), ranked best first, each headed "--- PDF PAGE n (printed p. m) ---".
  4. Writes <out_dir>/page_index.json and prints: document type, unit, statement basis, whether the
     price band is still [●], and the printed-page offset.
Cite PDF page numbers. The printed page is shown alongside for readers who use the printed number.
"""
import json, os, re, sys, subprocess

# heading anchors (strong) and body anchors (weak) per section
SECTIONS = {
    "restated_pl": (["restated consolidated statement of profit and loss", "restated statement of profit and loss",
                     "restated standalone statement of profit and loss", "statement of profit and loss"],
                    ["revenue from operations", "profit for the year", "total income", "earnings per"]),
    "restated_bs": (["restated consolidated statement of assets and liabilities", "restated statement of assets and liabilities",
                     "restated standalone statement of assets and liabilities", "statement of assets and liabilities",
                     "balance sheet"],
                    ["total equity", "trade receivables", "borrowings", "total assets", "equity share capital"]),
    "cash_flow": (["restated consolidated statement of cash flows", "restated statement of cash flows",
                   "restated standalone statement of cash flows", "statement of cash flows", "cash flow statement"],
                  ["operating activities", "investing activities", "financing activities"]),
    "auditor": (["examination report", "independent auditor", "auditor's report", "auditors' report"],
                ["emphasis of matter", "qualified opinion", "key audit matter", "companies (auditor's report) order",
                 "audit trail", "edit log", "caro"]),
    "restatement": (["restatement adjustments", "statement of adjustments", "material restatement",
                     "reconciliation between audited"], ["audit qualifications", "adjustments to", "prior period"]),
    "contingent": (["contingent liabilities"], ["claims against the company not acknowledged", "bank guarantee",
                                                 "disputed", "commitments"]),
    "accounting_policy": (["significant accounting policies", "material accounting policies"],
                          ["revenue recognition", "change in accounting policy", "ind as 115"]),
    "receivables_ageing": (["ageing of trade receivables", "trade receivables ageing schedule"],
                           ["outstanding for following periods", "expected credit loss", "allowance for doubtful",
                            "more than 3 years", "6 months - 1 year", "less than 6 months"]),
    "cwip_intangibles": (["capital work-in-progress", "capital work in progress"],
                         ["cwip ageing", "intangible assets under development", "projects in progress"]),
    "other_income": (["other income"], ["interest income", "gain on sale", "fair value gain", "dividend income"]),
    "related_party": (["related party transactions", "related party disclosures", "summary of related party"],
                      ["key managerial personnel", "relatives of", "nature of relationship"]),
    "offer_structure": (["the offer", "offer document summary", "summary of the offer", "details of the offer"],
                        ["offer for sale", "fresh issue", "selling shareholder", "offered shares"]),
    "capital_structure": (["capital structure", "history of the equity share capital", "history of share capital",
                           "build-up of"], ["weighted average cost of acquisition", "average cost of acquisition",
                                            "bonus", "allotment", "pledge"]),
    "pre_ipo_price": (["price per share of our company based on", "weighted average cost of acquisition of all shares"],
                      ["primary issuances", "secondary transactions", "last eighteen months", "last 18 months"]),
    "objects": (["objects of the offer", "objects of the issue"],
                ["general corporate purposes", "repayment", "prepayment", "monitoring agency", "net proceeds"]),
    "promoters_mgmt": (["our promoters and promoter group", "our management", "board of directors"],
                       ["independent director", "key managerial personnel", "senior management", "remuneration"]),
    "group_companies": (["our group companies", "group companies"], ["common pursuits", "conflict of interest",
                                                                    "related business"]),
    "shareholding": (["shareholding pattern"], ["pre-offer", "post-offer", "promoter and promoter group", "public"]),
    "basis_for_price": (["basis for offer price", "basis for issue price"],
                        ["comparison with listed industry peers", "price/earning", "p/e ratio", "return on net worth",
                         "net asset value per"]),
    "kpi": (["key performance indicators"], ["kpis", "operational", "non-gaap", "ebitda margin", "definition"]),
    "business": (["our business"], ["our strengths", "our strategies", "capacity utilisation", "installed capacity",
                                    "products", "customers"]),
    "concentration": (["customer concentration", "top 10 customers", "top ten customers"],
                      ["top 5 customers", "top five customers", "largest customer", "top 10 suppliers",
                       "top ten suppliers", "% of revenue from operations", "single customer"]),
    "industry": (["industry overview"], ["industry report", "commissioned", "market size", "cagr"]),
    "risk_factors": (["risk factors"], ["internal risk", "external risk", "risks relating to", "could adversely affect"]),
    "litigation": (["outstanding litigation and material developments", "outstanding litigation"],
                   ["criminal proceedings", "tax proceedings", "actions taken by regulatory", "statutory or regulatory",
                    "disciplinary action", "material civil", "show cause"]),
    "approvals": (["government and other approvals"], ["material approvals", "pending approvals", "applied for",
                                                       "expired"]),
    "mdna": (["management's discussion and analysis"], ["results of operations", "significant factors affecting",
                                                         "comparison of"]),
    "debt": (["financial indebtedness"], ["sanctioned amount", "outstanding amount", "covenant", "restrictive"]),
}
STATEMENTS = {"restated_pl", "restated_bs", "cash_flow"}
MULTI_PAGE = STATEMENTS | {"related_party", "litigation", "capital_structure", "basis_for_price"}  # tables that run over

SKILL_SECTIONS = {
    "forensic": ["restated_pl", "restated_bs", "cash_flow", "auditor", "restatement", "contingent",
                 "accounting_policy", "receivables_ageing", "cwip_intangibles", "other_income", "related_party"],
    "promoter": ["offer_structure", "capital_structure", "pre_ipo_price", "related_party", "objects",
                 "promoters_mgmt", "group_companies", "shareholding", "litigation", "restated_pl", "cash_flow"],
    "valuation": ["basis_for_price", "kpi", "offer_structure", "capital_structure", "pre_ipo_price",
                  "restated_pl", "restated_bs", "cash_flow"],
    "business": ["restated_pl", "restated_bs", "cash_flow", "kpi", "business", "concentration", "industry",
                 "mdna", "debt", "receivables_ageing"],
    "risk": ["risk_factors", "litigation", "contingent", "approvals", "concentration", "auditor", "debt",
             "restated_pl", "restated_bs", "promoters_mgmt"],
}
TOP_N = 3            # pages per section; read more with --pages
CHAR_CAP = 30000     # characters per section slice, to protect the context window


def _plumber_page(pdf, n, layout=False):
    try:
        import pdfplumber
        with pdfplumber.open(pdf) as d:
            return d.pages[n - 1].extract_text(layout=layout) or ""
    except Exception:
        return ""


def _pdftotext_page(pdf, n):
    try:
        return subprocess.run(["pdftotext", "-layout", "-f", str(n), "-l", str(n), pdf, "-"],
                              capture_output=True, text=True, timeout=60).stdout
    except Exception:
        return ""


def alt_pages(pdf, nums, cap=40):
    """Second text engine for several pages, opening the PDF once: pdfplumber layout mode, then pdftotext."""
    out = {}
    nums = list(nums)[:cap]
    try:
        import pdfplumber
        with pdfplumber.open(pdf) as d:
            for n in nums:
                try:
                    out[n] = d.pages[n - 1].extract_text(layout=True) or ""
                except Exception:
                    out[n] = ""
    except Exception:
        pass
    for n in nums:
        if len(out.get(n, "").strip()) < 50:
            t2 = _pdftotext_page(pdf, n)
            if len(t2.strip()) > len(out.get(n, "").strip()):
                out[n] = t2
    return out


def alt_page(pdf, n):
    return alt_pages(pdf, [n]).get(n, "")


def load_pages(pdf, cache_dir=None):
    """Extract every page once and cache it next to the work files, so --pages and --grep are fast."""
    st_ = os.stat(pdf)
    key = f"{os.path.basename(pdf)}|{st_.st_size}|{int(st_.st_mtime)}"
    cache = os.path.join(cache_dir or os.path.dirname(os.path.abspath(pdf)), ".pages_cache.json")
    try:
        c = json.load(open(cache))
        if c.get("key") == key:
            return c["pages"]
    except Exception:
        pass
    pages = []
    try:
        from pypdf import PdfReader
        pages = [(p.extract_text() or "") for p in PdfReader(pdf).pages]
    except Exception:
        pass
    if not pages:
        try:
            import pdfplumber
            with pdfplumber.open(pdf) as d:
                pages = [(p.extract_text() or "") for p in d.pages]
        except Exception:
            pass
    if not pages:
        out = subprocess.run(["pdftotext", "-layout", pdf, "-"], capture_output=True, text=True,
                             encoding="utf-8", errors="replace").stdout
        pages = out.split("\f")
    short = [i + 1 for i, t in enumerate(pages) if len(t.strip()) < 200]   # tables often extract near-empty
    for n, alt in alt_pages(pdf, short).items():
        if len(alt.strip()) > len(pages[n - 1].strip()):
            pages[n - 1] = alt
    try:
        json.dump({"key": key, "pages": pages, "layout": {}}, open(cache, "w"))
    except Exception:
        pass
    return pages


def printed_label(text):
    """The page number printed in this page's footer or header, if one is there."""
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    for l in (lines[-1:] + lines[:1]) if lines else []:
        m = re.fullmatch(r"-?\s*([A-Z]{1,2}-?\s?\d{1,3}|\d{1,3}|[ivxlc]{1,6})\s*-?", l)
        if m:
            return m.group(1).replace(" ", "")
    return None


def printed_offset(pages):
    """Most common (pdf_page - printed_page) from page-number footers."""
    from collections import Counter
    c = Counter()
    for i, t in enumerate(pages):
        lines = [l.strip() for l in t.strip().splitlines() if l.strip()]
        for l in (lines[-1:] + lines[:1]) if lines else []:
            if re.fullmatch(r"\d{1,3}", l):
                c[(i + 1) - int(l)] += 1
    return c.most_common(1)[0][0] if c else 0


def score(text, heads, body, statement):
    low = text.lower()
    top = low[:500]
    s = 0
    for h in heads:
        if h in top:
            s += 30
        elif h in low:
            s += 4
    for b in body:
        if b in low:
            s += 3 + min(low.count(b), 4)
    nums = len(re.findall(r"\(?\d[\d,]*\.\d{2}\)?", text))
    if statement:
        s += min(nums, 60) // 3 if s else 0
    if "table of contents" in low or "definitions and abbreviations" in low or "conventional and general terms" in low:
        s //= 5
    if statement and ("summary of" in top or "risk factor" in top):
        s //= 3
    return s


def detect_unit(pages):
    blob = " ".join(pages[:450]).lower()
    counts = {
        "₹ million": len(re.findall(r"(?:₹|rs\.?|inr)\s*(?:in\s*)?millions?|in ₹ million|(?:₹|rs\.?) mn", blob)),
        "₹ lakh": len(re.findall(r"(?:₹|rs\.?|inr)\s*(?:in\s*)?lakhs?|in ₹ lakh", blob)),
        "₹ crore": len(re.findall(r"(?:₹|rs\.?|inr)\s*(?:in\s*)?crores?|in ₹ crore", blob)),
    }
    best = max(counts, key=counts.get)
    return (best if counts[best] else "not detected - read the statement header"), counts


def parse_range(s, n):
    out = []
    for part in s.split(","):
        a, _, b = part.partition("-")
        a, b = int(a), int(b or a)
        out += [p for p in range(a, b + 1) if 1 <= p <= n]
    return out


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        print(__doc__); sys.exit(1)
    pdf = a[0]
    if "--work" in a:
        cache_dir = a[a.index("--work") + 1]
    else:
        cache_dir = a[1] if a[1] not in ("--pages", "--grep") else "work"   # text cache lives in the work folder
    os.makedirs(cache_dir, exist_ok=True)
    pages = load_pages(pdf, cache_dir)
    n = len(pages)
    off = printed_offset(pages)

    def label(p):
        pl = printed_label(pages[p - 1])
        return f"--- PDF PAGE {p}" + (f" (printed p. {pl})" if pl else "") + " ---"

    if a[1] == "--pages":
        layout = "--layout" in a
        want = parse_range(a[2], n)
        lay = alt_pages(pdf, want) if layout else {}
        if layout:   # keep layout text so verify.py can match quotes taken from it
            cp = os.path.join(cache_dir, ".pages_cache.json")
            try:
                c = json.load(open(cp)); c.setdefault("layout", {}).update({str(k): v for k, v in lay.items()})
                json.dump(c, open(cp, "w"))
            except Exception:
                pass
        for p in want:
            print(f"\n{label(p)}{' [layout engine]' if layout else ''}\n{lay.get(p, '') if layout else pages[p-1]}")
        return
    if a[1] == "--grep":
        q = a[2].lower()
        hits = [i + 1 for i, t in enumerate(pages) if q in t.lower()]
        print(f"'{a[2]}' on {len(hits)} pages: {hits}")
        for p in hits[:40]:
            line = next((l.strip() for l in pages[p-1].splitlines() if q in l.lower()), "")
            print(f"  p.{p}: {line[:160]}")
        return

    out, req = a[1], a[2:] or ["all"]
    names = []
    for r in req:
        if r == "all":
            names += list(SECTIONS)
        elif r in SKILL_SECTIONS:
            names += SKILL_SECTIONS[r]
        elif r in SECTIONS:
            names.append(r)
        else:
            print(f"unknown '{r}'. Options: {', '.join(list(SKILL_SECTIONS) + list(SECTIONS))}"); sys.exit(1)
    names = list(dict.fromkeys(names))
    os.makedirs(out, exist_ok=True)

    first = (pages[0] + " " + (pages[1] if n > 1 else "")).lower()
    doc = ("DRHP" if "draft red herring prospectus" in first else
           "RHP" if "red herring prospectus" in first else
           "Prospectus" if "prospectus" in first else "unknown")
    head = " ".join(pages[:15])
    price_pending = "[●]" in head or "[•]" in head
    unit, unit_counts = detect_unit(pages)
    lowall = " ".join(pages).lower()
    cons, stand = lowall.count("restated consolidated"), lowall.count("restated standalone")
    basis = "consolidated" if cons > stand else "standalone" if stand > cons else "unclear - read the statement headings"

    index = {"pdf": os.path.basename(pdf), "total_pages": n, "document": doc, "price_band_pending": price_pending,
             "unit": unit, "unit_counts": unit_counts, "statement_basis": basis,
             "printed_page_offset": off, "sections": {}}
    for name in names:
        heads, body = SECTIONS[name]
        st = name in STATEMENTS
        ranked = sorted(((score(t, heads, body, st), i + 1) for i, t in enumerate(pages)), key=lambda x: (-x[0], x[1]))
        top = [p for s, p in ranked if s > 0][:TOP_N]
        want = []
        for p in top:
            want.append(p)
            if name in MULTI_PAGE and p + 1 <= n and p + 1 not in want:
                want.append(p + 1)
        index["sections"][name] = top
        with open(os.path.join(out, f"{name}.txt"), "w", encoding="utf-8") as fh:
            fh.write(f"# {name}: top pages, best first. More candidates: {[q for s_, q in ranked if s_ > 0][TOP_N:TOP_N+6]}. "
                     f"Use --pages to read them, --grep to search.\n")
            used = 0
            for p in want:
                block = f"\n{label(p)}\n{pages[p-1]}\n"
                if used + len(block) > CHAR_CAP:
                    fh.write(f"\n[slice capped at {CHAR_CAP} characters; read PDF page {p} with --pages]\n")
                    break
                fh.write(block); used += len(block)

    json.dump(index, open(os.path.join(out, "page_index.json"), "w"), indent=2, ensure_ascii=False)
    print(f"{index['pdf']}: {n} pages | {doc} | price band pending: {price_pending} | unit: {unit} | "
          f"basis: {basis} | printed page = PDF page - {off}")
    for k, v in index["sections"].items():
        print(f"  {k:<20} best pages {v}" if v else f"  {k:<20} NOT FOUND - try --grep with the heading")


if __name__ == "__main__":
    main()
