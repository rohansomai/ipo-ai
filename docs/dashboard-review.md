# Dashboard review: what is missing for a one-stop IPO analysis page

Written 10 Dec 2026. Scope asked for: install the `ipoguru/ipo-analysis-skills` skill and see how it analyses; find what our dashboard lacks; make it one place for financials, technicals, risks, peers and news; end with a verdict that says what is right and what is wrong, built from every section.

Nothing here is committed or built. This is a review and a plan. It adds to `plan.md` (sections 18 to 28) and does not replace it.

---

## 1. The skill: what it is and how it analyses

**Installed** at `C:\Users\Rohan S\.claude\skills\ipo-guru` (the repo's `bundle/ipo-guru` folder, read in full before copying: `SKILL.md`, five playbooks, a page map, an icon and an `openai.yaml`; no scripts, nothing that runs code). It is global to your Claude, not part of this repo. Restart the session to have it listed.

**What it is.** Prompt files only. It tells an AI assistant which ipoguru.in pages to open and how to lay out the answer. It does no maths and holds no data. Five playbooks:

| Playbook | What it produces |
|---|---|
| Fundamentals | 11-section report: snapshot, analyst view, business, industry, 3-year trend table, valuation, issue structure, demand, strengths and risks, analyst view by horizon, "before you decide" |
| Deep dive | Same ground with a source on every claim (page of the site, or RHP page number), accounting watch-list, sellers' cost, peers from the RHP, litigation and related parties |
| Red flags | 16 fixed checks with written thresholds and weights, then a flag level from a stated rule |
| Demand screener | Ranks open IPOs by a Demand Score: GMP %, subscription and analyst sentiment, averaged, with separate bands for SME |
| Ask / compare | Short answers, or up to 5 IPOs side by side |

**What it does well (worth copying).**

1. **Flag level from a rule, not from judgement.** Any Critical flag, or five or more Normal flags = High; 2 to 4 = Medium; 0 or 1 = Low. The rule is printed beside the result. Six or more checks "not checked" = "incomplete". This is the shape of what you want for the final verdict.
2. **"Not checked" is never "clear".** A check with no data is shown as not checked. Same as our rule "never show a guess".
3. **Weights.** Regulatory action, promoter/criminal cases and audit qualification are Critical and override the count.
4. **Every number has a source and an as-of time**, and RHP figures carry page numbers.
5. **A separate "what this check does not cover" line.**

**What it does not do, and what we should not copy.**

- It never gives its own verdict. Its house rules forbid "buy / avoid" and send the reader to the opinions of analysts tracked by IPO Guru. You asked for the opposite: our own advice from all fields. That stays our layer, kept apart from the facts (plan section 24).
- It forbids any source except ipoguru.in and the RHP. We want many sources.
- It depends on a site we cannot read by script. **I could not run it end to end.** The listing page loaded once; the IPO detail and review pages (`/ipo/milestone-gears-ipo`, `/ipo-review/...`) answered **403 "Automated access to this site is not permitted"**, pointing to a paid API. Our own rule is not to work around blocking, so I stopped there. What I know of its analysis comes from reading its playbooks, not from a live run.
- Its API: free plan is 10 requests a day (calendar, details, current GMP); subscription, anchors and GMP history start at ₹299 a month; the full archive is ₹499 a month. Source: the [ipo-gmp-api README](https://github.com/ipoguru/ipo-gmp-api).
- Licence: MIT for the skill text, but the data belongs to IPO Guru and the README asks any build on it to keep a visible link to ipoguru.in. We have not used their data and should not copy their analyst opinions into our pages without their agreement.

**Its 16 red-flag checks against our app.**

| # | Their check (threshold) | Our status today |
|---|---|---|
| 1 | High valuation (P/E 25% above peer median, or above 50x with no peers) | Built (two P/E bases, peer range, live peer P/E) |
| 2 | Falling revenue growth | Built (Performance flags) |
| 3 | EBITDA margin down 2+ points | Built (ours uses 3 points; align or justify) |
| 4 | Weak profitability (loss, PAT margin under 3%, RoNW under 10%) | Partly (margins and ROE shown; no flag at these cut-offs) |
| 5 | High debt (borrowing over 1.5x net worth) | Partly (debt/equity shown; flag cut-off is different) |
| 6 | Weak demand at close (QIB under 5x or retail under 2x) | Partly (subscription and history shown; no rule flag) |
| 7 | Aggressive pricing (OFS over 70%, pre-IPO buys under 50% of price) | Partly (OFS and WACA shown; no flag) |
| 8 | Promoter or legal issues | Partly (counts only; no rupees by party) |
| 9 | Related-party transactions over 10% | **Missing** |
| 10 | Customer concentration (25% / 60%) | Partly (read where printed) |
| 11 | Supplier concentration | **Missing** |
| 12 | Weak industry outlook | **Missing** (industry text not read) |
| 13 | Regulatory issues | Partly (SEBI and wilful-defaulter text checks) |
| 14 | Unusual GMP movement | **Missing** (GMP is Phase 12) |
| 15 | Other (cash flow negative 2 of 3 years, audit qualification, contingent over 25% of net worth) | Built |
| 16 | Weak analyst consensus | **Missing** (no outside opinions at all) |

So the skill's list is mostly a subset of what we already plan. The real use is its **flag-level rule and the Critical weights**.

---

## 2. What is missing, against what you asked for

Five areas you named, plus the verdict. Status is from `plan.md` section 28 and the code on 10 Dec 2026 (tabs today: Overview, Financials, Peers, Risks, Demand & market, Your chances, Health check, Anchors, Documents).

| Area | Built | Missing |
|---|---|---|
| **Financials** | 3 years plus stub: revenue, EBITDA, profit, margins, ratios, cash flow vs profit, 8 flags, lender KPIs as printed | Segment, product, geography and customer mix; company's own KPI table; management's reasons for each year's change; returns breakdown; per-share series; gross profit; full statements as tables; lender set (net interest income, credit cost, ROA); Lalbaba profit line; Integris 3M margin check |
| **Technicals** | Bidding trend, demand vs 314 past issues, Nifty trend, last 10 listings | Everything about price: after listing, issue price vs price now, 20/50/200-day averages, RSI, volume, support and resistance, 52-week range; sector index; lock-in expiry dates as supply; before listing, the day-by-day subscription chart and GMP |
| **Risks** | Risk-factor table (16 of 17 exact), contingent liabilities, pledge, SEBI and defaulter text checks, litigation counts | Litigation by party with rupees; related-party transactions; governance and auditor block; approvals and licences; supplier concentration; our own top-risk ranking; severity summary |
| **Peers** | Peer table for 13 of 17, live delayed prices, trend and volume, industry tag, same-industry demand | Our own picks where the company names fewer than 3 (4 issues have none); peers' own profit, growth and debt; dividend yield |
| **News** | Nothing | The whole area: company, promoters, auditor, lead managers, sector, regulator orders |
| **Business and people** (not asked, but "all data in one place" needs them) | Industry tag | Business tab, industry report and who paid for it, market share; directors and management with other directorships and pay; shareholding before and after; ESOP for 3 issues; objects of issue as full schedule; lock-in calendar |
| **After listing** | History page | Per-IPO tab: listing price, return vs Nifty at day 1, week 1, month 1; use-of-proceeds tracking |
| **Verdict** | A rule signal (Skip, Wait, Meets rules) | Per-section verdicts; a combined verdict with reasons and "what would change it"; confidence from coverage |
| **Cross-IPO** | Plan-my-money, history | Analysis board home, compare 2 to 4, screener, market analytics |
| **Reach** | Mainboard | SME board |

The detail behind most rows is already written in `plan.md` sections 19 to 27. The gaps that are **new in this review** are: Technicals as a real tab, News, supplier concentration and industry outlook flags, outside analyst views, and the single flag format that makes the verdict possible (section 4 below).

---

## 3. Extra data sources and skills found

Found by web search on 10 Dec 2026. **None of these has been installed, tested or checked for terms.** Treat each as a lead, and read its licence and the site's terms first.

**Data**

| Need | Source | Notes |
|---|---|---|
| Filings, DRHP/RHP list | [SEBI public issues](https://www.sebi.gov.in/filings/public-issues.html) | Official, HTML pages, no API. Good for "filed / approved / RHP date" and for finding RHPs earlier than the calendar does |
| Company announcements, board meetings, corporate actions | NSE [RSS feeds](https://www.nseindia.com/rss-feed) | Free and official. Check the page terms; the main NSE site returns 403 to scripts and we do not work around that, so this needs a test first |
| IPO documents list | [Chittorgarh prospectus list](https://www.chittorgarh.com/report/ipo_prospectus_document_drhp_rhp_pdf/20/sme/) | Personal cross-check only (its disclaimer bars public use, `plan.md` Phase 0) |
| Structured IPO data | IPO Guru API (above); Apify "Indian IPO Tracker" and "India SEBI Filings Tracker" actors | Paid per use. Only if free sources fail |
| News headlines | Free IPO and business RSS lists (for example the [FeedSpot IPO list](https://rss.feedspot.com/ipo_rss_feeds/)) | Headlines and links only, with source and date |
| Peer financials | Screener.in via [screener-mcp](https://github.com/LogeshR15/screener-mcp) | Fills the "peers' own results" gap, but Screener.in's terms on automated use must be read first |

**Skills and servers to look at (not installed)**

| Repo | What it offers | Our use |
|---|---|---|
| [ajeeshworkspace/indian-trading-skills](https://github.com/ajeeshworkspace/indian-trading-skills) | 10 skills: stock analysis, news tracker, institutional flows, breadth, VCP screener | Ideas for the technicals and news tabs |
| [vishalmdi/india-equity-report-skill](https://github.com/vishalmdi/india-equity-report-skill) | Buy/Sell/Hold equity report for NSE/BSE stocks | A report layout to borrow for the after-listing view; its recommendation wording stays personal-mode only |
| [Shubhamkumartrichy/claude-trading-skills-india](https://github.com/Shubhamkumartrichy/claude-trading-skills-india) | 35 skills; our installed `ipo-analysis` came from here | Already used; its technical and valuation skills are the next to read |
| IPO Grid MCP (connected in this session) | US SEC filings (keyed by CIK) | Not useful for India |

No open-source project turned up that combines technicals, news, shareholding and a screener for Indian IPOs, so we build the combination ourselves.

---

## 4. The proposal: one flag format, section report cards, then the verdict

### 4.1 One flag format for every section

Every reader already produces facts with pages. Add one common output so any section can be rolled up:

```
section        Financials | Valuation | Peers | Risks | Governance | Demand | Technicals | News
items[]        { name, value, rule, status, page_or_source }
status         Good | Watch | Concern | Critical | Not readable
section_status worst-of with the counts (not an average)
coverage       items readable / items expected
```

Rules, taken from the skill and from our own ground rules:

- **Not readable is its own status.** It never counts as Good and never as a flag. It lowers *confidence*.
- **Critical overrides the count** (regulatory or criminal action on a promoter or director, audit qualification, related-party loans to promoter-linked entities, wilful-defaulter status).
- **Every threshold is ours, labelled as a rule of thumb, editable in Settings**, and printed beside the result.
- A threshold is written down once, in one file, so the page, the verdict and the tests read the same numbers.

### 4.2 Section report cards (the "what is right, what is wrong" view)

At the top of the Overview, three short lists built from the flags, each item linking to its evidence:

- **What looks right** (Good items, up to 5, strongest first)
- **What needs a look** (Watch)
- **What looks wrong** (Concern and Critical)

Plus a row of eight chips, one per section, each showing its status and coverage, for example "Risks: 2 Concern, 6 Watch, 31 Good, 2 not readable".

### 4.3 The final verdict

Built on the plan's section 24 (two views kept apart), now fed by the section cards:

| View | Answers | Fed by |
|---|---|---|
| **Long-term view** | Does the business and price hold up on the documents? | Financials, Valuation, Peers, Risks, Governance, News |
| **Listing view** | Is a gain around listing likely, from demand and market? | Demand, Anchors, Technicals (market), same-industry history, GMP only if switched on |
| **Headline** | One line from a fixed table: Apply (long term), Apply (listing only), Avoid, Wait, Cannot judge | Both views |

Rules:

1. Any Critical in a long-term section caps the long-term view at **Avoid**.
2. Otherwise the view follows the section statuses by a fixed table (for example: 0 Concern and at most 3 Watch = Apply; 1 Concern or 4+ Watch = Wait; 2+ Concern = Avoid). The table lives in Settings and is back-tested.
3. **Confidence** (High / Medium / Low) comes from coverage. Under 70% readable = "Cannot judge" for that view.
4. Every verdict lists the flags that drove it and **what would change it** ("if cash from operations turns positive, Financials moves to Watch").
5. Worse inputs never improve the verdict (test).
6. A change is logged with time and rules fired.
7. Label: "Rule-based verdict from the app's rules, not investment advice."

**Legal line (unchanged from plan 24.6).** In India, telling the public to apply or avoid generally needs SEBI registration as a research analyst or adviser. So the Verdict stays in **personal mode**; public mode shows the section cards and facts only until the legal opinion is in. The "what is right / wrong" lists are factual flags and can stay on in public mode, as long as they never say apply or avoid.

---

## 5. Plan

Order follows what you asked for (one place, all data, then verdict), and what the verdict needs first. Estimates are for one person, as in `plan.md`.

| Step | Work | Weeks | Done when |
|---|---|---|---|
| **A. Flag format and thresholds file** | Section 4.1: one schema, one thresholds file, convert the existing checklist, performance flags and risk checks to it. Align cut-offs with the skill where we differ and record why | 1 | All current checks emit the common format; tests prove colours did not change without a reason |
| **B. Finish Risks (8a)** | Litigation by party with rupees, related-party transactions, governance and auditor, approvals, supplier concentration, severity summary | 2 | For all 17 prospectuses the totals match the printed tables; each Concern links to its page |
| **C. Finish Financials (7c)** | Mix, KPIs, management's reasons, returns breakdown, per-share, lender set, open items | 2 | Scorecard matches printed statements for every year (hand check) |
| **D. News tab** | NSE announcements RSS (after a terms and access test), SEBI orders, free business RSS; headlines with date, source and link; keyword flags only for clear terms (fraud, probe, SEBI order, default, raid, resignation); **no sentiment score** | 1.5 | Each IPO shows 12 months of dated links; flags show the matched phrase |
| **E. Technicals tab** | Day-by-day subscription chart; after listing: price vs issue price, moving averages, RSI, volume, 52-week range, from the delayed Yahoo feed we already use (labelled delayed, unofficial); lock-in expiry dates as dated supply; sector index | 2 | Listed issues show a chart with indicators and lock-in dates; unreadable = blank with reason |
| **F. Business, people, shareholding** | As Phase 8 in `plan.md`: business and industry, directors and pay, shareholding before and after, objects schedule | 2.5 | Same zero-empty-field test as plan 19.2 |
| **G. Section cards and Overview** | Section 4.2: chips and the right/needs a look/wrong lists | 1 | Every IPO shows eight chips with coverage |
| **H. Verdict engine (Phase 11)** | Section 4.3, back-test on the 279 past issues for the listing view, verdict log, mode switches | 2.5 | Golden cases, monotonic and gating tests pass; table published with sample sizes |
| **I. Analysis board, compare, screener (9a)** | As `plan.md` 25.4, now ranking by section status | 2 | Rank and filter open IPOs without opening bidding data |
| **J. GMP and SME** | As `plan.md` 24.1 and Phase 13 | later | As planned |

Parallel work that does not touch the same files: **D (News)** and **E (Technicals)** are new tabs and can run beside B and C. A must come first; G and H must come last.

**Quick wins (under a week each):**

1. Turn the skill's checks 4, 5, 6, 7 into flags on data we already have (profitability, debt, demand at close, OFS and WACA).
2. Show the "of every ₹100" bar (promised in plan 2.2, never drawn).
3. Add the subscription over-time chart (the data is stored).
4. Add the "what this tells you / does not" panel under subscription.

---

## 6. Risks and open decisions

| Item | Note |
|---|---|
| **Verdict legality** | Decision already recorded: personal mode now, legal opinion before any public use |
| **Our thresholds are not standards** | The research found none with published numbers; every cut-off is a labelled rule of thumb, tuned on the 17 prospectuses and the 279-issue back-test |
| **Outside analyst opinions** | The skill's strength (analyst consensus) needs IPO Guru's data and agreement; not planned unless you want to pay for the API or ask them |
| **News needs judgement** | Sentiment from headlines would be a guess. We show headlines and clear-term flags only |
| **Technicals on a new issue are thin** | Under about 20 trading days there is little to show; the tab says so |
| **Source terms unverified** | NSE RSS, SEBI pages, Screener.in, and every skill repo above need a terms and access check before use |
| **Scope** | About 10 to 20 weeks of work in total; the order above keeps something shippable at each step |

**Decisions needed from you:**

1. Keep the Verdict in personal mode until the legal gate (recommended), or plan the legal opinion now?
2. Do you want to pay for IPO Guru's API (₹299 to ₹499 a month) for analyst consensus and GMP history, or stay on free sources?
3. Start with A, B and D together (flag format, risks, news), or put Technicals first?

---

## 7. Progress on 10 Dec 2026 (built, tested, not committed)

Order followed: finish what was part-built, then add the new pieces. 237 backend tests pass (at the last run); the frontend builds; the new Overview, Technicals and News tabs were opened in a browser with no console errors.

| Step | State |
|---|---|
| **A. Flag format and thresholds** | Done. `backend/engines/flags.py` holds the one format and every cut-off (overridable under `thresholds` in `data/settings.json`). The EBITDA-margin cut-off now follows the skill (2 points, was 3). No settings screen for thresholds yet |
| **Quick wins** | Skill checks 4, 5, 6, 7 are flags (net profit margin, borrowings to net worth, demand at close, offer-for-sale share and insider cost). "Of every ₹100" bar drawn on the valuation card. "What this tells you / does not" panel under subscription. The over-time subscription chart was already built |
| **G. Section cards** | Done: `/api/ipos/{symbol}/report`, eight chips with coverage, right / needs a look / wrong lists, on the Overview |
| **H. Verdict engine** | Built in personal mode (`engines/report.py`): Critical cap, fixed table, coverage gate, drivers, what would change it, change log (`verdict_log`, `/verdict-log`). Hidden when `IPO_PUBLIC_MODE=1`. **Not done:** the back-test of the listing view on the 279 past issues. The old rule signal in the side panel can still disagree with the verdict; it is now labelled as the user's own rules and explains the difference |
| **D. News** | Built with a Google News RSS feed (headlines, source, date, link; clear-term flags only, no sentiment). **Terms of that feed are unchecked.** NSE and SEBI feeds not tried |
| **E. Technicals** | Price after listing from the delayed Yahoo feed (averages, RSI, 52-week range, volume, return table), lock-in dates (usual SEBI minimums, labelled as such). Sector index not done |
| **B. Risks** | Partly done. Litigation by party with rupees (16 of 17), related-party loans and the printed 10% statement, supplier concentration (8 of 17), approvals, board independence (13 of 17). **Missing:** industry outlook (shown as "not readable") and a severity summary beyond the chip counts |
| **C. Financials** | Partly done. Management's reasons for year-on-year changes (14 of 17) and the company's KPI table (1 of 17). **Missing:** returns breakdown, segment and geography mix, per-share series, more lender measures |
| **F. Business and people** | Partly done. Directors with role and age (1 of 17). **Missing:** business description (tried, dropped as wrong on most issues), directors' pay and other directorships, objects schedule, shareholding table |
| **I. Analysis board, compare, screener** | Not started |
| **J. GMP and SME** | Not started; needs the decision on IPO Guru's API or free sources |

**Step B update (Risks readers).** Built in `backend/analysis/risk_extra.py`, wired into the worker, the Risks tab and the Risks card. Litigation by party with rupees (16 of 17 read), related-party loans and the printed 10% statement (a share-of-revenue figure was dropped as unreliable), supplier concentration (8 of 17, prose only), approvals (statements only; mostly "no clear statement"). Fixed an existing bug where `N/A` cells made litigation tables unreadable (Atomberg now reads), plus the "Other matters" column and footnote numbers (Lalbaba). Hand check in `phase3/handcheck.md`. Not done from step B: governance and auditor block (directors' other directorships and pay), and a severity summary beyond the chip counts. Old runs were back-filled; `CODE_VERSION` was not bumped, so nothing is re-analysed unless you want it.

**Step C update (Financials gaps).** Added the company's own KPI table (reads on 1 of 17; the rest are laid out too differently, so they show "not readable" with the page) and management's stated reasons for each year-on-year change (14 of 17, quoted, never reworded). Both appear at the foot of the Financials tab. Not built: the returns breakdown, and anything on segment or geography revenue. Hand check in `phase3/handcheck.md`.

**Signal vs verdict.** The old signal box in the side panel is now labelled as "your own rules" and, when it points a different way from the report-card verdict, says so and why (Milegears: rules say long term, verdict says Avoid). The two are not merged: the signal still follows the thresholds in Settings, the verdict follows `engines/flags.py`. Merging them, or back-testing the verdict on past issues, is still open.

**Governance block.** Added independent directors on the board (13 of 17 read, 4 left unread rather than guessed) as a Governance flag and on the Risks tab. Auditor name, tenure and directors' pay were not built: their layouts differ too much to read without guessing. Auditor qualifications and changes were already covered by the existing check.

**Step F (business and people).** Built: directors with role and age (1 of 17 readable, partial lists withheld). Tried and dropped: a business-description reader (wrong on most issues). Not built: directors' other directorships and pay, shareholding before and after as a table (the promoter share before and after the issue is already read), objects of the issue as a full schedule (the split by purpose is already read). Business and industry report text needs a different approach than rules over page text.

**Verdict back-test (10 Dec 2026): listing view done; long-term view cannot be tested.** `backend/engines/verdict_backtest.py` replays the real listing-view rules (`report.demand`, `report.technicals`, `report._listing_view`, the cut-offs in `flags.py`, nothing tuned) on each past issue using only what was known at its close: final QIB and retail demand, retail rank against *earlier* issues only, Nifty trend before the close and the opening return of the ten listings before it. Endpoint `GET /api/history/verdict-backtest`; 8 tests; 245 backend tests pass. Not shown on the History page yet.

| Label | Issues | With a listing result | Opened above issue price | Median opening return | Median vs Nifty, month 1 |
|---|---|---|---|---|---|
| Supportive | 195 | 178 | 85% | +17.7% | +23.4 pts |
| Mixed | 6 | 6 | (too few to rely on) | | |
| Weak | 95 | 80 | 42% | 0.0% | -1.5 pts |
| Cannot judge | 10 | 10 | (too few) | | |
| All issues (base rate) | 306 | 274 | 71% | +10.1% | +12.2 pts |

Reading: the labels sort issues the right way round (Supportive well above the base rate, Weak below it). Cautions: the sample is mostly 2024 to 2026, a strong period for listings; "Supportive" covers 64% of issues, so it is a loose bar, not a rare signal; Mixed has 6 issues, so nothing is said about it; the replay uses only the demand and market checks (the live view has the same ones before listing); opening price is Yahoo's, not the exchange's. Issues before Dec 2023 have no Nifty reading and were judged on demand alone. Still open: the long-term view (needs checklists on about 40 older prospectuses, plan 24.4) and merging the old signal with the verdict.

**Verdict items closed (10 Dec 2026, later).**

1. **History page:** the listing back-test now shows on `#/history` (table by label with the base rate, a plain reading, the cautions). Hidden in public mode.
2. **Signal and verdict merged into one answer.** The Overview verdict box now carries a "Your own thresholds (Settings)" line: it says "agree", or "differ" with the reason, naming the three top flags that drove the verdict (`engines/report.compare_signal`, returned as `verdict.own_rules`). The separate signal box in the side panel is hidden whenever the verdict is shown; it still appears in public mode, where the verdict is off. The verdict stays the answer; the user's own thresholds are the check beside it. Example: Milegears, your thresholds say "Meets your long-term rules", the verdict says Avoid because of debt payback (3.82x), borrowings to net worth (2.76x) and top-10 customers at 91.5%.
3. **Long-term back-test: harness built, result not possible yet.** `GET /api/history/verdict-backtest-longterm` labels every listed issue that has a stored prospectus analysis (from Financials, Valuation, Risks and Governance only, so Peers' live prices and today's news cannot leak the result) and compares with month-1 and month-3 returns. Today 4 analysed issues have listed, none has a month-1 result, so the page says so and shows no figures. Groups under 5 issues show counts only. **Needs about 40 older prospectuses analysed**, each with the hand check the project requires; SEBI's robots.txt allows fetching its public-issues pages, but terms of use and the exact file source have not been checked, so none were downloaded.

247 backend tests pass; frontend builds; History and Milegears pages opened in the preview with no console errors. Nothing committed.

**Risks items worked (10 Dec 2026).**
- Severity summary: new `risk_summary` in `engines/report.py`, in the report API and shown at the top of the Risks tab. It groups the flags into six blocks, shows each block's worst status and counts, and lists the three most serious items with their page. It uses the existing flag thresholds and adds no new reading.
- Supplier concentration: 8 of 17 before, 11 now (table rows read; share-of-total-expenses layouts kept unread with the reason).
- Approvals: the three standard headings are read; where a list follows ("except as disclosed below") the page says a list exists. The statement is still unread on most issues because the lists differ.
- Auditor: the name is read for 17 of 17. Tenure is not printed on that page, so it is not shown.
- Related-party sales and purchases as a share of revenue: still hidden; no strict layout passed.
- CODE_VERSION is 8-3; the stored readings were backfilled. Details and hand checks in `phase3/handcheck.md`, Phase 8e. Full suite: 258 passed.

**Financials items worked (10 Dec 2026).**
- Lalbaba's profit line is read (a blank line dropped wrapped labels); Encube's profit is now the total, not the owners' share; Integris' 63% quarter was a one-off gain inside profit before tax, and EBITDA now starts from profit before one-offs (14.4%).
- Returns breakdown: margin x asset turnover x leverage = return on equity, per full year, on the Financials tab.
- Per-share series: EPS (17 of 17) and net asset value per share (2 of 17) as printed.
- Gross profit as the company prints it (2 of 17); revenue split by product, segment or geography where the rows add up and the total is the statements' revenue (9 of 17).
- Company KPI table 3 of 17 (was 1). Lender set: net interest income and return on equity for all 3 lenders; credit cost and return on assets are printed only for industry peers, so they stay absent.
- CODE_VERSION 8-5, all issues re-analysed. Hand checks in `phase3/handcheck.md`, Phase 7e.
