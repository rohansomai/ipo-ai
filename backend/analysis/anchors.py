"""Anchor-investor allocation tables read from NSE's scanned 'Anchor Intimation Letter' PDFs, with free OCR.

Needs `pypdfium2` (renders pages) and `rapidocr-onnxruntime` (reads them); both are optional. Without them
`ocr_available()` is False and nothing here runs. OCR (`ocr_boxes`) is split from parsing (`parse_boxes`) so the
parsing can be tested on stored boxes.

A row of the table reads: serial, name, shares allocated, % of anchor portion, price per share, total amount.
OCR often breaks a row over several text lines, so rows are found by arithmetic (shares x price = amount) and
placed by position, not by reading lines. The letter states the total shares allocated, and the rows must add up
to it exactly; otherwise the result is marked not ok and must not be trusted.
"""
import re

TOTAL = re.compile(r"allocation\s*of\s*(?:an\s*aggregate\s*of\s*)?([0-9][0-9\s,]{4,}?)\s*Equity\s*Shares", re.I)


def ocr_available():
    """True when both packages are installed. Checked without importing them: the models are large."""
    import importlib.util
    return all(importlib.util.find_spec(m) for m in ("pypdfium2", "rapidocr_onnxruntime"))


def ocr_boxes(pdf_path, scale=2.5):
    """Every text box OCR finds: {'page', 'x0', 'y0', 'x1', 'y1', 'text'} in page pixels."""
    import numpy as np
    import pypdfium2 as pdfium
    from rapidocr_onnxruntime import RapidOCR
    engine = RapidOCR()
    pdf = pdfium.PdfDocument(pdf_path)
    out = []
    for i in range(len(pdf)):
        img = np.array(pdf[i].render(scale=scale).to_pil().convert("RGB"))
        found, _ = engine(img)
        for b, t, _conf in found or []:
            xs, ys = [p[0] for p in b], [p[1] for p in b]
            out.append({"page": i + 1, "x0": min(xs), "y0": min(ys), "x1": max(xs), "y1": max(ys), "text": t})
    return out


def read_pdf(pdf_path):
    """OCR an anchor letter and parse its table. Slow on a CPU: about 20-40 seconds a letter."""
    return parse_boxes(ocr_boxes(pdf_path))


def lines_of(boxes):
    """Text lines in reading order, page by page."""
    out = []
    for page in sorted({b["page"] for b in boxes}):
        out += group_lines([([(b["x0"], b["y0"]), (b["x1"], b["y0"]), (b["x1"], b["y1"]), (b["x0"], b["y1"])],
                              b["text"], 1.0) for b in boxes if b["page"] == page])
    return out


def group_lines(boxes):
    """[(box, text, conf)] -> list of line strings. box is 4 corner points."""
    items = sorted(((b[0][1], b[0][0], b[2][1] - b[0][1], t) for b, t, _ in boxes))
    lines, cur, cur_y, cur_h = [], [], None, 1
    for y, x, h, t in items:
        if cur and abs(y - cur_y) > 0.6 * cur_h:
            lines.append(cur)
            cur = []
        if not cur:
            cur_y, cur_h = y, max(h, 1)
        cur.append((x, t))
    if cur:
        lines.append(cur)
    return [" ".join(t for _, t in sorted(ln)) for ln in lines]


def _int(s):
    return int(re.sub(r"[^\d]", "", s))


_NUM_IN_TEXT = re.compile(r"\d[\d,]*(?:\.\d+)?%?")
_SERIAL = re.compile(r"^(\d{1,3}[A-Za-z]?)[.)]?$")


def _number_tokens(boxes):
    """Numbers inside the boxes, with an estimated x for each (a box may hold several, e.g. '986,860 17.78%')."""
    out = []
    for b in boxes:
        t = b["text"]
        for m in _NUM_IN_TEXT.finditer(t):
            raw = m.group(0)
            digits = raw.rstrip("%").replace(",", "")
            try:
                v = float(digits)
            except ValueError:
                continue
            w = b["x1"] - b["x0"]
            out.append({"page": b["page"], "y": (b["y0"] + b["y1"]) / 2, "h": b["y1"] - b["y0"],
                        "x": b["x0"] + w * m.start() / max(len(t), 1), "value": v, "raw": raw,
                        "pct": raw.endswith("%"), "whole": float(v).is_integer()})
    return out


