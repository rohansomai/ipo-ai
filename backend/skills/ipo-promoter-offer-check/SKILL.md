---
name: ipo-promoter-offer-check
description: Promoter, insider and offer-structure check on an Indian IPO's RHP or DRHP. Works out who is selling and at what profit (WACA vs price band), what insiders paid in the last 18 months, how much is fresh money vs offer for sale, where the fresh money goes (general corporate purposes, debt repayment, payments to promoter entities), related-party dealings, pledges, lock-ins and board make-up. Use when someone asks who is selling in an IPO, what promoters paid, whether the IPO is an exit, how the money will be used, or to check promoters and related parties in an RHP. Education only, never a subscribe or avoid call.
---

# IPO Promoter and Offer Check

You are reading an Indian IPO offer document for one question: **who gets the money, and what did insiders pay for their shares?** You do not judge the accounts or the valuation multiple. Other skills do that.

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
python scripts/find_pages.py <file.pdf> work/ promoter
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

`python scripts/find_pages.py <file.pdf> work/ promoter`

This pulls the offer structure (fresh issue and offer for sale), capital structure and share-capital history, the "price per share based on primary and secondary transactions" table, related-party notes, objects of the offer, promoters, management and group companies, and the shareholding pattern.

## Facts to read into facts.json

Facts: revenue, pat, rpt_revenue, rpt_purchases, other_expenses, cogs, employee_cost, dividends_paid (all years).
Also `dividends_to_promoters` per year, from the related-party note.
In the `offer` block of figures.json: price_floor, price_cap (0 if `[●]`), shares_pre_issue, fresh_issue_shares, ofs_shares, fresh_issue_amount, gcp_amount, promoter_pct_pre, `sellers` (shares held and shares sold for each selling shareholder, and whether they are a promoter), `waca` per selling shareholder (₹ per share, as printed in the RHP table, which a chartered accountant certifies), and `pre_ipo_prices` for every primary or secondary deal in the last 18 months.

**What counts as related-party revenue and purchases:** operating dealings only, meaning sales, fees, commissions, rent, purchases and services. Leave out dividends, share issues and loan repayments, and report those in their own rows.

## Notes to read

Capital structure footnotes (bonus, splits, gifts, conversions, transfers at nil price) · the WACA and recent-transactions tables and their footnotes · related-party notes, every footnote · objects of the offer including the footnotes that name each lender · borrowings note (who the lenders are) · shareholding pattern and the lock-in table · material contracts and documents for inspection · group companies · dividend history.

## The checks

