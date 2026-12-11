# Phase 0 findings: data sources and rules (8 Dec 2026)

Tested from your laptop with plain HTTP GET requests, a normal browser User-Agent, one request every 2–3 seconds, no login. Nothing was downloaded except small JSON/HTML pages. I did not try to get around any block.

## 1. Laptop

| Item | Result | What it means |
|---|---|---|
| RAM | 31.4 GB total, about 15 GB free | Room for a 7B–8B model (4-bit, about 5–6 GB) with the browser open |
| CPU | Intel i7-1165G7, 4 cores / 8 threads | CPU-only inference works but is slow; fine for a background job |
| GPU | Intel Iris Xe (integrated) | No useful GPU for models |
| Disk | about 107 GB free | Enough for RHPs, snapshots and 2–3 models |
| Python 3.12.10, Node 24 | present | OK |
| Ollama | **not installed** | Needs your OK to download (see "Waiting on you") |
| Python deps | installed in `backend/.venv` (pypdf, pdfplumber, httpx, pytest) | OK |

## 2. Sources

| Source | Result | Use it for |
|---|---|---|
| **NSE `api/ipo-current-issue`** | Works with no cookie. Returns every open issue (mainboard and SME mixed), dates, price band, size, total subscription. 9 open issues on 8 Dec | Calendar, "open now" list |
| **NSE `api/all-upcoming-issues?category=ipo`** | Works. 5 upcoming issues (dates, band) | Upcoming list |
| **NSE `api/public-past-issues`** | Works. 1,504 past issues since 2012 (dates, band, listing date, symbol) | History for backtest and odds calibration |
| **NSE `api/ipo-active-category?symbol=X`** | Works. **NSE + BSE combined** bids by category: QIB (FII/DFI/MF/others), NII, **bNII (above ₹10 lakh), sNII (₹2–10 lakh)**, Retail (cut-off vs price bids), Total. Shares offered, shares bid, times subscribed, and an "Updated as on" time | **The live subscription feed.** Use this one |
| **NSE `api/ipo-detail?symbol=X&series=EQ`** | Works. Issue info (lot, price band, registrar, UPI cut-off, lead managers), **links to the RHP, anchor allocation report and ratios**, demand-by-price tables. Its `bidDetails` block is **NSE-only**, so it is lower than the combined view | Issue facts and document links. Do **not** use its `bidDetails` as the subscription |
| **NSE document archive** (`nsearchives.nseindia.com/content/ipo/RHP_<SYMBOL>.zip`, `ANCHOR_<SYMBOL>.zip`) | HEAD requests return 503; a one-byte range GET works. The Integris RHP zip is 12.7 MB | RHP and anchor files (needs your OK to download) |
| **NSE website homepage and robots.txt** | Homepage 403s without a browser session; `robots.txt` redirects to nseindia.in and allows `/` | Not needed: the API endpoints above work directly |
| **BSE APIs** (`api.bseindia.com`) | **Blocked** ("Access Denied" from bot protection). The public pages are a JavaScript app with no data in the HTML | **Dropped.** NSE's combined feed already includes BSE bids |
| **Chittorgarh** | Pages load; robots.txt allows normal crawlers. Each IPO page shows reservation split, lot table (Retail/sHNI/bHNI min and max in lots and ₹), **"Max Allottees" per category**, anchor split by investor type, dates, registrar | Cross-check for quotas and odds; listing and allotment dates. Use sparingly and cache; check its terms before any public use |
| **Investorgain** | Loads | Not used (its main page is GMP, which we do not collect) |
| **SEBI public issues page** | Loads; robots.txt allows crawling | RHP/DRHP filing list; later sources for circulars |
| **Registrars (KFin, MUFG Intime, etc.)** | Not tested | Phase 1–4; allotment status stays manual by default |

### Findings that change the plan