def _price_and_pairs(toks):
    """The allocation price is the number p for which the most (shares, amount) pairs satisfy shares x p = amount
    on the same page and nearly the same height. Returns (p, [(shares_tok, amount_tok)]) or (None, [])."""
    whole = [t for t in toks if t["whole"] and not t["pct"] and t["value"] >= 1]
    by_page = {}
    for t in whole:
        by_page.setdefault(t["page"], {}).setdefault(round(t["value"]), []).append(t)
    cands = {t["value"] for t in toks if not t["pct"] and 1 <= t["value"] <= 100000 and t["whole"]}
    best = (None, [])
    for p in cands:
        pairs = []
        for a in whole:
            if a["value"] * p < 10000:              # an amount is at least five digits; skips serials and prices
                continue
            for b in by_page.get(a["page"], {}).get(round(a["value"] * p), []):
                if b is not a and abs(b["y"] - a["y"]) <= 4 * max(a["h"], b["h"]) and b["x"] > a["x"]:
                    pairs.append((abs(b["y"] - a["y"]), a, b))
        pairs.sort(key=lambda z: z[0])
        used, chosen = set(), []
        for _, a, b in pairs:                        # each printed number belongs to one row
            if id(a) in used or id(b) in used:
                continue
            used.update((id(a), id(b)))
            chosen.append((a, b))
        if len(chosen) > len(best[1]):
            best = (p, chosen)
    return best


_HEADER = re.compile(r"(?i)\b(name\s*of|investors?\b|allocated|allocation|portion|per\s*equity|price|sr\.?\s|no\.|total)")
_LEAD_SERIAL = re.compile(r"^(\d{1,3}[A-Za-z]?)[.)]?\s+(?=\D)")