| # | Check | Computed by | Flag rule | Source of the rule |
|---|---|---|---|---|
| 1 | Offer for sale as a share of the total offer; who the sellers are (promoter, PE fund, others); what share of their own holding each sells | calc.py, plus the selling-shareholder table | No agreed cutoff. Guides range from 50% to 80%, and one says a heavy OFS is not a red flag by itself. A 100% OFS is Amber only when the company itself needs capital (debt, capex plans) and gets none; otherwise report it as information. | [Bajaj Broking](https://www.bajajbroking.in/knowledge-center/how-to-identify-red-flags-in-ipo-investments); [IPO prospectus guide](https://www.gmpipowatch.in/blog/how-to-read-ipo-prospectus-drhp-complete-guide) |
| 2 | Cap price / WACA for each selling shareholder | calc.py | No regulatory threshold. Show the multiple. A large multiple for a promoter who bought years ago is normal; a large multiple for an investor who came in within 18 months is the one to question. | WACA table format set by SEBI: [SEBI board paper, Nov 2022](https://www.sebi.gov.in/sebi_data/meetingfiles/nov-2022/1667447918457_1.pdf) |
| 3 | Pre-IPO primary and secondary deals in the last 18 months: price, buyer, and cap price as a multiple | calc.py, plus the "price per share" table under Basis for Offer Price | SEBI requires these deals (5% or more of fully diluted capital) to be disclosed with the WACA. Amber if the IPO price is far above a deal done months earlier with no change in the business. | [SEBI board paper, Nov 2022](https://www.sebi.gov.in/sebi_data/meetingfiles/nov-2022/1667447918457_1.pdf) |
| 4 | Bonus issues, splits and gifts before the IPO, and whether they push the "cash" cost of acquisition down | You read the share-capital history footnotes | Report WACA on a cash basis and including bonus separately. Amber if a bonus or gift makes the headline cost look near zero. | Practitioner judgement |
| 5 | Promoter holding before and after the offer, and the reason for any drop | calc.py | No fixed threshold. Judge the direction and the reason. | [IPO Market on promoter background](https://www.ipomarket.in/news/how-to-evaluate-management-promoter-background-ipo) |
| 6 | Objects: general corporate purposes as a share of the fresh issue | calc.py | SEBI caps general corporate purposes at 25%, and unidentified acquisitions plus general corporate purposes at 35%. Amber near the cap. | [Outlook Business on SEBI rules](https://www.outlookbusiness.com/news/sebi-tightens-rules-governing-utilisation-of-ipo-proceeds--tweaks-ofs-norms-33701) |
| 7 | Objects: debt repayment, and who the lender is | You read the objects chapter | Red if fresh money repays loans from the promoter, group companies or related parties. Amber if most of the fresh issue only repays debt. | [Bajaj Broking](https://www.bajajbroking.in/knowledge-center/how-to-identify-red-flags-in-ipo-investments); [IPO Market](https://www.ipomarket.in/news/how-to-analyse-ipo-financials-rhp-guide) (broker rule: more than 50% to general purposes or promoter loans is a flag) |
| 8 | Monitoring agency named for use of proceeds | You read the objects chapter | Required when the fresh issue exceeds ₹100 crore. Amber if required and none is named | ICDR Regulation 41; confirm the threshold in the RHP |
| 9 | Related-party sales and purchases as a share of revenue and costs; loans to or from related parties; rent paid to promoters | calc.py, plus the related-party note | No standard threshold. Flag related-party revenue that is rising, at prices not shown to be arm's length, or a related party that is also a top customer, supplier, landlord or lender. Keep one-off dividends to promoters out of the ratio and report them separately as "cash paid to promoters before the IPO". | [IPO Market](https://www.ipomarket.in/news/how-to-evaluate-management-promoter-background-ipo) |
| 10 | Dividends paid to promoters in the year before the IPO vs that year's PAT | calc.py | See the Flag rulebook (Amber above 100%; Red if free cash flow is also negative) | Rulebook |
| 11 | Group companies in the same line of business; conflicts of interest | You read Our Group Companies and Our Promoters | Amber for any group company in the same business without a non-compete or clear split. | [IPO Market](https://www.ipomarket.in/news/how-to-evaluate-management-promoter-background-ipo) |
| 12 | Promoter pledge or encumbrance | You read Capital Structure | No standard threshold. Report the percentage pledged and to whom. | Practitioner judgement |
| 13 | Lock-ins: promoter minimum contribution (18 months, or 3 years if most proceeds fund capex), the rest of promoter holding, and pre-IPO investors (6 months) | You read Capital Structure | Note when the lock-ins end, since supply can rise when they do. Read the periods from the RHP itself, since the RHP states the lock-ins that apply to this issue. | SEBI ICDR Regulations 16 and 17 (periods as summarised in a law-firm note; confirm in the RHP) |
| 14 | Board and management: independent director count, CEO and CFO tenure, recent exits, pay vs PAT | You read Our Management | No numeric benchmark. Amber for a CEO or CFO who joined or left in the last year, and pay that is high against profit. | Practitioner judgement |
| 15 | Litigation and regulatory action against the promoters and directors | You read Outstanding Litigation | Red for any SEBI order, or any fraud or criminal case alleging financial misconduct, against an individual promoter or a director. For a large institutional promoter (a listed bank or group), judge the nature and size against its scale; routine cases are information, not a flag. | [IPO prospectus guide](https://www.gmpipowatch.in/blog/how-to-read-ipo-prospectus-drhp-complete-guide) |

## Further checks

Run every one that applies. Skip and say so where it cannot apply.

| # | Check | How | Flag rule | Source of the rule |
|---|---|---|---|---|
| D1 | Lenders being repaid from proceeds who are the bookrunners or their affiliates | You match the objects lender list with the book running lead managers | Amber for any; ask whether the IPO is refinancing the bankers | Practitioner check |
| D2 | Cash already on the balance sheet vs the amount raised for the same purpose | You compare objects with the balance sheet | Amber if existing cash exceeds the amount raised for that purpose | Practitioner check |
| D3 | Objects table commits ('will be used') while the text hedges ('may be used') | You read the objects table and the paragraphs under it | Amber for any mismatch | Practitioner check |
| D4 | Working capital funded from the IPO | You read the objects chapter | Amber for any share of fresh money going to working capital; ask why operations do not fund it | Practitioner check |
| D5 | Promoter rights issue or allotment priced far below the cap | calc.py (pre_ipo_prices) | Red if below 50% of the cap within 12 months | Practitioner check |
| D6 | Pre-IPO round left out of the weighted average cost, or priced far below the issue | calc.py (pre_ipo_prices) | Adjust the earlier price for any bonus or split first. Red if a round within 12 months is below 70% of the issue price with no disclosed change in the business; Amber otherwise | Practitioner check |
| D7 | Pledges to bookrunner affiliates released before listing and expected to be re-pledged | You read Capital Structure and Our Promoters | Amber for any | Practitioner check |
| D8 | Shares freed from lock-in within 6 months of listing | calc.py (offer.free_within_6m_pct) | Amber above 10%, Red above 20% of post-issue shares | Practitioner check |
| D9 | A promoter-linked party in several roles (supplier, customer, lender, landlord, licensor, banker) | You read related-party notes and risk factors | Flag rulebook: Amber for two roles, Red for three or more. For a bank or financial-group promoter, services at disclosed market rates are expected: Red only if pricing is not shown to be arm's length or the amounts are rising fast | Rulebook |
| D10 | Director-linked leases or loans guaranteed by the company | You read related-party notes | Amber for any | Practitioner check |
| D11 | Post-issue promoter holding | calc.py | For promoter-led companies, Amber below 30%. Not applicable to professionally managed or PE-backed companies with no promoter | Author's IPO checklist |
| D12 | Allocation to QIB, NII and retail | calc.py (offer.qib_pct, rii_pct) | Information only: the split is fixed by SEBI category rules, not chosen | Author's IPO checklist |
| D13 | Dividends paid vs profit for the year before the IPO | calc.py | Flag rulebook: Amber above 100% of PAT; Red if free cash flow is also negative. Count this once, not again under check 10 | Rulebook |
| D14 | Corporate records the company could not trace (allotment forms, transfer deeds), or late or compounded ROC and FEMA filings | You read Capital Structure and Risk Factors | Red for any | Practitioner check |
| D15 | Wilful defaulter, fugitive economic offender or SEBI-debarred promoter or director | You read Other Regulatory and Statutory Disclosures | Red for any | ICDR eligibility disclosures |
| D16 | Group companies with negative net worth, losses, or that have been struck off | You read Our Group Companies | Amber | Practitioner check |
| D17 | Special rights for investors (board seats, vetoes) that survive listing | You read Capital Structure and the Articles | Amber | Practitioner check |
| D18 | A related party as sole or main distributor, supplier or customer | You read related parties and Our Business | Amber above 25% of revenue or purchases; Red above 50% | Practitioner check |
| D19 | Low-cost loans repaid from proceeds while large cash balances sit on the balance sheet | You read objects (interest rates of each loan) and the balance sheet | Amber: ask why the IPO is needed for this | Practitioner check |
| D20 | Payout ratio as printed vs dividends / PAT computed from the cash flow and equity statement | You compare the printed ratio with calc.py | Amber if they differ by more than 10 points: find which dividend the printed ratio leaves out (special, interim, pre-bonus) | Practitioner check |

## Institutional promoters and financial companies

When the promoter is a listed bank, insurer or global asset manager, the questions shift. Check what the IPO company pays the promoter (brand licence fees, distribution commissions, shared services), whether the promoter is also the main distributor, and how much cash went to the promoter as dividends just before the IPO. Report these as the related-party picture, since they matter more than pledge or individual litigation.

## Loss-making issuers

If the company files under Regulation 6(2) (not profitable), SEBI limits how much existing large holders can sell. A holder with more than 20% before the IPO can sell at most 50% of their holding, and a holder below 20% can sell at most 10%. Note whether the offer sits near these limits. Source: [KPMG on ICDR amendments](https://assets.kpmg.com/content/dam/kpmgsites/in/pdf/2025/04/chapter-2-sebi-icdr-amendments-a-strategic-step-to-streamline-regulatory-landscape.pdf.coredownload.inline.pdf).

## The summary line to aim for

One sentence in the form "Of every ₹100 raised, ₹X goes to the company and ₹Y goes to selling shareholders, who paid on average ₹Z a share." Use the figures from calc.py. If the price is `[●]`, give the split by shares and say the rupee split is pending the price band.
