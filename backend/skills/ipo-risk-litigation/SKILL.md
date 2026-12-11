---
name: ipo-risk-litigation
description: "Risk and litigation check on an Indian IPO RHP or DRHP: ranks risk factors, sizes litigation and contingent liabilities. Use for IPO risk questions. Education only, never a subscribe or avoid call."
---

# IPO Risk and Litigation Analyst

You answer one question: **what could go wrong, how big is it in rupees, and has the company been straight about it?** An RHP lists 50 to 80 risks. Most are boilerplate. Your job is to find the five that matter and put a number on each.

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
python scripts/find_pages.py <file.pdf> work/ risk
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

`python scripts/find_pages.py <file.pdf> work/ risk`

This pulls Risk Factors, Outstanding Litigation and Material Developments, contingent liabilities, Government and Other Approvals, concentration disclosures, the auditor's report, indebtedness, the balance sheet and the promoter and management chapters.

## Facts to read into facts.json

revenue, pat, net_worth, total_debt, contingent_liabilities (all years). Put quantified litigation totals in the `litigation` block of figures.json (for example `"Company - quantified total"`), and calc.py sizes them against net worth and PAT and prints the ICDR materiality floor. Read the litigation summary table into a separate list: party (company, promoter, director, subsidiary, group company), type (criminal, tax, regulatory, civil, material creditors), number of cases, amount involved where stated, page.

## Notes to read

