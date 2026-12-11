"""Fetch older red herring prospectuses from SEBI's public-issues filings, for the long-term back-test only.

    backend/.venv/Scripts/python.exe backend/scripts/fetch_sebi_rhp.py select      # print the candidate issues (rule below)
    backend/.venv/Scripts/python.exe backend/scripts/fetch_sebi_rhp.py fetch       # find, download and register them
    backend/.venv/Scripts/python.exe backend/scripts/fetch_sebi_rhp.py fetch SYMBOL ...   # only these

Source: sebi.gov.in "Public Issues > Red Herring Documents filed with ROC" (the same list the site's own search form shows).
SEBI's Website Policy has no bar on automated access; it asks for permission before material is *reproduced*, so the PDFs stay
in data/ (not published) and only figures read from them are shown. One request at a time, 2.5 s apart (PoliteClient's floor).

Selection rule (made without looking at any outcome): issues in hist_ipo with a 63-day close, listed 2024-01-01 to 2026-02-28,
every 4th one in listing-date order, skipping any already in the `ipo` table.

Each fetched issue is stored in `ipo` with board='backtest' so it never appears on the dashboard, in the alerts or in the NSE
refresh (those all filter board='mainboard'). The back-test endpoint reads every row of `ipo`.
"""
import hashlib
import html
import os
import re
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import httpx

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
os.chdir(BACKEND)
from app import db                                       # noqa: E402
from analysis.pipeline import issue_dir                  # noqa: E402
from collectors.http import PoliteClient, UA             # noqa: E402
from collectors.nse import now_iso                       # noqa: E402

LIST_PAGE = "https://www.sebi.gov.in/sebiweb/home/HomeAction.do?doListing=yes&sid=3&ssid=15&smid=11"
LIST_AJAX = "https://www.sebi.gov.in/sebiweb/ajax/home/getnewslistinfo.jsp"
STEP = 4
FIRST, LAST = "2024-01-01", "2026-02-28"


def candidates(conn):
    rows = conn.execute("SELECT h.symbol, h.company, h.open_date, h.close_date, h.listing_date, h.issue_price, h.issue_type "
                        "FROM hist_ipo h JOIN hist_listing l ON l.symbol=h.symbol AND l.open_date=h.open_date "
                        "WHERE l.d63_close IS NOT NULL AND h.listing_date BETWEEN ? AND ? ORDER BY h.listing_date, h.symbol",
                        (FIRST, LAST)).fetchall()
    have = {r["symbol"] for r in conn.execute("SELECT symbol FROM ipo")}
    return [r for i, r in enumerate(rows) if i % STEP == 0 and r["symbol"] not in have]


def norm(name):
    n = re.sub(r"\b(limited|ltd|private|pvt)\b\.?", " ", name.lower().replace("limited", " limited "))
    return re.sub(r"[^a-z0-9]+", " ", n).strip()


class Sebi:
    def __init__(self):
        self.polite = PoliteClient(min_gap_seconds=2.5)
        self.polite.get(LIST_PAGE, accept="text/html")            # session cookie, as the browser would hold

    def search(self, company, open_date):
        o = date.fromisoformat(open_date)
        body = dict(nextValue="1", next="s", search=re.sub(r"(?i)\s*limited\s*$", "", company).strip(),
                    fromDate=(o - timedelta(days=75)).strftime("%d-%m-%Y"), toDate=(o + timedelta(days=3)).strftime("%d-%m-%Y"),
                    fromYear="", toYear="", deptId="-1", sid="3", ssid="15", smid="11", ssidhidden="15", intmid="-1",
                    sText="Filings", ssText="Public Issues", smText="Red Herring Documents filed with ROC", doDirect="-1")
        with self.polite._lock:                                   # share the one-request-at-a-time gap
            wait = 2.5 - (time.monotonic() - self.polite._last.get("www.sebi.gov.in", -1e9))
            if wait > 0:
                time.sleep(wait)
            self.polite._last["www.sebi.gov.in"] = time.monotonic()
            r = self.polite._http.post(LIST_AJAX, data=body, headers={"Referer": LIST_PAGE, "X-Requested-With": "XMLHttpRequest"})
        if r.status_code != 200:
            raise RuntimeError(f"SEBI search HTTP {r.status_code}")
        out = []
        for m in re.finditer(r"<tr.*?</tr>", r.text.split("#@#")[0], re.S):
            link = re.search(r"href='([^']+\.html)'", m.group(0))
            if link:
                title = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", m.group(0)))).strip()
                out.append((title, link.group(1)))
        return out

    def pdf_url(self, page_url):
        t = self.polite.get(page_url, accept="text/html").decode("utf-8", "ignore")
        m = re.search(r"file=(https://www\.sebi\.gov\.in/sebi_data/[^\"' ]+\.pdf)", t, re.I)
        return m.group(1) if m else None


