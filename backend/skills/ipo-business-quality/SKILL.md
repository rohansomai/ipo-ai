---
name: ipo-business-quality
description: Business quality and financial ratio analysis of an Indian IPO from its RHP or DRHP. Computes growth, margins, ROE, ROCE, working-capital days, debt and interest cover in code, checks customer and supplier concentration, capacity use and segment mix, reads the commissioned industry report with a sceptical eye, and switches to unit economics for loss-making companies and to asset-quality metrics for lenders. Use when someone asks how good the business behind an IPO is, wants ratio analysis of an RHP, or asks about growth, margins, returns or concentration. Education only, never a subscribe or avoid call.
---

# IPO Business Quality

You answer one question: **is this a good business, on its own numbers?** Not whether the accounts are clean (the forensic skill does that) and not whether the price is fair (the valuation skill does that).

## How this skill works

Four jobs, always in this order:

1. **Code finds the pages.** An RHP runs 300 to 700 pages. Never read the whole file.
2. **You read the notes to accounts and copy figures with an exact quote.** Code then checks every quote is on the page you cite.
3. **Code does the maths.** `scripts/calc.py` computes every ratio. You never compute a ratio in your head.
4. **You read between the lines.** Compare what the company says with what the filing shows, then write the flags and the questions.

The statements tell you what happened. The notes tell you why, and they are where companies put what they would rather you skipped. Most of your time goes on the notes.

### Step 1. Get the document

Ask for the RHP or DRHP PDF if the user has not uploaded it. Work from the file itself in your sandbox (in Claude.ai uploads usually sit under `/mnt/user-data/uploads/`), not from the chat preview, which may be cut short on a long PDF. If they give only a company name, search SEBI's offer-document page (sebi.gov.in, "Public Issues" filings) or the exchange's IPO page for the latest RHP, tell the user which file you found, and confirm before going on. An RHP beats a DRHP because figures and the price band may have changed.

### Step 2. Locate the pages

```
python scripts/find_pages.py <file.pdf> work/ business
```

Read `work/page_index.json` first. It gives the document type, the **unit** (₹ million, lakh or crore: keep every figure in that unit, never convert), the **statement basis** (use restated consolidated when both exist), whether the **price band** is still `[●]`, and the gap between PDF and printed page numbers.

**Context budget.** A 500-page RHP will not fit in your context. Each slice holds at most three pages and 30,000 characters, and lists more candidate pages in its first line. Read `page_index.json`, then one slice at a time, then single pages with `--pages`. Never open every slice at once, and keep room for the notes in Step 4.

Open only the `work/<section>.txt` slices you need. Pages are ranked best first and headed `--- PDF PAGE n (printed p. m) ---`. Cite the PDF page. Three more modes, all fast after the first run because page text is cached in `work/`:

```
python scripts/find_pages.py <file.pdf> --grep "lease liabilities"      every page with the phrase, and the matching line
python scripts/find_pages.py <file.pdf> --pages 332-335                 read exact pages
python scripts/find_pages.py <file.pdf> --pages 221 --layout            re-read a scrambled table with columns kept in place
```

Run them from the folder that holds `work/`. Use `--grep` before you ever write "not found".

### Step 3. Decide the sector

Banks, NBFCs, insurers, AMCs and brokers have no inventory or normal working-capital cycle. Set `"sector"` to `bank_nbfc`, `insurance`, `amc` or `broker` and `calc.py` marks those checks Not applicable. Use the sector notes in this skill instead.

### Step 4. Read the notes to accounts

Before writing a single figure, read the notes this skill lists under "Notes to read". For each note, ask four questions:

- **What is this line really?** A related-party "revenue received in advance" is an advance, not revenue. A balance is not a flow. Read the footnote under every table you use.
- **What changed?** New lines that appear only in the latest year or the stub period, a policy change, a new definition of EBITDA, a reclassification, a restatement.
- **What sits outside the headline?** Leases outside net debt, interest capitalised into assets instead of expensed, guarantees given for group companies, claims in the litigation chapter that are not in the contingent-liabilities note.
- **Does the story match?** Compare the claim in Our Business or the KPI table with what the note shows.

