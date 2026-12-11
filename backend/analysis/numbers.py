"""Reading numbers and table rows from prospectus text. Pure functions, no I/O.

A statement row looks like:  "Revenue from operations 24 7,342.31 4,852.54 25,786.00 19,024.66 15,533.82"
label, an optional note number, then one number per period. Brackets mean negative, a lone dash or the word Nil means zero.
"""
import re

_NUM = re.compile(r"^\(?-?\d[\d,]*\.?\d*\)?$")
_DASH = {"-", "–", "—", "−", "Nil", "nil", "NIL"}
# a note reference at the end of a label: 4A, 34, 38(f), 7B, 5.3A, 9.3.2
# or a roman-numeral note: II.II, I.XIII
_NOTE_AT_END = re.compile(r"\s+(\d{1,3}(?:\.\d{1,2}){0,2}[A-Za-z]?(\([a-z]\))?|[IVX]{1,6}(\.[IVX]{1,6})?)$")
# list markers: (i)  (a)  -  i)  1)  a.
_LIST_PREFIX = re.compile(r"^(\(([ivx]+|[a-z])\)|([ivx]+|[a-z]|\d{1,2})\)|[a-z]\.(?=\s)|[-•*])\s*", re.I)


def is_number(tok):
    return tok in _DASH or bool(_NUM.match(tok))


def parse_number(tok):
    """'(154.88)' -> -154.88; '7,342.31' -> 7342.31; '-' -> 0.0; anything else -> None."""
    if tok in _DASH:
        return 0.0
    if not _NUM.match(tok):
        return None
    neg = tok.startswith("(") or tok.startswith("-")
    try:
        v = float(tok.strip("()").lstrip("-").replace(",", ""))
    except ValueError:
        return None
    return -v if neg else v


_ROMAN_PREFIX = re.compile(r"^[IVX]{1,4}\.?\s+(?=[A-Za-z(])")     # "V Profit for the year", "II Expenses"


# a subtotal marker at the end of a label: "TOTAL EQUITY (C)", "TOTAL ASSETS (A+B)", "PROFIT FOR THE YEAR (V+VI)"
_SUBTOTAL_AT_END = re.compile(r"\s*\((?:[A-Za-z]|[IVXivx]{1,4})(?:\s*[+\-]\s*(?:[A-Za-z]|[IVXivx]{1,4}))*\)$")


def clean_label(label):
    """Lower-case, list markers and trailing note references removed, spaces collapsed."""
    s = re.sub(r"\s+", " ", label.replace("&", " and ")).strip()
    s = re.sub(r"\s+", " ", s)
    s = _ROMAN_PREFIX.sub("", s)
    s = _LIST_PREFIX.sub("", s)
    s = _NOTE_AT_END.sub("", s)
    s = _SUBTOTAL_AT_END.sub("", s)
    return s.strip().lower()


def parse_row(line, ncols):
    """One text line -> (label, values) or None.

    The values are the last `ncols` numbers of the trailing run of numeric tokens. If the run holds one more
    number than there are periods, the extra first one is the note number and is dropped. Lines with fewer
    numbers than periods are headings or wrapped text and are skipped, never guessed at.
    """
    toks = line.split()
    i = len(toks)
    while i > 0 and is_number(toks[i - 1]):
        i -= 1
    run = toks[i:]
    if len(run) < ncols or not run:
        return None
    if all(t in _DASH for t in run) and len(run) < ncols:
        return None
    values = [parse_number(t) for t in run[-ncols:]]
    if any(v is None for v in values):
        return None
    label = " ".join(toks[:i] + run[:-ncols])
    if not label.strip():
        return None              # a sub-total printed without its label (the label is further down the page)
    return label, values