1. **Two subscription views disagree, on purpose.** At 16:09 on 8 Dec, for Integris Medtech, the combined feed shows total 1.88x, QIB 1.53x, NII 2.69x, Retail 1.70x, while NSE's own `bidDetails` shows 1.40x, 1.07x, 2.19x, 1.15x. We use the combined feed and show its "updated as on" time.
2. **No application counts.** NSE publishes shares bid, never the number of applications. The odds model must estimate applications from shares and an average lots-per-application learned from past data, as planned in section 6.3. Chittorgarh's "Max Allottees" gives the number of winners available per category, which is the `W` in our formula, and matches it exactly for Retail (23,52,225 ÷ 31 = 75,878).
3. **Quotas vary by issue.** Integris is split 75% QIB / 15% NII / 10% Retail (a loss-making issuer under the other ICDR route), not 50/15/35. The quota must come from each issue's data, never a constant. This is already in the plan.
4. **Data covers both boards.** NSE returns mainboard and SME together; we filter to mainboard with `series`/issue size and the issue-info page.
5. **UPI cut-off is confirmed** in `issueInfo`: 5:00 PM on the last bidding day.

## 3. Rule check: a correction to the plan (pending one confirmation)

Chittorgarh lists for Integris: sNII 11,76,112 shares with **2,709** max allottees, bNII 23,52,226 shares with **5,419** max allottees. 11,76,112 ÷ 434 shares (14 lots, the smallest application above ₹2 lakh) = 2,709. 23,52,226 ÷ 434 = 5,420. So the winners in **bNII also get the smallest NII allotment (14 lots), not the smallest bNII application (69 lots)**.

Section 6 of the plan says each bNII winner gets the smallest application above ₹10 lakh (69 lots here). That would be wrong. If the Chittorgarh figures are right, a bNII applicant blocks at least ₹10 lakh for the same 14-lot prize as an sNII applicant who blocks about ₹2 lakh, but faces a different oversubscription level. That changes which category is "best per ₹ blocked".

**Confirmed in the primary source.** I downloaded the Integris RHP (685 pages, `data/ipos/integris/`) and read it:

- PDF p. 88 (printed p. 83) and PDF p. 645 (printed p. 640): *"The allotment to each Non-Institutional Bidder shall not be less than the minimum application size, subject to the availability of Equity Shares in the Non-Institutional Portion, and the remaining Equity Shares, if any, shall be allotted on a proportionate basis."* The one-third / two-thirds split (above ₹0.20 million up to ₹1.00 million; above ₹1.00 million) is on the same pages.
- PDF p. 88: Retail gets *"not less than the minimum Bid Lot"*, with the rest proportionate.
- PDF p. 1 and p. 604: the offer is under **Regulation 6(2)**, and p. 3 says not more than 10% goes to Retail, which is why the split is 75/15/10.
- PDF p. 617: the RHP mentions a ₹25 discount for eligible employees in an employee reservation.
- The RHP's price band is still `[●]` (the page finder flags `price_band_pending: true`); the band of ₹450–473 comes from NSE. This is the case the valuation skill's "if the price band is [●]" rule covers, so the app must take the band from NSE, not the RHP.

So the plan's section 6 was wrong for bNII and has been corrected: a bNII lottery winner receives the minimum NII application, not the ₹10 lakh size bid. Mild oversubscription (proportionate allotment above the minimum) is added to section 6.2 as well.

I did not find the exact lot count of the "minimum NII application" printed in the RHP pages I read (the term appears only on p. 645). The 14 lots for Integris comes from Chittorgarh's lot table (434 shares, ₹2,05,282 at the cap). It is derived from the price band, which the RHP does not yet contain. The engine computes it from the price band and lot size (smallest whole number of lots above ₹2 lakh) and checks it against the basis of allotment after the issue.

## 4. Done in Phase 0 so far

- One shared script set in `backend/skills/scripts/` (`calc.py`, `find_pages.py`, `verify.py`), merged from the five zips. The `calc.py` copies differed in only three places: negative net worth handling and a PAT-averaging fix (risk copy), and the interest-capitalised label (forensic copy). The merged file has all of them. `find_pages.py` and `verify.py` were identical in all five.
- The five SKILL.md files are in `backend/skills/<name>/`.
- Tests: `backend/tests/test_calc.py`, 3 passing.

## 5. Waiting on you

1. **Download the Integris Medtech RHP (12.7 MB zip, from nsearchives.nseindia.com).** Needed to confirm the allotment rules, run the parser on a real RHP, and start the golden test files.
2. **Install Ollama and one or two small models.** The installer comes from github.com/ollama/ollama (size not shown by the server; expect about 1 GB), models are roughly 2–5 GB each. It would be used only to benchmark text-reading speed and accuracy on this laptop.