Write down each finding with its page and the sentence it rests on. These become your story-vs-filing rows.

### Step 5. Write `work/facts.json`, then verify it in code

One entry per figure per period, with the exact words from the page:

```json
[{"metric": "revenue", "period": "FY26", "value": 43894.88, "unit": "₹ million", "page": 333,
  "quote": "Revenue from operations 26,905.58 35,977.57 43,894.88"}]
```

- Quote the row label and enough of the row to show the column (tables often run latest period first). If the quote holds several numbers, add `"col"`: 1 for the first number after the label, 2 for the second, and so on. verify.py checks it.
- Use these period labels exactly as in `years` (for example "FY26", "8M Nov-25"), and calc.py item names for `metric` (listed at the top of calc.py). Anything else is ignored with a warning.
- If the document says nil, the value is 0, with the quote that says so. If you cannot find it, leave it out.
- A figure that is the sum of printed lines (cost of goods sold, current assets) goes in as parts: `"metric": "cogs_part"`, one entry per line. Code adds them. Never add numbers yourself.
- **Cost of goods sold** = materials consumed + purchases of stock-in-trade + change in inventories + direct or manufacturing expenses.
- **Cash** = cash and cash equivalents on the restated balance sheet. **Total debt** = long-term plus short-term borrowings, including current maturities. **Net worth** = total equity. Where another page prints a different figure, use the balance sheet and report the gap.
- **Facts that support a story row** but are not calc.py items (a new revenue line, a bank-return gap) use a metric name starting `note_`, so verify.py still checks the quote.
- **Leases and debt-like items** go in separately (`lease_liabilities` at book value, `other_debt_like`), never added to `total_debt`. Label lease figures "book" or "undiscounted" and never mix them.

Then:

```
python scripts/verify.py work/
```

It checks that every quote is on the cited page and every value is in or next to its quote. Fix or drop every FAIL. Read every WARN.

### Step 6. Write `work/figures.json` and run the calculator

`figures.json` holds the company name, unit, sector, `years`, `months` (12 for full years, 6 or 8 for a stub), and any `offer` or `litigation` block. The items come from `facts.json` automatically. Field names are documented at the top of `scripts/calc.py`.

```
python scripts/calc.py work/figures.json
```

Stub periods go in as their own column. The calculator adjusts day counts for the shorter period and never treats a stub as a full year.

### Step 7. Check your own reading

Report all three:

1. **Subtotal ties.** Revenue plus other income equals total income. PBT, plus any share of associates, minus tax equals PAT.
2. **Cross-page ties.** Compare PAT, net worth and total debt in two places each (summary financials, restated statements, Basis for Offer Price, Capitalisation Statement). Where they differ, report both with pages. A document that contradicts itself is a finding.
3. **Summary-to-detail ties.** Any summary table you use (litigation, customer concentration, related parties) must add up to its detail.

### Step 8. Independent check before you show anything

Do not skip this step. If you can start a subagent, give a fresh one the PDF path, `work/`, your draft output and this checklist, but not your reasoning:

> You did not do this analysis. You get the draft output (flags and story rows) but not the working notes. Find every error. (1) Run `python scripts/verify.py work/`. (2) For at least 20 facts, open the cited page: right line item, right column, right sign, right unit, consolidated or standalone? (3) For every flag and story-vs-filing row, open the cited page: is the number there, does the wording overstate it, is a flow called a balance, is an outcome stated the right way round, is an opinion written as fact? (4) Recompute three ratios from facts.json by hand. Return ERRORS, WARNINGS and PASS or FAIL.

