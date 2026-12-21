# IPO-AI — Plan

A personal system that tracks every open and upcoming Indian IPO, runs the five attached analysis skills on its RHP, scores it against the IPO Tracker checklist, estimates the chance of getting an allotment in each category (Retail, sHNI, bHNI, Shareholder, Employee, several family PANs), and shows all of it on one dashboard that refreshes by itself. Every number shows where it came from.

Written 8 Dec 2026. Revised 8 Dec 2026 with your answers (section 0). **Revised 9 Dec 2026: gap review against the `ipo-analysis` skill and the Markov study PDF, new "every detail" scope. See sections 18 to 23 at the end; they add phases 7 to 12 and do not change the phases already built.**

## 0. Decisions so far

| Question | Decision |
|---|---|
| Hosting | Your laptop for now. The design keeps a free hosted option ready for later (section 15) |
| Boards | Mainboard first. SME is Phase 6 |
| Prices | No broker API. Use free public quotes |
| Alerts | Telegram bot (free, no message limits that matter here). Email via Gmail as an optional backup, also free |
| Paid tools | Nothing paid except hosting later. No paid LLM required (section 8) |
| AI | **Ollama on your laptop (CPU only)** is the planned AI. It reads text only, in the background, once per IPO (section 8.0). The app also works with AI off |
| Planner | New "Plan my money" feature: you enter how much to invest and how many demat accounts you have; it suggests what to do from the analysis (section 17) |
| Users | Other people will use it too, and they will not have Claude or any AI subscription. All analysis runs once per IPO on our side; users only open the dashboard |
| Audience | Complete beginners. Every screen gets a plain-language layer (section 16) |
| "IPO Series" | Treated as the RHP (the company's offer document). See section 14 |
| Scope (9 Dec) | **Every detail of an IPO, no compromise.** Each IPO page must show every field in the section 19 inventory, with a source, or say "Not disclosed in the RHP". Never blank, never guessed. Full spec in sections 19 and 20 |
| Study layer (9 Dec) | The Markov PDF becomes the model for the **10-point study scorecard and a Learn section** (section 21). English only; Hindi was considered and dropped on 9 Dec. Facts and structure only; wording is our own |

Inputs used:

| Input | What it gives us |
|---|---|
| `IPO Tracker Updated (1).xlsx` (sheet *Mainboard*) | 45 checklist metrics in 10 groups, each with a description and a source ("IPO Series" = the RHP, Investorgain, Groww/Kite) |
| `IPO-Business-Quality-Skill.zip` | Growth, margins, ROE/ROCE, working-capital days, concentration, industry report (12 checks + 15 further) |
| `IPO-Forensic-Accountant-Skill.zip` | CFO/PAT, accruals, Beneish M-score, other income, auditor, CARO, restatement (29 checks + 11 further) |
| `IPO-Risk-Litigation-Check-Skill.zip` | Risk factors, litigation vs net worth, contingent liabilities, approvals, news search (13 checks + 8 further) |
| `IPO-Valuation-Check-Skill.zip` | Market cap, P/E, EV/EBITDA, P/B, peer set, pre-IPO rounds vs price (9 checks + 12 further) |
| `IPO Promoter Offer Check Skill.zip` | OFS share, WACA, objects of issue, RPTs, pledges, lock-ins, promoter holding (15 checks + 20 further) |

---

## 1. Ground rules (the system must keep these)

1. **Evidence on every number.** Each figure carries its source: an RHP page (`p. 333` plus the exact quote) or a URL plus the time it was fetched. No source, no display.
2. **Code does the maths.** The table parser (or the optional AI) copies figures with quotes. `verify.py` checks every quote is on the cited page. `calc.py` computes every ratio. Nothing else does arithmetic.
3. **Grey market premium (GMP): shown as unofficial sentiment, gated, never the basis of a verdict by default.** *Decision 9 Dec 2026 (replaces the earlier "no GMP" rule).* SEBI advised intermediaries on 23 Nov 2026 to stop publishing GMP (per the Markov PDF, to be re-checked on sebi.gov.in). So GMP is built as a separate, clearly labelled panel with its own sources, a warning on every display, an off-by-default switch for using it in the verdict, and a public-mode gate (section 24). Kostak and subject-to-sauda rates stay excluded.
4. **The skills give analysis, not advice; the app's Verdict is a separate, rule-based layer.** The skills never say subscribe or avoid. The Verdict ("Apply long term / Apply for listing only / Avoid / Wait", with a listing view and a long-term view kept apart) comes from the rule engine in section 24, using thresholds you set. *Decision 9 Dec 2026.* Every verdict lists the rules that fired and what would change it, and is labelled *"Rule-based verdict from the app's rules, not investment advice."*
   **Once other people use the app, this matters legally.** In India, giving buy/sell or subscribe/avoid recommendations to the public is regulated: it generally needs SEBI registration as a Research Analyst or Investment Adviser, and the GMP advisory above applies to publishing GMP. So Verdict and GMP are built behind mode switches: **personal mode** (your laptop) has both on; **public mode** has both off until the legal gate in section 24.6 is cleared. Public mode otherwise shows facts, flags, odds and each user's *own* rule settings.
5. **Flags use one rulebook.** Red, Amber and Green follow the shared Flag rulebook in the skills, so the same RHP always gets the same colour. "Not in this document" and "Not applicable" are separate labels and never count as flags.
6. **The tracker says to apply on the last day.** The default recommendation is computed on the evening of day 2 and refreshed through the last bidding day, when subscription data is most complete.

---

## 2. What the dashboard shows

### 2.1 Home: IPO calendar

One row per IPO, with tabs for **Open now · Upcoming · Closed (awaiting allotment) · Listed (last 90 days)**, and a toggle for **Mainboard / SME**.

Columns: name, sector, open–close dates, allotment date, listing date, price band, lot size, minimum amount, issue size (fresh / OFS), live subscription (QIB / NII / sNII / bNII / Retail / Shareholder / Employee / Total), flag count (R/A/G), checklist score, **rule signal**, **best category and its allotment odds**, last-updated time.

### 2.2 IPO detail page (one per IPO)

| Tab | Contents |
|---|---|
| **Summary** | "In five lines" from each skill, the rule signal and the reasons for it, the best category, and "of every ₹100 raised, ₹X goes to the company and ₹Y to selling shareholders" |
| **Checklist** | All 45 tracker metrics (section 4), each with value, flag, threshold, source and page |
| **Business quality** | Skill output: flag table, story vs filing, questions, what could not be checked |
| **Forensic** | Same format, plus Beneish M-score and the cash-flow checks |
| **Risk & litigation** | Top-10 risk table (rank, risk, ₹ size, specific vs generic, page) and litigation by party and type |
| **Valuation** | Multiples at floor and cap vs the RHP peer median and our own peer median, plus "why it could be rich" and "why it could be cheap" |
| **Promoter & offer** | OFS split, WACA per seller, pre-IPO rounds, objects, RPTs, pledge, lock-in calendar |
| **Subscription (live)** | Category-wise subscription over time (chart, refreshed during bidding), application counts, anchor book and anchor names |
| **Allotment odds** | Category table (section 6), a calculator (your PAN count, category, amount), and the evidence behind every input |
| **Market** | Nifty on open/close days and after listing, sector index, recent IPO listings in the same sector |
| **News** | Last 12 months of news on the company and promoters, from the risk skill's check 13, each with a link |
| **Evidence** | Every fact with page, quote and `verify.py` result; every web figure with URL and fetch time; the raw `calc.py` output |
| **Post-listing** (after listing) | Listing price, day-1 / week-1 / 1-month return vs Nifty, and whether the signal turned out right |

### 2.3 Other pages

- **Plan my money** (new): enter your budget and demat accounts, get a concrete application plan across all open IPOs (section 17).
- **My applications**: which IPO, which PAN (stored as a nickname only), category, lots, UPI mandate status, allotment result, listing P&L.
- **Backtest**: how the rule signal and the odds model did on past IPOs.
- **Settings**: rule thresholds, your PAN nicknames and their eligibility (shareholder of which listed parent, employee of whom), refresh times.

---

## 3. Architecture

```
 ┌──────────────── Collectors (scheduled) ───────────────┐
 │ calendar · RHP/DRHP · live subscription · anchors      │
 │ basis of allotment · listing prices · Nifty · news     │
 └──────────────┬─────────────────────────────────────────┘
                │ raw snapshots (HTML/JSON/PDF, timestamped)
                ▼
 ┌──────────────── Store ────────────────┐      ┌──────── Analysis workers ────────┐
 │ SQLite (Postgres later)               │◄────►│ find_pages.py → parser (+AI opt.) │
 │ ipos, snapshots, facts, flags,        │      │ → facts.json → verify.py         │
 │ subscription_ts, allotment, evidence  │      │ → calc.py → skill report (JSON)  │
 └──────────────┬────────────────────────┘      │ 5 skills in parallel per RHP     │
                │                               │ independent checker (Step 8)     │
                ▼                               └──────────────────────────────────┘
 ┌──────────────── Engines (pure code) ───────────────────┐
 │ checklist scorer · allotment-odds model · rule signal  │
 └──────────────┬─────────────────────────────────────────┘
                ▼
 ┌──────────────── API (FastAPI) → Dashboard (React) ─────┐
 │ alerts: Telegram / email / desktop push                 │
 └─────────────────────────────────────────────────────────┘
```

### Stack (recommended)

| Layer | Choice | Why |
|---|---|---|
| Language | Python 3.12 | The skill scripts are Python (`pypdf`, `pdfplumber`) |
| API | FastAPI | Small, typed, async for collectors |
| Store | SQLite + SQLModel; Postgres when hosted | Zero setup on your laptop |
| Scheduler | APScheduler inside the service while it runs; Windows Task Scheduler starts it at login and wakes it in market hours | Free, already on your laptop |
| HTTP | `httpx` with a cookie session; Playwright only for pages that need a browser (NSE sets cookies first) | NSE and some registrars block bare requests |
| Extraction (no AI) | `pdfplumber` / `camelot` table parsing + keyword rules, built on the skills' `find_pages.py` | Free; handles the numeric tables (section 8) |
| AI reading (optional) | Pluggable provider: **none**, a **free-tier API** (Google Gemini, Groq), a **local model** (Ollama), or Claude if you ever choose to pay | The app works with "none"; AI only adds the plain-English notes reading |
| Frontend | React + Vite + Tailwind + Recharts | Charts for subscription curves; fast to build |
| Alerts | Telegram bot | Free, phone-friendly |
| Hosting | Laptop now; later a free or cheap always-on server (section 15) | Bidding data changes during market hours |

### Repository layout

```
ipo-ai/
  plan.md
  backend/
    app/            api routes, models, settings
    collectors/     calendar.py, rhp.py, subscription.py, anchors.py, allotment.py, listing.py, nifty.py, news.py
    skills/         the five SKILL.md files + ONE shared scripts/ (find_pages.py, verify.py, calc.py)
    analysis/       runner.py (skill orchestration), checker.py (independent Step 8)
    engines/        checklist.py, odds.py, signal.py
    backtest/
    tests/          fixtures: 3 real RHPs with hand-checked facts
  frontend/
  data/             sqlite db, raw snapshots, RHP PDFs, work/ folders per IPO
```

**Script consolidation.** The five zips ship the same `find_pages.py` and `verify.py`. `calc.py` comes in three variants: the risk skill's copy adds "no colour when net worth is negative", and the forensic copy uses "Amber above 30%, Red above 50%" for interest capitalised. Merge them into one `calc.py` that has both changes, and add tests so the five skills keep giving the same colour.

---

## 4. Checklist: the 45 tracker metrics and who fills each one

Automation level: **A** = collector (no AI), **C** = `calc.py` from facts the table parser extracted and checked (no AI), **L** = needs reading text. With an AI provider switched on, the AI reads it and quotes the page. With AI off, the system finds the right pages by keyword, shows the excerpt with the matching lines highlighted, and applies keyword rules where they are reliable (for example "qualified opinion", "emphasis of matter", "wilful defaulter"); anything it cannot judge shows as "Read this page" instead of a colour.

Roughly 30 of the 45 metrics are **A** or **C**, so they work fully free with no AI.

| Group | Metric (from the tracker) | Filled by | Level | Flag rule (source) |
|---|---|---|---|---|
| Mandatory | Profitability, last 3 years | Business quality, `pat` | C | Loss in latest year → the "only profitable IPOs" rule in your settings decides |
| Mandatory | Revenue growth, 3 years | Business quality #1 | C | 25%+ with volume = strong (skill) |
| Financial | Revenue YR-2, YR-1, YR0 | facts `revenue` | C | Base number |
| Financial | CFO positive and growing | Forensic #1, Risk #6 | C | Negative latest year = Amber |
| Financial | EBITDA margin 3-year trend | Business quality #2 | C | Jump in 12–18 months before filing = Amber |
| Financial | PAT margin trend, divergence from EBITDA | Business quality #2 | C | Wide gap = Amber |
| Financial | Other income % | Forensic #10 | C | >10% of PBT Amber, >25% Red |
| Financial | Debt / equity (ST + LT) | Business quality #7 | C | >2x Amber, >3x Red |
| Financial | Capex need | Business quality #8, objects | C+L | vs peers and own trend |
| Financial | ROE | Business quality #3 | C | 15–25% strong, <10% weak, >40% check leverage |
| Financial | ROCE | Business quality #4 | C | 20%+ strong, <12% weak; falling while revenue rises = Red |
| Proceeds | OFS % | Promoter #1 | C | Information; Amber only if 100% OFS and the company needs capital |
| Proceeds | Use of proceeds: specific or generic | Promoter #6, #7, D1–D4 | C+L | GCP near 25% cap = Amber; repaying related-party loans = Red |
| Proceeds | Allocation RII vs QIB | Promoter D12, collector | A | Information (fixed by SEBI category rules) |
| Sentiment | Subscription RII/NII/QIB | Subscription collector | A | Tracker: RII >2x and QIB >1x = strong demand |
| Sentiment | Anchor investor quality | Anchor collector + a maintained list of top MFs, FIIs and insurers | A+L | Count of top-20 MFs, large FIIs, insurers; share of anchor book |
| Sentiment | Overall sentiment | Signal engine | C | From subscription, anchors, Nifty trend, recent listings in sector |
| Sentiment | Nifty return, listing day and 1 week | Nifty collector | A | Shown alongside listing return |
| Valuation | P/E vs sector | Valuation #2, #5 | C | vs peer median, not the single flattering peer |
| Valuation | P/B | Valuation #4 | C | Main multiple for lenders |
| Valuation | P/S vs peers (incl. global) | Valuation #3, D7 | C | Show range |
| Valuation | Pre-IPO round vs IPO price | Valuation #7, Promoter #3, D6 | C | Within 12 months and below 70% of issue price = Red |
| Valuation | Promoter acquisition cost | Promoter #2 | C | Multiple of WACA per seller |
| Valuation | WACA cash-only vs incl. bonus | Promoter #4 | C+L | Bonus making cost look near zero = Amber |
| Governance | Post-IPO promoter holding | Promoter #5, D11 | C | <30% Amber (promoter-led companies) |
| Governance | RPT % of revenue | Promoter #9, Forensic #19 | C | >10% Amber, >25% Red |
| Governance | Key-management dependency | Risk #10, Business D7 | L | No succession plan = Amber |
| Industry | Industry CAGR | Business #12 | L | Commissioned report = always Amber, sponsor named |
| Industry | Market share and position | Business D3 | L | Top 3–5 preferred |
| Industry | Competition | Business #12, D2 | L | Moat, licences |
| Industry | Government stance | Business D4, Risk #9 | L | Pending policy hitting >10% revenue = Amber |
| Efficiency | DSO | Business #5, D5 | C | <45 days ideal for consumer/manufacturing only |
| Efficiency | Receivables % of sales | Business D5 | C | <15% ideal (same caveat) |
| Efficiency | Cash conversion cycle | Business #5 | C | Trend |
| Efficiency | DIO | Forensic #7 | C | Sharp rise = Amber |
| Forensic | CFO / PAT | Forensic #1 | C | <0.5x Red, 0.5–0.8x Amber |
| Forensic | Cash / PAT | Forensic D9 | C | Persistent gap vs CFO/PAT = Amber |
| Forensic | Contingent liabilities % net worth | Risk #5 | C | >15% Amber, >50% Red |
| Forensic | Volume vs price growth | Business #1 | L | Price-only growth is weaker |
| Forensic | Auditor changes, 3 years | Forensic #16 | L | No reason = Amber; mid-term resignation = Red |
| Forensic | Deferred tax asset reliance | Forensic D8 | C | Material share of PAT = Amber |
| IPO risks | Customer concentration | Business #9, Risk #7 | L | One customer >20% or top 10 >60% Amber; top 5 >50% Red |
| IPO risks | Competitive moat | Business D2 | L | Easy licence or renewal due = Amber |
| IPO risks | Export vs domestic | Business D1 | C+L | Large unhedged exports = Amber |
| IPO risks | Litigation and regulatory | Risk #4, D6 | C+L | Any regulatory action or fraud case vs promoter/director = Red |
| IPO risks | SEBI compliance history | Risk D3, Promoter D15 | L | Order against promoter/director = Red |

**Checklist score.** Each metric scores Green 2, Amber 1, Red 0, Not applicable/not in document excluded. Score = earned / possible, shown as a percentage and as R/A/G counts. Mandatory checks act as gates: if a gate fails, the signal engine marks the IPO "fails your mandatory checks" whatever the score.

---

## 5. Data sources and refresh schedule

Each collector stores the raw response with a timestamp and a hash, so any number on screen can be traced back to the snapshot it came from. **Phase 0 confirms each source works and is allowed to be fetched** (terms of use, robots.txt, rate limits); where a site forbids automated access, we drop it and use the next source.

| Data | Primary source | Backup | When it refreshes |
|---|---|---|---|
| IPO calendar (dates, band, lot, size, registrar) | NSE and BSE public-issue pages | Investorgain / Chittorgarh listing pages | Every 6 hours; hourly the week of an issue |
| RHP / DRHP PDF | SEBI "Public Issues" filings; NSE/BSE offer documents | Lead manager's site | Check daily; when a new RHP or addendum appears, download and start analysis |
| Price band (if RHP says `[●]`) | Exchange price-band notice / price-band ad | Calendar sources | Hourly until set; then re-run valuation |
| Live subscription by category, incl. sNII/bNII, shareholder, employee | NSE and BSE bid-details pages (category-wise shares bid, and number of applications where shown) | Investorgain subscription table | Every 30 min, 10:00–17:30 on bidding days; final snapshot after 19:00 on the last day |
| Anchor allocation | Exchange anchor-allocation notice (day before open) | Chittorgarh anchor page | Once on anchor day |
| Basis of allotment (applications per category, allotment ratio) | Registrar (KFin Technologies, MUFG Intime, Bigshare, Skyline, Cameo, Maashitla, Purva) and the basis-of-allotment notice filed with exchanges | Chittorgarh | On allotment day; this feeds the odds-model calibration |
| Allotment status for your PANs | Registrar status page | Exchange status page | **Manual by default** (you enter results); auto-check only after Phase 0 confirms it is allowed. PANs stay on your machine |
| Listing price and later prices | NSE/BSE public quote pages | Yahoo Finance (free, unofficial; used only as backup) | Listing day every 15 min; then daily for 90 days |
| Nifty 50 and sector index | NSE indices | Yahoo Finance | Daily, plus intraday on listing days |
| Peer prices for valuation refresh | Screener.in / exchange quotes (full-year EPS basis as the skill requires) | — | Once at analysis time, re-run before close |
| News | Exchange announcements, SEBI orders, business newspapers via web search | — | Daily for open/upcoming IPOs |

**Collected only under section 24.1:** GMP (manual entry first, any scraped source only if its terms allow). **Not collected:** Kostak, subject-to-sauda rates.

**Can we get the latest data every minute?** Technically yes, but it would not make the data any fresher:

- **The sources do not change every minute.** The exchanges publish the subscription figures in batches during the day, not tick by tick, and RHPs, anchors and allotment come once. Polling faster than the source changes only repeats the same number.
- **Fast polling gets you blocked.** NSE in particular cuts off clients that hit it too often. A blocked collector means *no* data on the last day, which is the day that matters.
- **So we poll at the rate the source changes, and show the source's own time.** Each collector saves a snapshot only when the content actually changed (compared by hash), and every panel shows both "source updated at" and "we checked at". In Phase 0 we measure how often each exchange page really changes; if it turns out to update every few minutes in the last hours, we tighten the schedule to match (down to every 2–5 minutes for that one page, that one afternoon).
- **The laptop has to be on.** On the laptop setup, refreshes run while the laptop is awake. Windows Task Scheduler wakes it in market hours if you allow that. True all-day updates with the laptop off need the hosted option in section 15.

**"Update frequently" in practice:**

| Window | Refresh |
|---|---|
| No IPO open | Calendar every 6 hours, news daily |
| Week an IPO opens | Calendar hourly, analysis done before day 1 |
| Bidding days | Subscription every 30 min in market hours, odds and signal recomputed each time |
| Last day 15:00–19:00 | Every 15 min, then the final snapshot; push alert with the final signal and odds before UPI cut-off (5 pm on closing day) |
| Allotment day | Basis of allotment collected, odds model recalibrated |
| Listing day | Prices every 15 min; post-listing review written |

---

## 6. Allotment odds: how each category works and how we compute the chance

The rules below come from SEBI ICDR as it applies to mainboard IPOs. **Phase 0 re-checks every number against the current SEBI regulations and each RHP's "Offer Structure" and "Issue Procedure" chapters, and the engine reads the quota split from the RHP, never from a constant.**

### 6.1 Categories

| Category | Who | Application size | Quota (profitable issuer, Reg 6(1)) | How allotment works when oversubscribed |
|---|---|---|---|---|
| **Retail (RII)** | Individuals | Up to ₹2 lakh | At least 35% of net offer (10% if loss-making issuer under Reg 6(2)) | Lottery. Each winner gets 1 lot. Applying for more lots does not raise odds |
| **sHNI (small NII)** | Individuals, HUFs, companies | Above ₹2 lakh up to ₹10 lakh | 1/3 of the NII portion (NII = 15% of net offer) | Each bidder gets at least the **minimum NII application** (the smallest number of lots above ₹2 lakh); the rest is proportionate. When the proportionate share is below that minimum, it becomes a lottery and each winner gets exactly the minimum NII application. *Confirmed in the Integris RHP, p. 88 and p. 645* |
| **bHNI (big NII)** | Same | Above ₹10 lakh | 2/3 of the NII portion | **Same minimum as sHNI, not the ₹10 lakh size you bid.** A bHNI lottery winner gets the minimum NII application (for example 14 lots, about ₹2 lakh) even though ₹10+ lakh was blocked. *Same RHP pages; matches Chittorgarh's "max allottees" for bNII* |
| **Shareholder** | Holders of the listed parent/promoter company's shares on the RHP date | Up to ₹2 lakh in this quota (larger goes to NII rules per RHP) | Up to 10% of issue, as the RHP states | Lottery like retail. You may also apply in Retail or NII; the two are separate draws |
| **Employee** | Eligible employees | Up to ₹5 lakh (₹2 lakh guaranteed level, often with a discount) | Set in the RHP | Usually undersubscribed: often full allotment |
| **Policyholder / others** | As the RHP defines | — | Set in the RHP | Read from the RHP |
| QIB | Institutions | — | 50% (75% for Reg 6(2)) | Proportionate; not for individuals |

Other rules the engine enforces:

- **One application per PAN per category.** A second application with the same PAN in the same category gets both rejected. Different PANs (each family member with their own demat, bank account and money) are separate entries in the draw.
- **UPI limit ₹5 lakh** per application. bHNI applications go through bank ASBA (net banking), not UPI.
- **Cut-off price** is allowed for Retail, Shareholder and Employee, not for NII.
- **Money is blocked, not debited,** until allotment; listing is T+3 after close.
- SME IPOs follow different rules (higher minimum application, no sNII/bNII split in the same way). **SME odds are a Phase 6 item** and will be built from the current SEBI SME framework, which Phase 0 confirms.

### 6.2 The formulas

Inputs: shares reserved in the category `Q` (from the RHP and final allocation), lot size `L`, the number of valid applications `N` in the category, and the **minimum allotment in lots `m`**: 1 for Retail and Shareholder; for **both** sHNI and bHNI, the smallest number of lots whose value is above ₹2 lakh (the "minimum NII application"). A bHNI applicant who bids ₹10 lakh still receives `m` lots if they win.

```
winners available   W = floor(Q / (m × L))
chance per PAN      p = min(1, W / N)
with k PANs         P(at least one) = 1 − (1 − p)^k
expected lots       E = k × p × m      (when p < 1)
Shareholder + Retail on the same PAN:  P = 1 − (1 − p_retail)(1 − p_shareholder)
```

If `p = 1` (undersubscribed), everyone gets the minimum and the rest is shared out pro rata; the engine computes that case too.

**Mild oversubscription in NII.** If the category is subscribed `x` times and a bidder applied for `a` lots, the proportionate share is `a / x` lots. If `a / x ≥ m`, everyone gets that proportionate share and the chance is 100%. If `a / x < m`, the draw is a lottery as above. The engine checks both cases per category.

### 6.3 Getting `N` (number of applications) while bidding is live

- **Best:** exchange bid data that shows the number of applications per category. Use it directly.
- **If only shares bid are shown:** `N ≈ shares bid in category / (average lots per application × L)`. Average lots per application is learned from past basis-of-allotment documents for that category and issue-size band (Phase 4). Until calibrated, the dashboard shows a range (for example 1.1–1.6 lots per retail application) and labels the odds "estimated".
- **Projection to close:** last-day subscription usually jumps. The engine projects the final `N` from the curve of similar past IPOs (same size band, same category) and shows "odds now" and "projected odds at close" with their range.
- **After allotment:** the actual ratio from the basis of allotment replaces the estimate, and the error is logged for calibration.

### 6.4 Worked example (illustrative numbers only)

Price ₹500, lot 30 shares (₹15,000). Net offer 1,00,00,000 shares. Retail 35% = 35,00,000 shares → `W = 1,16,666` lots. Final retail applications `N = 23,00,000` → `p = 5.1%`. With 4 family PANs: `1 − 0.949^4 = 18.9%`.

sHNI: 15% × 1/3 = 5,00,000 shares; minimum NII application = 14 lots (₹2.1 lakh) = 420 shares → `W = 1,190`. Applications `N = 60,000` → `p = 2.0%`. Blocked: ₹2.1 lakh.

bHNI: 10,00,000 shares; **same 14-lot minimum** = 420 shares → `W = 2,380`. Applications `N = 9,000` → `p = 26%`; but ₹10.05 lakh is blocked per try and a win pays only 14 lots (₹2.1 lakh), so the chance per ₹1 lakh blocked is about 2.6 percentage points versus about 1 for sHNI at this made-up N. Real numbers decide which is better; the app computes it for each IPO.

The dashboard shows each row with **chance, capital blocked, chance per ₹1 lakh blocked, expected listing gain at the signal's range**, and picks the "best category" as the highest chance per ₹ blocked that you are eligible for (from Settings).

### 6.5 Output on the Allotment-odds tab

| Category | Eligible? | Quota (shares) | Min application | Applications now | Odds now | Odds at close (range) | ₹ blocked | Evidence |
|---|---|---|---|---|---|---|---|---|

Evidence column links to the RHP page for the quota, the snapshot of the exchange page with its time, and the calibration set used.

---

## 7. Rule signal (your rules, not advice)

A transparent, deterministic engine with thresholds in `settings.yaml`. It prints every rule that fired.

```
Gate rules (any fails → "Fails your mandatory checks")
  - profitable in latest full year            (tracker: "only research profitable IPOs")
  - revenue growing over 3 years
  - no Red on: auditor qualification, promoter/director regulatory or fraud case, related-party debt repayment

Quality score  = checklist score (section 4)
Demand score   = QIB ×, NII ×, Retail × on the last day; anchor quality; tracker rule "RII > 2x and QIB > 1x = strong"
Market score   = Nifty 5-day and 20-day trend; average listing return of the last 10 mainboard IPOs
Valuation note = P/E at cap vs your peer median (from the valuation skill)

Signal
  "Apply — long term"      gates pass, quality ≥ your threshold, valuation within your band
  "Apply — listing only"   gates pass, demand strong, quality or valuation below threshold
  "Skip"                   gates fail, or demand weak and quality low
  "Wait for last day"      shown before day 3 evening whatever the inputs
```

Default thresholds are starting points from the tracker and skills. The **backtest page** shows how each setting would have done on past IPOs (listing-day and 3-month return vs Nifty), so you can tune them from evidence. GMP is not an input unless you switch it on (section 24.3).

---

## 8. Analysis pipeline per IPO (the five skills)

### 8.0 Do we need an AI model? Short answer: no, but it helps

The five skills were written for Claude. Their method splits into parts that need no AI and parts that do:

| Job | Needs AI? | Free way to do it |
|---|---|---|
| Find the right pages in a 500-page RHP | No | `find_pages.py` already does this with keyword scoring |
| Read the restated P&L, balance sheet, cash flow (revenue, PAT, CFO, debt, net worth…) | No, mostly | Table parser on those pages, mapped by row label ("Revenue from operations", "Total equity"…). `verify.py` still checks each value against the page text |
| All ratios and flag colours | No | `calc.py`, unchanged |
| Offer details, lot, price, quotas, OFS split, WACA table, pre-IPO deals | No, mostly | Fixed-format tables SEBI requires; parsed by row label. Exchange pages give the rest |
| Subscription, anchors, odds, Nifty, listing returns | No | Collectors + formulas |
| Customer concentration %, capacity use, litigation totals | Partly | Keyword search + number capture near the keyword ("top 10 customers", "aggregate amount involved"); shown with the sentence so you can check it |
| Story vs filing, "why it matters", reading footnotes, generic vs specific risks, plain-English summary | Yes | Free-tier AI if on; otherwise shown as highlighted excerpts |

**How it works for users:** the analysis runs **once per IPO on our machine**, not on each user's device. Users never need Claude or any AI account; they see stored results. India has roughly 5–15 mainboard IPOs a month, so even with AI on the volume is small.

**Free AI options** (all pluggable through one `ai_provider` setting; Phase 0 checks each one's current free limits and data terms, which change often):

| Option | Cost | Trade-off |
|---|---|---|
| None | ₹0 | Numbers, flags and odds complete; text checks shown as excerpts |
| Google Gemini API free tier | ₹0 within daily limits | Good at long documents. Free-tier data may be used by Google to improve its products; fine for public RHPs, never send user data |
| Groq / OpenRouter free models | ₹0 within limits | Fast, smaller context; send page slices only |
| **Ollama on your laptop (your choice)** | ₹0 (uses your CPU) | Private. Small models are slow on CPU and make more reading mistakes, so we use them for short, narrow jobs (below) |
| Claude API (paid) | Pay per use | Best fit for the skills as written; only if you change your mind |

Whatever reads the text, the safety net stays the same: every figure has a quote, `verify.py` checks it is on the page, `calc.py` does the maths, and the golden-RHP tests (section 11) measure the accuracy of whichever provider you pick. Weaker models get caught by those checks rather than silently shown.

**Making Ollama work well on a CPU-only laptop** (the plan, since you chose it):

- **It is a background job, not a live feature.** An RHP arrives days before the issue opens, so the analysis can take an hour or two. Users never wait on it; the dashboard shows "Text checks: running / done".
- **Small models only (about 3B–8B parameters, 4-bit).** Phase 0 tested two on your laptop (one RHP, four questions): **llama3.2:3b** and **llama3.1:8b**. Both got every answer right; the 3B verified 2 of 4 quotes in 79 s, the 8B verified 3 of 4 in 337 s (about 3–5 words a second). Neither can be trusted to quote exactly, so the quote check is mandatory, and the 3B is the default for speed with the 8B as a slower second pass on items whose quote fails. The test was small (4 questions, 1 RHP); the 3a/3b phases repeat it on 3 golden RHPs.
- **Narrow jobs, never "analyse this RHP".** One question per call on 1–3 pages, with a strict answer format (JSON with a value, the page and an exact quote). Example: "In this litigation table, list each party, case type and amount." The model never does arithmetic and never decides a colour; code does both.
- **Everything the model returns is checked.** `verify.py` confirms the quote is on the page; anything that fails is dropped and shows as "Read this page". A wrong small-model answer therefore costs you a blank, not a wrong number.
- **Plain-English summaries come from templates filled with verified numbers.** The model may only rephrase a template sentence; the checker compares the numbers in its output with the facts.
- **Runs when the laptop is idle,** at low priority (Windows Task Scheduler "run when idle"), one job at a time, resumable if you close the lid.
- **RAM matters.** A 4-bit 7B–8B model needs roughly 5–6 GB free; a 3B model about 2–3 GB. Phase 0 reads your laptop's RAM and picks the size. If memory is tight, text checks fall back to excerpts only.

### 8.1 Pipeline steps

Runs automatically when a new RHP lands, again when the price band is set, and again if an addendum appears.

1. **Download** the RHP to `data/ipos/<slug>/rhp.pdf`; record URL, date, hash.
2. **`find_pages.py <pdf> work/ <skill>`** for each skill → `page_index.json` (unit, statement basis, price band status, page offset).
3. **Extract facts without AI first.** The table parser fills `facts.json` (value, page, quote) for every metric it can find by row label. `verify.py` checks them. `calc.py` runs. This alone produces the numeric flags.
3b. **Text checks.** If an AI provider is on, it runs each skill's reading steps (notes, story vs filing, questions) on the page slices only, and may add facts the parser missed, each with a quote. If AI is off, the keyword rules and highlighted excerpts take its place.
4. **Shared facts.** The five skills read many of the same lines (revenue, PAT, net worth). The runner merges their `facts.json`; if two skills copied different values for the same metric and period, the IPO is marked "facts disagree" and the item goes to the checker.
5. **Independent check (Step 8).** Code checks run always: `verify.py` on every fact, the subtotal ties (revenue + other income = total income; PBT − tax = PAT), and the cross-page ties (PAT, net worth, debt printed in two places). If AI is on, a second fresh AI call also reviews the AI-written text against its cited pages. Anything that fails is shown with a red "unverified" banner, never hidden.
6. **Store** each report as structured JSON (flags, story-vs-filing rows, questions, could-not-check) plus the rendered Markdown.
7. **Checklist scorer** maps the reports onto the 45 metrics.
8. **Alert**: "Analysis ready for X: 3 Red, 7 Amber, 22 Green".

Staying inside free limits: page slicing keeps each AI call to a few pages; `find_pages` text is cached; one run per RHP version; runs are queued and spread out if a provider's daily limit is near. Calls per IPO are logged on the Settings page.

---

## 9. Data model (main tables)

| Table | Key fields |
|---|---|
| `ipo` | id, name, slug, board (mainboard/SME), sector, registrar, lead managers, open, close, allotment_date, listing_date, price_floor, price_cap, lot_size, issue_size, fresh, ofs, quotas (json), status |
| `document` | ipo_id, type (DRHP/RHP/addendum/BoA), url, fetched_at, sha256, path |
| `snapshot` | source, url, fetched_at, sha256, raw_path, parsed_json |
| `subscription_ts` | ipo_id, ts, category, shares_offered, shares_bid, times, applications, snapshot_id |
| `anchor` | ipo_id, investor, shares, amount, tier (top MF / FII / insurer / other) |
| `fact` | ipo_id, metric, period, value, unit, page, quote, verify_status, skill |
| `flag` | ipo_id, skill, check_id, value, colour, threshold, source_of_rule, page |
| `report` | ipo_id, skill, version, json, markdown, checker_result |
| `odds` | ipo_id, ts, category, W, N, N_low, N_high, p, p_close_low, p_close_high, inputs_snapshot_ids |
| `signal` | ipo_id, ts, signal, fired_rules (json), settings_hash |
| `allotment_actual` | ipo_id, category, applications, ratio, source_snapshot |
| `listing` | ipo_id, listing_price, day1_close, week1_close, m1_close, m3_close, nifty_same_dates |
| `my_application` | ipo_id, pan_nickname, category, lots, amount, result, sold_price |
| `profile` | budget, risk_style, horizon, max_per_ipo_pct, reserve_pct (stored on your machine only) |
| `demat_account` | nickname (never the PAN), eligible_shareholder_of (list of listed parents), is_employee_of, funds_available |
| `plan` | ts, profile_hash, ipo_id, account, category, lots, amount_blocked, p_low, p_high, rules_fired, snapshot_ids |

---

## 10. Build phases

| Phase | Scope | Done when |
|---|---|---|
| **0. Verify sources and rules** (2–3 days) — **done 8 Dec 2026, see `phase0/report.md`; four items carried forward (below the table)** | Test every source in section 5 (access, terms, field names); record working endpoints in `sources.md`. Re-check category rules in section 6 against current SEBI regulations and two recent RHPs. Merge the three `calc.py` variants with tests | A fixture file per source, a confirmed rules table, one shared scripts folder that passes on all five skills |
| **1. Calendar + store + basic dashboard** (1 week) — **done 8 Dec 2026; see README.md. Added: plain-language tooltips, data-freshness bar, snapshot evidence. RHP is linked, not auto-downloaded (download starts in Phase 3)** | Collectors for calendar and RHP download; SQLite; FastAPI; Home page and IPO header | You open the dashboard and see every open and upcoming mainboard IPO with dates, band, lot and RHP link |
| **2. Live subscription + odds engine** (1 week) — **done 8 Dec 2026. Built: NSE+BSE combined subscription every 15 min (5 min on the last day, one final fetch after the close), odds as estimated ranges for Retail/sNII/bNII with stated assumptions and 1-6 accounts, anchor file download (store and link only: NSE publishes a scanned image, names need OCR, not built), Telegram sender off until a token is set. Shareholder/employee odds move to Phase 3; the lots-per-application assumptions are placeholders until Phase 4 calibration** | Subscription collector every 30 min; anchors; odds formulas with ranges; Allotment-odds tab; Telegram alert on last day | During a live IPO, the odds tab updates on its own and every input links to its snapshot |
| **3a. Free extraction** (2 weeks) — **numbers part done 8 Dec 2026: P&L, balance sheet and cash flow read from 3 prospectuses (Integris, Foodlink, Matangi; 3 layouts, in million and lakh units), every figure checked against its page, 15 of 45 checklist items scored. OCR trial (RapidOCR + pypdfium2, installed in backend/.venv, not yet in requirements): anchor tables read for all 6 letters, rows found by shares x price = amount and tied exactly to each letter's stated total (125 investors); 2 of 125 names still take one line from a neighbour; stored and shown in the IPO page (Anchor investors), read automatically by the 10-minute job. Hand check 9 Dec 2026: 54 of 55 sampled figures across 11 prospectuses right (98%; exit test passed, see phase3/handcheck.md). Text checks 9 Dec 2026 (rules, no AI, each with its quote): litigation table, SEBI actions, wilful defaulter, customer concentration, auditor remarks; 7 more items point at the pages to read. Lenders get the text checks only. Offer checks 9 Dec 2026: fresh/OFS split, promoter stake after the IPO (a range, worked out with the price band), use of proceeds. Shareholder/employee odds 9 Dec 2026: quotas read from NSE's subscription feed by name (rows 4, 5... vary by issue); employee = proportionate draw (chance about 1/x for a 1-lot bid, no assumption needed); shareholder = lottery like Retail, a separate draw, with the combined chance of applying in both. Live check: employee quotas at InCred, Mehta Hitech, TMC; no current IPO has a shareholder quota, so that path is tested only on an invented example. Employee discount is announced with the price band, not in the prospectus, so blocked amounts are at full price. Phase 3a complete** | Table parser + keyword rules on top of `find_pages.py`; verify, calc, code ties; checklist scorer; Evidence tab; beginner explanations for every metric | On 3 recent RHPs, the parser's facts match a hand check (≥ 95% of 50 sampled facts) with AI switched off |
| **3b. Optional AI reading** (1 week) — **trial 9 Dec 2026, not enabled: on Integris, llama3.2:3b gave 1 of 5 supported answers and llama3.1:8b 2 of 4 (quotes exist on the page but often do not support the answer, see phase3/handcheck.md). Code is in analysis/ai_reader.py, off by default, not shown in the page. Gemini untried (needs a key)** | `ai_provider` switch; Gemini free tier first, Ollama second; skill reading steps on page slices; second-call review | On the same 3 RHPs, AI-written findings cite correct pages; accuracy per provider recorded so you can choose |
| **4. History + calibration + backtest** (1–2 weeks) | Load 2–3 years of past mainboard IPOs: final subscription, applications, basis of allotment, listing returns, Nifty. Calibrate lots-per-application and last-day projection. Backtest page | Odds-at-close error on held-out IPOs is reported (target: true ratio inside the shown range ≥ 80% of the time) |
| **5. Signal engine + My applications + planner** (1.5 weeks) | `settings.yaml`, signal with fired rules, application tracker, post-listing review, **"Plan my money" planner (section 17)** with the wizard screens (section 16) | Signal shows for each open IPO with every fired rule; a first-time user enters budget and accounts and gets a plan whose every line shows its inputs; plan totals never exceed the budget or the per-account rules |
| **5b. Hosting (when you are ready)** | Move to an always-on server (section 15); add user accounts if others use it | Refreshes keep running with your laptop off |
| **6. SME board** (later) | SME calendar, SME category rules, SME odds | Same as phases 1–2 for SME |

**Carried forward from Phase 0:** (1) registrar status pages and SEBI circular pages, to test in Phases 2–4 when they are needed; (2) NSE's own terms of use for redistribution, to check before any public version (Chittorgarh's disclaimer bars public or commercial use, so it stays a personal cross-check); (3) the NSE anchor-allocation file is a scanned image, so parsing needs OCR (decide in Phase 3); (4) repeat the Ollama test on 3 golden RHPs and on table-heavy pages in Phase 3a/3b.

---

## 11. Testing and quality

- **Golden RHPs:** three real RHPs (one manufacturer, one lender, one loss-making new-age company), each with 50 hand-checked facts and expected flag colours. CI fails if a code change moves a colour without a reason.
- **Odds model tests:** formulas checked against published basis-of-allotment ratios for at least 20 past IPOs.
- **Collector tests:** saved HTML/JSON fixtures, so a site layout change breaks a test instead of silently showing zero.
- **Staleness guard:** every panel shows "updated X min ago"; if a collector fails twice, the panel turns grey and an alert fires. A stale number is never shown as live.
- **Unit guard:** lakh vs crore vs million is copied from `page_index.json`, never converted by the model (the skills' top listed mistake).

---

## 12. Risks and how we handle them

| Risk | Handling |
|---|---|
| Exchange or registrar sites block scripts or forbid scraping | Phase 0 checks terms; use official pages with polite rates and a session; fall back to manual entry for anything not allowed |
| Live application counts not published per category | Estimate with calibrated ranges; label as estimated; replace with actuals after allotment |
| Parser or AI misreads a figure | Quotes plus `verify.py`, merged-facts disagreement check, independent checker, golden-RHP tests |
| SEBI rule changes (quotas, NII split, SME rules, T+3) | Quotas read from each RHP; rules in one config file with source links; Phase 0 and a quarterly review |
| Using family members' PANs | Each account must be the member's own, with their own money and consent. The app stores only a nickname and eligibility, never the PAN, password or bank details |
| Treating the signal or verdict as advice | Every signal and verdict carries its fired rules, your settings and the disclaimer; the skills themselves never give a verdict; public mode hides the verdict and GMP until the legal gate (section 24.6) |
| Free AI tiers change or shrink | The app works with AI off; providers are swappable by one setting; queue runs to stay under daily limits |
| Free-tier AI providers may keep the data sent to them | Send only public RHP pages, never anything about users |
| Publishing recommendations to the public is SEBI-regulated | Public version shows facts, odds and each user's own rules; legal opinion before going public (ground rule 4) |
| Laptop asleep on the last bidding afternoon | Task Scheduler wake timer; Telegram alert if a scheduled refresh was missed |

---

## 13. Daily use (what it looks like when done)

1. Morning: Telegram digest — new RHPs, IPOs opening today, analysis ready, flag counts.
2. Open the dashboard → **Open now** → an IPO → Summary: five-line findings from each skill, checklist score, rule signal and why.
3. **Allotment odds** tab: enter how many family PANs and which are shareholders of the parent → best category, chance, ₹ blocked.
4. Last day, 3 pm: push alert with final-day subscription, projected odds and the signal.
5. Allotment day: odds model compares its estimate with the actual ratio; you mark results in **My applications**.
6. Listing day: post-listing review shows whether the signal and odds were right; the backtest page updates.

---

## 14. What "IPO Series" means in the tracker

The tracker's "Info Source" column says **IPO Series** for almost every company-level metric: profitability, revenue, CFO, margins, debt, ROE, ROCE, P/E, promoter holding, related-party deals, litigation, auditor changes, customer concentration. Every one of those comes from the company's own offer document, the **RHP** (Red Herring Prospectus) or its earlier draft, the **DRHP**. The other sources in that column are named separately: Investorgain for subscription and anchors, Groww/Kite for Nifty.

So "IPO Series" most likely means one of two things, and the plan works the same either way:

- shorthand for "the IPO's own documents" (DRHP → RHP → prospectus → basis of allotment), or
- a YouTube channel, course or newsletter the tracker's author used, which itself reads those numbers out of the RHP.

The system goes to the RHP directly. That is the original source, it is free, and it gives page numbers for the evidence. If you later find out it was a specific channel, it can be added as an extra "commentary" link, never as the source of a number.

**Quick glossary for this plan** (the app will have a full one, section 16):

| Term | Plain meaning |
|---|---|
| IPO | A company selling its shares to the public for the first time |
| DRHP / RHP | The company's draft and final offer documents filed with SEBI. 300–700 pages: the business, the accounts, the risks, the price |
| Price band, lot | The price range per share; the minimum bundle of shares you must apply for |
| Fresh issue / OFS | Fresh issue: new shares, money goes to the company. OFS (offer for sale): existing owners sell, money goes to them |
| Retail / sHNI / bHNI / QIB | Categories by application size: up to ₹2 lakh / ₹2–10 lakh / above ₹10 lakh / institutions |
| Subscription "10x" | People applied for 10 times the shares on offer in that category |
| Anchor investors | Large institutions that buy a day before the IPO opens; their names hint at professional interest |
| Allotment | The lottery that decides who actually gets shares |
| Listing | The day the shares start trading on NSE/BSE |

---

## 15. What it costs

| Item | Cost | Notes |
|---|---|---|
| Code, Python, FastAPI, SQLite, React, charts | ₹0 | Open source |
| Data: NSE, BSE, SEBI, registrars, public quotes | ₹0 | Public pages, fetched politely (section 5) |
| Analysis without AI | ₹0 | Table parser + `calc.py` |
| AI reading (optional) | ₹0 on a free tier or Ollama | Within the provider's free limits; checked in Phase 0 |
| Alerts | ₹0 | Telegram bot |
| Running on your laptop | ₹0 | Electricity only; laptop must be on in market hours |
| **Hosting later (the one paid item you accepted)** | ₹0 to roughly ₹500 a month | Free: Oracle Cloud "Always Free" VM (free forever, but sign-up and capacity are hit and miss). Cheap: a small VPS (Hetzner, DigitalOcean, Hostinger). Dashboard alone can sit free on Cloudflare Pages |
| Domain name (optional) | Roughly ₹800–1,000 a year | Only if you want a nice web address |

Hosting prices change; Phase 5b picks the option using then-current prices.

**A free way to host later without a server:** collectors run on GitHub Actions on a schedule and write the results as JSON files; the dashboard is a static site on Cloudflare Pages that reads those files. Cost ₹0. The catch: GitHub's scheduled runs can be delayed by several minutes at busy times and run at most every 5 minutes, which is fine for everything except the last bidding afternoon. Phase 5b compares this with a server.

---

## 16. Beginner-friendly design

You said you have no market or finance background, and neither will most users. So the app has two layers on every screen: **plain** by default, **detail** one click away.

1. **Traffic lights first, numbers second.** Each metric shows a green / amber / red dot and one sentence: *"The company turned profits into real cash. Good sign."* The number, threshold and RHP page sit underneath.
2. **"What is this?" on everything.** Every metric, category and term has a two-line explanation and an example in rupees, from one glossary file so the wording stays consistent.
3. **Odds in everyday language.** "About 1 in 20 chance per family member's account" instead of "p = 5.1%". With a picture: 20 people, one highlighted.
4. **The "Plan my money" wizard** (full design in section 17). Asks how much money you can set aside, how many demat accounts you have, and whether any is a shareholder of a parent company or an employee. It then gives a concrete plan: which IPO, which accounts, which category, how many lots, how much is blocked, your chance, and why. It explains the steps to apply in your broker's app (UPI mandate, cut-off price) without asking for any login.
5. **Plain-English summary per IPO.** Five sentences: what the company sells, is it growing, is it making cash, who is selling shares, what is unusual. With AI off, this is built from templates filled by the numbers; with AI on, it is written by the model and checked against the facts.
6. **"Why?" behind every signal.** Each rule that fired is listed in plain words: *"Retail subscribed 45x: lots of competition, low chance."*
7. **Learn section.** Short guides: how an IPO works day by day, how the allotment lottery works, why applying for more lots in Retail does not raise your chance, what the red flags mean, and that a listing gain is never guaranteed.
8. **Safe defaults.** Beginner mode hides QIB detail and forensic jargon; "Show advanced" brings back the full skill reports.

The beginner layer is part of Phases 1–5, not an add-on: each metric ships with its explanation.

---

## 17. "Plan my money": budget + demat accounts → suggested plan

### 17.1 What the user does

A three-step screen, in plain language:

1. **How much money can you set aside for IPOs?** One number (for example ₹3,00,000). The app explains that the money is only *blocked* in your bank for about 3–4 days, not spent, and is released if you do not win.
2. **How many demat accounts can you apply from?** For each account: a nickname ("Me", "Mom", "Dad"), how much money is free in the linked bank for it, and two yes/no questions: *Does this account hold shares of a listed parent company of the IPO?* and *Is it an employee account?* Each account must be the person's own, with their own money and consent. The app never asks for PAN numbers, passwords or bank details.
3. **What are you aiming for?** Pick one: **Safer** (only IPOs that pass your quality gates), **Balanced**, or **Listing-gain hunter** (accepts weaker quality if demand is strong). Beginners get Safer as the default.

The answers stay on the user's own machine. Nothing leaves it.

### 17.2 What it shows

A **plan table** for every open IPO, plus a "coming soon" list for ones opening in the next 7 days so money is not all used up too early:

| IPO | Verdict from your rules | Accounts | Category | Lots each | Blocked | Chance at least one account wins (range) | Why |
|---|---|---|---|---|---|---|---|

Under it:

- **Total blocked vs your budget** as a bar. A plan line only exists if it fits.
- **Best / typical / worst case** for the plan: how many accounts you might win something on, with odds shown as a range from section 6, never as one number.
- **Money timeline:** when each amount is blocked and released (apply day, allotment day, refund day, listing day), so it is clear when funds are free for the next IPO.
- **"Skip" lines with the reason in plain words,** for example *"Fails your profit check"* or *"Retail subscribed 80x: your chance is about 1 in 80, and the quality score is only 40%"*.
- **Step-by-step "how to apply"** for the lines in the plan.

Every number opens to its evidence (RHP page, exchange snapshot and time, calibration set), like everywhere else in the app.

### 17.3 How the plan is computed (all code, no AI)

Inputs: budget `B`, each account's free funds and eligibility, the IPO list with signals (section 7), odds ranges (section 6), lot amounts.

1. **Gate.** Drop every IPO whose gates fail under the chosen style. Safer: all gates plus quality at or above the threshold. Balanced: gates plus quality above a lower floor. Hunter: mandatory gates only (profit, and no Red on auditor qualification, promoter fraud or regulatory action, related-party debt repayment). Dropped IPOs are listed with the reason, never hidden.
2. **Build the options for each remaining IPO, per account, from the section 6 rules:**
   - **Retail:** exactly **1 lot** per account when the issue is oversubscribed, since a bigger application does not raise the chance of winning. If Retail is *under*subscribed (chance of the minimum is 100%), the option becomes "as many lots as you want, up to ₹2 lakh", because extra lots can then be allotted.
   - **Shareholder quota:** only for accounts marked as shareholders. It is a separate draw from Retail, so the same account can take **both**. Money for both is blocked.
   - **sHNI:** the smallest application above ₹2 lakh, only when the account has that much free. Shown as an alternative, not the default.
   - **bHNI:** the smallest application above ₹10 lakh, net banking only; shown only when the account has the funds. A win pays only the minimum NII allotment (see section 6), so the plan shows it as a capital-heavy alternative, not a default.
   - **Employee:** only for accounts marked as employees.
   - Rules enforced in code: one application per category per IPO per account; ₹5 lakh UPI cap; no cut-off price for NII; free funds must cover the amount blocked.
3. **Score each option** by chance per ₹1 lakh blocked, using the middle of the odds range, with the range shown beside it. The planner does **not** invent a listing gain: there is no honest forecast of one (GMP is excluded). The "history" shown next to a line is the backtest's average and spread of listing-day returns for past IPOs with the same signal, presented as history, not a prediction.
4. **Pick options greedily under the constraints:**
   - Sort by the style's priority (Safer: quality score first, then chance per ₹; Hunter: demand and chance first).
   - Add an option only if it fits the budget and the account's funds and does not reuse an account's category.
   - **Reserve for the next 7 days:** keep a share of the budget (default 25%, adjustable) unallocated for IPOs opening soon.
   - **Cap per IPO** (default 40% of the budget), so one listing never carries the whole plan.
   - If an earlier IPO's refund arrives after the next IPO opens, the timeline shows it and the money counts as still blocked.
5. **Compute the summary exactly:** chance that at least one application wins = 1 − Π(1 − pᵢ) across independent draws (Retail, Shareholder and different accounts are separate draws), with low and high ends from the odds range; expected lots; total blocked; what must be paid if every application wins.
6. **Say "do nothing" when that is the answer.** If no IPO passes the gates, or the budget is below one lot, the plan is "Skip this week" with the reasons, not a forced pick.
7. **Re-run on every new snapshot.** The plan on screen is dated. On the last bidding day a Telegram alert sends the final plan before the UPI cut-off, and says what changed since the last one and why.

**Examples the tests must pass:**

- Budget ₹30,000, one account, retail lot ₹15,000 → at most two lines, never more than ₹30,000.
- Budget ₹4,00,000, four accounts, two of them shareholders of the parent → a Retail line for four accounts plus a Shareholder line for two, with the second draw's odds shown separately.
- Budget ₹12,00,000, one account with ₹12 lakh free → the bHNI option appears with a note that net banking is required and ₹10+ lakh is blocked for a small chance.
- Retail undersubscribed → the Retail option switches to extra lots.
- Budget below one lot → "Skip this week".

### 17.4 Guard rails

- **Label on every plan:** *"Suggested from your rules and the analysis. It is not a recommendation to invest, and a listing gain is never guaranteed."* The rules that fired are always listed.
- **No pressure:** no "hot IPO" language and no countdown timers.
- **Spare money only:** step 1 asks the user to confirm the money is spare, and the text says a stock can list below its issue price.
- **Own accounts only:** each account must belong to the person using it, with their consent and money. The app will not suggest spreading one person's money across other people's names.
- **Public version:** as in ground rule 4, before other users get this, the planner runs on *their own* rule settings, shows facts and odds, and gets a legal opinion first.

### 17.5 Build order

The planner needs the odds engine (Phase 2) and the signal engine (Phase 5), so the full version ships in Phase 5. A basic version, "which category gives the best chance per ₹ for these accounts", ships in Phase 2 because it needs only the odds.

---

## Phase 5 (first part): signal, planner, tracker: built

- **Signal** (`backend/engines/signal.py`, `GET /api/ipos/{symbol}/signal`): mandatory checks (profit, revenue growth, auditor, litigation, wilful defaulter, use of proceeds), checklist quality %, and demand (retail and institutions subscribed). Outputs: Skip, Wait for the last day, Meets your long-term rules, Meets your listing-gain rules only, Cannot judge (unreadable profit, or a lender), Not open yet. Every rule that fired is listed. Thresholds are defaults, overridable in `data/settings.json` (JSON, no PyYAML needed). It says "not checked yet" for market trend and peer valuation, which need Phase 4 data. GMP is never used.
- **Planner** (`backend/engines/planner.py`, `POST /api/plan`): code only, nothing stored on the server. Styles Safer, Balanced, Listing hunter set the quality bar. Reserve for IPOs opening within 7 days, per-IPO cap, one lot of Retail while bidding is open, extra lots only when final figures show undersubscription, shareholder and employee quotas as separate draws, Small and Big NII shown only as alternatives, "chance of at least one allotment" computed from the lines (left out when a line is only provisional), a timeline and "how to apply".
- **My applications**: a private log in the browser (localStorage). Add from the plan with "I applied", then set the status and lots allotted.
- Tests: 155 passing, including the plan section 17.3 cases (small budget, four accounts with two shareholders, Big NII only as alternative, undersubscribed switch, skip this week, styles, cap and reserve, exact chance of any win).
- **Not built yet**: market-trend and valuation rules (need Phase 4), allotment-result lookup by PAN (never asked for), profit/loss from listing price (needs listing data), signal history.

---

## Phase 4 (history, partly): built 9 Dec 2026

- **Downloaded once, topped up later** (`backend/collectors/history.py`): NSE past issues (587 mainboard issues, 465 KB); final subscription by category for 314 issues that closed since Dec 2023 (8 unreadable); 739 days of Nifty 50 from Yahoo (NSE's index endpoint returns 503); first-day open and day 1, 5, 21 and 63 closes for 279 issues from Yahoo (35 could not be used: mostly Yahoo's series not starting on NSE's listing date, so they are left out rather than guessed).
- **Base rates** (`GET /api/history/summary`, page `#/history`): Retail was fully subscribed in 90% of issues (median 9.2x, 10th to 90th percentile 1.0x to 76x). The signal now says where the live demand ranks among past issues and shows the Nifty trend and the last 10 listings' average, as context only.
- **Back-test** (`GET /api/history/backtest`): issues with strong closing demand (your rule: retail above 2x and institutions above 1x) opened +14.3% on median and 79% ended above the issue price at listing; the rest opened 0.0% and 43% were above. Retail under 1x: 42% above issue price; over 20x: 87%. After 3 months: strong demand +20.2% median, others -2.8%.
- **Caveats**: in-sample (rule thresholds were not tuned on it, but have not been tested on unseen issues); issues with unreadable prices are excluded; listing price is Yahoo's first-day open, not NSE's discovered price; the quality score is not back-tested (no checklist for old issues).
- **Not possible**: basis-of-allotment files (no stable source; registrars each differ), so lots-per-application stay placeholder ranges and odds are not calibrated; intraday history of past issues does not exist, so the last-day projection cannot be calibrated.

## Phase 5 (rest): done 9 Dec 2026

- **Signal log**: `signal_log` records the signal (label, quality, retail and institutional demand, closed or not) whenever it changes, written by the subscription job. Nothing existed before 9 Dec, so older issues are reviewed from closing demand and marked "rebuilt".
- **Post-listing review** (`GET /api/review`, shown on `#/history`): recent listings with what the signal said, the listing, day 1 and month 1 returns, and whether the rule matched the result (listing up or not). On the last 5 issues it matched 3; too few to conclude anything, the back-test is the larger evidence.
- **Settings** (`GET/PUT /api/settings`, `#/settings`): the four thresholds, validated (numbers in range, Balanced floor not above the long-term bar), saved to `data/settings.json`. Changing them needs a Pro account once billing is live (open to everyone during launch).
- Tests: 172 passing.

---

## 18. Review of 9 Dec 2026: what the new inputs say and where we conflict

### 18.1 Inputs

| Input | What it is | How we use it |
|---|---|---|
| `ipo-analysis` skill (skills.sh, repo `shubhamkumartrichy/claude-trading-skills-india`, folder `skills/ipo-analysis`) | One 5.3 KB `SKILL.md`, no scripts. A checklist for reading an Indian IPO: timeline, issue structure, category quotas, subscription reading, allotment odds, SME, lock-ins, an output template | **Installed** at `.claude/skills/ipo-analysis/SKILL.md` (downloaded from the repo's raw file, read in full before use). It guides Claude when working on this repo. It is not shipped to users and is not part of the five analysis skills in `backend/skills` |
| `Markov_Study_IPO_Scorecard_EN_HI.pdf` (11 pages, English pages 1-5, Hindi pages 6-10, scorecard page 11) | An educational study: why GMP was never the answer, how to read an IPO from its own documents, a 10-point scorecard | Scope reference for the **study layer** (section 21). It is a third party's document under their SEBI RA registration: we take the structure and the facts, write our own words, and never copy their text, branding or registration number |

### 18.2 Where the inputs disagree with the plan (decisions)

| Topic | The input says | The plan says | Decision |
|---|---|---|---|
| **GMP** | The skill allows an optional "GMP line, unofficial". The PDF cites SEBI Press Release No. 75/2026 of 23 Nov 2026 (GMP is "unofficial, unverified and unregulated") | Ground rule 3: no GMP at all | **Changed by your decision (9 Dec): GMP is built**, as an unofficial-sentiment panel with warnings, off by default in the verdict, and gated in public mode. Details in section 24. Re-check the press release number on sebi.gov.in |
| **Verdict** | The skill's output template ends with "Long-term view: apply / avoid / wait". The PDF's scorecard says the score "measures how well you have studied the IPO, not whether you should apply" | Ground rule 4: no subscribe/avoid verdict | **Changed by your decision (9 Dec): Verdict is built** with the skill's two-part shape (listing view and long-term view) on top of the existing rule signal. Details in section 24. The study scorecard stays separate and keeps the PDF's "homework, not a verdict" framing |
| Anchor lock-in | Anchors: 50% free after 30 days, 50% after 90 days; pre-IPO holders 6 months; promoters' minimum contribution 18 months (3 years in some cases) | A "lock-in calendar" is listed in the Promoter & offer tab but is not built | Build it (section 19, group H). Dates come from the RHP's capital-structure lock-in text, not from constants, and the generic rule above is shown only as the fallback with the label "standard rule, check the RHP" |
| Subscription reading | A table: QIB above 50x is the most informative; high NII with weak QIB is fragile; high retail with weak QIB has poor listing odds | The plan shows subscription and a "demand" input to the signal | Add a "What this tells you / what it does not" panel under the live subscription (the PDF says the same: demand, not quality). Wording is conditional ("often", "historically") and the cut-offs live in `settings.json`. Phase 4 already holds the history to test them: the back-test shows strong closing demand with a median first-day open of +14.3%, so we can show our own numbers beside the skill's |
| Timeline | T-1 anchor allocation, T+3 listing, special pre-open 09:00-10:00 then trading from 10:00 | The Timeline card has open, close, allotment, refund, listing | Add the anchor day and the pre-open call auction to the timeline (section 19, group B) |

Everything else in the skill (quotas, minimum application sizes, lottery maths, one-PAN-one-application, T+3, SME caution) already matches section 6 of this plan.

### 18.3 What is built today (checked in the code, 9 Dec 2026)

- **IPO page has 5 tabs:** Overview, Your chances, Health check, Anchors, Documents. The plan's section 2.2 promised 12 tabs.
- **Checklist has 30 items** (`backend/analysis/catalog.json`), not the tracker's 45. About 14 tracker metrics have no row at all (list in 18.4).
- **Not in the code at all** (searched backend and frontend): peer comparison, market cap, P/B and EV/EBITDA, pre-IPO rounds and WACA, pledges, face value, ESOP, capacity use, contingent liabilities, directors and management, shareholding pattern, learn section, scorecard, language switch.
- The fresh-issue / OFS split is read by `analysis/offer.py` but the page never says "of every ₹100 raised, ₹X goes to the company" (section 2.2 Summary promised it).
- Subscription is stored as a time series (`subscription_obs`) but only the latest bars are drawn; there is no over-time chart.
- GMP appears nowhere in the code (a comment says it is never used; that comment changes with section 24). The signal engine gives Skip / Wait / Meets long-term rules / Meets listing-gain rules; the "Apply / Avoid" Verdict wording does not exist yet.

### 18.4 Tracker metrics with no checklist row yet (14)

Capex need · P/E vs sector · P/B · P/S vs peers · pre-IPO round vs IPO price · promoter acquisition cost · WACA cash-only vs including bonus · related-party transactions % of revenue · cash conversion cycle · DIO · cash / PAT · contingent liabilities % of net worth · deferred-tax-asset reliance · export vs domestic. Anchor quality, overall sentiment and Nifty return exist elsewhere in the app but are not scored as checklist rows.

Also unbuilt from the five skills' own lists: pledge, objects-of-issue schedule, pre-IPO placements, litigation by party and rupee amount (counts exist), approvals and licences, top-10 risk table.

---

## 19. "Every detail" inventory: the must-have field list per IPO

Rule for all rows: **show the value with its source (RHP page and quote, or exchange page and fetch time), or show "Not disclosed in the RHP" / "Not applicable".** An empty cell is a bug. Each IPO page shows a completeness line: "Details found: 118 of 134, 16 not disclosed or still being read".

Source key: **RHP** = offer document, **NSE** = NSE public-issue feed, **REG** = registrar, **CALC** = `calc.py` or engine, **ADS** = price-band and issue ads, **MKT** = public quotes. Level: **A** collector, **C** parsed table + calc, **L** needs reading text (rules first, AI only as the optional extra, section 8). Status: **Built / Partial / Missing** as of 9 Dec 2026.

| # | Group | Fields | Source | Level | Status |
|---|---|---|---|---|---|
| **A** | **Identity** | Company name, symbol, ISIN, CIN, date of incorporation and age, registered office, website, industry and sector, face value, issue type (book-built), exchanges to list on | RHP, NSE | A, L | Partial (name, symbol, type) |
| **B** | **Dates and mechanics** | DRHP filing date, RHP date, price-band announcement, anchor day (T-1), open, close, bid hours, UPI cut-off, allotment, refund and demat credit, listing, **pre-open call auction 09:00-10:00 and trading from 10:00**, registrar status-check link, how to apply, T+3 explained | RHP, NSE, ADS | A | Partial (no anchor day, no pre-open, no status link) |
| **C** | **Price and size** | Price band, lot, minimum amount **per category** (retail, sHNI, bHNI, employee, shareholder), face value, issue size in ₹, fresh issue ₹ and shares, OFS ₹ and shares, **"of every ₹100: ₹X to the company, ₹Y to sellers"**, employee and shareholder discount, shares reserved and ₹ per category, post-issue market cap at floor and cap | RHP, NSE, ADS | A, C | Partial (band, lot, size text; quotas used in odds only; no discount, no market cap) |
| **D** | **Selling shareholders and capital structure** | Each selling shareholder (name, type: promoter / investor, shares offered, % of their holding, weighted average cost per share), pre- and post-issue shareholding pattern (promoter, promoter group, public), share-capital history, ESOP and convertible instruments, outstanding dilution | RHP | C, L | Missing |
| **E** | **Promoters** | Names and background, holding before and after, **pledge or encumbrance**, other ventures and group companies, promoter group entities, promoter litigation, promoter acquisition cost | RHP | C, L | Partial (post-issue stake range only) |
| **F** | **Objects of the issue** | Each use of proceeds with ₹, % of proceeds and year-by-year deployment, general corporate purposes % against the 25% cap, loan repayment (whose loans, related party?), capex detail, monitoring agency, any amount already spent | RHP | C, L | Partial (use-of-proceeds colour, no table) |
| **G** | **Financials** | Restated P&L, balance sheet and cash flow, last 3 full years plus the stub period, **shown as tables with page links**; company KPIs (the RHP's "Key Performance Indicators" table); revenue split by product, segment and geography; capacity and utilisation; order book; employee count; unit (lakh / crore / million) shown beside every number | RHP | C, L | Partial (numbers read and checked; ratios shown; no full statements view, no splits, no KPIs) |
| **H** | **Valuation and basis for price** | Peer table from the RHP (name, revenue, EPS, P/E, RoNW, NAV), P/E, P/B, P/S, EV/EBITDA, market cap, **IPO P/E at floor and cap vs peer median** (the PDF's Figure 1), pre-IPO placements in the last 18 months (date, buyer, price, amount) against the issue price, WACA per seller, **lock-in calendar** (anchor 50% at 30 days and 50% at 90 days, pre-IPO holders 6 months, promoter minimum contribution 18 months or 3 years, in dates) | RHP | C, L | **Missing entirely** |
| **I** | **Business** | What it sells, to whom, how it earns (two-sentence plain summary), products and brands, plants and locations, customers (top 1, 5, 10 shares), suppliers, competitors and market share, industry size and growth, who commissioned the industry report, moat, licences and IP, subsidiaries, associates and JVs | RHP | L | Partial (customer share and five "read this page" pointers) |
| **J** | **People** | Board and key management (name, role, age, experience, other directorships, pay), independent director count, board committees, auditor and any change in three years, key-person dependency | RHP | L | Missing |
| **K** | **Risk, legal and related parties** | Top 10 risk factors (rank, ₹ size, specific vs generic, page), litigation by party (company, promoters, directors, subsidiaries) and type (criminal, tax, regulatory, civil) with counts and ₹, **contingent liabilities** and % of net worth, regulatory approvals and pending licences, SEBI actions, wilful-defaulter status, **related-party transactions** (₹ and % of revenue, loans to or from related parties), auditor qualifications | RHP | C, L | Partial (litigation counts, SEBI, defaulter, auditor; no ₹ by party, contingent, RPT, approvals) |
| **L** | **Demand and anchors** | Live subscription by category (QIB, bNII, sNII, retail, shareholder, employee, total), **day-by-day chart**, shares bid vs offered, applications where the exchange publishes them, anchor book (each investor, shares, price, ₹, share of book), **anchor quality tier** (mutual fund, insurer, foreign fund, other), anchor lock-in expiry dates, a "what this tells you / does not" panel | NSE, RHP | A | Partial (live bars, OCR anchors; no chart, no tier, no expiry dates) |
| **M** | **Allotment and odds** | Odds per category with ranges (built), calculator for accounts and amount (built), final basis of allotment where a stable source exists, actual vs estimated ratio | NSE, REG | A, C | Built; actuals Missing (no stable source, section 10 Phase 4) |
| **N** | **Market context** | Nifty trend around the issue, sector index, last 10 listings' average, other recent IPOs in the same sector and how they did | MKT | A | Partial (Nifty and last-10 in the signal; no sector index, no same-sector list) |
| **O** | **Listing and after** | Listing price and day-1, week-1, 1-month and 3-month return against Nifty, **lock-in expiry supply dates as a calendar across all listed IPOs**, first results after listing, price vs issue price | NSE, MKT, RHP | A | Partial (history and review page; no per-IPO tab, no lock-in calendar) |
| **P** | **Documents** | DRHP, RHP, addenda, price-band ad, anchor letter, basis of allotment, final prospectus, each with date and hash | RHP, NSE | A | Partial (RHP and anchor letter) |
| **Q** | **News** | Last 12 months on the company and promoters, each with a link and date | web | L | Missing |
| **R** | **Education** | Glossary on every term (built: 22 terms), plain-language line on every metric (built), Learn guides, self-test questions, scorecard | own | , | Partial (glossary and metric wording; no Learn, no scorecard) |

### 19.1 Fields the skills define that no group above yet names

The five skills list about 145 checks in total (27 + 40 + 21 + 21 + 35 counting the "further" lists). Phase 7 and 8 walk each skill's list and map every check to a group above or record why it is dropped, so nothing the skills can find is silently left out. The result is a table in `phase7/skill-coverage.md`.

### 19.2 Completeness test

For each stored prospectus (11 analysed so far), a test counts how many inventory fields are filled, marked "not disclosed", or empty. **Phase exit: zero empty fields.** The hand check (section 11) is repeated on the new fields: 50 sampled values per phase, at least 95% right.

---

## 20. IPO page layout: from 5 tabs to 13

Tabs marked **new** do not exist yet. Overview, Your chances, Health check, Anchors and Documents stay.

| Tab | Contents | Status |
|---|---|---|
| Overview | Five-line plain summary, rule signal and reasons, timeline with anchor day and pre-open, **"of every ₹100" bar**, completeness line | Edit |
| **Business** | What it does in two sentences, products, customers, segments, capacity, industry, competitors, moat | New |
| **Financials** | Restated P&L, balance sheet, cash flow as tables, KPIs, 3-year trend charts, unit shown, page links | New |
| Health check | The checklist, grown from 30 to the full 45 plus extras | Edit |
| **Valuation** | RHP peer table, P/E at floor and cap vs peers (bar chart as in the PDF), P/B, EV/EBITDA, market cap, "why it could look expensive / cheap" | New |
| **Offer and promoters** | Fresh vs OFS, selling-shareholder table with WACA, pre/post shareholding, pledge, objects of the issue with ₹ and schedule, pre-IPO rounds, **lock-in calendar** | New |
| **People** | Board, key management, auditor, related-party deals | New |
| **Risks and legal** | Top-10 risk table, litigation by party and type with ₹, contingent liabilities, approvals, SEBI actions | New |
| Demand | Live subscription, **day-by-day chart**, "what it tells you / does not", applications | Edit (today inside Overview) |
| Your chances | Odds, calculator (built) | Keep |
| Anchors | Anchor book (built), plus tier and **expiry dates** | Edit |
| **After listing** | Listing price, returns vs Nifty, lock-in expiry countdown, whether the rules matched | New |
| **Study scorecard** | The 10-point scorecard, section 21 | New |
| **News** | Last 12 months with links | New |
| Documents | All filings with dates and hashes (built for RHP and anchor letter) | Edit |

Beginner mode shows Overview, Business, Financials, Valuation, Study scorecard and Your chances first; "Show advanced" opens the rest (section 16 item 8).

---

## 21. Study layer from the PDF: scorecard, Learn, About-GMP page

### 21.1 The 10-point study scorecard (per IPO, new tab)

The PDF's ten checks, each tied to evidence the app already finds or will find. **The user ticks Yes, not the app**: the PDF says to tick Yes only if you checked it in the RHP. The app shows what it found and the page, as a hint beside each tick box. The score is saved on the user's own device (like My applications).

| # | Check | What the app pre-fills as a hint | Who decides |
|---|---|---|---|
| 1 | I can explain the business in two sentences | The Business tab summary and the RHP's own description page | The user, in a free-text box. The app never fills this |
| 2 | Revenue grew in each of the last 3 years | Revenue by year from the checklist, with the pages | User ticks |
| 3 | Profit is growing, or losses are clearly narrowing | PAT by year | User ticks |
| 4 | Cash from operations is positive | CFO by year, CFO / PAT | User ticks |
| 5 | Debt looks manageable compared with peers | Debt / equity, net debt / EBITDA, interest cover, with peer figures when Phase 7 lands | User ticks |
| 6 | P/E is in line with listed peers, or the premium is explained | IPO P/E at floor and cap against the RHP peer table (Phase 7) | User ticks |
| 7 | A meaningful part is fresh issue, with specific uses | Fresh / OFS split, objects table, general-corporate-purposes share | User ticks |
| 8 | Promoters keep a meaningful stake; no large pledge | Post-issue promoter holding, pledge (Phase 7) | User ticks |
| 9 | I read the top risk factors and litigation; nothing threatens the core business | Top-10 risks and litigation table with links | User ticks |
| 10 | My reason is written down, and it is not GMP or a tip | None | The user, in a free-text box |

Score line: "Your score: x / 10. This measures how well you have studied the IPO, not whether to apply. Each 'No' is homework." Each "No" opens a plain-language question to answer. This framing is also the safest one legally for a public version (ground rule 4), because it reports study progress and never a verdict.

### 21.2 Learn section (new page `#/learn`)

Short guides, each with one rupee example, built from the PDF's structure and our own wording:

1. Why GMP was never the answer, and what SEBI said (the About-GMP page below).
2. How to study an IPO from its own documents: business, numbers, price, where the money goes, promoters, risks, in ten minutes.
3. Fresh issue vs OFS, with the PDF's worked example: a ₹1,000 crore issue with ₹850 crore OFS gives the company ₹150 crore.
4. Subscription: what it shows and does not (100x subscribed is demand, not quality).
5. How to apply safely: only through a SEBI-registered broker or your bank, ASBA or UPI, money is blocked not paid, never pay for "guaranteed allotment".
6. How the allotment lottery works (already in section 16 item 7).
7. SME IPOs: different rules, smaller, riskier (the skill and the PDF agree).
8. Self-test: the two questions above, with answers, plus more of our own.
9. "Write your reason": the sentence the scorecard asks for.

### 21.3 "About GMP" page (the content behind every GMP warning label)

Plain-language explainer: what GMP is, that it is off-exchange with no settlement guarantee, that SEBI advised intermediaries on 23 Nov 2026 to stop publishing it, why it can be manipulated, and what the app uses beside it (documents, subscription, anchors). Every GMP number in the app links here. Gating tests are in section 24.5.

---

## 22. New build phases (added 9 Dec 2026)

These come after the work already done (Phases 0 to 5 first part and rest, 4 partly). Estimates assume one person.

| Phase | Scope | Done when |
|---|---|---|
| **7. Valuation and offer detail** (2-3 weeks) | Groups D, F, H and the contingent / RPT rows of K: peer table, P/E, P/B, EV/EBITDA, market cap, pre-IPO placements, WACA, selling shareholders, shareholding pattern, pledge, objects table with schedule, lock-in calendar. The 14 missing checklist metrics (18.4). "Of every ₹100" bar. Walk the skills' lists into `phase7/skill-coverage.md` | Every stored prospectus shows every group D, F, H field or "not disclosed"; 50 hand-checked values at least 95% right; checklist reaches 45 |
| **8. Business, people, risks** (2-3 weeks) | Groups E, I, J and the rest of K: directors and management, promoter background, segments and geography, capacity, customers, subsidiaries, industry, approvals, top-10 risk table, litigation by party with ₹. Rules first; AI optional and only if it passes the hand check (the 3b trial did not) | Same exit test; groups E, I, J, K have zero empty fields |
| **9. Page restructure + study layer** (1.5 weeks) | The 13-tab layout (section 20), Financials tab with full statements, day-by-day subscription chart, anchor tier and expiry dates, timeline with anchor day and pre-open, scorecard, Learn, About-GMP page, completeness line | A new user can open any IPO and see all 13 tabs; scorecard saves locally |
| **10. After listing and lock-ins** (1 week) | Group O: per-IPO After-listing tab, lock-in expiry calendar across all listed IPOs, results-after-listing link, News (group Q) | Calendar lists every anchor and pre-IPO expiry of the last 90 days and the next 90 |
| **11. Verdict engine** (2-3 weeks) | Section 24.2 to 24.4: scoring, listing view and long-term view, reasons and "what would change it", verdict log, back-test, mode switches | Verdict shows on every open IPO with all fired rules; back-test table published with sample sizes; mode-gating tests pass |
| **12. GMP panel** (1.5 weeks, then 3 months of logging before any accuracy claim) | Section 24.1 and 24.3: manual entry, optional permitted source, observation log, panel with warnings, accuracy scoreboard, optional verdict input | GMP shows only in personal mode with its warning; every figure has source and time; accuracy table appears once 30 IPOs are logged |
| **13. SME board** (this is the old Phase 6, kept last) | As before, with the skill's cautions: small float, large lots, thin liquidity, SEBI's 2025 tightening, checked against current rules in Phase 0 | Same as phases 1 and 2 for SME |

Order (see also section 25.5, which puts a valuation-fix phase 7a first and an analysis-board phase 9a beside 7): 7, 8, 9 can partly overlap (9 needs the tabs' data, so each tab ships as its data lands). Verdict (11) needs Phase 7 data (valuation, pledge) to be complete, so it follows 7 to 9; a first version using today's signal inputs can ship earlier. GMP (12) is independent and can start any time. The old Phase 5b (hosting) and the public-launch gate (below) are independent of these.

**Public-launch gate (extended 9 Dec):** (1) legal opinion on SEBI research-analyst rules for a public version, **covering the Verdict and GMP specifically**; (2) NSE's terms for redistributing its data (carried forward from Phase 0; Chittorgarh stays a personal cross-check only); (3) our own disclaimers written, not borrowed from the PDF; (4) hosting (5b). Until (1) is cleared, `IPO_MODE=public` hides Verdict and GMP.

---

## 23. Risks added by this review

| Risk | Handling |
|---|---|
| Scope is large (about 135 fields per IPO, three RHP table layouts seen so far, 11 prospectuses analysed) | Rules and table parsers first, each group shipped with its own 50-value hand check; "Not disclosed in the RHP" is a valid answer, a wrong value is not |
| Directors, risks, business text need reading, and the free local models failed the trial | Rules and highlighted excerpts first. A hosted model only if it passes the hand check on 3 RHPs; until then these fields show the exact page and quote, labelled as such |
| The PDF's author is a SEBI-registered research analyst; copying their material would infringe and could imply their endorsement | Own wording, own disclaimers, no Markov name or registration number anywhere in the app |
| Verdict and GMP shown to the public before the legal gate | Mode switches default to personal; public mode hides both; CI test (section 24.5) |
| Peer P/E depends on the RHP's peer list, which companies choose | Show the RHP peers and the number of peers, plus the plan's own sector median where Phase 4 data allows, and say which is which |

---

## 24. Verdict and GMP: how we will build them (decision 9 Dec 2026)

You asked for both. Both are built, as separate layers on top of the evidence, with switches so the same code can run in two modes:

| | Personal mode (your laptop, default) | Public mode (other users) |
|---|---|---|
| Verdict | On | Off until legal gate 24.6 is cleared; users see signal facts and their own rule settings |
| GMP panel | On, always with the warning label | Off until 24.6 is cleared |
| Setting | `IPO_MODE=personal` | `IPO_MODE=public`, plus `IPO_PUBLIC_VERDICT=1` and `IPO_PUBLIC_GMP=1` only after the legal opinion |

Why the switches: SEBI's advisory (23 Nov 2026, per the PDF) is aimed at intermediaries and market participants publishing GMP, and recommending subscribe or avoid to the public needs SEBI registration. Showing them to yourself is a different position from publishing them to others, so the build keeps that line in code, not in a promise.

### 24.1 GMP: data

| Item | Design |
|---|---|
| **Source, step 1** | **Manual entry** on a small form (IPO, GMP in ₹, source name, time). No scraping risk, no terms problem. Works from day one |
| **Source, step 2 (optional)** | Fetch from a third-party GMP page only after Phase 0 style check of its terms and robots.txt. Chittorgarh's disclaimer already bars public or commercial use, so any fetched source is **personal mode only**, polite rate (every 3-6 hours, not every minute), stored as raw snapshot with URL and fetch time |
| **Never one number** | If two or more sources exist, show each, plus the median and the spread. A lone figure is labelled "single source" |
| **Table `gmp_obs`** | ipo, source, observed_at, fetched_at, gmp_rs (can be negative), issue_price_cap, implied_listing_price and implied_pct (both calculated by `calc.py`, not typed), entered_by (manual or collector), snapshot_id |
| **Staleness** | A figure older than 24 hours is greyed and says how old; older than 3 days is hidden from the verdict |
| **Excluded** | Kostak, subject-to-sauda and any "deal" rates: they describe tradable off-market contracts, not sentiment |

### 24.2 Verdict: structure

Two verdicts per IPO, kept apart (the skill's own point: the listing trade and the investment case are different questions):

| Verdict | Question | Labels |
|---|---|---|
| **Listing view** | How likely is a gain around listing, from demand and market conditions? | Strong / Moderate / Weak / Cannot judge |
| **Long-term view** | Does the business and price hold up on the documents? | Apply / Avoid / Wait for listing and 2-3 months of price history / Cannot judge |

And one combined headline, from a fixed table: **Apply (long term)**, **Apply (listing only)**, **Avoid**, **Wait for the last day** (before day-3 evening whatever the inputs, as the tracker says), **Cannot judge** (unreadable profit, lenders until their checks exist).

Every verdict shows: the headline, a confidence level (High / Medium / Low, from how much of the evidence was readable), the **reasons in plain words**, **what would change it** (for example "if QIB subscription passes 10x on the last day, the listing view moves to Moderate"), the study-scorecard progress as a separate line, and the disclaimer.

### 24.3 Verdict: inputs and scoring (all code, no AI)

| Input | Feeds | Source in this plan |
|---|---|---|
| Mandatory gates (profit, revenue growth, no Red on auditor, promoter fraud or regulatory action, related-party debt repayment) | Long-term | Sections 4 and 7 |
| Checklist score and Red / Amber counts (grows from 30 to 45 items in Phase 7) | Long-term | Section 4 |
| Valuation: IPO P/E at cap against the RHP peer median and own median, pre-IPO round against issue price | Long-term | Phase 7 |
| Promoter: post-issue stake, pledge, OFS share, WACA | Long-term | Phase 7 |
| Demand: QIB, NII and retail subscription at close, with the skill's reading rules (high QIB is most informative; high NII with weak QIB is fragile; high retail with weak QIB has poor listing odds) | Listing | Phase 2, thresholds in `settings.json` |
| Anchor quality (share of book from mutual funds, insurers, long-only foreign funds) | Listing | Phase 9 |
| Market: Nifty 5- and 20-day trend, last 10 listings' average, same-sector listings | Listing | Phases 4 and 11 |
| Supply to come: anchor 30- and 90-day expiries, pre-IPO lock-ins | Long-term and listing (small) | Phase 10 |
| **GMP** | Listing only, **off by default** | 24.1. Switch `use_gmp_in_verdict` in settings. When on, it moves the listing view by at most one step, never changes the long-term view, and appears in the reasons as "Unofficial GMP of ₹x (source, time) pushed the listing view up/down" |

Scoring: each input gives points under thresholds you can edit; the listing and long-term scores map to labels through a fixed table in `settings.json`; gates override the score (a failed gate caps the long-term view at Avoid). Same inputs always give the same verdict. Worse inputs never improve a verdict (a test checks this for every input).

### 24.4 Verdict and GMP: evidence and honesty

- **Back-test the verdict.** Phase 4 holds 279 issues with listing and later prices. The listing view is back-tested on those (demand and market inputs exist for them). Report, per label: number of issues, share listed above issue price, median day-1 and 3-month return against Nifty. The long-term view cannot be back-tested yet because old issues have no checklist; Phase 11 runs the checklist on a sample of about 40 older prospectuses so there is at least a first table, shown with its small sample.
- **Verdict log.** Every change is saved with time, the rules that fired and the settings hash, never edited afterwards. After listing, the review page compares each verdict with the result. A Telegram alert goes out when a verdict changes.
- **GMP scoreboard.** From the first day we log, compare each IPO's last GMP-implied listing price with the actual listing price. Show the error per IPO and overall once 30 IPOs are logged (roughly 2-3 months at 5-15 mainboard issues a month). Until then the panel says "no accuracy record yet". No history exists to back-test GMP earlier, and we will not invent any.
- **Label rules.** GMP: always "Unofficial, unverified, unregulated (SEBI, 23 Nov 2026)" with a link to the About-GMP page. Verdict: always "Rule-based verdict from the app's rules, not investment advice. A listing gain is never guaranteed." No countdown timers and no "hot IPO" wording, as in section 17.4.

### 24.5 Build steps and tests

1. **Settings and modes:** `IPO_MODE`, `IPO_PUBLIC_VERDICT`, `IPO_PUBLIC_GMP`, `use_gmp_in_verdict`, thresholds. One function `feature_on(name)` that every route and page uses.
2. **Verdict engine:** `backend/engines/verdict.py` on top of `signal.py`; `GET /api/ipos/{symbol}/verdict`; verdict log table; Overview card and Telegram alert.
3. **GMP module:** `backend/collectors/gmp.py`, table `gmp_obs`, `POST /api/gmp` (manual entry), `GET /api/ipos/{symbol}/gmp`, panel on the Demand tab (collapsed behind the label), scoreboard on the History page.
4. **Tests:**
   - Gating: in public mode with flags off, no API response, database export or page text contains a verdict label or a GMP figure; in personal mode both appear with their labels.
   - Golden cases: each verdict label has at least two fixed IPOs with expected output.
   - Monotonic: improving any single input never lowers the verdict.
   - Reproducible: same inputs and settings give the same verdict.
   - GMP: figure is always shown with source, time and warning; a single-source figure is labelled; stale figures are greyed; implied percentage matches `calc.py`.
   - The existing "GMP is never used" comment and test are replaced by "GMP is used only where 24.3 says".
5. **Phases:** Verdict is Phase 11, GMP is Phase 12 (section 22). A first Verdict from today's signal inputs can ship before Phase 7 data is complete, marked "Provisional: valuation and promoter checks not available yet".

### 24.6 Public-launch gate for Verdict and GMP

Before `IPO_PUBLIC_VERDICT` or `IPO_PUBLIC_GMP` is ever turned on for other users: written legal opinion on (a) whether publishing the Verdict needs SEBI Research Analyst or Investment Adviser registration for this app, (b) whether showing GMP to users conflicts with SEBI's advisory and what disclosure is needed, (c) the terms of any GMP source used. If the answer is "registration needed", the options are to register, to keep the Verdict personal-only, or to show users only their own rule settings. That decision stays with you.

---

## 25. Analysis-first dashboard, and the design agent's limits checked against real prospectuses (9 Dec 2026)

Direction from you: the dashboard should be an **analysis tool**, not a subscription tracker. Subscription stays as one panel. The question the home page answers becomes "which of these IPOs is worth studying, and why", not "how many times is it subscribed".

### 25.1 What the design agent delivered (recorded)

- Top bar now has Past IPOs; footer links Discover, Watchlist, Past IPOs, Plan my money, My applications, Signal settings.
- **Financials tab** (`GET /api/ipos/{symbol}/financials`, `backend/engines/financials.py`): market value at the top of the band, P/E, P/B, price-to-sales; revenue and profit chart; table of revenue, EBITDA, profit, net worth, borrowings, cash flow with year-on-year growth; key ratios.
- **Demand & market tab** (`GET /api/ipos/{symbol}/technicals`): bidding trend chart, this IPO's demand against 314 past issues, Nifty trend and last 10 listings' average.
- **Overview** shows a "What you are paying for" valuation snapshot.
- Its stated limits: no peer comparison; P/E not confirmed right; absurd cash-conversion numbers hidden; lenders get statements only; figures come from automated reading.

### 25.2 Real-data check of those limits

Method: the app's valuation was run for every analysed prospectus (16 in `data/ipo.db`), then compared with what the prospectus itself prints in its "Basis for Offer Price" pages (page numbers in the stored page cache). Nothing here was estimated from outside the stored documents.

**A. EPS against the prospectus (the input to P/E).** The app works out EPS on post-IPO shares, so it is converted back to the pre-IPO basis (EPS × shares after ÷ shares before) and compared with the printed FY26 diluted EPS.

| IPO | App, converted to pre-IPO basis | Printed in the prospectus (basic / diluted) | Gap vs diluted |
|---|---|---|---|
| Encube | 14.33 | 14.38 / 14.36 (p. 140) | -0.2% |
| Foodlink | 5.57 | 5.58 / 5.48 (p. 180) | +1.6% |
| Integris | 26.92 | 27.16 / 27.03 (p. 171) | -0.4% |
| Milestone Gears | 3.73 | 3.72 / 3.72 (p. 143) | +0.3% |
| Veritas Finance | 25.16 | 25.17 / 24.99 (p. 137) | +0.7% |
| Prismoyo (Oravel) | 0.66 | 0.68 / 0.63 (p. 330) | +4.8% |
| Travelstack | 2.95 | 3.05 / 2.86 (p. 164) | +3.1% |
| TMC Transformers | 13.51 | 14.11 / 14.05 (p. 158) | -3.8% |
| Monomark | 3.76 | 3.84 / 3.84 (p. 136) | -2.1% |
| **Fibe** | **7.62** | **8.60 / 8.05 (p. 173)** | **-5.3% (-11% vs basic)** |
| **Swara Baby** | **3.91** | **4.24 / 4.24 (p. 175)** | **-7.8%** |
| Gujarat Victory, Matangi, Mehta Hitech, Lalbaba, Atomberg | not checked: no printed EPS row found by the check | | |

**Result: 9 of 11 checkable IPOs within 5% of the printed EPS; 2 are off by 5 to 8% (Fibe, Swara); 5 could not be checked.** The small gaps are expected (the prospectus divides by weighted-average shares over the year, the app by shares in issue); the two larger ones need a hand look at the share count. Monomark's net worth also reconciles: the prospectus prints NAV ₹16.91 per share (p. 137) and the app's inputs give ₹16.92.

**B. The P/E the app shows is not the P/E the prospectus and its peer table use.** The app divides the post-IPO market value by last year's profit. A prospectus (and the peer P/Es in it) divides the price by the diluted EPS, which ignores the new shares. For issues with a large fresh issue the two differ a lot:

| IPO | Price at cap | App P/E | Prospectus-method P/E (cap ÷ printed diluted EPS) | App is higher by |
|---|---|---|---|---|
| Encube | 657 | 45.8 | 45.8 | 0% (all OFS) |
| Travelstack | 175 | 63.8 | 61.2 | 4% |
| Integris | 473 | 19.6 | 17.5 | 12% |
| Prismoyo (Oravel) | 13 | 23.1 | 20.6 | 12% |
| Foodlink | 191 | 40.9 | 34.9 | 17% |
| TMC Transformers | 642 | 53.3 | 45.7 | 17% |
| Fibe | 179 | 26.4 | 22.2 | 19% |
| Veritas Finance | 351 | 16.7 | 14.0 | 19% |
| Swara Baby | 111 | 33.6 | 26.2 | 28% |
| Milestone Gears | 222 | 83.5 | 59.7 | 40% |
| Monomark | 65 | 24.1 | 16.9 | 42% |

Neither method is wrong, but **showing one number with the label "P/E" invites a wrong comparison**: a user who sets the app's 83.5 for Milestone Gears next to a peer's 40 is comparing two different things. Fix in 25.3.

**C. P/B.** Monomark agrees with its printed NAV. **Integris does not**: the prospectus prints NAV ₹363.77 per share (p. 173), which at the ₹473 cap is about 1.3x book, while the app shows 2.0x. The two use different share counts (the prospectus' weighted-average count versus shares in issue plus the fresh issue). One of them is misreading the share base. Treat the app's P/B as **unconfirmed** until this is traced by hand.

**D. Valuation refused.** Atomberg's share count read as 515,251,381, which does not fit its net worth, so the app correctly hides value ratios. The check works; the underlying share-count read for that prospectus is still wrong and should be fixed. Lalbaba shows no P/E or EPS and only 2 of the ratio rows (68 verified facts, against 105 to 165 for the others): its statements are only partly read.

**E. The cash-conversion-cycle filter hides a data fault; it does not fix one.**

| IPO | Stored values (days) |
|---|---|
| Gujarat Victory | cash conversion cycle 2,760 / 354 / 803; DIO -1,801 / -1,123 / -3,180; DPO -4,545 / -1,458 |
| Monomark | cash conversion cycle 858 / 381 / -1,033; DIO -13,342 / 5,457 / 6,066; DPO -14,156 / 5,116 |
| Atomberg | cash conversion cycle 2,196 / 2,131 / 1,566; DIO 2,381 / 2,145 / 1,575 |
| Integris (for comparison, sensible) | cash conversion cycle 160 / 141 / 141; DIO 123 / 108 / 131; DPO 78 / 69 |

For these three the inventory or payables line was read wrongly (negative days cannot be real). The page now hides the cycle when any year is above 730 days. Of the 14 non-lender prospectuses, 6 show no cycle: 3 hidden as absurd (Atomberg, Gujarat Victory, Monomark) and 3 where it was never worked out (Lalbaba, Prismoyo, Travelstack, no inventory or payables rows were found). The bad DIO and DPO rows are still in the stored results and anything that reads them later would pick them up. The hide is a stopgap, not a cure.

**F. Lenders.** Fibe and Veritas Finance get statements only (no ratios), as stated. But the page still shows them **price-to-sales (4.29 and 3.13)**, which is not a meaningful measure for a lender, and the lender-specific figures that matter (gross and net NPA, capital adequacy, assets under management, net interest margin, cost to income) are not read at all.

**G. Automated reading.** The 98% hand check (54 of 55, `phase3/handcheck.md`) covers the statement lines, not the new valuation inputs (share count before the IPO, fresh-issue size, face value). Those are only guarded by the "share count fits net worth" test. Section 25.2 A is the first check of them and found 2 of 11 off by more than 5%.

### 25.3 What we will do about each limit

| Limit | Fix | Done when |
|---|---|---|
| No peers | The prospectus **does** print a peer table with real figures. Example, Integris p. 174 (revenue is in the table's own unit, not yet converted): Poly Medicure (price ₹1,636.80, P/E 51.55, revenue 18,752.59, EPS 31.79 / 31.75, RoNW 10.57%, NAV 300.80) and Laxmi Dental (price ₹189.67, P/E 36.06, revenue 2,778.58, EPS 5.27 / 5.26, RoNW 12.00%, NAV 43.95), against the company's own row (EPS 27.16 / 27.03, RoNW 7.47%, NAV 363.77). So Integris at 17.5x (prospectus basis) sits well below both peers; the app's 19.6x does too, but the gap is not the same size. Parse that table in Phase 7 (names, revenue, EPS, P/E, RoNW, NAV, peer price date), show peers beside the IPO, and state the peer price date because those prices are fixed on the day the prospectus was drafted. Until then the page keeps its "compare with listed companies yourself" text | 15 of 16 stored prospectuses show their peer table, 50 hand-checked cells at least 95% right |
| P/E unconfirmed, two bases | Show **two named numbers**: "P/E on the prospectus basis (price ÷ diluted EPS), comparable with the peer table" and "P/E on post-IPO value (includes the new shares)". The first is the default. **Cross-check every IPO against the printed diluted EPS and hide the P/E if the gap is above 5%**, with the reason (this would hide Fibe and Swara today until their share counts are fixed) | The check runs for every IPO; the 5 unchecked ones either pass or say why they cannot be checked |
| P/B disagreement | Trace Integris by hand (shares used by the prospectus' NAV versus shares in issue). Compute book per share from the printed NAV where the prospectus gives one and show the app's own figure only when they agree within 5% | Integris resolved; the rule is in the test suite |
| Cash cycle hidden | Fix the cause: for the three bad runs, find which inventory and payables lines were taken, tie inventory and payables to the balance-sheet totals, and reject any DIO or DPO that is negative or above a sane bound **at calculation time**, so bad numbers are never stored. Keep the page-level hide as a second guard | Gujarat Victory, Monomark, Atomberg show a believable cycle or "not readable", with no bad values left in the stored results |
| Lenders | Show P/B, RoE, RoA and the lender KPI table (GNPA, NNPA, capital adequacy, AUM, net interest margin, cost to income) read from the prospectus' key-metrics pages; hide price-to-sales for lenders now | Fibe and Veritas show lender KPIs with page links |
| Automated reading risk | Extend the hand check to the valuation inputs (shares before, fresh issue, face value, EPS, NAV) for all 16 prospectuses, 95% bar | `phase3/handcheck.md` gets a valuation section |

The Financials tab also keeps one visible sentence for users: "Read from the offer document by code and checked against its page. Verify against the offer document", with the page numbers shown beside each figure.

### 25.4 Analysis-first dashboard: what changes

The five-tab IPO page and the calendar home stay, but the **home page becomes an analysis board** and the IPO page opens on analysis.

| Piece | What it shows | Data source (already in the plan unless marked new) |
|---|---|---|
| **Analysis board (new home view)** | One row per open and upcoming IPO with the analysis, not the bids: checklist score and R/A/G counts, 3-year revenue growth, profit trend, cash from operations vs profit, debt, valuation on the prospectus basis against the peer median, demand rank against 314 past issues, anchor quality, and the verdict (personal mode, section 24). Sortable and filterable. Subscription is one column, not the page | Checklist, financials, Phase 7 peers, Phase 4 history |
| **Compare** (new) | Choose 2 to 4 IPOs and see them side by side: growth, margins, debt, cash conversion, P/E on the prospectus basis, promoter stake after the IPO, fresh vs OFS | Same as above |
| **Screener** (new) | Filters such as "profitable in all three years", "fresh issue above 50%", "P/E below the peer median", "no Red flag" | Same as above |
| **IPO page opens on Analysis** | A "In five lines" summary and the **valuation card with both P/E bases and the peer chart**, the checklist, then the financial trend charts. Bidding and odds move into their own "Demand and odds" tab | Section 20 |
| **Market analytics page** (extends Past IPOs) | Distribution of listing gains, subscription against listing return (scatter over the 279 issues with prices), results by issue size and by sector, how often strong demand actually led to gains (the 14.3% / 79% figures from Phase 4, drawn as charts with sample sizes) | Phase 4 data |
| **Trend charts** (new) | Revenue, EBITDA and profit margin, cash flow, debt and ROCE as lines across years and the stub period, with the RHP page on hover | Financial series already built |
| **Sector and peer view** (new) | Where the IPO sits against the RHP's own peers on growth, margin, RoNW and P/E | Phase 7 |

**Principles for the analysis board:** every column links to its evidence; a column that cannot be filled shows "Not readable" with the page to read, never a guess; no number is shown unless it passed its cross-check (25.3). The board's default sort is the checklist score, and the verdict column appears only in personal mode.

### 25.5 Phases added or reordered

| Phase | Scope | Done when |
|---|---|---|
| **7a. Make the valuation trustworthy** (1.5 weeks, first) | Section 25.3: two P/E bases with the printed-EPS cross-check, P/B trace, share-count fixes (Atomberg, Fibe, Swara, Lalbaba), cash-cycle root cause, lender KPIs and no price-to-sales for lenders, valuation hand check | All 16 prospectuses either pass the EPS cross-check or show why not; no negative or absurd days stored |

**7a status (9 Dec 2026): done except lender KPIs and the Lalbaba P&L read.** Two named P/Es with a three-level printed-EPS check (within 5% ok; 5–25% shown with a note; above 25% hidden) are live; 11 of 16 match, 4 differ by 5–8% (shown, noted), 1 not compared (Lalbaba), none hidden. Cost-of-goods label fix plus a calc-time guard removed the absurd days. No price-to-sales for lenders. Integris P/B: printed NAV is on a pre-bonus year-end share count, so the app's own P/B stays. Detail in `phase3/handcheck.md`. Moved to Phase 7: lender KPIs (GNPA, NNPA, CRAR, AUM, NIM, cost-to-income), Lalbaba P&L labels, peer table.

**Phase 7, first slice (9 Dec 2026): done.** (1) The prospectus' own peer P/E summary (high, low, average or composite) is read for 13 of 17 issues and 4 are recorded as having no comparable peers; the card shows where the issue's P/E sits against it. (2) Lender measures (GNPA, NNPA, CRAR, AUM, NIM, cost to income) are read for the 3 lenders and shown as printed. (3) InCred Holdings, the largest open issue, had no financials because its statements print no column dates; fixed. (4) 'Profit / (Loss) after Tax' wording now read as profit. Still to do in Phase 7: peer names with their EPS and RoNW rows, pre-IPO rounds and WACA, pledge, ESOP, contingent liabilities, capacity use, the 15 extra checklist items, the skill-coverage table; Lalbaba's profit line is still not read.

**Phase 7, second slice (10 Dec 2026): done.** WACA (what primary and secondary buyers paid in the last 18 months, or the last five transactions when there were none), shown against the top of the band, read for 13 of 17; promoter pledge read for 14 of 17, with Atomberg flagged as having pledged promoter shares. Remaining after this slice: see the third slice below.

**Phase 7, third slice (10 Dec 2026): done.** Three more lines on the valuation card, each with its prospectus page. Contingent liabilities (claims and guarantees not on the balance sheet) with the total as a share of last year's net worth, read for 17 of 17 (a warning shows above 25%: Atomberg 145% on indirect-tax disputes, Fibe 182% mostly a guarantee for its own lending subsidiary). Employee stock options still to be exercised as a share of the shares before the IPO: read for 7, "no scheme" for 6, Veritas has five schemes so no total is shown, Foodlink, Monomark and Prismoyo not read. Capacity use is shown only where a clear percentage row with three or more periods is printed (Atomberg, Matangi); it is plant-by-plant in most prospectuses, so most pages say nothing rather than guess. Remaining in Phase 7: WACA for Fibe, Gujvictory, Milegears, Prismoyo; pledge for Fibe, Veritas, Mehta; peer names with EPS and RoNW; ESOP for Foodlink/Monomark/Prismoyo; capacity use for the rest; the extra checklist items (30 to about 45); the skill-coverage table; Lalbaba's profit line.
| 7. Valuation and offer detail | As in section 22, now building on 7a: parse the prospectus peer table first | As before |
| **9a. Analysis board, compare, screener, trend charts, market analytics** (2 weeks, after 7a and part of 7) | Section 25.4 | A user can rank open IPOs by analysis, compare any two, and filter by rule without opening bidding data |
| 9. Page restructure + study layer | Unchanged, except the IPO page opens on Analysis (25.4) | As before |

Order: 7a, then 7 and 9a together (the board needs peers and the cross-checks), then 8 and 9. Verdict (Phase 11) reads the same cross-checked numbers.

## 26. Next phase: peer comparison in detail, following the money, and future plans (10 Dec 2026)

Asked for: "Top 5 peer comparison in same industry", "end goal: where the money goes after the company raises it", and the future plans written down. Today's state, so the plan starts from the truth: the page shows only the prospectus' own peer P/E range (highest, lowest, average) and where the issue sits against it. It does not show peer names, peer figures, peer prices or demand. The objects-of-the-offer table is read and checked (fresh issue against offer for sale, general-corporate-purposes share, loans from related parties), but nothing follows the money after listing.

### 26.1 Phase 7b: Top 5 peers in the same industry, in detail (about 2 weeks, right after the rest of Phase 7)

**What the user sees.** A "Peers" block on the Valuation tab and a full page behind it: this issue and up to five listed peers side by side, one column per company.

| Row group | Rows | Where it comes from |
|---|---|---|
| Size | Revenue, profit after tax, net worth, market value | Prospectus peer table (printed, with its date and unit) for the peer's own figures; the app's own statements for this issue |
| Growth | Revenue and profit growth over the years the peer table prints | Peer table, or the peer's own latest results when we have a live source |
| Quality | Operating margin, return on net worth, return on capital, debt to equity | Peer table where printed; otherwise from the peer's filed results (later step) |
| Value | Price, P/E on the prospectus basis, P/B, price to sales, dividend yield | Prospectus table (as on its printed date) first; live price from a quote source second |
| Position | Rank of this issue among the six on each row, premium or discount to the peer median and to the closest peer | Computed |
| Demand | How the market treats this industry: subscription and listing gain of the last same-industry IPOs, and (later) the peer stocks' own volume and delivery trend | Our own Phase 4 history first; external feed later |

**How we pick the five.** The prospectus names the peers; the company chooses them, so the list can flatter. Rules, in order: (1) start with the prospectus' peers and keep the ones that are listed; (2) where there are more than five, rank by closeness of revenue to this issue's revenue and by the same business line, and keep five; (3) where fewer than three are named, or the prospectus says there are none (Atomberg, Foodlink, Swara, Travelplus today), add listed companies of the same industry tag, chosen by a maintained industry-to-peers list we curate and show as "our pick, not the company's"; (4) always show which peers are the company's and which are ours, and how many the company named; (5) never show a peer without its source and date.

**Build steps.**
1. Parse the prospectus peer table into rows: name, face value, price date, revenue, EPS basic and diluted, P/E, RoNW, NAV. Handle each prospectus' unit (million, lakh, crore), consolidated against standalone, and the page where it sits. Hand check against all 17 prospectuses, as in Phase 7a. Done when every printed peer row matches the page.
2. Industry tag for every issue (the `sector` column exists but is coarse): a fixed list of about 40 industries, set from the prospectus' industry section and the peer names, shown on the page and used for the next step.
3. Same-industry demand: the last 10 IPOs of the same industry from Phase 4 history with subscription by category, listing gain and gain after 30 days; shown as a small table and a line "this industry's last 10 issues listed at +x% on average". Uses data we already hold.
4. Live peer prices and results: choose one quote source (NSE or BSE end-of-day, with Yahoo as a check), map each peer to its listing code, refresh once a day, show the date beside every number, and say "as printed in the prospectus on <date>" until the live feed is trusted. This step needs a source decision before it starts.
5. Peer stock demand: delivery percentage and volume trend for the five peers over 3 months. Later, and only if step 4's source gives it cleanly.
6. UI: comparison table with the issue highlighted, a rank bar per row, a "company's peers" against "our pick" tag, and a plain sentence on top ("on growth it is first of six; on valuation it is second most expensive").

**Rules.** Same as 25.4: a number that cannot be read shows "Not readable" with the page, never a guess; mixed units or mixed years are converted or labelled, never silently compared; the comparison never says buy or avoid, the Verdict (Phase 11) reads it.

**Done when.** For the 17 issues in the database, each shows five peers or the reason it cannot (with a link to the page), every peer figure matches the prospectus page, the industry tag is set, and the same-industry demand table shows at least five prior issues where we have them. Live prices are a separate, later tick.

**Risks.** Peer lists chosen by the company; peers with different financial years (we label the date, we do not adjust); peers that are foreign or unlisted (shown, no price); lenders compared on different measures (GNPA, CRAR, price to book rather than P/E), so lenders get their own row set.

### 26.2 End goal: where the money goes after it is raised (Phase 10, with part of it earlier)

The question an investor really asks is "who gets my money and what does it do". Today we show the split and the objects. The end goal is to follow the rupee from the offer to the company's books and to say whether the company did what it promised.

**Step A, before listing (mostly built, to be finished in Phase 7).** A money map for each issue: gross offer size; how much goes to the company (fresh issue) and how much goes to selling holders (offer for sale), with names and amounts; issue expenses; net proceeds to the company; each object with its amount, its percentage of net proceeds, and its year-wise deployment schedule; the share that is "general corporate purposes" (flag above 25%); money used to repay loans, split into loans from promoters or related parties against bank loans; money already spent before the issue (bridge loans, "deployed so far" with the certificate date). Sentences in plain words, for example "Of every ₹100 you put in, ₹62 reaches the company and ₹38 goes to existing shareholders". Hand check against the objects table of every prospectus.

**Step B, after listing (new, Phase 10).** Listed companies must file a quarterly monitoring-agency report on the use of issue proceeds (for issues above ₹100 crore) and a statement of deviation, on the exchanges. The plan: pick up that filing for each listed issue, read the amounts actually used per object and per quarter, show the planned against the actual, and show the unused balance and where it is parked (fixed deposits, mutual funds). Alerts: money used on a purpose that is not in the objects, large deviation, delay beyond the schedule, repayment of related-party loans. A "money trail" bar per issue: planned, spent, parked, diverted.

**Step C, the long view.** For past issues, did the stated object produce the result the prospectus promised (capacity added, branches opened, debt reduced, return on capital after two years). Shown as a short scorecard on the Past IPOs page, and fed back into the Verdict as a track record of the company's management and of the lead managers.

**Data and risk.** Step B depends on a stable exchange filing feed and on parsing varied PDF formats, so it starts with one exchange and the top issues by size; each figure shows its filing and date; a filing we cannot read says so. Nothing here is advice.

### 26.3 Future plans (after Phase 12, in the order we expect to build them)

| Order | Item | Why | Depends on |
|---|---|---|---|
| 1 | SME IPOs (Phase 13) | The same analysis with SME rules: smaller books, lot sizes of ₹1 lakh and above, different peers, higher risk flags | Phases 7 to 9 stable |
| 2 | Alerts and reminders by email or phone message: opens today, price band announced, anchor lock-in expiry, allotment out, listing | Keeps users returning without opening the app | Existing reminders, a sending service |
| 3 | Portfolio view for IPO holdings: cost, listing price, gain, lock-in dates, tax on gain | Closes the loop after allotment | Phase 10 listing data |
| 4 | Back-tested Verdict track record shown publicly, with hits and misses | Trust: show how the checklist scored the 279 past issues | Phase 11 |
| 5 | Subscription and listing-day predictor with stated error bars | Helps with the demand question; always labelled an estimate | Phase 4 history, Phase 12 GMP |
| 6 | Broker hand-off: pre-fill the application details, deep link to the user's broker | Cuts the last step, never places a bid for the user | Broker partnerships |
| 7 | Hindi and other languages | Removed from the plan on 9 Dec at the owner's request; keep out unless asked again | None |
| 8 | Follow-on offers, rights issues and buybacks using the same readers | Same documents, same method | Phase 7 readers |
| 9 | Industry pages: one page per industry with its listed companies, valuation range, recent IPOs, demand history | Grows from the peer work in 26.1 | 26.1 steps 2 to 4 |

**Order of work from here.** Finish Phase 7 (WACA and pledge gaps, peer names and ratios, checklist items, skill-coverage table, Lalbaba) with 26.1 steps 1 to 3 as its closing part; then Phase 8 and 9a; 26.2 Step A joins Phase 7's closing work, Step B and C ride on Phase 10; Phase 11 and 12 read all of it; future plans after that. Live peer prices (26.1 step 4) are built, on Yahoo Finance delayed quotes; see the 26.1 status below.

**26.1 status (updated 10 Dec 2026): steps 1 to 6 are built; only our own peer picks are open.** Step 1: the prospectus peer table is read into named rows for all 13 issues that name peers (62 rows; 57 pass the price over P/E equals diluted EPS check, none fail, 5 cannot be checked); Atomberg, Foodlink, Swara and Travelplus say there are no comparable peers and show nothing else. Step 2: an industry tag for each analysed issue. Step 3: same-industry demand from past issues, on a hand-kept seed file. Step 4: live peer prices. Step 5: peer price and volume trend (delivery percentage is not available). Step 6: the Peers tab. Peer counts are what the companies named (Gujvictory 1, Integris 2, Mehta Hitech 2, Matangi 3), so those comparisons are thin and the page says so. Still open from 26.1: our own picks where fewer than three peers are named; peers' own results (profit, net worth, growth, debt, dividend yield); a wider industry seed file (7 of 40 are "Other"). Detail for each step follows in the status paragraphs below.

**26.1 step 2 status (10 Dec 2026): done for the 17 analysed issues; blocked for past issues on a data source.** Every analysed issue now carries one industry tag from a fixed list of 16 (lenders are set by the analysis run's own lender flag; the rest by rules over the company name, the peers the prospectus names and the company's own business sentences, so boilerplate about banks and loans cannot make a manufacturer a lender). Tags: Milegears, Mehta Hitech, TMC, Monomark and Lalbaba (engineering and capital goods or infrastructure), Encube and Integris (pharma and healthcare), Fibe, InCred, Veritas (lenders), Prismoyo and Travelplus (travel), Matangi (auto parts), Gujvictory (metals), Atomberg, Foodlink and Swara (consumer). The tag shows on the Valuation card, labelled as our own.

**26.1 step 3 is blocked, with a decision needed.** The same-industry demand table needs an industry for each of the 586 past issues (279 with listing prices), and the app holds none: NSE's calendar and history feeds carry no industry field, and NSE's per-company quote page, which does, returns 403 without a browser session. Options, in order of cost: (a) classify past issues by company name only, labelled "by name", rough and with many "Other"; (b) a seed file of symbol to industry that we keep by hand for the past issues that matter (the last 40 listed, for example), growing over time; (c) a licensed or free data source chosen by the owner. We do not get around the exchange's block.


## 27. Financial performance and risk, in detail (10 Dec 2026)

Asked for: profit, revenue and EBITDA for at least the past three years, and risk. Both are called missing. This section records what is actually there, what the research says a complete view contains, and the build plan. Two phases are added: **7c Financial performance** and **8a Risk**, with 8a pulled forward ahead of the rest of Phase 8.

### 27.1 What the app shows today (checked in the code, 10 Dec 2026)

| Area | Today | Gap |
|---|---|---|
| Revenue, EBITDA, profit after tax | Financials tab: table of every year and half-year the prospectus gives (three full years plus the stub period), year-on-year growth, revenue CAGR. EBITDA is derived (profit before tax + finance cost + depreciation - other income), shown in rupees crore | No charts; no margin trend (gross, EBITDA, net) shown beside the numbers; no plain sentence ("sales grew 31% a year, margin fell 4 points"); stub period not compared with the same period a year earlier; EBITDA definition the company uses is not shown beside ours |
| Ratios | 10 ratios (EBITDA margin, net margin, ROE, ROCE, debt to equity, interest cover, net debt to EBITDA, cash from operations vs profit, days to collect, cash cycle) | No quality-of-earnings view, no returns breakdown, no balance-sheet strength block beyond three debt ratios, no per-share series |
| What drives the numbers | Nothing | No segment, product, geography or customer split; no management's own explanation of why revenue or margin moved; no company-disclosed KPIs |
| Lenders | GNPA, NNPA, CRAR, AUM, NIM, cost to income as printed (3 lenders) | No net interest income, pre-provision profit, credit cost, return on assets, funding mix or maturity gaps |
| Risk | Health check counts, a few text checks (litigation counts, SEBI, defaulter, auditor), contingent liabilities with % of net worth, promoter pledge | No risk-factor table at all; litigation has counts but no rupees by party; no related-party transactions; no approvals; no governance block |

So the three-year numbers exist but are shown as a bare table. The risk side is the larger gap.

### 27.2 What the research says (and how far it can be trusted)

Sources are mostly broker guides and law-firm notes; none gives numeric thresholds, so every threshold below is **our own proposal, labelled as a rule of thumb, adjustable by the user**, not an industry standard.

- **Three years is the rule, not the ceiling.** SEBI's ICDR rules require restated financial information for the last three financial years plus the interim (stub) period, and the key performance indicators must cover the same periods, be confirmed by the audit committee, and include everything disclosed to investors in the three years before filing. Group restructurings are reflected across all three years. So the prospectus always carries 3 years plus a stub; showing less than that is a gap in our page, and showing more needs the industry report or annual reports (later).
- **The basis for the offer price carries comparisons already.** Where there were recent transactions the prospectus gives the weighted average cost of acquisition and compares KPIs and ratios for the same three years; otherwise the last five transactions in three years. (Built for WACA; the KPI comparison is not yet read.)
- **Analysts' core checks:** revenue and profit trend across years, margin direction, debt, cash flow next to profit (profit that does not turn into cash needs an explanation: unpaid customers, stock build-up, working capital), return on equity and capital, peer comparison, valuation.
- **Quality of earnings:** separate repeating profit from one-offs; be wary of "adjusted" EBITDA that hides recurring costs; compare cash from operations with profit; look at receivable and payable ageing and the cash cycle; check what share of profit is other income; a spike in performance just before the issue is a flag in its own right.
- **Concentration and related parties:** any single customer above about 10% of revenue deserves a look (not automatically bad); related-party dealings are normal but risky when money flows from the company to promoter-linked entities; check terms and size against revenue.
- **Risk factors:** the ICDR disclosure schedule (Schedule VI, Part A, point 5(G)) sets minimum content and asks issuers to prioritise the most material risks in a top-10 list. Good risk factors are specific: they say what the risk is, why it applies to this company and how it could hit operations or results; imprecise or misplaced ones draw SEBI observations. The offer document covers internal and external risks.
- **Red-flag lists agree on:** recurring losses, sharp revenue swings, fast-rising debt, qualified auditor remarks, customer concentration, unclear use of proceeds, promoter dilution, high management pay, related-party leakage. These are prompts for a closer look, not proof.

Limits of the research: the regulation text itself was not read, only commentary; litigation disclosure rules (which sit in other parts of the schedule) were not found. Before the Risk phase starts, read the current ICDR text for the litigation and risk-factor items, and the stock exchanges' materiality policy wording each prospectus quotes.

### 27.3 Phase 7c: Financial performance page (about 2 weeks, after the rest of Phase 7)

A "Performance" section on the Financials tab, three full years plus the stub period always, older years when the prospectus gives them. Every number has its page; a number that fails a cross-check is hidden with the reason, as in 7a.

| Block | What it shows | Source |
|---|---|---|
| **Scorecard** | Revenue, gross profit where printed, EBITDA, EBIT, profit before and after tax for each year and the stub, with year-on-year change, three-year CAGR and the stub against the same stub a year earlier. One plain sentence on top: "Revenue grew X% a year; EBITDA margin moved from A% to B%; profit grew Y%." | Restated statements (built) plus new derived rows |
| **Charts** | Bars for revenue, EBITDA, profit; lines for gross, EBITDA and net margin; one tap to the numbers. Stub bars are labelled "6 months, not annualised" | Same |
| **Margin bridge** | What moved the EBITDA margin: raw materials, employee cost, other expenses as a share of revenue, year by year | Expense lines of the statement |
| **Quality of earnings** | Cash from operations against profit and against EBITDA; free cash flow; other income as a share of profit before tax; exceptional items; tax rate; receivables and inventory growth against revenue growth; capital spending against depreciation; difference between audited and restated profit (the restatement note) | Statements, cash flow, restatement note |
| **Returns** | ROE and ROCE as built, plus a three-part breakdown (margin x asset turnover x leverage) so a high return is explained, not just shown | Statements |
| **Balance-sheet strength** | Debt to equity, net debt to EBITDA, interest cover, current ratio, borrowings split (short and long), contingent liabilities % of net worth (built), promoter pledge (built) | Statements, notes |
| **Per share** | EPS (basic, diluted), book value, dividend per share, share count on the same basis as the valuation | Statements, offer data |
| **Mix** | Revenue by segment, product, geography and customer type; top 1, 5 and 10 customers as a share of revenue; top suppliers | Business and financial notes |
| **The company's own KPIs** | The KPI table as printed, with the audit-committee confirmation sentence and the period, next to our computed figures so differences show | KPI section, basis for offer price |
| **Management's explanation** | For revenue, expenses and profit: the short reason the prospectus gives for each year's change, quoted with its page | Management's discussion section |
| **Spike check** | Stub or latest-year growth against the earlier trend; margin jump above 5 points; profit growth far above revenue growth; flagged, not judged | Derived |
| **Peers on the same lens** | This issue's three-year growth and margins against the named peers, where the industry report prints them; live peer results later (26.1 step 4) | Industry report |
| **Lender set** | Net interest income, net interest margin, pre-provision profit, credit cost, return on assets and equity, GNPA and NNPA trend, capital adequacy, AUM growth and mix, funding mix, cost to income, asset-liability gaps; replaces revenue and EBITDA for lenders | Lender sections |

**Flags proposed (user can change them):** revenue falling in the latest year; EBITDA margin down more than 3 points in a year; cash from operations below half of profit two years running; receivables growing 10 points faster than revenue; other income above 20% of profit before tax; profit growth above three times revenue growth in the latest year; net debt to EBITDA above 4 for non-lenders; interest cover below 2. These are starting rules of thumb to calibrate on the 17 prospectuses and later issues, not standards.

**Build steps:** (1) derive gross profit, EBIT, expense shares and per-share rows from facts we already store; (2) charts and the one-sentence summary; (3) quality-of-earnings block; (4) segment and customer split reader (rules first, since the AI trial failed the hand check); (5) KPI table and management-explanation reader; (6) lender set; (7) flags wired into the checklist, replacing the generic "CFO positive" style rows with the proposed rules.

**Done when:** for all 17 prospectuses the scorecard matches the printed restated statements for every year (hand check, as 7a); each block either fills or says "not readable" with the page; flags are listed with the number behind each; lender pages show the lender set instead of revenue and EBITDA.

### 27.4 Phase 8a: Risk (about 2 weeks, pulled ahead of the rest of Phase 8)

A "Risk" tab (it can start as a section of the Health check) built so each item is a fact with a page, then summarised.

| Block | What it shows | How it is read |
|---|---|---|
| **Risk-factor table** | Every numbered risk factor: number, heading, page, group (internal or external, as the prospectus gives), category (business, financial, legal and regulatory, promoter and governance, industry, issue-related), whether it is **specific** to this company or generic boilerplate, and any rupee or percent size stated in it. The prospectus' own top-10 list is shown first | Headings from the Risk Factors chapter by rules; category and specific-or-generic by keyword rules (named customer, named regulator, rupee amounts, "our" facts against "industry in general" wording); a hosted AI model only if it passes the hand check, which the earlier free-model trial did not |
| **Plain-words card per top risk** | One sentence on why it matters to a first-time investor, built from the category and the numbers in the text, with a link to the page | Templates plus the quoted numbers; no invented facts |
| **Litigation by party and type** | Company, promoters, directors, subsidiaries, group companies against criminal, direct tax, indirect tax, regulatory, civil and material cases: count and rupees, total as a share of net worth and of profit, the five largest cases by amount, and the materiality policy the prospectus applies | Outstanding litigation section tables |
| **Regulatory and disciplinary** | SEBI, exchange or other regulator actions against the company, promoters, directors; wilful-defaulter or fugitive status; bans from the market; pending show-cause notices | Same section, text rules (partly built as counts) |
| **Related-party transactions** | Rupees and share of revenue by kind (sales, purchases, loans given or taken, guarantees, rent, remuneration); loans to promoters or their companies; trend over three years | Related-party note and summary table |
| **Contingent liabilities and commitments** | Built (17 of 17). Add capital commitments | Done |
| **Governance** | Promoter pledge (built), board independence and committee setup, auditor remarks (qualification, emphasis of matter, CARO items), auditor changes in three years, key-person dependence, senior management exits, promoter holding after the issue | Management and governance sections, auditor report |
| **Approvals and licences** | Licences or approvals pending or due for renewal, and how much revenue depends on them | Government approvals section |
| **Concentration** | Top customer, top 5 and 10 customers; top suppliers; one plant or one state; share of exports | Business section (links to the Mix block of 7c) |
| **Money and use of proceeds** | General-corporate-purposes share, loans from related parties being repaid, money already spent | Built, shown here as risks |
| **Issue-specific** | Offer-for-sale share, promoter dilution, lock-in expiries, price against pre-issue rounds (WACA built), anchor quality | Offer data, anchors |
| **News** | Twelve months of news on the company and promoters, each with a link | News source (Phase 8 plan, check 13) |

**Risk summary at the top:** counts of red, amber and green items by block, the three most serious items in plain words, and "what the prospectus itself ranks highest", so the user sees both our view and the company's.

**Severity rules proposed (adjustable):** any regulatory or criminal action against a promoter or director is Red; total litigation above 15% of net worth Amber and above 50% Red (matches the plan's earlier contingent-liability bands); related-party sales or purchases above 25% of revenue Amber; loans to promoters Amber, to promoter-linked companies Red when unsecured; top customer above 20% or top 10 above 60% Amber and top 5 above 50% Red (already in the plan); qualified auditor opinion Red; auditor changed more than once in three years Amber; pending approvals covering more than 10% of revenue Amber.

**Build steps:** (1) read the ICDR risk and litigation items and each prospectus' materiality policy; (2) risk-factor table reader and the specific-or-generic rules, hand checked on all 17; (3) litigation tables by party with rupees; (4) related-party reader; (5) governance and auditor block; (6) approvals and concentration; (7) summary and severity rules wired into the checklist; (8) news.

**Done when:** for all 17 prospectuses the risk-factor count equals the printed count (or the gap is explained), the prospectus' own top-10 matches ours, litigation totals match the printed tables, every Red or Amber item links to its page, and an empty block says "not readable" with where to look.

### 27.5 Order from here

Finish the rest of Phase 7 and 26.1 (industry tag, same-industry demand), then **8a Risk** (it is the larger gap and the checklist and Verdict both need it), then **7c Financial performance**, then the rest of Phase 8, 9a and 9. Verdict (Phase 11) reads both blocks. If the owner prefers the three-year performance page first, swap 7c and 8a; they share no code except the statement reader.

### 27.6 Sources used for 27.2 (read 10 Dec 2026; commentary, not the regulation text)

- [IPO Market: how to analyse IPO financials from the RHP](https://www.ipomarket.in/news/how-to-analyse-ipo-financials-rhp-guide)
- [Business Today: IPO rush, how to spot red flags](https://www.businesstoday.in/markets/ipo-corner/story/ipo-rush-at-dalal-street-not-every-issue-is-worth-investing-in-how-to-spot-red-flags-552602-2026-09-01)
- [Angel One: how to analyse an IPO](https://www.angelone.in/smart-money/investment-course/how-to-analyse-an-ipo) and [Kotak Securities: how to analyse an IPO](https://www.kotaksecurities.com/investing-guide/ipos/how-to-analyse-an-ipo)
- [LiveLaw: The DRHP Rulebook](https://www.livelaw.in/law-firms/law-firm-articles-/the-drhp-rulebook-law-firms-articles-293635) (risk-factor rules, top-10 prioritisation)
- [Taxmann: Risk factors in DRHP, key challenges](https://www.taxmann.com/post/blog/opinion-risk-factors-in-drhp-key-challenges-for-investors) and [JSA: What SEBI looks for in an RHP](https://www.jsalaw.com/capital-markets-securities/what-does-sebi-look-for-in-an-rhp-a-guide-to-the-icdr-disclosure-framework/)
- [Khaitan: ICDR amendment, KPI disclosure](https://khaitanco.com/thought-leaderships/SEBI-ICDR-Regulations-amendment-of-November-2022-Part-II-SEBI-mandates-discloure-of-KPIs-and-filing-of-offer-documents-with-SEBI-Head-Office), [AZB: ICDR Fourth Amendment 2022](https://www.azbpartners.com/wp-content/uploads/2022/12/Client-Alert-SEBI-ICDR-Fourth-Amendment-Regulations-2022-W.pdf) and [SEBI board memo, Nov 2022](https://www.sebi.gov.in/sebi_data/meetingfiles/nov-2022/1667447918457_1.pdf)
- [PwC India: IPO insights, restructuring and restated financials](https://www.pwc.in/ghost-templates/initial-public-offering-insights--impact-of-restructuring-on-res.html)
- [Intralinks: 12 financial due-diligence red flags](https://www.intralinks.com/guides/12-due-diligence-red-flags) and [CFA Institute blog](https://blogs.cfainstitute.org/?p=26337) (quality of earnings, cash conversion, concentration, related parties; general deal guidance, not India-specific)

### 27.7 Phase 7c status (10 Dec 2026): first slice built

Built for the 14 non-lender issues (lenders keep their own KPI block; the lender set in 27.3 is still to do):

- **Performance section** on the Financials tab: one plain sentence (sales and profit growth a year, EBITDA margin from-to, latest part-year against the same part a year earlier), a margin line chart, and a table of EBITDA, pre-tax and net margin, staff cost and other expenses as a share of sales, other income as a share of pre-tax profit, tax paid, and cash from operations against profit.
- **Eight flags** from 27.3, each with the figure behind it (revenue fall, EBITDA margin down over 3 points, profit growth over 3x sales growth, receivables outgrowing sales by 10 points, cash under half of profit two years running, other income over 20% of pre-tax profit, interest cover under 2 or negative, net debt over 4x EBITDA). Run on the 14 issues they fire between 0 and 4 times each, which looks about right for a first calibration; thresholds are still our own.
- **Known gaps:** EBITDA margin is missing for 5 issues (Lalbaba, Milegears, Monomark, Prismoyo, TMC) because depreciation was not read from their statements, and cash-to-profit is missing for several where the cash-flow statement was not read. Both fall under the remaining 7a reader work, not new code. Gross profit, mix by segment and customer, the company's own KPIs, management's explanations, returns breakdown, per-share series and the peer lens are the rest of 27.3 (steps 4 to 7).
- **Not yet hand checked against the printed statements for all 14;** two issues were spot-checked (Milegears net margin 4.6% = 335.07 / 7,281.02; Encube EBITDA margin 35.9%).

**26.1 step 3 status (10 Dec 2026): done, on a hand-kept seed file.** `backend/analysis/industry_seed.csv` tags the last 40 listed issues (set from company names; 7 are "Other" because the name does not say, and those are left out of every comparison). The Valuation card now shows, for the issue's own industry, how those past issues were received: subscription (total, retail, institutions), the opening price against the issue price, and the price after about a month, with a one-line average. Under three tagged issues it says there are too few to call a pattern (lenders 2, pharma 1, travel 1 today); capital goods has 5, infrastructure 6, consumer 7. To widen it, add rows to the seed file; nothing else changes. Not done in 26.1: live peer prices (step 4, needs a source decision), peer-stock demand (step 5), the full-page layout (step 6), our own peer picks where fewer than three are named.


**27.7 update (10 Dec 2026): depreciation fixed.** The label rule only matched "amortis" (British spelling) and missed "amortization", "Depreciation / Amortization" and a bare "Depreciation" (`analysis/labels.py`, `CODE_VERSION` 7-17, all 17 re-analysed, 198 tests pass). EBITDA margin now shows for 13 of 14 non-lender issues. **Still missing: Lalbaba**, whose profit-before-tax line is not read (the old Phase 7 gap). **To check:** Integris' 3M Jun-25 column shows a 63% EBITDA margin, far from its full years (10.6% to 20.8%), so that stub column is probably misread or has a one-off.

**26.1 step 4 status (10 Dec 2026): live peer prices done, delayed quotes from Yahoo Finance.** `collectors/peer_prices.py` finds each named peer's exchange symbol once by name search (kept in `peer_ticker`; a symbol is accepted only when the distinctive words of the names match, so a wrong company is not priced) and then fetches its latest price (`peer_price`) every 30 minutes for issues that have not listed. The peer table adds "Live price" (with the day's change) and "Live P/E" (live price over the printed diluted EPS) and a median live P/E, and says how many peers have a quote and when. A live price that is under 0.4x or over 2.5x the printed one is hidden (wrong match or a split). Result for Milestone Gears: 4 of 5 peers priced; Sona BLW has no match and shows a dash. Limits: Yahoo is delayed and unofficial; live P/E uses the printed EPS, so it ages as new results come out (Ramkrishna reads 209 against 198 printed). Open in 26.1: peer-stock demand (step 5), full-page layout (step 6), our own peer picks where fewer than three are named.

**26.1 step 5 status (10 Dec 2026): done as price and volume trend; delivery percentage is not available.** The peer table adds, from the same Yahoo fetch (now 3 months of daily candles): price change over about 1 and 3 months, and "volume vs usual" (average of the last 10 days over the 50 days before), with the peer median. Delivery percentage is not in Yahoo's feed (NSE publishes it, but only behind its blocked pages and bulk files we have not chosen to use), so it stays out and the page says so. Each figure is blank when there are too few trading days. Open in 26.1: full-page layout and plain-sentence summary (step 6), our own peer picks where fewer than three are named.

**26.1 step 6 status (10 Dec 2026): done, a "Peers" tab on every IPO page.** One column per company (this IPO highlighted, each peer tagged "company's peer" with its exchange code), rows grouped as Size, Quality, Value and How the stock has been trading, a peer-median column, and a "where this IPO stands" column with a dot per company marking the issue's place (and "fifth of 6, biggest first"). Above the table, plain sentences built from the same numbers (size, return on net worth, P/E as "the fourth most expensive of 6" with the gap to the peer median, the closest peer in size, and how many peers the company named). Not done in 26.1: our own peer picks where fewer than three are named (Atomberg, Foodlink, Swara, Travelplus still show no peers and say we do not pick for the company); profit, net worth, growth and debt rows (the prospectus table does not print them for peers, so they need the peers' own filed results); dividend yield.


### 27.8 Phase 8a status (10 Dec 2026): risk-factor table built

- **What exists:** a new **Risks** tab on each IPO page lists every risk factor the prospectus prints: number, page, internal or external group, our category (business, financial, legal and regulatory, promoters and governance, issue and shares, industry and economy), whether it names a figure or specific fact ("specific") or is a general worry, and the figures quoted. Filter by category or "specific only". Reader: `backend/analysis/risks.py`; endpoint `/api/ipos/<symbol>/risks`; stored with each analysis run.
- **How it reads:** risk headings are printed in bold, so the reader opens only the Risk Factors chapter pages and picks out bold headings (plain text cannot tell them apart). Each prospectus numbers its risks, so the count is checked against the highest printed number.
- **Check against the printed numbers, all 17 issues:** 16 exact (for example Milegears 82 of 82, InCred 103 of 103); Prismoyo reads 104 of 105 (no. 92 missed).
- **Correction to 27.4:** these prospectuses print no "top 10 risks" summary list, so the tab shows risks **in the order printed** and says that is not a ranking. Our own top-risk ranking is a later step.
- **Known limits:** category and "specific" come from keyword rules and need a hand check on a sample (not done yet); the group split (company, industry, offer) leans on the headings the prospectus prints, so some issue-related risks count under "company".
- **Still to build in 8a:** litigation by party with rupees, related-party transactions, governance and auditor block, approvals, concentration, the severity summary and its checklist rules, news.

## 28. Status snapshot and order of work (10 Dec 2026)

**Built and checked:** Phases 0 to 6 and the planner; Phase 7 slices (valuation inputs, peers, lender KPIs, WACA, pledge, contingent liabilities, ESOP, capacity use); 26.1 step 1 (peer table, 13 of 13 issues that name peers read, 57 of 62 rows pass the arithmetic check); industry tag per IPO; **7c first slice** (Performance section: plain summary, margin chart, margins and earnings-quality table, eight flags; EBITDA margin now read for 13 of 14 non-lender issues after the depreciation label fix); **8a first slice** (Risks tab: 16 of 17 issues match the printed risk count exactly). 209 tests pass. Nothing is committed.

**Open items carried forward:** Lalbaba profit-before-tax line; Integris 3M Jun-25 EBITDA margin (63%) to check; Prismoyo risk no. 92; hand check of risk category and "specific" labels; WACA for Fibe, Gujvictory, Milegears, Prismoyo; pledge for Fibe, Veritas, Mehta; ESOP for Foodlink, Monomark, Prismoyo; capacity use for the rest; live peer prices need a quote source (NSE returns 403, no workaround).

**Order from here:**

| Step | Work | Why this order |
|---|---|---|
| 1 | Rest of **8a Risk**: litigation by party and type with rupees, related-party transactions, governance and auditor block, approvals, concentration, severity summary wired into the checklist | The checklist and Verdict both need it; the risk table is the larger gap |
| 2 | Rest of **7c Performance**: gross profit, segment, customer and geography mix, the company's own KPIs, management's explanations, returns breakdown, per-share series, lender set | Completes the "past three years" view |
| 3 | Close the open items above | Each is small and raises trust in what is already shown |
| 4 | Phase 8 remainder, 9a, 9 (Learn, scorecard) | As section 22 |
| 5 | Phase 11 Verdict, Phase 12 GMP, then Phase 13 SME | They read everything above; GMP source starts as manual entry (section 24) |

**Working notes:** `CLAUDE.md` at the project root holds the commands, the "bump `CODE_VERSION` then run `backend/scripts/reanalyse.py` in the background" routine, and the rules (facts with pages, our own thresholds labelled, no workaround for blocking, hand check against the 17 prospectuses).

**Lender coverage gaps, status (11 Dec 2026).** Lenders now get their own financial checks (profit, revenue growth, return on net worth, gross and net bad loans, capital adequacy, borrowings against net worth) on the Financials tab and report card; questions that do not exist for a lender or a company with no named promoter (customer and supplier concentration, promoter pledge and holding) show "Not applicable" and are left out of coverage. Two readers added: a single-object use of proceeds (Veritas, InCred) and two board-sentence layouts (Veritas, Matangi, Monomark). Veritas now has a long-term view ("Apply" on 77% coverage, three Watch flags, the maximum the rule allows) instead of "Cannot judge". Still unread for Veritas and open: court cases and SEBI actions against the promoters, related-party transactions, approvals, insider purchase prices and industry outlook. Encube's board is still unread (no board sentence).

**Pipeline page, analysis queue and top bar, status (18 Dec 2026).** Built and documented in `docs/01`, `02` and `05`: (1) the analysis queue is visible: `/api/queue`, a step card on pages waiting for a prospectus, and the top-bar chip; up to 5 issues are analysed per 10-minute cycle, one at a time. (2) A **Pipeline** page: `#/pipeline` lists every issue still in play with a 17-stage dot strip (four groups: find the issue, read the prospectus, check and score, follow the market), `#/pipeline/SYMBOL` shows each stage in plain words with counts, pages used, timings, what failed and what runs next. Stage data is derived from stored tables; the worker now records per-reader seconds in `analysis_run.stages_json` (reading page text is the slowest step, about 150 s uncached for a 700-page prospectus). (3) Top bar reworked to be quieter: four links, a More menu (Past IPOs, Pipeline, Signal settings), one status chip, icon buttons; a refresh button now exists on phones (it reloads stored data; fetching fresh data from NSE is allowed only from the computer running the app). Code review of the pipeline page left eight findings open: a failed re-analysis hidden behind an older finished run, the wrong "lender figures not read by design" text, "final figures stored" not checked against a post-close snapshot, one bad issue failing the whole list, missing tests for most stages, several stages shown as running at once, anchor status ignoring file hash and parser version, and unchecked cadence claims in the plain-words text.

**GMP, feasibility check (18 Dec 2026, research only, nothing built).** The code, README, footer and tests say GMP is never used ("by design"), but section 24 of this plan says it is built as a gated, personal-mode panel. These disagree and need one decision before any work. Findings: no free source offers an API or RSS feed (only HTML pages, and the one working table found is on fnoscan.com; its terms were not read); several trackers have stopped or look stale since SEBI's 23 Nov 2026 advisory asking intermediaries to stop publishing it; a paid API exists (IPO Guru, about 299 to 499 rupees a month). If built, the safe shape is information only, personal mode, manual entry first (about 6 to 10 hours), with hide rules (nothing unless a reading under 24 hours old, "not readable" when sources disagree, nothing older than 3 days), a plain "unofficial price talk, not a forecast" label, and no use in signal, planner or verdict (the test in `test_planner.py` keeps that true). A scraped source adds 6 to 10 hours and must wait for a terms check and a hand check. Public mode needs the legal opinion first. Status: not started; waiting on the owner's decision.

**GMP built, information only (21 Dec 2026).** Decision by the owner: add GMP, labelled unofficial, always visible. Status: manual entry is built (`gmp_obs`, `engines/gmp.py`, three `/api/ipos/{symbol}/gmp` routes, the Overview card, `docs/04` section 9). The automatic fetch from fnoscan.com is not built: its robots.txt allows its pages, but its page says GMP is hidden in line with SEBI guidelines, so no figure exists to read, and its terms bar scraping or redistributing in breach of rights. Writing is allowed only from the owner's own computer, so a public deployment shows a figure only if one is already stored there. The legal opinion about showing GMP publicly (SEBI's 23 Nov 2026 advice to intermediaries) is still open and is the owner's risk. Never an input to signal, planner or verdict.

**GMP automatic fetch, IPO Master (21 Dec 2026).** Source checks: fnoscan hides GMP; ipowatch discontinued it; Investorgain and Chittorgarh terms bar copying; IPO Guru API is allowed but may stop after 31 Dec 2026. The owner chose ipomaster.net (robots.txt allows all; terms ask written consent for public use; the owner will settle that with the site's owner personally). Built: `collectors/gmp_ipomaster.py`, `gmp_tick` every hour plus on every Refresh press, exact name and price matching, 4 tests, hand-checked against the printed table; documented in `docs/04` section 9 and `docs/01`. Open: written consent before sharing the app widely.

**GMP shown everywhere, card redesigned (21 Dec 2026).** `gmp` field on every issue from the API; key bar cell at the top of the issue page, tag on Discover cards and table rows, and a redesigned Overview card with a price ladder. Documented in `docs/04` section 9 and `docs/05`. Tested: 315 backend tests, browser check on desktop and mobile.

**GMP percentage first; plain-counting chance line (21 Dec 2026).** GMP tag, key bar cell and card now lead with the percentage of the top of the band; rupees are secondary. Each allotment-odds card gets a `one_in` line (for example "About 1 in 4 applications gets shares" or "About 6 to 7 in every 10") that does not change with the number of accounts. Documented in `docs/04` (sections 1 and 9); 2 new tests.
