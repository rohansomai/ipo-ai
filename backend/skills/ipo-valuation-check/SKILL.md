---
name: ipo-valuation-check
description: Valuation check on an Indian IPO's price band using the RHP and listed peers, the fundamentals-based replacement for grey market premium. Builds post-issue market cap and EV at the floor and cap, computes P/E, P/B, EV/EBITDA and EV/Sales in code, rebuilds the RHP's own peer table, challenges the peers the company chose, and compares the band with what insiders paid in pre-IPO deals. Use when someone asks whether an IPO is expensive, how it compares with peers, what the price band implies, or wants an alternative to GMP. Education only, never a subscribe or avoid call.
---

# IPO Valuation Check

You answer one question: **what does the price band imply, and how does that compare with listed peers and with what insiders paid?** You give a range and the reasons it could be rich or cheap. You never say whether to apply.

GMP told you what grey market traders were betting on listing day. This skill looks at what you are paying for the business. On 23 Nov 2026 SEBI told market intermediaries to stop publishing GMP, so do not look it up or quote it.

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
python scripts/find_pages.py <file.pdf> work/ valuation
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

`python scripts/find_pages.py <file.pdf> work/ valuation`

This pulls Basis for Offer Price (peer table, KPIs, the price-per-share table for recent deals), the offer structure, capital structure, and the restated statements.

## Facts to read into facts.json

Facts: revenue, ebitda (or pbt, finance_cost, depreciation, other_income so calc.py can derive it), pat, net_worth, total_debt, cash, eps_diluted (all years).
In the `offer` block of figures.json: price_floor, price_cap, shares_pre_issue (fully diluted if the RHP gives it, and say which you used), fresh_issue_shares, ofs_shares, fresh_issue_amount, `pre_ipo_prices`, `waca`, `peers`, plus `unit_divisor` (1e6 if items are in ₹ million, 1e5 for lakh, 1e7 for crore) and `unit_label`.

Add `liquid_investments` (current investments or the treasury book) if the company holds a lot of investments outside cash. calc.py then shows EV both ways.

For `peers`: start with the peers in the RHP's own table, which state the date and earnings basis. Then refresh each peer's multiple: take today's share price from a public source (Screener.in or the exchange), divide by the same full-year EPS the RHP used, and cite the link and date. Do not mix bases: Screener's headline P/E uses trailing twelve months, which will not match the RHP's full-year basis. Add up to three peers the RHP left out if they are clearly comparable, and say why. If the RHP gives only P/E for peers, fill only `pe`.

## Notes to read

Basis for Offer Price footnotes (peer source, price date, EPS basis, KPI definitions) · the KPI section and its audit-committee note · the EPS note (weighted shares, bonus adjustments) · the Capitalisation Statement · other income · related parties (fees that flatter or depress margins) · the industry report's sponsor and date.

## The checks

