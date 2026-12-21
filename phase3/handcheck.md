# Phase 3a hand check — 9 Dec 2026

Plan exit test: "the parser's facts match a hand check (≥ 95% of 50 sampled facts) with AI switched off".

**Sample:** 55 facts, 5 drawn at random (seed 20261209) from each of the 11 stored prospectus runs (code version 3a-5).
**Method:** for each fact, the page's printed text was opened, and the row label, the column heading for the period, and the
value were compared by hand. A fact counts as correct only if the value, the row and the column are all right.

**Result: 54 of 55 correct (98.2%) — passes.** No wrong values. One row miss:

- #3 Encube profit for the year: the statement prints the total profit on a line with no label, after "Attributable to: Equity
  holders of the parent". The parser took the parent-share line instead. FY24 is the same on both lines; for FY26 it stored
  4,370 against a total of 4,367 (0.07% higher). Known, not yet fixed.

| # | Issue | Page | Metric | Period | Value | Quote | Hand check |
|---|---|---|---|---|---|---|---|
| 1 | ENCUBE | 335 | inventory | FY25 | 4,065.0 | Inventories 8 5,149 4,144 4,406 4,065 2,526 | correct |
| 2 | ENCUBE | 336 | other_expenses | 6M Sep-25 | 2,317.0 | Other expenses 24 2,568 2,317 4,640 3,469 2,989 | correct |
| 3 | ENCUBE | 336 | pat | FY24 | 1,561.0 | Restated Profit for the year Attributable to: Equity holders of the parent 2,805 1,831 4,370 2,500 1,561 | row miss: took the parent-share line (same value in FY24) |
| 4 | ENCUBE | 335 | total_assets | FY25 | 23,001.0 | Total assets 31,079 24,481 27,921 23,001 18,718 | correct |
| 5 | ENCUBE | 335 | inventory | 6M Sep-25 | 4,144.0 | Inventories 8 5,149 4,144 4,406 4,065 2,526 | correct |
| 6 | FOODLINK | 313 | payables_part | 6M Sep-26 | 600.95 | Total outstanding dues of creditors other than micro enterprises and small enterprises 22 600.95 557.43 441.48 | correct |
| 7 | FOODLINK | 314 | pat | FY25 | 142.61 | V Profit/(Loss) for the period / year (V) (161.50) 291.07 142.61 (153.52) | correct |
| 8 | FOODLINK | 314 | revenue | FY25 | 4,508.61 | Revenue from operations 27 2,198.25 5,674.99 4,508.61 3,771.93 | correct |
| 9 | FOODLINK | 314 | employee_cost | FY25 | 880.86 | Employee benefits expenses 30 618.75 1,164.76 880.86 755.05 | correct |
| 10 | FOODLINK | 313 | payables_part | FY26 | 557.43 | Total outstanding dues of creditors other than micro enterprises and small enterprises 22 600.95 557.43 441.48 | correct |
| 11 | GUJVICTORY | 85 | total_debt_part | FY25 | 132.44 | (i) Borrowings 387.66 397.72 132.44 136.78 | correct |
| 12 | GUJVICTORY | 87 | capex_part | FY26 | 49.02 | Purchase of Property, Plant & Equipment (including CWIP) (31.20) (49.02) (73.82) (313.63) | correct |
| 13 | GUJVICTORY | 85 | total_debt_part | FY24 | 118.19 | (i) Borrowings 6.26 10.85 134.88 118.19 | correct |
| 14 | GUJVICTORY | 86 | deferred_tax | FY25 | 2.04 | Deferred Tax 1.52 (3.82) 2.04 9.97 | correct |
| 15 | GUJVICTORY | 86 | total_income | 3M Jun-26 | 2,878.23 | Total Income 2,878.23 8,340.95 6,141.10 5,154.56 | correct |
| 16 | INTEGRIS | 419 | deferred_tax | FY26 | -52.13 | - Deferred tax credit/(expense) (37.98) 3.89 (52.13) (99.60) (220.85) | correct |
| 17 | INTEGRIS | 419 | employee_cost | FY25 | 3,491.55 | Employee benefits expense 29 1,221.65 976.29 4,979.77 3,491.55 2,788.01 | correct |
| 18 | INTEGRIS | 419 | eps_diluted | FY25 | 5.73 | Diluted (₹) 3.81 27.61 27.03 5.73 (1.38) | correct |
| 19 | INTEGRIS | 418 | cwip | 3M Jun-25 | 107.99 | Capital work-in-progress 4B 263.64 107.99 177.38 111.68 61.33 | correct |
| 20 | INTEGRIS | 419 | finance_cost | FY24 | 633.98 | Finance costs 30 150.96 159.96 614.28 686.60 633.98 | correct |
| 21 | MATANGI | 301 | total_expenses | FY26 | 10,107.33 | Total Expenses 3,970.34 10,107.33 7,810.42 8,497.53 | correct |
| 22 | MATANGI | 299 | current_assets | FY26 | 10,807.05 | Total Current Assets 11,394.61 10,807.05 7,471.15 4,194.32 | correct |
| 23 | MATANGI | 299 | receivables | FY25 | 2,434.55 | (i) Trade Receivables I.VII 2,966.29 2,783.54 2,434.55 1,307.66 | correct |
| 24 | MATANGI | 299 | total_debt_part | FY24 | 2,671.9 | i) Short Term Borrowings I.XVII 5,198.91 5,767.80 3,618.11 2,671.90 | correct |
| 25 | MATANGI | 299 | inventory | FY25 | 3,472.6 | a) Inventories I.VI 5,885.05 5,506.27 3,472.60 2,359.12 | correct |
| 26 | MEHTAHITEC | 416 | pbt | FY25 | 232.0 | Profit before tax 55.01 159.44 232.00 96.68 | correct |
| 27 | MEHTAHITEC | 415 | payables_part | 3M Jun-26 | 157.93 | - Total outstanding dues of micro enterprises and small enterprises 157.93 138.47 46.22 47.40 | correct |
| 28 | MEHTAHITEC | 418 | cfo | FY24 | 103.62 | Net Cash generated from / (used in) operating activities (34.70) 28.07 (13.39) 103.62 | correct |
| 29 | MEHTAHITEC | 416 | depreciation | FY26 | 19.03 | Depreciation and Amortisation Expense 4 5.23 19.03 41.75 37.54 | correct |
| 30 | MEHTAHITEC | 415 | payables_part | FY25 | 46.22 | - Total outstanding dues of micro enterprises and small enterprises 157.93 138.47 46.22 47.40 | correct |
| 31 | MILEGEARS | 84 | total_income | FY26 | 7,341.41 | Total income 2,311.89 1,685.24 7,341.41 5,468.89 5,359.93 | correct |
| 32 | MILEGEARS | 83 | payables_part | 3M Jun-26 | 5.1 | Total outstanding dues of micro 5.10 23.19 14.62 22.47 - | correct |
| 33 | MILEGEARS | 83 | receivables | 3M Jun-26 | 1,792.84 | i. Trade receivables 1,792.84 1,710.08 1,571.69 1,436.24 1,378.04 | correct |
| 34 | MILEGEARS | 83 | inventory | FY26 | 2,255.75 | Inventories 2,173.17 1,722.87 2,255.75 1,669.12 1,326.71 | correct |
| 35 | MILEGEARS | 84 | pbt | 3M Jun-25 | 126.02 | Restated profit before tax 222.47 126.02 433.94 265.48 103.55 | correct |
| 36 | MONOMARK | 88 | deferred_tax | FY25 | -69.25 | Deferred tax (32.17) 78.75 (69.25) 170.36 | correct |
| 37 | MONOMARK | 88 | total_income | FY25 | 47,728.73 | Total income 14,282.03 56,474.38 47,728.73 39,214.41 | correct |
| 38 | MONOMARK | 86 | cwip | FY25 | 0.0 | (e) Capital work in progress - - - 3.23 | correct |
| 39 | MONOMARK | 86 | lease_liabilities_part | FY26 | 25.2 | - Lease liabilities 19.10 25.20 58.35 89.95 | correct |
| 40 | MONOMARK | 86 | total_assets | FY26 | 34,219.33 | Total assets 34,929.54 34,219.33 29,352.42 24,081.21 | correct |
| 41 | SWARA | 361 | payables_part | 3M Jun-26 | 89.72 | total outstanding dues of micro enterprises and small enterprises 89.72 119.67 95.49 132.24 | correct |
| 42 | SWARA | 361 | current_assets | FY26 | 4,810.58 | Total current assets 5,153.99 4,810.58 3,892.48 2,671.24 | correct |
| 43 | SWARA | 361 | lease_liabilities_part | FY25 | 9.62 | (ii) Lease liabilities 7 9.64 9.58 9.62 0.71 | correct |
| 44 | SWARA | 362 | revenue | 3M Jun-26 | 3,228.84 | Revenue from operations 30 3,228.84 11,639.00 9,429.76 7,499.60 | correct |
| 45 | SWARA | 362 | total_income | 3M Jun-26 | 3,348.29 | Total income 3,348.29 12,124.42 9,596.65 7,666.06 | correct |
| 46 | TMCINDIA | 96 | payables_part | 3M Jun-26 | 382.7 | - Total outstanding dues of creditors other than micro enterprises and small enterprises 382.70 468.53 266.12  | correct |
| 47 | TMCINDIA | 96 | payables_part | 3M Jun-26 | 9.0 | (iii) Trade payables - Total outstanding dues of micro enterprises and small enterprises 9.00 40.34 50.01 81.0 | correct |
| 48 | TMCINDIA | 96 | payables_part | FY24 | 125.3 | - Total outstanding dues of creditors other than micro enterprises and small enterprises 382.70 468.53 266.12  | correct |
| 49 | TMCINDIA | 97 | cogs_part | FY25 | 1,794.56 | Cost of materials consumed 751.63 2,605.15 1,794.56 1,957.49 | correct |
| 50 | TMCINDIA | 97 | total_income | FY25 | 2,731.57 | III. Total Incomes (I+II) 1,515.94 4,196.49 2,731.57 2,480.02 | correct |
| 51 | TRAVELPLUS | 295 | current_assets | 3M Jun-26 | 2,778.56 | TOTAL CURRENT ASSETS (B) 2,778.56 2,487.13 1,909.45 1,723.99 | correct |
| 52 | TRAVELPLUS | 296 | depreciation | FY26 | 43.56 | Depreciation and amortisation expense 27 8.57 43.56 36.75 13.41 | correct |
| 53 | TRAVELPLUS | 295 | net_ppe | 3M Jun-26 | 4.93 | (a) Property, plant and equipment 3 4.93 5.75 14.35 5.55 | correct |
| 54 | TRAVELPLUS | 297 | interest_paid | FY26 | 41.58 | Interest paid (18.21) (41.58) (33.91) (17.59) | correct |
| 55 | TRAVELPLUS | 295 | cash | 3M Jun-26 | 82.09 | (iii) Cash and cash equivalents 12 82.09 33.30 66.35 26.75 | correct |