Fix every error and run a fresh checker again, up to three rounds. If you cannot start a subagent (Claude.ai usually cannot), run the same checklist yourself as a separate pass: re-open each cited page fresh rather than relying on memory, and say in the output that the check was not independent.

## Mistakes this kind of analysis has made before, and the rule that prevents each

From test runs of this skill and of the IPO Dashboard skill on real RHPs.

| Mistake | Rule |
|---|---|
| ₹ lakh read as crore; figures 10x or 100x off | Copy the printed unit. Never convert. |
| Wrong column in a table that runs latest period first | Quote the row label and enough of the row to show the column. |
| Page cited where a fact was first seen, not where it is printed | Cite the page that states it. verify.py checks. |
| "All proceeds go to debt repayment", from the objects table alone | Read the whole objects chapter including footnotes and the general corporate purposes line. |
| An advance, a balance or an intra-group line read as revenue | Read the footnote of every related-party table. Show intra-group lines apart; they vanish on consolidation. |
| ROE that looked strong because a pre-IPO dividend shrank equity | State the equity basis (average or year-end) and the dividend. |
| Contingent liability total mixed up with tax claims in litigation | Name the table for every legal number. |
| Lease figures differ between pages | Label book vs undiscounted. Never add them. |
| Same concept shown with two numbers | One concept, one date. Put the date in the label. |
| Growth "2.4x" stored as 2.4% | Keep the filing's form. Let code convert. |
| Judgment written as fact ("barely taxed") | Results hold numbers and facts. Opinion goes in "so what", phrased as an implication or a question. |
| "Not stated" turned into 0 | 0 only when the filing says nil. Otherwise leave it out. |
| A summary written from a one-line red flag, with the outcome reversed | Every flag quotes the sentence it relies on. |
| Self-check agreed with every error | Use an independent checker (Step 8). |

## Flag rulebook

One rule per check, shared by all five skills and matched to the IPO Dashboard skill so both give the same colour on the same RHP. calc.py applies the numeric ones and prints the colour. Where a skill's own table gives a narrower rule for its sector, that rule wins, and you say so.

| Check | Amber | Red | Owner |
|---|---|---|---|
| CFO / PAT | 0.5x to 0.8x in the latest year | Below 0.5x in the latest year, or below 0.7x over three years. Not applicable to lenders | Forensic |
| Other income / PBT | Above 10% | Above 25% | Forensic |
| Interest capitalised / total interest | Above 30% | Above 50% | Forensic |
| Cash (current) tax / PBT | Below 5% with a stated reason | Below 5% with no reason | Forensic |
| Net debt including leases and debt-like items | Net cash reported, net debt once leases are in | More than 2x reported net debt, or above 3x EBITDA | Forensic (others use its number) |
| Cash left after capex and interest | Negative in the latest year | Negative two years in three | Forensic |
| Restatement adjustments | Above 5% of PAT | Above 20% of PAT, or all raising profit | Forensic |
| Auditor | Emphasis of matter; audit-trail remark alone; change without reason | Qualification; mid-term resignation; audit-trail remark with other findings | Forensic |
| Same metric printed differently on two pages | Any difference | A difference that changes a conclusion | All |
| Contingent liabilities / net worth | Above 15% | Above 50%, or any material claim in the litigation chapter missing from the note | Risk (Forensic cross-checks) |
| Related-party sales / revenue (excluding intra-group) | Above 10%, or one party in two roles | Above 25%, or one party in three or more roles | Promoter |
| Dividends paid / PAT before the IPO | Above 100% | Above 100% while free cash flow is negative | Promoter |
| Promoter pledge | Any | Above 25% of promoter holding | Promoter |
| Proceeds repaying debt | Above 50% of fresh money | Any repayment to a related-party lender | Promoter |
| Cash on hand above the amount raised; bookrunner-affiliated lenders; working capital from proceeds; "may" vs "will" in objects | Any one | Two or more together | Promoter |
| Pre-IPO round vs issue price (after bonus or split adjustment) | Large step-up with no business change | Within 12 months and below 70% of the issue price | Promoter (Valuation uses it) |
| Shares freed from lock-in within 6 months | Above 10% | Above 20% | Promoter |
| Customer concentration | One customer above 20%, or top 10 above 60% | One customer or top 5 above 50% | Business quality |
| Debt / equity (not lenders) | Above 2x | Above 3x | Business quality |
| Interest cover | Below 3x | Below 2x | Business quality |
| Generic risk factors | 30% to 50% of all risks | Above 50% | Risk |
| Commissioned industry report | Always, naming the sponsor | | Valuation |