def find(sebi, row):
    want = norm(row["company"])
    best = None
    for title, link in sebi.search(row["company"], row["open_date"]):
        base = re.sub(r"^[A-Z][a-z]{2} \d{1,2}, \d{4}\s+", "", title)           # the list prefixes the filing date
        base = re.sub(r"(?i)\s*[-–]\s*(rhp|red herring.*)$", "", base).strip()
        if re.search(r"(?i)addend|corrigend|abridged|draft", title) or not re.search(r"(?i)\brhp\b|red herring", title):
            continue
        if norm(base) == want:
            best = (title, link)
            break
    return best


def register(conn, row, url, body):
    if not body.startswith(b"%PDF"):
        raise ValueError("not a PDF")
    sha = hashlib.sha256(body).hexdigest()
    d = issue_dir(row["symbol"]) / "rhp"
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"rhp_{sha[:10]}.pdf"
    path.write_bytes(body)
    now = now_iso()
    conn.execute("INSERT OR IGNORE INTO ipo(symbol, company, board, open_date, close_date, listing_date, issue_type, rhp_url, nse_status, first_seen, last_seen) "
                 "VALUES (?,?,?,?,?,?,?,?,?,?,?)", (row["symbol"], row["company"], "backtest", row["open_date"], row["close_date"],
                                                   row["listing_date"], row["issue_type"], url, "Closed", now, now))
    conn.execute("INSERT OR IGNORE INTO document(symbol, kind, url, sha256, path, size_bytes, fetched_at) VALUES (?,?,?,?,?,?,?)",
                 (row["symbol"], "rhp", url, sha, str(path), len(body), now))
    conn.commit()


def main(argv):
    conn = db.connect()
    cands = candidates(conn)
    if argv and argv[0] == "select":
        for r in cands:
            print(r["symbol"], r["listing_date"], r["company"])
        print(len(cands), "candidates")
        return
    only = {a.upper() for a in argv[1:]}
    sebi = Sebi()
    for r in cands:
        if only and r["symbol"] not in only:
            continue
        if conn.execute("SELECT 1 FROM document WHERE symbol=? AND kind='rhp'", (r["symbol"],)).fetchone():
            print(r["symbol"], "already stored", flush=True)
            continue
        try:
            hit = find(sebi, r)
            if not hit:
                print(r["symbol"], "NOT FOUND on SEBI list:", r["company"], flush=True)
                continue
            pdf = sebi.pdf_url(hit[1])
            if not pdf:
                print(r["symbol"], "no PDF link on", hit[1], flush=True)
                continue
            body = sebi.polite.get(pdf, accept="application/pdf")
            register(conn, r, pdf, body)
            print(r["symbol"], "stored", len(body) // 1024, "KB", pdf, flush=True)
        except Exception as e:                                        # noqa: BLE001 - report and carry on
            print(r["symbol"], "FAILED", str(e)[:200], flush=True)
            if "403" in str(e) or "HTTP 4" in str(e) and "404" not in str(e):
                print("blocked or refused: stopping rather than working around it", flush=True)
                break


if __name__ == "__main__":
    main(sys.argv[1:])