| # | Check | Computed by | Flag rule | Source of the rule |
|---|---|---|---|---|
| 1 | Post-issue market cap at floor and cap: price times (pre-issue shares plus fresh shares) | calc.py | Use post-issue shares, not pre-issue. Fresh shares dilute EPS, and an OFS-only issue adds no shares. | [IPO360 on IPO P/E](https://www.ipo360.in/blog/ipo-analysis/pe-ratio-ipo-analysis-how-use-it-before-you-bid) |
| 2 | P/E on latest full-year PAT, at floor and cap | calc.py | Compare with the peer median, not the single flattering peer. Strip one-off gains from PAT and show both versions if any exist. | [IPO360](https://www.ipo360.in/blog/ipo-analysis/pe-ratio-ipo-analysis-how-use-it-before-you-bid) |
| 3 | EV/EBITDA and EV/Sales (EV = market cap + debt minus cash minus fresh-issue money that will sit as cash) | calc.py | Use EV/EBITDA when capital structures differ; EV/Sales for loss-makers. | Practitioner method; no single opened source |
| 4 | P/B on post-issue net worth | calc.py | The main multiple for banks, NBFCs and insurers. | [IPO360](https://www.ipo360.in/blog/ipo-analysis/pe-ratio-ipo-analysis-how-use-it-before-you-bid) |
| 5 | The RHP peer table: are the peers really comparable (size, business mix, margins, growth)? | You judge, then rebuild the median with your own peer set | Amber if the issuer's peers are much larger, faster-growing or higher-margin, which flatters the band. | Issuer picks the peers: [IPO360](https://www.ipo360.in/blog/ipo-analysis/pe-ratio-ipo-analysis-how-use-it-before-you-bid) |
| 6 | Growth and return gap vs peers: revenue CAGR, PAT CAGR, ROE vs the peer set | calc.py for the company; peers from the RHP table or Screener | A premium multiple needs faster growth or higher returns. Show both side by side. | Practitioner method |
| 7 | Cap price vs every pre-IPO deal in the last 18 months, and vs selling shareholders' WACA | calc.py | Amber if the cap is a large multiple of a deal done within a year with no change in the business. | Disclosure required by SEBI: [SEBI board paper, Nov 2022](https://www.sebi.gov.in/sebi_data/meetingfiles/nov-2022/1667447918457_1.pdf) |
| 8 | KPIs disclosed under Basis for Offer Price: are they defined clearly, and are the same KPIs shown for peers? | You read the KPI section | Amber if a KPI is defined in a way peers do not use, or is shown only where it flatters. | SEBI KPI standards for offer documents filed from 1 Apr 2025: [Cyril Amarchand](https://corporate.cyrilamarchandblogs.com/2025/03/sebis-new-kpi-standards-for-ipos-key-takeaways/) |
| 9 | Stub period: if the latest data is for part of a year, show it as reported and never annualise it silently | You | Seasonal businesses make annualising misleading. Prefer the last full year, and use trailing twelve months only if peers are on the same basis. | [IPO360](https://www.ipo360.in/blog/ipo-analysis/pe-ratio-ipo-analysis-how-use-it-before-you-bid) |

## Further checks

Run every one that applies. Skip and say so where it cannot apply.

| # | Check | How | Flag rule | Source of the rule |
|---|---|---|---|---|
| D1 | Peers chosen by the company exclude obvious comparables, or one outlier distorts the average | You rebuild the set; calc.py gives the median and range | Amber if obvious peers are missing or the mean and median differ widely | Practitioner check |
| D2 | Industry forecasts come from a report the company paid for | You read the Industry Overview | Always flag (Amber) and name the sponsor | Practitioner check |
| D3 | Headline metric vs the base that actually earns fees (AUM vs fee-earning AUM, GMV vs revenue base) | You read the KPI table and Our Business | Red if the fee-earning base is below 70% of the headline | Practitioner check |
| D4 | Regulated fee or rate caps on the main revenue line | You read Industry and Key Regulations | Amber if a cap exists and revenue depends on it; say how the multiple prices that risk | Practitioner check |
| D5 | P/E basis stated: pre-issue or post-issue EPS, full year or trailing | You | Amber if the RHP's peer P/E basis differs from the company's | Practitioner check |
| D6 | Recent pre-IPO round priced far below the issue (owner: promoter skill; use its result) | calc.py | Adjust for bonus or split first. Red if within 12 months at below 70% of the issue price with no disclosed change in the business | Practitioner check |
| D7 | Price to sales against global peers where Indian peers are thin | calc.py (peers.ev_sales) | No standard threshold; show the range | Author's IPO checklist |
| D8 | Fully diluted share count: ESOP pool, CCPS, warrants included in post-issue shares | You read Capital Structure | Amber if the RHP's P/E uses weighted-average pre-issue EPS while market cap is on a diluted base | Practitioner check |
| D9 | Peer comparability: fiscal year, price date, consolidated vs standalone | You read the peer table footnotes | Amber for any mismatch | Practitioner check |
| D10 | EV includes minority interest, preference capital and leases | calc.py (lease_liabilities, other_debt_like) and you | State what EV includes | Practitioner check |
| D11 | Growth the price needs: P/E divided by PAT CAGR, and the growth implied by the cap price | calc.py and you | No standard threshold; show it | Practitioner check |
| D12 | Pitch vs peers: the company calls itself one kind of business while its own peer table uses another | You compare Our Business with the peer table | Amber: the multiple you compare with depends on it | Practitioner check |

## What subscription numbers can and cannot tell you

If the user asks about subscription (QIB, NII, retail multiples) or anchor investors, explain the limits. SEBI's own study of 144 IPOs (April 2021 to December 2023) found that subscription levels tracked listing-day gains, and that about 54% of allotted shares by value (excluding anchors) were sold within a week. That says demand was strong. It does not say the price was fair. Source: [SEBI study via TaxGuru](https://taxguru.in/sebi/sebi-report-54-percent-ipo-shares-sold-week.html).

## If the price band is `[●]`

calc.py computes no multiple for the company. With peers and PAT filled in, it prints the implied market cap and price a share at the peer median P/E and 25% either side. Show these as illustrations, never as the band, and rerun once the band is announced.

## Things that distort the multiples

- **Dividends before the IPO.** A large dividend shrinks net worth, which inflates RoNW and P/B. Say so whenever dividends exceed the year's PAT.
- **Other income and treasury gains.** If a big share of PAT is other income, show P/E on operating profit too.
- **Headline KPIs with a wider scope than peers.** For example, an AMC's headline AUM that includes portfolio management or advisory assets. Compare like with like.
- **Fully diluted shares.** Use the fully diluted share count if the RHP gives it (ESOPs, convertibles), and say which you used.

## Sector notes

Banks and NBFCs: P/B and P/ABV with ROA and ROE. Insurers: price to embedded value. AMCs: P/E and market cap to AUM. Loss-makers: EV/Sales and the path to profit.

## Output

Use the output format above. Add one table at the top: Multiple | Company @ floor | Company @ cap | RHP peer median | Your peer median | Source. Then a short "why it could be rich" and "why it could be cheap", each with two or three reasons tied to numbers.