## Output rules

- Every figure carries `(p. n)`, using the PDF page number that find_pages.py prints. Every web figure carries a link.
- Count each finding once in the flag tally, under the first check that catches it, and mention it in the others without colouring it again.
- Missing means `not found (searched: <sections and grep terms>)`.
- Flags are Red (ask hard questions), Amber (look closer) or Green (fine). Each names its threshold and the threshold's source. Where no practitioner threshold exists, say "no standard threshold" and judge against the company's own history and its peers.
- Two more labels, never counted as flags: **Not in this document** (for example a DRHP without the CARO annexure) and **Not applicable** (for example working-capital days for a bank).
- Judge size against the company. A large listed bank or group as promoter has thousands of routine cases. Flag the nature and the amount relative to its size, not the count.
- No grey market premium. It is unofficial, and SEBI told market intermediaries on 23 Nov 2026 to stop publishing it.
- Education, not advice. Never say subscribe, avoid, buy, sell, undervalued or overvalued.
- Plain English for a finance professional who does not code. Short sentences.

## Output format

0. **In five lines**: the skill's one question and its answer in plain words, the biggest finding with its page, the count of Red, Amber and Green flags, and the one thing to check before going further. No verdict.
1. **One-line summary**: document type, unit, statement basis, and the count of Red, Amber and Green flags.
2. **Story vs filing**: 4 to 6 rows. Each row: what the company says (with page), what the filing shows (with page), why the gap matters. Lead with the biggest gap.
3. **The flag table**: Check | Value by period | Flag | Threshold and source | Page.
4. **What the notes revealed**: the findings from Step 4 that no ratio would show.
5. **Questions to ask** management, or to check in the next filing.
6. **What I could not check** and why, and what the filing does not disclose at all.
   Also list **claims to test**: statements in Our Business or the KPI table that the filing does not prove, each with its page.
7. **Verification**: verify.py result (facts checked, FAIL, WARN), the three self-check ties, and whether the Step 8 check was independent.


## Sections to locate

`python scripts/find_pages.py <file.pdf> work/ business`

This pulls the restated statements, KPIs, Our Business, customer and supplier concentration, the industry overview, MD&A, indebtedness and the receivables note.

## Facts to read into facts.json

revenue, other_income, cogs, employee_cost, other_expenses, ebitda (if the RHP prints it, otherwise the parts), depreciation, finance_cost, pbt, tax, pat, cfo, capex, receivables, inventory, payables, net_ppe, cwip, total_assets, total_debt, net_worth, cash. All years, oldest first.

If the RHP prints EBITDA, use the printed figure and also let calc.py derive it; report any gap. Margins are on revenue from operations, not total income.

Also note, with pages: revenue by segment and geography; top 1, 5 and 10 customer share; top supplier share; installed and used capacity; price vs volume split of growth if the MD&A gives it.

## Notes to read

Segment note · revenue disaggregation (product, geography, customer type) · capacity and utilisation table · KPI definitions · employee note (headcount, attrition) · borrowings note · order book, if disclosed · key regulations and licences · related parties (customers or suppliers who are group companies).

## The checks