## Text checks (rules, no AI) — 9 Dec 2026

Run over the 14 stored prospectuses (code version 3a-6). Each coloured result was compared with the prospectus text it quotes.

| Check | Coloured | "Read this page" | Hand check |
|---|---|---|---|
| Litigation (SEBI summary table) | 11 of 14 | Gujarat Victory (written as prose, no table), Encube (blank cells: 5 values for 6 columns), Veritas (promoter row not readable), Fibe | Counts checked against the raw table rows for Foodlink, Integris, InCred, Matangi, Monomark and Swara: all right. An early version took the column order from the paragraph above the table (Monomark's 3 tax cases read as criminal); fixed and covered by a test |
| SEBI actions against promoters | 12 of 14 | 2 | Same table, same rows |
| Wilful defaulter | 14 of 14 | — | Swara Red is real: a promoter was listed as a large wilful defaulter by TransUnion CIBIL (p36). Glossary definitions were wrongly Red at first (Matangi, Monomark, Milestone); fixed |
| Customer concentration | 9 of 14 | lenders, Foodlink, Gujarat Victory, Travelstack | Every share checked against its quoted sentence. Tables are skipped on purpose: flattened to text, their rows cannot be paired with their headings |
| Auditor remarks | 14 of 14 | — | Changes come from "Except as disclosed below, there has been no change…" sentences, checked on the quoted pages. NBFC dividend rules mentioning "auditor qualifications" were wrongly Red at first; fixed |

The 7 "Read this page" items (key people, industry growth, market position, competition, government policy, moat, volume vs price) are not judged; each points at the 1–2 pages that discuss it most.

## Offer checks (rules, no AI) — 9 Dec 2026

Over the 16 stored prospectuses (code version 3a-7).

| Check | Read | Not read | Hand check |
|---|---|---|---|
| Fresh issue / offer for sale | 16 of 16 | — | Totals match each cover page (e.g. Milestone ₹800 + ₹175 crore = ₹9,750 million; Lalbaba ₹6,800 + ₹2,870 million). Share counts are valued at the top of the price band |
| Promoter stake after the IPO | 14 of 16 (2 have no promoter: Fibe, Veritas) | — | Stake before is row (A) of SEBI's shareholding table, checked on its page for each. A red herring prospectus leaves the stake after blank, so it is worked out as a range: from "promoters sell none of the offered shares" to "every offered share is theirs". InCred (21%) and Travelstack (25%) are under 30% even before the IPO |
| Use of proceeds | 13 of 16 (Encube is all offer for sale: nothing to spend) | InCred, Veritas (lenders: no amounts table) | Each objects table compared with its page, including two that run over a page break (Foodlink, Milestone). Swara is Amber: part is for acquisitions not yet identified |

No prospectus has an object that repays promoter loans, so the Red rule is covered by a test only.

## Optional AI reading (phase 3b trial) — 9 Dec 2026

Integris, 7 narrow questions (key people, industry growth, market position, competition, government policy, moat,
volume vs price), each on the 2 pages the keyword search ranks highest. Both models already on this laptop; JSON answer
with page and exact quote, quote must be found word for word on the page. Judged by reading the page.

| Model | Seconds per question | Quote found on page | Answer actually supported by its quote |
|---|---|---|---|
| llama3.2:3b | 30–90 | 5 of 7 | 1 of 5 (competition names plausible; key people answer contradicted by its own quote; moat, policy, market position quotes unrelated) |
| llama3.1:8b | 100–170 | 4 of 6 | 2 of 4 (competition, tax-rate policy right; key people and market position wrong) |

Finding: the quote check stops invented text but not wrong conclusions, so a verified quote is not proof of a right
answer. Neither model is reliable enough to show AI-written findings. Decision: the AI reader (`analysis/ai_reader.py`)
stays in the code, off by default (`IPO_AI_PROVIDER=ollama` to try it) and **not wired into the page**; the seven
"Read this page" items keep pointing at the keyword-ranked pages. Gemini was not tried (needs a key). Exit test for 3b
("AI findings cite correct pages") not met.

## Phase 7a: valuation hand check (9 Dec 2026)

Method: for each of the 16 analysed prospectuses, the app's worked-out EPS (profit ÷ paid-up shares before the IPO) is compared with
the diluted EPS the prospectus prints for the latest full year (page numbers are in the app's check line). Rule: within 5% is "ok",
5–25% is shown with a "differs" note (the prospectus divides by the weighted-average share count), above 25% the valuation is hidden.
Prospectus-basis P/E = price ÷ printed diluted EPS; post-IPO P/E = value after new shares ÷ profit.

| Result | IPOs |
|---|---|
| ok (within 5%) | Encube, Foodlink, Gujvictory, Integris, Mehta Hitec, Milegears, Monomark, Prismoyo, TMC India, Travelplus, Veritas Fin (11) |
| differs 5–8% (shown, noted) | Atomberg (-6.5%, loss-maker), Fibe (-5.4%, lender), Matangi (-5.7%), Swara (-7.7%): consistent with shares issued after the year end |
| not compared | Lalbaba: its profit line is not read (P&L label differs), so only the prospectus-basis P/E from the printed EPS (₹5.80) is shown |
| hidden | none |

Spot checks by hand: Integris 473 ÷ 27.03 = 17.5x (app 17.5); Swara 111 ÷ 4.24 = 26.2x (app 26.2); Matangi's P/E 16.6 is the price over its printed ₹10.36. Integris P/B: the printed NAV sits on a
year-end pre-bonus share count (about 63.4 million shares), so the printed NAV is not comparable; the app's own P/B (post-issue value ÷ net worth + fresh issue) is kept.

Cash cycle: the root cause was the cost-of-goods label rule missing "Cost of material consumed" (singular), so only the inventory change
(negative) was kept as cost. Fixed in `analysis/labels.py`; `calc.py` now also refuses cost of goods ≤ 0 and days above 1,460.
After re-analysis Gujvictory shows -18 / 3 / 35 days (was absurd), Monomark 25 / 76 / 14, Atomberg 165 / 159 / 202. Still blank: Lalbaba,
Prismoyo, Travelplus (inventory or payables not read) and lenders (not applicable).

Not done in 7a: lender KPIs (GNPA, NNPA, CRAR, AUM, NIM, cost-to-income) and the Lalbaba P&L read: moved to Phase 7.

## Phase 7 (first slice): peers, lender KPIs, InCred statements (9 Dec 2026)

**Peer P/E summary** (`offer.read_peers`): the prospectus' "Industry Peer Group P/E" box (highest, lowest, average / composite).
13 of 17 read; 4 say there are no comparable listed companies (Atomberg, Foodlink, Swara, Travelplus), each confirmed by reading the
page. Hand checks: Integris 36.06–51.55 (avg 43.81) p.172; Matangi 9.33–42.72 (composite 23.53) p.134; InCred 11.44–75.29 (avg 31.17,
P/B column ignored) p.162. Shown as "the prospectus' own peers", never as a sector median. Gujvictory's one peer gives a range of a
single number (27.52). The peer names and their EPS/RoNW rows are not parsed yet (layouts differ too much).

**Lender KPIs** (`offer.read_lender_kpis`): Fibe, Veritas Fin and InCred: gross and net NPA, CRAR, AUM, net interest margin (Veritas also
cost-to-income) read as printed rows, latest period first. Hand check on InCred p.28/29/55: GNPA 1.93/2.17/2.10/2.08/2.14, NNPA
0.64/0.82/0.77/0.73/0.85, CRAR 23.99/25.29/24.90/25.73/30.44 (the Tier I row is not taken for CRAR). Fibe and Veritas call NPA
"Stage 3", kept as their wording. Column names (latest period, same period a year earlier, latest full year…) are positional; they
rest on the order in the three prospectuses read, not on parsed dates.

**InCred Holdings** (open now) had no financials at all (0 facts) because its full statements print no column dates, and its summary
prints months over years ("As at September 30, As at March 31," above "2026 2025 2026 2025 2024"), which the old reader mixed up
(it saw FY26 twice). Fixed in `analysis/statements.py`: stacked-header parser, and dates borrowed from the statement's summary page when the
full statement has none. Result: 110 facts, periods FY24–FY26 plus 6M Sep-25 and 6M Sep-26; EPS cross-check -0.2% (₹6.21 vs printed
₹6.22); P/E 20.9 on the prospectus basis.

## Phase 7 (second slice): what earlier buyers paid, and promoter pledge (10 Dec 2026)

**WACA** (`offer.read_waca`): rows end in the Floor/Cap cells, which anchor the value. Read for 13 of 17; not read: Fibe, Gujvictory,
Milegears, Prismoyo (header wording differs). Hand checks: Swara primary 10.35 / secondary 22.50 p.182 (top of band 111 = 10.7x / 4.9x);
Atomberg primary Nil, secondary 98.72 p.207; TMC India last-five primary 407.92, secondary N.A. p.171; Mehta last five 190 p.226.
Caveat: Integris' WACA 1,930.63 is far above its price band (0.2x); the prospectus does not say whether it is bonus-adjusted, so read page 186
before leaning on it. Several rows show as "none" in the table because the prospectus prints no value (not the same as "NA").

**Promoter pledge** (`offer.read_pledge`): 11 say none are pledged; **Atomberg has promoter shares pledged for the promoters' own
loans** (risk factor 10, p.40), shown as a warning; Swara says none "except as disclosed" (shown as qualified); Fibe, Veritas and
Mehta unread. A first version marked Atomberg and Mehta "none" wrongly (it took "Pledged Shares are not being considered" and
"Minimum Promoters' Contribution not pledged" for a denial); both fixed and covered by tests.

## Phase 7 (third slice): contingent liabilities, employee options, capacity use (10 Dec 2026)

Read from the cached prospectus text for all 17, then checked against the page text by hand for the ones below.

| IPO | Contingent liabilities (₹ crore) | Checked | Employee options |
|---|---|---|---|
| Encube | 8.30 (printed total 83 million) | matches p.97 | 1,535,100 outstanding (p.129) |
| Atomberg | 394.74 (sum; no total printed) = 145% of net worth | p.98 shows 3,938.09 million indirect tax = 145.06% | 3,466,736 outstanding (p.178) |
| Fibe | 3,982.48 (sum): guarantee for its subsidiary 3,745.36 plus default-loss guarantee 237.12 | p.89 | 13,037,600 shares (p.153, the "resultant shares" column) |
| Mehta Hitech | 12.86 (printed 128.62 million, includes 103.23 capital commitments) | p.103 | no scheme (p.396) |
| Milegears | 4.33 (printed) | p.87 | no scheme (p.118) |
| Matangi | 6.63 (printed, unlabelled total row, in lakhs) | p.80 | no scheme (p.104) |
| Veritas | 1.07 (sum) | p.81 | five schemes: no total shown (p.118 onward) |
| TMC | none for the latest period (earlier years had 1.18 million) | p.99 | no scheme (p.120) |

Caveats: when no total is printed the app sums the lines and says so on the page. The percent of net worth uses last financial year's net worth, so it differs a little from the prospectus' own percentage where that uses the latest half-year (Milegears 2.7% against 2.45% printed). Capacity use is shown for Atomberg and Matangi only; Encube and Gujvictory print only two periods or a different layout and are left out rather than guessed. Foodlink, Monomark and Prismoyo employee options are not read (different wording). 184 tests pass.

## Phase 7b step 1: peer table rows (10 Dec 2026)

Reader: `read_peer_table` in `analysis/offer.py`; view: `peer_table_view` in `engines/financials.py`. Checked against the printed table for these:

| IPO | Peers read | Spot check against the page | Note |
|---|---|---|---|
| Lalbaba | 7 (5 shown) | Titagarh 749.65, 31,858.20 million, EPS 9.12 / 9.11, P/E 82.29x, RoNW 5.18%: matches p.161 | Column order here is FV, price, revenue, EPS, NAV, P/E, RoNW |
| Milegears | 5 | Bharat Forge revenue 168,116.53 million = 16,812 crore, P/E 81.15: matches p.145; median P/E 81.2 | The prospectus' own range 48.3x to 198.2x agrees with the rows |
| Encube | 9 | Zydus 2,71,484 (Indian commas), OneSource Specialty EPS (6.44) and RoNW (1.26%) negative with no P/E: matches p.142 to 143 | Row for OneSource sits on the next page; wrapped names like "Pharmaceutical s" are repaired |
| InCred | 7 (5 shown) | Bajaj Finance P/E 37.08, P/B 6.07, EPS 8.66 basic / 30.60 diluted: matches p.163 | Has a market cap / revenue column; the reader recognises it so the other figures stay in line |
| Matangi | 3 | Ceat sales 15,71,838 lakhs, EPS 172.78, P/E 20.50, RoNW 14.81%: matches p.135 | Unit is lakhs; no NAV column; issuer row has no price |
| Gujvictory | 1 | Jain Resource Recycling P/E 27.52, RoNW 22.50%: matches p.138 | Only one peer is named; table also has a net worth column |
| Mehta Hitech | 2 | MacPower CNC P/E 61.90, Jyoti CNC 70.36: matches p.219; "Basic & Diluted EPS" is one column | Only two peers named |

Caveats: the company names the peers, so the comparison is a reference, not a sector view. Peers' financial years and consolidated or standalone basis can differ (the basis is shown where printed). A table whose columns are not the ones we know, or whose rows do not have exactly the expected number of figures, is skipped rather than guessed; none of the 13 were skipped. 188 tests pass.

## Phase 7b step 2: industry tags (10 Dec 2026)

`analysis/industry.py`. Checked by reading each issue's own description: all 17 match what the company does. Swara (baby products) falls to Consumer once "baby", "diaper" and "wipes" are in the consumer words; before that it was "Other". Atomberg (fans and home appliances) is Consumer; Gujvictory (forgings, with a copper-recycling peer) is Metals, though Capital goods is the runner-up. The tag is a grouping label only, shown as "our label". 192 tests pass.

## Phase 7c, performance view, first slice (10 Dec 2026)

Code: `performance_view` in `backend/engines/financials.py`, returned as `performance` by `/api/ipos/<symbol>/financials`; shown by `Performance` in `frontend/src/components/Financials.jsx`. Tests: `backend/tests/test_performance.py` (3).

Checked by hand: Milegears net margin FY24 1.3% (67.20 / 5,333.24), FY26 4.6% (335.07 / 7,281.02); Encube EBITDA margin 27.1% to 35.9%. Run over all 14 non-lender issues without errors; flags fire 0 to 4 times each.

Open: EBITDA margin missing where depreciation was not read (Lalbaba, Milegears, Monomark, Prismoyo, TMC); profit-spike flag also fires on turnarounds from a loss (Integris, Foodlink), which is fair as a prompt but the wording should say "from a loss" there.

## Phase 7b step 3: same-industry demand (10 Dec 2026)

`engines/industry_demand.py`, seed file `analysis/industry_seed.csv`. Checked for capital goods and engineering (5 issues): HD Fire Protect issue price 271, opened 335 = +23.6%, subscribed 131.7x; Hy-Tech Engineers 53 to 75 = +41.5%, 244.4x; Tempsens Instruments 300 to 634 = +111.3%. These match the stored subscription and listing rows. Caveats: the sample is small and one-sided (all five opened higher), so the page says it is not a prediction; industries are from company names, so a wrong tag only moves an issue to the wrong group; the issue being viewed is left out of its own comparison; one consumer issue (M. K. Sons Fine Jewels) has no subscription row and shows a dash. 198 tests pass.


Depreciation label fix (10 Dec 2026): EBITDA margin now read for 13 of 14 non-lender issues. Lalbaba still has no profit-before-tax line. Integris 3M Jun-25 EBITDA margin 63.0% needs a look against the prospectus.

## Phase 7b step 4: live peer prices (10 Dec 2026)

Fetched for 21 peers of Milestone Gears, Mehta, Lalbaba and InCred: 20 matched a symbol on the name check (Bharat Forge BHARATFORG.NS 1,894.5; Happy Forgings 1,875.3; Texmaco TEXRAIL.NS; Tube Investments TIINDIA.NS; SBFC Finance). Sona BLW Precision Forgings found no match and is shown as no quote rather than guessed. Live P/E for Milestone Gears peers: Bharat Forge 83.9 (printed 81.2), Happy Forgings 58.7 (58.8), Shanthi Gears 56.1 (48.3); median live P/E 71.3 against printed 81.2. Two bugs found and fixed: the search returns nothing for some names written with "Limited" (we now search without it), and an empty answer is retried next time instead of being saved as "no symbol". 202 tests pass. Not verified: prices against a second source.

## Phase 7b step 5: peer trend (10 Dec 2026)

Milestone Gears peers (61 trading days each): Bharat Forge +9.8% in 1 month, -3.1% in 3, volume 2.37x usual; Happy Forgings +4.1% / -16.0% / 1.08x; Ramkrishna +15.7% / +13.5% / 0.77x; Shanthi Gears +13.0% / -22.7% / 1.71x; medians +11.4% / -9.6% / 1.4x. Arithmetic checked in a unit test (60 rising closes, volume doubling in the last 10 days gives 2.0x). Not checked: the figures against a second source. 203 tests pass.

## Phase 7b step 6: Peers tab (10 Dec 2026)

Milestone Gears: the page's figures match the printed peer table and the live fetch (revenue 728 against 16,812 for Bharat Forge; P/E 59.7 against peer median 81.15, 26% below). Sentences match the arithmetic: revenue fifth of 6, return on net worth first of 6 (20.9 against 17.4, 15.2, 13.2, 7.5, 2.8), P/E fourth most expensive of 6 (above 58.78 and 48.34, below 81.15 or higher). The live-P/E row ranks among 5 because Sona BLW has no quote, and says so ("third of 5"). The tab always shows; when no peers were read it gives a plain reason. 204 tests pass. Not checked: layout on a phone width; the table scrolls sideways in the narrow card.


## Phase 8a, risk-factor table (10 Dec 2026)

Code: `backend/analysis/risks.py`, worker hook, `/api/ipos/<symbol>/risks`, `frontend/src/components/Risks.jsx`. Tests: `backend/tests/test_risks.py` (5); full suite 209 passed.

Count check against each prospectus' own numbering: 16 of 17 exact; Prismoyo 104 of 105 (no. 92 missing). Not yet done: hand check of category and "specific" labels on a sample of 20 risks per issue.

## Phase 8b: risk readers (10 Dec 2026)

Readers in `backend/analysis/risk_extra.py`, run over the cached page text of all 17 stored prospectuses (the 17 are the same set the other readers were checked on). Layouts differ a lot, so each reader keeps only what it can line up and says "not readable" otherwise.

| Reader | Result on 17 | Checked against the printed page |
|---|---|---|
| Litigation by party with amount | 16 read (Gujvictory table not found); rows that did not line up are listed as unread, not filled | MILEGEARS p48: company 5 tax, 1 civil, ₹39.29 million, matches. ATOMBERG p44: company 8 tax, 1 civil, ₹3,947.90 million, matches (the page used to come out unread because `N/A` was not treated as a blank cell; fixed in `textchecks._NA`, which also lets the existing litigation check read it). LALBABA p55: 6 criminal against directors, company ₹68.17 million, matches (needed the "Other matters" column and footnote numbers like `68.17(5)(6)`). ENCUBE p46: a blank cell leaves a row one cell short; stays unread by design |
| Related-party transactions | Section found on 17 of 17. Reports the printed "none over 10%" statement (MILEGEARS p89, the only one that prints it in a readable form), and whether loans given or taken appear | A "largest share of revenue" figure was tried and **dropped**: it picked up a footnote (SWARA, 100%), a header (MONOMARK) and a subsidiary equity conversion (ATOMBERG, 12.97%) |
| Supplier concentration | 8 of 17 read, from prose sentences only (MILEGEARS p29 top 3 = 79.73%, LALBABA p35, INTEGRIS p53, MATANGI p31, MONOMARK p51, SWARA p34, TMCINDIA p24, ENCUBE p38). Tables, customer tables that run into a supplier heading, and industry text ("Japan is the largest supplier of imports") are skipped. The other 9 are not readable | Each quote read against its page |
| Approvals | Section found on 16 of 17. Statements of pending or expired approvals are kept (ENCUBE p474); heading lines, definitions, "may expire in the ordinary course" and trademark applications are not. Most issues come out "no clear statement" | ENCUBE p474 matches |

Tests: `backend/tests/test_risk_extra.py` has one fixture for each layout above, including the ENCUBE one that must stay unread.

## Phase 7d: KPI table and management's reasons (10 Dec 2026)

Readers in `backend/analysis/fin_extra.py`, run over the cached page text of all 17 prospectuses.

| Reader | Result on 17 | Checked against the printed page |
|---|---|---|
| Company KPI table | **1 of 17 reads** (Milegears p146-147, 9 rows). The other 16 print the table with wrapped labels or split cells, so it stays "not readable" and the page is pointed to | MILEGEARS p147: PAT 166.04 / 93.61 / 335.07 / 220.64 / 67.20, PAT margin 7.25%, RoCE 5.50%, RoNW 9.39%, net debt to equity 3.07, cash conversion cycle 185 days: all match. Two rows were first misread (Revenue: "5,333.24" wrapped to "5,333.2 4"; revenue growth: "NA**") and are now dropped by the same-column-count rule, so they are not shown. A peer comparison page ("Our Company" column) is deliberately not read |
| Management's reasons | 14 of 17 read (Incrdfin, Matangi, Swara not found). Reason text is quoted from the sentence; where the sentence gives none the page says so | ATOMBERG p460: total income +46.86%, revenue +47.83%, other income +4.61%: match. MILEGEARS p417-418: revenue +36.35%, total expenses +34.00%, other expenses +39.40%: match. Segment sentences ("Revenue from external customers in our ... segment") are skipped on purpose |

Not built: a derived returns breakdown (profit margin x asset turnover x leverage). ROE and ROCE are already shown from the statements; a split would need average balances for every issue and was left out rather than approximated.

Tests: `backend/tests/test_fin_extra.py`: the KPI layout, a peer page that must stay unread, a wrapped-number row that must be dropped, and the reasons reader including a sentence with no reason.

## Phase 8c: board composition (10 Dec 2026)

`risk_extra.board`: directors in total and independent directors, from the sentence that states both. 13 of 17 read (Atomberg 3 of 6, Fibe 4 of 8, Foodlink 3 of 6, Gujvictory 3 of 6, Incrdfin 4 of 7, Integris 3 of 9, Lalbaba 4 of 8, Mehtahitec 3 of 6, Milegears 3 of 6, Prismoyo 5 of 8, Swara 4 of 8, Tmcindia 4 of 6, Travelplus 3 of 6; each compared with the printed sentence: Milegears p301 "six Directors ... three are Independent Directors", Integris p388 "nine Directors ... three Non-Executive Independent Directors": match). Unread on purpose: Veritasfin and Monomark (the sentence also names a single independent or non-independent director, so a count would be a guess), Encube and Matangi (no sentence found). Flag: below one third of the board is Concern, below half is Watch (half is needed only when the chairman is an executive or promoter-related, which the page says). Tests in `tests/test_risk_extra.py`.

## Phase 8d: directors list and business description (10 Dec 2026)

`risk_extra.directors`: name, designation and age from the "Our Management" board table, shown only when the number found equals the board size the prospectus states. **Reads on 1 of 17** (Milegears p301-302: Ashok Kumar Tandon 80, Aman Tandon 52, Biresh Kumar Thakur 63 and three more; all six match the printed table). Atomberg gave 5 of 6, so it is not shown; the other 15 print the table in layouts code cannot line up. Other directorships and pay were not read.

**Business description reader: tried and not shipped.** A sentence-based reader of the opening "We are a ..." description picked up risk-factor sentences on 13 of 17 prospectuses (for example Foodlink: "We are required to comply with various government regulations"), and a heading-based version read only 4. A wrong description is worse than none, so nothing is shown. The company's self-description still feeds only the industry tag.

## Phase 8e: supplier tables, approval headings, auditor name (10 Dec 2026)

CODE_VERSION is now 8-3. Readers in `backend/analysis/risk_extra.py`, run over the cached pages of all 17 prospectuses.

| Reader | Result on 17 | Checked against the printed page |
|---|---|---|
| Supplier shares printed as a table row | Prose reader still 8; the table reader adds **3 more**, so **11 of 17 read**. Takes the latest period (first column) and the share, not the amount. Dropped unless every share is 100 or less and the share never falls from top 1 to 3 to 5 to 10 | GUJVICTORY p33: top 1/3/5/10 = 10.82 / 27.88 / 40.17 / 56.42, matches the printed row. FOODLINK p44: top 3/5/10 = 8.36 / 12.25 / 19.80, matches. MEHTAHITEC p50: top 3 / top 5 = 23.68 / 30.38, matches (the top 10 row is on the next page and is not read) |
| Supplier share against total expenses | ATOMBERG p36 prints the ten largest suppliers as a share of total expenses (22.39%), not of purchases. Not compared with the purchase cut-offs; shown as not readable with that reason | ATOMBERG p36 read by eye |
| Approvals, three standard headings | A heading counts as "none" only when Nil or "there are no ..." follows it. "Except as disclosed below" means a list follows, shown as not readable with the heading and page. 4 of 17 read as none stated (Atomberg, Incrdfin, Prismoyo, Tmcindia); Milegears, Lalbaba and Fibe now say a list exists | Quotes read in the probe for TMCINDIA p441 (all three Nil), PRISMOYO p1108 (one sentence "there are no" for all three), MILEGEARS p443 (list present). Not every page was compared line by line: Incrdfin and Atomberg were checked on the quote only |
| Auditor name | **17 of 17 read** from the definitions page (Atomberg gives two joint auditors). Name only: tenure is not printed there, so it is not shown | Names match the first-page definitions for all 17 in the probe output |

Not built: related-party sales and purchases as a share of revenue. The earlier attempt picked up footnotes and a subsidiary's equity conversion; no strict layout was found, so it stays hidden.

Tests: `backend/tests/test_risk_extra.py` has a fixture for the paired-column table, the share-only table, the wrapped Foodlink table, a table whose shares fall (must stay unread), the total-expenses basis (must stay unread), the three approval forms, and the joint-auditor, direct and not-named cases. `risk_summary` is tested for grouping and order.

## Phase 7e: Financials list (10 Dec 2026)

CODE_VERSION is now 8-5; all analysed issues were re-run. Readers in `analysis/statements.py`, `labels.py`, `fin_extra.py`, `offer.py`; derived views in `engines/financials.py`.

| Item | Result | Checked against the printed page |
|---|---|---|
| Lalbaba profit line | Fixed. A blank line between a wrapped row label and its numbers dropped the label, so profit before tax, tax and profit after tax were not read. Only Lalbaba's facts changed in a before/after comparison of all 17 | LALBABA p93: PBT 975.75 / 566.02 / 372.40, tax 262.19 / 141.60 / 106.32, profit after tax 713.56 / 424.42 / 266.08 (3M Jun-26: 146.93), all match. The profit rule had also taken the "attributable to owners" line (593.43) as profit; it no longer does |
| Encube profit | Was the owners' share (4,370); now the total under the "Attributable to" split (4,367), read only when the two shares add up to it | ENCUBE p336: 2,803 / 1,831 / 4,367 / 2,496 / 1,561 match |
| Integris 63% quarter margin | Explained and fixed. The June 2025 quarter includes an exceptional gain of ₹2,362.18 million inside profit before tax (2,780.00 against 417.82 before exceptional items). EBITDA is now built from profit before the one-off line (new fact `pbt_pre`): the quarter is 14.4%, not 63.0%. Same fix moves Prismoyo FY24 and Integris FY26, which had one-off gains and losses inside EBITDA | INTEGRIS p419 read line by line: 417.82 + 2,362.18 = 2,780.00 |
| Returns breakdown | Net profit margin x sales to total assets x total assets to net worth = return on equity, full years only, year-end balances, so it equals the ROE already in the ratios table. Needs positive net worth | Arithmetic test; Milegears FY26: 4.60% x 0.92 x 4.92 = 20.9% |
| Per-share series | Basic and diluted EPS per full year read for **17 of 17** from the Basis for Offer Price table; net asset value per share for **2 of 17** (Swara, Travelplus; the others print it where the code cannot tell it from a different table). Part-year rows left out | MILEGEARS p143, INTEGRIS p171 and TMCINDIA p158 compared with the printed rows. The other 14 were read by the same rule and not compared line by line |
| Gross profit | Read as the company prints it, **2 of 17** (Lalbaba, Prismoyo). A printed column is kept only when the revenue beside it equals a period's revenue in the statements, which also names the period. Other companies do not print gross profit | LALBABA p164-165: 4,042.70 for Fiscal 2026 equals revenue 10,937.25 less cost of materials 6,985.51 plus the inventory change 90.96, which is the definition the page prints. PRISMOYO p438 line compared, its footnote definition was not found |
| Revenue split | A table of two or more rows that add up to its printed total, in every column, and whose total equals the statements' revenue: **9 of 17** show at least one (Encube, Fibe, Gujvictory, Integris, Mehta Hitech, Prismoyo, Swara, Tmcindia, Travelplus). Tables that add up to something else (taxes, balance sheet, contract revenue only) are dropped | GUJVICTORY p34 domestic 2,676.64 + exports 179.02 = 2,855.66, matches; the others were checked by the code's sum and match test only |
| Company KPI table | **3 of 17** (was 1): Milegears, plus Foodlink and Lalbaba through a second layout, the Units column table. Shown with the period names the header prints, and only when the header names exactly as many periods as the rows have figures. Rows that wrap their numbers over two lines are dropped, so the table can be short | FOODLINK p177 revenue, EBITDA, margin and profit after tax match. LALBABA p163 gross margin 36.96% equals 4,042.70 / 10,937.25. Swara p319 (a subsidiaries table that also says Particulars / Units) must stay unread and does |
| Lender set | Net interest income and return on equity added for all 3 lenders. They are read only on a page that also prints the company's own net interest margin row, with exactly five period columns. **Credit cost and return on assets are not printed for any of the 3 companies**; the only such rows are for industry peers (INCRDFIN p225: Credila, Avanse, Auxilo), so they stay absent | FIBE p39 and VERITASFIN p33 net interest income rows; INCRDFIN p225 read in full to confirm the rows there are peers |

Not done: segment and product revenue for issues whose labels wrap, the KPI table for 14 issues, net asset value per share for 15, and gross profit for 15 (not printed). Each is left unread rather than guessed.

Tests: `backend/tests/test_fin_more.py` (19): the wrapped Lalbaba row, owners-only profit refused, the Encube split read and one whose shares do not add up refused, the Integris one-off, EBITDA from the pre-one-off profit, the returns split and a negative net worth case, EPS in both date layouts and a one-year table that must stay unread, gross profit with a wrapped label and one whose revenue matches nothing, splits that add up and one that does not, the Units-column KPI layout and the subsidiaries table that must stay unread, lender rows on the company's own page and on an industry-peer page.

## Phase 8 lender gaps: single-object use of proceeds and board layouts (11 Dec 2026)

Use of proceeds, `offer.single_object`: Veritas (pdf page 132, printed 127) one object "Augmenting our capital base ... towards onward lending", amounts [●]; InCred (pdf page 155, printed 151) one object, investment in its wholly owned subsidiary to raise its capital base, amounts [●]. Both Green; Fibe, Milestone Gears and Swara still return the same answers as before (checked after the re-run). Left unread by test: a "general corporate purposes" only row, and a table with a second numbered row.
Independent directors, `risk_extra.board`: Veritas 3 of 7 (page 274: Chairman is an independent, plus two of the four other non-executive directors; Chairman 1 + MD 1 + executive 1 + 4 = 7); Matangi 3 of 6 (page 265: 1 + 1 + 1 + 3 = 6); Monomark 5 of 10 (page 65: 1 + 3 + 5 + 1 = 10, the one non-independent director no longer counted as independent). The other 12 issues that already read keep their numbers (Milegears 3 of 6, Fibe 4 of 8, InCred 4 of 7, Atomberg 3 of 6, Integris 3 of 9, Prismoyo 5 of 8, Swara 4 of 8, TMC 4 of 6, Lalbaba 4 of 8, Mehta 3 of 6, Gujvictory 3 of 6, Foodlink 3 of 6, Travelplus 3 of 6). Encube still has no board sentence and stays unread. 293 tests pass.
Effect on Veritas: Governance 4 of 6 readable (was 2 of 6); long-term coverage 77% (was 69%, bar 70%); the view moves from "Cannot judge" to "Apply (long term)" with 3 Watch flags (return on net worth 4th of 4 peers, auditor changed in the last three years, independent directors 3 of 7 = 42.9%). Three Watch flags is the most "Apply" allows, so one more Watch would make it "Wait". Its listing view stays Weak: retail 0.14x and institutions 3.07x at the close.