def _median(xs):
    xs = sorted(xs)
    return xs[len(xs) // 2] if xs else 0


def _names(boxes, row_toks):
    """(serial, name) for each row: the text left of the row's numbers. A long name wraps onto more lines, and
    which row a wrapped line belongs to depends on whether the letter top-aligns or centres its table cells."""
    out = []
    for page in sorted({a["page"] for a in row_toks}):
        rows = [a for a in row_toks if a["page"] == page]
        h = _median([a["h"] for a in rows]) or 10
        nx = min(a["x"] for a in rows)
        cand = [b for b in boxes if b["page"] == page and b["x1"] <= nx + 2
                and rows[0]["y"] - 5 * h <= (b["y0"] + b["y1"]) / 2 <= rows[-1]["y"] + 5 * h]
        # serial column: where serial-looking boxes sit on the same line as a row's numbers
        on_row = [b["x0"] for b in cand if (_SERIAL.match(b["text"].strip()) or _LEAD_SERIAL.match(b["text"]))
                  and any(abs((b["y0"] + b["y1"]) / 2 - a["y"]) <= h for a in rows)]
        col = _median(on_row) if on_row else None
        serials, texts = [], []
        for b in cand:
            t, y = b["text"].strip(), (b["y0"] + b["y1"]) / 2
            near_col = col is not None and abs(b["x0"] - col) <= 2 * h
            if _SERIAL.match(t) and near_col:
                serials.append((y, _SERIAL.match(t).group(1)))
                continue
            if re.fullmatch(r"[0-9.,%()\s]+", t) and not _SERIAL.match(t):   # a lone "7" away from the serial
                continue                                                      # column is part of a name: "Scheme 7"
            m = _LEAD_SERIAL.match(t)
            if m and near_col:
                serials.append((y, m.group(1)))
                t = t[m.end():]
            texts.append((y, b["x0"], t))
        lines = []                                    # (y, text) per visual line
        for y, x, t in sorted(texts):
            if lines and abs(y - lines[-1][0]) <= 0.6 * h:
                lines[-1][1].append((x, t))
            else:
                lines.append((y, [(x, t)]))
        lines = [(y, " ".join(t for _, t in sorted(parts))) for y, parts in lines]
        ys = [a["y"] for a in rows]
        step = _median([b - a for a, b in zip(ys, ys[1:])]) or 3 * h
        # Two layouts: the name starts on the numbers' line and wraps downward, or the numbers sit in the middle
        # of the name. In the first, every row has name text on its numbers' line; in the second, a two-line name
        # leaves the numbers between its lines, or a name line sits just above the first row.
        bare = any(not any(abs(y - a) <= 0.5 * h for y, _ in lines) for a in ys)
        centred = bare or any(ys[0] - 2.5 * h < y < ys[0] - 0.5 * h and not _HEADER.search(t) for y, t in lines)
        if centred:
            cuts = []                                 # the widest gap between two rows (cell padding); ties: middle
            for a, b in zip(ys, ys[1:]):
                pts = [a] + [y for y, _ in lines if a + 0.5 * h < y < b - 0.5 * h] + [b]
                gap = max((pts[i + 1] - pts[i] - 0.01 * abs((pts[i] + pts[i + 1]) / 2 - (a + b) / 2), i)
                          for i in range(len(pts) - 1))[1]
                cuts.append((pts[gap] + pts[gap + 1]) / 2)
            bounds = [ys[0] - step / 2] + cuts + [ys[-1] + step / 2]
        else:
            cuts = [b - 0.5 * h for b in ys[1:]]
            bounds = [ys[0] - 0.5 * h] + cuts + [ys[-1] + step - 0.5 * h]
        for k, a in enumerate(rows):
            lo, hi = bounds[k], bounds[k + 1]
            edge = k == 0 or k == len(rows) - 1      # header text above the table, "Total" below it
            words = [t for y, t in lines if lo <= y < hi and not (edge and _HEADER.search(t) and abs(y - a["y"]) > 0.5 * h)]
            ser = min((abs(y - a["y"]), s) for y, s in serials if lo <= y < hi)[1] if any(
                lo <= y < hi for y, _ in serials) else None
            out.append((ser, re.sub(r"\s+", " ", " ".join(words)).strip()))
    return out


def parse_boxes(boxes):
    """OCR boxes -> {'total_shares', 'price', 'rows', 'sum_shares', 'missing_shares', 'ok'}.

    Every table row prints shares and the amount paid, and amount = shares x price. So a row is any pair of
    numbers that satisfies that for the one price the letter uses, however OCR broke the row into lines. Rows
    are read top to bottom until they add up to the stated total: a second table further down (the mutual-fund
    schemes inside the same allocation) repeats rows and would overshoot, so it is not counted again."""
    m = TOTAL.search(" ".join(lines_of(boxes)))
    total = _int(m.group(1)) if m else None
    price, pairs = _price_and_pairs(_number_tokens(boxes))
    pairs = [(a, b) for a, b in pairs if total is None or round(a["value"]) != total]   # the totals row
    pairs.sort(key=lambda ab: (ab[0]["page"], ab[0]["y"]))
    kept, running = [], 0
    for a, b in pairs:
        shares = int(round(a["value"]))
        if total is not None and running + shares > total:
            break                                    # past the table: the repeated mutual-fund scheme table
        kept.append((a, b))
        running += shares
    names = _names(boxes, [a for a, _ in kept])
    rows = []
    for (a, b), (serial, name) in zip(kept, names):
        on_line = [bx for bx in boxes if bx["page"] == a["page"] and abs((bx["y0"] + bx["y1"]) / 2 - a["y"]) <= a["h"]
                   and bx["x1"] > a["x"]]
        pct = next((t["value"] for t in _number_tokens(on_line) if t["pct"] or
                    (not t["whole"] and t["value"] <= 100)), None)
        rows.append({"serial": serial, "name": name, "shares": int(round(a["value"])), "pct_of_anchor": pct,
                     "price": price, "amount": int(round(b["value"]))})
    for i, r in enumerate(rows):                       # a serial OCR missed, between two that it read: 6, ?, 8
        prev = rows[i - 1]["serial"] if i else "0"
        nxt = rows[i + 1]["serial"] if i + 1 < len(rows) else None
        if r["serial"] is None and prev and prev.isdigit() and (nxt is None or (nxt.isdigit() and int(nxt) == int(prev) + 2)):
            r["serial"] = str(int(prev) + 1)
    return {"total_shares": total, "rows": rows, "sum_shares": running, "price": price,
            "missing_shares": (total - running) if total is not None else None,
            "ok": total is not None and running == total}


def main(src, out_json):
    """Worker entry point: `python -m analysis.anchors <anchor zip or pdf> <out.json>`. Runs in its own process
    because OCR loads large models; the web server only reads the JSON it writes."""
    import json
    import os
    import tempfile
    from pathlib import Path
    with open(src, "rb") as f:
        body = f.read()
    with tempfile.TemporaryDirectory() as tmp:
        pdf = Path(tmp) / "anchor.pdf"
        if body.startswith(b"%PDF"):
            pdf.write_bytes(body)
        else:
            from analysis.pipeline import extract_rhp_pdf      # same safe unzip: largest PDF, no member paths
            extract_rhp_pdf(body, pdf)
        result = read_pdf(str(pdf))
    part = out_json + ".part"
    with open(part, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False)
    os.replace(part, out_json)


if __name__ == "__main__":
    import sys
    main(sys.argv[1], sys.argv[2])