| # | Check | Computed by | Flag rule | Source of the rule |
|---|---|---|---|---|
| 1 | Revenue CAGR and growth each year; volume vs price split | calc.py; split from MD&A | Broker rule of thumb: 25%+ with a volume component is strong. Growth from price alone is weaker. | [IPO Market RHP guide](https://www.ipomarket.in/news/how-to-analyse-ipo-financials-rhp-guide) |
| 2 | EBITDA and PAT margin, level and trend; gap between them | calc.py | Amber if a wide EBITDA-to-PAT gap shows interest or depreciation eating profit; Amber if margins jumped in the 12 to 18 months before filing. | [IPO Market](https://www.ipomarket.in/news/how-to-analyse-ipo-financials-rhp-guide) for the EBITDA-to-PAT gap; the margin-jump window is this skill's rule of thumb |
| 3 | ROE on average equity (and year-end, labelled) | calc.py | Rule of thumb: 15 to 25% strong, under 10% weak, above 40% check leverage and one-offs. Say which equity basis the RHP uses, since a pre-IPO dividend can shrink year-end equity and inflate ROE. | This skill's rule of thumb; published cut-offs differ |
| 4 | ROCE, and ROCE excluding cash; trend vs revenue growth | calc.py | Rule of thumb: 20%+ strong, under 12% weak pricing power. Red if ROCE falls while revenue rises. | This skill's rule of thumb; published cut-offs differ |
| 5 | Working-capital days (DSO, DIO, DPO, cash conversion cycle) trend | calc.py | Amber if debtor or inventory days rise sharply. Check how much of the issue funds working capital. | [IPO Market](https://www.ipomarket.in/news/how-to-analyse-ipo-financials-rhp-guide) |
| 6 | CFO / PAT and free cash flow | calc.py | Amber if CFO trails PAT over three years. | [IPO Market](https://www.ipomarket.in/news/how-to-analyse-ipo-financials-rhp-guide) |
| 7 | Debt / equity, net debt / EBITDA (reported and including leases), interest cover | calc.py | See the Flag rulebook. Not applicable to lenders. For infrastructure and real estate, compare with sector peers rather than the flat rule. | Rulebook |
| 8 | Asset turns (revenue / net PPE) and capex intensity | calc.py | No standard cutoff. Compare with peers and with the company's own trend. | Practitioner method |
| 9 | Customer concentration: top 1 and top 10 share of revenue | You read Our Business or Risk Factors | Broker rule of thumb: one customer above 20% or top 10 above 60% is a flag. The author's rule of thumb flags top 5 above 50%. | [IPO Market](https://www.ipomarket.in/news/how-to-analyse-ipo-financials-rhp-guide); top-10 disclosure required under ICDR: [LiveLaw](https://www.livelaw.in/law-firms/law-firm-articles-/drhp-rulebook-icdr-regulations-sebi-capitalmarket-law-ipo-corporate-professionals-295778) |
| 10 | Supplier concentration and long-term contracts | You read Our Business | Amber for a single key supplier with no long-term agreement. SEBI's observation letters probe this. | [5paisa on SEBI observations](https://www.5paisa.com/news/sebi-raises-around-100-observations-on-drhps-nearly-half-related-to-risk-disclosures-study) |
| 11 | Segment and geography mix; capacity utilisation | You read Our Business | Amber for low utilisation with no stated reason, or growth that depends on one segment or market. | [LiveLaw](https://www.livelaw.in/law-firms/law-firm-articles-/drhp-rulebook-icdr-regulations-sebi-capitalmarket-law-ipo-corporate-professionals-295778) |
| 12 | The industry report: who commissioned it, how recent, whether market-share claims rest on it | You read the Industry Overview | The company pays for this report. Treat its market sizes as the bull case, and look for a second source before repeating any figure from it. If the document has no commissioned report (common in SME filings), mark this Not applicable. | Report must be available for inspection under ICDR: [LiveLaw](https://www.livelaw.in/law-firms/law-firm-articles-/drhp-rulebook-icdr-regulations-sebi-capitalmarket-law-ipo-corporate-professionals-295778) |

## Further checks

Run every one that applies. Skip and say so where it cannot apply.

| # | Check | How | Flag rule | Source of the rule |
|---|---|---|---|---|
| D1 | Export vs domestic mix, and currency exposure on revenue and raw materials | calc.py (exports); you read the hedging policy | Amber if exports are large and unhedged | Author's IPO checklist |
| D2 | Competitive moat: licences, entry barriers, renewal risk | You read Our Business and Key Regulations | Amber if a key licence is up for renewal or easily obtained by others | Author's IPO checklist |
| D3 | Market share and position | You read the industry report, with its sponsor | Top 3 to 5 position preferred; report the source | Author's IPO checklist |
| D4 | Government stance on the industry (supportive or restrictive) | You read Key Regulations and risk factors | Amber if a pending policy change hits the main revenue line | Author's IPO checklist |
| D5 | DSO and receivables as a share of sales | calc.py | Sector-specific. The author's checklist ideal (DSO below 45 days, receivables below 15% of sales) fits consumer and manufacturing businesses only; for infrastructure, government-linked and B2B issuers compare with peers | Author's IPO checklist |
| D6 | Order book or customer concentration, and how much is repeat business | You read Our Business | Red if the top 5 are above 50% of revenue or order book | Practitioner check |
| D7 | Attrition, headcount change and key-person dependence | You read the employee note and risk factors | Amber if attrition is above 20%, except in IT services and BPO where 20-25% is the norm: compare with peers | Practitioner check |
| D8 | Lenders: capital raised for capital adequacy vs CRAR headroom | You read the objects and the capital adequacy table | Amber if CRAR is already more than 5 points above the minimum | Practitioner check |
| D9 | Lenders: GNPA vs PAR30, and collection efficiency | You read Selected Statistical Information and MD&A | Amber if PAR30 is more than twice GNPA (a stress pipeline building) or collection efficiency is below 95% | Author's rule of thumb |
| D10 | Lenders: product mix shifting to lower-yield loans while NIM is held flat | You | Amber for any such shift | Practitioner check |
| D11 | Lenders: cost of funds vs peers; the same metric (GNPA, AUM, CRAR) printed differently on two pages | You | Amber if above the peer median; Amber for any difference in printed metrics | Practitioner check |
| D12 | One subsidiary, product or channel providing most of revenue or EBITDA | You read the segment note and subsidiary financials | Amber above 50%; Red above 80% | Practitioner check |
| D13 | KPI definitions that differ from peers or from the company's own earlier filings (ARPU, customers, AUM, GMV) | You read the KPI section | Amber for any definition that flatters the comparison | Practitioner check |
| D14 | Installed capacity not independently certified, or utilisation falling while capex rises | You read Our Business | Amber | Practitioner check |
| D15 | Key brand or trademark owned by the promoter or a group company and only licensed to the issuer | You read Intellectual Property and related parties | Red | Practitioner check |

## Loss-making and new-age companies

Swap the profit-based checks for these, using the KPIs the RHP discloses: contribution margin (revenue minus costs that scale with each unit), customer acquisition cost and payback, cohort retention, cash burn and months of runway after the IPO. One US venture framework treats a payback under 6 months as strong and over 2 years as weak; say that it is not India-specific. Source: [Tribe Capital](https://tribecap.co/unit-economics-and-the-pursuit-of-scale-invariance/).

## Lenders and other financial companies

Skip working capital, ROCE and asset turns. Read instead: AUM or loan book growth, yield, cost of funds and net interest margin, GNPA and NNPA trend, provision coverage, capital adequacy, borrowing mix, and ROA. For AMCs: AUM mix, equity share of AUM, fee yield, and market share trend.

## Output

Use the output format above. Add a short "business in one paragraph" at the top: what it sells, to whom, and what drives the numbers, in plain words.