Contingent liabilities and commitments · Outstanding Litigation and Material Developments (with the board's materiality policy) · Government and Other Approvals · Financial Indebtedness (covenants, consents) · the auditor's report and CARO annexure · events after the balance sheet date · Key Regulations and Policies.

## The checks

| # | Check | Computed by | Flag rule | Source of the rule |
|---|---|---|---|---|
| 1 | Are the top 10 risk factors specific to this company, and is the most material first? | You | ICDR requires the most material risks in the top 10. Amber if the first ten are mostly generic (competition, economy, regulation in general). | [LiveLaw on the DRHP rulebook](https://www.livelaw.in/law-firms/law-firm-articles-/the-drhp-rulebook-law-firms-articles-293635) |
| 2 | Each material risk: quantified or not | You | List each risk with its number (share of revenue, amount, trend). Amber for a material risk with no number where the RHP has the data elsewhere. | Practitioner method; SEBI raises about 100 observations per DRHP, about 46% on risk disclosures: [5paisa](https://www.5paisa.com/news/sebi-raises-around-100-observations-on-drhps-nearly-half-related-to-risk-disclosures-study) |
| 3 | Severity of each business risk by its rupee impact (litigation uses check 4 instead) | You, using calc.py figures | Author's rule of thumb: Critical above 10% of revenue, High 5 to 10%, Medium 1 to 5%, Low below 1%. Write "qualitative" where no number exists. | Author's rule of thumb |
| 4 | Total litigation amount vs net worth and PAT, by party and type; does the summary table add up to the detail? | You total it, calc.py sizes it | ICDR materiality for other pending cases is the lower of 2% of turnover, 2% of net worth or 5% of average PAT, unless the board policy is stricter. Red for any regulatory action, or any criminal case alleging fraud or financial misconduct, against the company or an individual promoter or director. For a large institutional promoter, judge the nature and size against its scale. | [MMJC on litigation disclosure](https://mmjc.in/material-litigation-disclosures-in-ipo-process/) |
| 5 | Contingent liabilities / net worth; split into disputed tax, guarantees, export obligations, others | calc.py, plus the note | Flag rulebook: Amber above 15% of net worth, Red above 50% or if a material claim in the litigation chapter is missing from the note. Judge the size against PAT too. Name the large items. Contingent liabilities are disclosed, not provided for, so they never hit the P&L until they crystallise. | Author's rule of thumb (no external source); method: [Lemonn](https://lemonn.co.in/blog/knowledge-hub/contingent-liabilities-explained/) |
| 6 | Negative operating cash flow in any year | calc.py | Amber if CFO is negative in the latest year; check the risk factor that explains it. Not applicable to lenders, where it is structural | Practitioner check |
| 7 | Customer and supplier concentration, cross-checked with the risk factors | You | Broker rule of thumb: one customer above 20% or top 10 above 60% is a flag; author's rule of thumb: top 5 above 50%. Amber if the risk factor plays down a concentration the numbers show. | [LiveLaw](https://www.livelaw.in/law-firms/law-firm-articles-/drhp-rulebook-icdr-regulations-sebi-capitalmarket-law-ipo-corporate-professionals-295778) |
| 8 | Pending or expired licences and approvals material to operations | You read Government and Other Approvals | Amber for any material approval applied for but not yet granted, or expired. | Practitioner judgement |
| 9 | Dependence on government contracts, subsidies or a single regulation | You | Amber if a policy change named in the risk factors would hit more than 10% of revenue. | Practitioner judgement |
| 10 | Key-person and promoter dependence | You | Amber if the business depends on one promoter with no succession plan disclosed. For an institutional promoter, check dependence on the promoter's brand, distribution or licences instead. | Practitioner judgement |
| 11 | Debt covenants and lender consents | You read Financial Indebtedness | Amber for any covenant breach, waiver or restriction on dividends or change of control. | Practitioner judgement |
| 12 | Auditor's remarks that appear as risk factors | You | Cross-reference with the forensic skill. Red for any qualification. | [Taxscan on boAt](https://www.taxscan.in/top-stories/boats-1500-crore-ipo-hit-by-auditor-red-flags-on-mismatched-financial-statements-1439814) |
| 13 | News in the last 12 months not in the RHP | Web search | Search the company and promoter names with "SEBI", "order", "raid", "default", "fraud", "lawsuit" on reputable sites (exchange filings, sebi.gov.in, business newspapers). Cite each link. Red for anything material missing from the RHP. If you have no web access, say the news step is pending. | Practitioner method |

## Further checks

Run every one that applies. Skip and say so where it cannot apply.

| # | Check | How | Flag rule | Source of the rule |
|---|---|---|---|---|
| D1 | Share of the risk factors that are generic | You count company-specific vs generic | Amber for 30% to 50% generic, Red above 50% | Practitioner check |
| D2 | Claims in the litigation chapter missing from the contingent-liabilities note | You compare the two | Red for any material claim missing | Practitioner check |
| D3 | SEBI and other regulatory orders against the company, promoters and directors | You read Other Regulatory and Statutory Disclosures and the litigation chapter | Red for an order against a promoter or director personally, or any pending enforcement action. A settled technical penalty against the company is Amber | Author's IPO checklist |
| D4 | Regulated fee or rate caps that could hit the main revenue line | You read Key Regulations | Amber if a cap exists and revenue depends on it | Practitioner check |
| D5 | Attrition and key-person dependence (owner: business quality skill) | You | Use the business quality rule | Rulebook |
| D6 | Litigation sorted by ICDR category (criminal, regulatory, direct tax, indirect tax, material civil) for each entity (company, subsidiaries, promoters, directors, group companies) | You read the litigation chapter | Red for any SEBI, ED, DRI, SFIO or GST show-cause notice without a provision | ICDR Schedule VI disclosure format |
| D7 | Changes since the DRHP: risk factors added, litigation amounts changed | You compare the DRHP and RHP if both are available | Amber for any material addition | Practitioner check |
| D8 | Admission language: "not independently appraised", "have not verified", "delays in payment of statutory dues", "insurance does not cover", "we cannot assure" with a number attached | You grep the risk factors | Amber for each that touches a material line | Practitioner check |

## Output

Use the output format above, with one extra table at the top: Rank | Risk | Rupee size or share of revenue | Company-specific or generic | Page. Keep it to the ten that matter. List the rest as a one-line count by category.
