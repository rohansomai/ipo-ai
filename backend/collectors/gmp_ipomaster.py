"""Unofficial grey-market premium from ipomaster.net, read once from its public GMP page (one request per run, through the polite client).

The site's owner is known to the project owner, who arranged use of the page for this personal dashboard. Every stored figure is labelled
"IPO Master" and shown as unofficial and information only (engines/gmp.py). A figure is stored only when the issue's name matches exactly and the
price on the page equals our price band, so a wrong match never shows as a fact."""
import html
import re
from datetime import datetime, timezone

URL = "https://ipomaster.net/ipo-gmp"
SOURCE = "IPO Master"
_NOISE = {"limited", "ltd", "private", "pvt"}


def _text(cell):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", cell))).strip()


def _rupees(s):
    m = re.search(r"([+\-\u2212])?\s*\u20b9\s*([\d,]+(?:\.\d+)?)", s or "")
    if not m:
        return None
    v = float(m.group(2).replace(",", ""))
    return -v if m.group(1) in ("-", "\u2212") else v


def name_key(name):
    """Company name reduced to its words, without Limited / Pvt, so 'Krishna Buildspace Limited' equals 'Krishna Buildspace'."""
    words = re.sub(r"[^a-z0-9 ]", " ", (name or "").lower().replace("&", " and ")).split()
    return " ".join(w for w in words if w not in _NOISE)


def parse(body):
    """Rows of the GMP table: [{name, gmp_rs, price}]. A row whose GMP or price cannot be read as rupees is left out (never guessed)."""
    t = body.decode("utf-8", "replace") if isinstance(body, (bytes, bytearray)) else body
    for tb in re.findall(r"<table.*?</table>", t, re.S):
        rows = re.findall(r"<tr.*?</tr>", tb, re.S)
        if not rows:
            continue
        head = [_text(c) for c in re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", rows[0], re.S)]
        if "GMP" not in head or "Price" not in head:
            continue
        gi, pi = head.index("GMP"), head.index("Price")
        out = []
        for r in rows[1:]:
            cells = [_text(c) for c in re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", r, re.S)]   # the company name is a row-header <th>
            if len(cells) <= max(gi, pi):
                continue
            name = re.split(r"\s+IPO\b", cells[0])[0].strip()
            gmp, price = _rupees(cells[gi]), _rupees(cells[pi])
            if name and gmp is not None and price:
                out.append({"name": name, "gmp_rs": gmp, "price": price})
        return out
    return []


def refresh(conn, client, now=None, get=None):
    """Fetch the page and store a reading for each issue we track. Returns (stored, skipped_text)."""
    from engines import gmp as gmp_engine
    now = now or datetime.now(timezone.utc)
    body = (get or client.get)(URL, accept="text/html")
    rows = parse(body)
    if not rows:
        raise ValueError("no GMP table found on the page (layout changed?)")
    ours = {}
    for r in conn.execute("SELECT symbol, company, price_cap FROM ipo WHERE board='mainboard'"):
        ours.setdefault(name_key(r["company"]), r)
    stored, skipped = 0, []
    for row in rows:
        mine = ours.get(name_key(row["name"]))
        if not mine:
            continue
        if not mine["price_cap"] or abs(mine["price_cap"] - row["price"]) > 0.5:
            skipped.append(f"{mine['symbol']} price differs")
            continue
        if gmp_engine.check_entry(row["gmp_rs"], mine["price_cap"]):
            skipped.append(f"{mine['symbol']} figure refused")
            continue
        conn.execute("INSERT INTO gmp_obs(symbol, gmp_rs, source, observed_at, entered_at) VALUES(?,?,?,?,?)",
                     (mine["symbol"], row["gmp_rs"], SOURCE, now.isoformat(timespec="seconds"), now.isoformat(timespec="seconds")))
        stored += 1
    conn.commit()
    return stored, "; ".join(skipped)
