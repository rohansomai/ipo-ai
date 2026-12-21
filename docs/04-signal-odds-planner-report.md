# 04. Allotment odds, rule signal, report cards, verdict, planner and tracker

Developer guide for the "decision layer" of IPO-AI: everything that turns collected data (NSE subscription, the prospectus checklist, history) into odds, a signal, report cards, a verdict, a money plan and a private tracker.

Every statement below was checked against the code on 11 Dec 2026. Where `plan.md` says something different, it is listed in section 14. Worked examples are marked **illustrative**: the inputs are made up, the outputs were produced by running the real functions.

Related reading: `CLAUDE.md` (rules), `plan.md` sections 6, 7, 17, 24, `docs/dashboard-review.md` (sections 4.1 to 4.3 describe the flag format and verdict).

---

## 0. Map of the layer

```
NSE subscription rows ──► engines/odds.py ───────────────► GET /api/ipos/{sym}/odds ──► Detail.jsx OddsBlock, Home.jsx Featured
(subscription_row)                    │                                                  
                                      └─► POST /api/plan ──► engines/planner.py ──────► Plan.jsx ──"I applied"──► mine.js ──► Applications.jsx
prospectus checklist ─┐                                ▲
subscription + history ┴► engines/signal.py ───────────┘  (signal is an input of the planner)
                          GET /api/ipos/{sym}/signal ──► Detail.jsx SignalBlock
                          GET/PUT /api/settings ───────► Settings.jsx          (4 thresholds, data/settings.json)

analysis + financials + risks + technicals + price + news
        └► engines/report.py (section builders, build, lists, verdict, compare_signal, risk_summary)
              uses engines/flags.py (status format + every cut-off)
              GET /api/ipos/{sym}/report ──► Report.jsx (ReportBlock, VerdictBlock), Risks.jsx (RiskSummary)
              verdict_log table, GET /api/ipos/{sym}/verdict-log
engines/verdict_backtest.py ──► GET /api/history/verdict-backtest, /verdict-backtest-longterm ──► History.jsx
alerts/rules.py ──► alerts/telegram.py (two alert kinds, sent once each)
```

Two separate "answers" exist on purpose:

| | Rule signal (`signal.py`) | Verdict (`report.py`) |
|---|---|---|
| Whose thresholds | The user's four numbers in Settings (`data/settings.json`) | Fixed rules of thumb in `flags.py` (key `thresholds` of the same file can override) |
| Looks at | Checklist quality percent, six mandatory checks, retail and QIB subscription | Eight sections: Financials, Valuation, Peers, Risks, Governance, Demand, Technicals, News |
| Labels | Meets your long-term rules / Meets your listing-gain rules only / Skip / Wait for the last day / Not open yet / Cannot judge | Apply (long term) / Apply (listing only) / Wait / Avoid / Cannot judge |
| Feeds | The planner (eligibility, order) | Nothing else; `compare_signal` prints it next to the signal |
| Public mode | Not hidden | Hidden |

Terms: "x" means times subscribed = shares bid / shares offered (`services.times_subscribed`, `signal.demand`). "Lot amount" = lot size x top of the price band (`ipo.price_cap`). Dates and the 5 pm bid end are IST (`services.BID_END = 17:00`).

---

## 1. Allotment odds (`backend/engines/odds.py`)

### Purpose
Turn live "shares offered / shares bid" per category into the chance that one application (or one per demat account) wins shares. Pure functions, no database, no network. Everything is an **estimate**: NSE publishes shares bid, not the number of applications, so the number of applications is derived from an assumed average lots per application.

### Inputs
`compute_odds(sub, lot, price, accounts=1)`
- `sub`: `{category: (shares_offered, shares_bid)}` for any of `retail`, `snii`, `bnii`, `shareholder`, `employee`. Missing keys are skipped. The route builds it from `subscription_row` rows via `services.latest_subscription` (newest observation).
- `lot`: `ipo.lot_size`. `price`: `ipo.price_cap` (top of the band; the odds always use the top price).
- `accounts`: 1 to 20 (route validates `ge=1, le=20`).

The quota size is NOT read from the prospectus; it is whatever NSE reports as shares offered in that row. (`plan.md` 6 says the engine reads the quota from the RHP; see section 14.)

### Calculation

Constants:
- `NII_FLOOR = 200_000`, `SNII_CEIL = 1_000_000` (rupees).
- `ASSUME` = assumed average lots per application as (low, high) multiples of the category's smallest bid: retail (1.1, 1.6), snii (1.0, 2.0), bnii (1.0, 4.0), shareholder (1.1, 1.6). These are placeholders; plan 6.3 says they should be calibrated from basis-of-allotment files, which no source provides (the History page says so).

Helper formulas:
- `min_nii_lots(lot, price) = floor(200000 / (lot*price)) + 1` (smallest lots count worth more than Rs 2 lakh). Also what every NII lottery winner receives.
- `max_snii_lots(lot, price) = floor(1000000 / (lot*price))`; the smallest big-NII bid is `max_snii_lots + 1` lots.
- `lottery_p(offered, min_lots, lot, applications) = min(1, floor(offered / (min_lots*lot)) / applications)`; 1.0 when applications <= 0.
- `at_least_one(p, k) = 1 - (1-p)^k`.

Per category, `specs = (smallest bid in lots, lots a lottery winner gets)`: retail (1,1), snii (m,m), bnii (max_snii_lots+1, m), shareholder (1,1), where `m = min_nii_lots`.

`_result` rule order, with `x = bid/offered`:
1. `x` unknown (offered or bid missing/zero): `kind="unknown"`, `p_low = p_high = None`, note "No bidding data yet."
2. `x <= 1`: `kind="full"`, p = 1.0 both ends ("every valid application is allotted in full").
3. Otherwise derive applications. `avg_lo, avg_hi = ASSUME_low*bid_lots, ASSUME_high*bid_lots`; `apps_most = bid/(avg_lo*lot)`, `apps_fewest = bid/(avg_hi*lot)` (fewer lots per application means more applicants). `applications_est = [round(apps_fewest), round(apps_most)]`.
4. If `bid_lots / x >= min_lots`: `kind="proportional"`, p = 1.0, `lots_expected = round(bid_lots/x, 1)`, note "about {round(100/x)}% of the lots you apply for". By the arithmetic this can only happen for big NII (67/x >= 14 when x <= 4.79 at the example prices); for retail and small NII `bid_lots/x >= min_lots` means `x <= 1`, already handled.
5. Else `kind="lottery"`: `p_low = lottery_p(..., apps_most)` (more applicants, lower odds), `p_high = lottery_p(..., apps_fewest)`, `lots_expected = min_lots` (this is the win size, not a statistical expectation), `winners = floor(offered/(min_lots*lot))`. Non-retail rows add "Bigger bidders may take part of the shares, so your real odds can be a bit lower."

`_employee`: no assumption needed. `x <= 1`: full. Else `kind="proportional"`, `p_low = p_high = 1/x` (a 1-lot bid has about a 1 in x draw), `lots_applied=1`, note adds that discounts exist and the amount shown is at full price.

After each category (`compute_odds`):
- If p known: `p_accounts_low/high = at_least_one(p_low/high, accounts)`, `accounts` echoed.
- Shareholder rows append "This is a separate draw from Retail" and, when Retail odds exist, `with_retail_low/high = 1 - ((1-p_sh)(1-p_retail))^accounts` (two independent draws per account).
- `amount_blocked = round(bid_lots * lot * price)`.

Route-only additions (`main.get_odds`):
- `provisional = status_of(ipo, today) == "open" and bidding_state(ipo) != "final"`. Every category gets `provisional`; a provisional `full` row has its note replaced by "Not oversubscribed so far. Bidding is still open and this usually changes by the close."
- Returns `{symbol, available, accounts, provisional, observed_at, price_used, lot_size, categories, scope_note, disclaimer}`. If no subscription rows, or lot or price missing: `{available: False, reason}`.

**Worked example (illustrative).** Price Rs 500, lot 30 shares (Rs 15,000), 4 accounts; offered/bid: retail 35,00,000 / 7,00,00,000 (20x), small NII 5,00,000 / 15,00,000 (3x), big NII 10,00,000 / 50,00,000 (5x).
- `m = 14` lots (Rs 2.1 lakh); small NII max 66 lots, so the smallest big-NII bid is 67 lots (Rs 10.05 lakh).
- Retail: winners = floor(3,500,000/30) = 116,666. Assumed 1.1 to 1.6 lots per application gives about 1,458,333 to 2,121,212 applications, so `p_low = 5.5%`, `p_high = 8.0%`. For 4 accounts: 1-(0.945)^4 = 20.2% and 1-(0.92)^4 = 28.4%.
- Small NII: `14/3 < 14` so lottery; winners = floor(500,000/(14*30)) = 1,190; applications between 1,786 and 3,571 give 33.3% to 66.6% per account.
- Big NII at 1.5x instead of 5x: `67/1.5 = 44.7 >= 14` so proportional, expected 44.7 lots, p = 100%. At 5x it is a lottery with `p_low 95.7%`, `p_high 100%` per account, while Rs 10.05 lakh is blocked and a win pays only 14 lots.
- Employee, 36,363 reserved, 86,158 bid (2.37x), 2 accounts: p = 42.2% per account, 66.6% for two.
- Shareholder 5x with Retail 20x, 2 accounts: shareholder 22% to 32% per account, with Retail added 45.7% to 60.9%.

### Output fields (per category)
`category, offered, bid, subscription_x, lots_applied, amount_blocked, min_lots, estimated (always True), kind (unknown|full|proportional|lottery), p_low, p_high, one_in, p_accounts_low, p_accounts_high, accounts, lots_expected, note`; lottery/proportional also `assumed_avg_lots, applications_est`; lottery also `winners`; shareholder also `with_retail_low/high`; route adds `provisional`.

### Plain-counting line (`one_in`, added 21 Dec 2026)
`ratio_text(p_low, p_high)` restates the **per-application** chance (`p_low`, `p_high`, before any account uplift) in counts, so it never changes with the number of accounts: every application gets shares when `p_low >= 0.995`; when `p_high <= 0.5`, "About 1 in N applications gets shares" with `N = round_half_up(1/p)` (a range "1 in lo to 1 in hi" when the two ends differ); above 50%, "About a to b in every 10 applications get shares" with `a, b = round_half_up(10 * p)`; "Almost every application" when the rounded low end reaches 10. Example: 63% to 70% reads "About 6 to 7 in every 10"; 25% reads "About 1 in 4". `None` when odds are unknown. Shown under the range bar of each card and explained under "How these were worked out". Tests: `test_ratio_text_says_the_per_application_chance_in_plain_counts`, `test_ratio_does_not_change_with_the_number_of_accounts`.

### Display
- `Detail.jsx` `OddsBlock`: tab "Your chance of getting shares" (only when the IPO is `open` or `closed`; `upcoming` shows an empty state, `listed` says allotment no longer applies). A stepper picks 1 to 6 accounts and refetches `/odds?accounts=n` every 60 s. Each card shows the subscription chip, a big range (`range(p_accounts_low, p_accounts_high)`, or "~100%" for `full`), a range bar, the kind label (Full allotment / "Full allotment so far (may change)" when provisional / About N lots / Draw in proportion to bids / Lottery), money blocked and lots. "How these were worked out" prints each note, the with-Retail figure, and the assumed lots and application counts. Footer: disclaimer plus "Figures as of {IST time}; the last day can change them a lot."
- The sidebar "Your chance (Retail)" uses the same block with `summary` (Retail card only, 1 account).
- `Home.jsx` `Featured`: the hero card for the open IPO closing soonest shows "Retail allotment chance" (`range(...)` for 1 account, or "Full allotment so far").
- `Plan.jsx` consumes the same function server side (section 8).

### Guard rails
- `estimated: True` on every row and the disclaimer "Estimates from shares bid, not application counts. Not investment advice." are in the route output.
- A live "not oversubscribed" row is never a promise: `provisional` wording and the "(may change)" label.
- Non-retail lottery note about bigger bidders; employee note about discounts; bNII "net banking only" note is in the planner.
- Unknown data yields `kind="unknown"` with `None` odds, never a made-up number.
- The assumption ranges are shown to the user ("Assumed 1.1 to 1.6 lots per application"), so the range is traceable.

### Tests
`tests/test_odds.py` (10 tests): minimum NII lots = 14 at 500/30; the plan 6.4 numbers (retail 5.07% and 18.9% for 4 accounts, small NII 1.98%, big NII 26.4%); undersubscribed gives full; 20x retail range and accounts uplift; mild big-NII oversubscription is proportional; small NII minimum bid becomes a lottery once oversubscribed; missing data gives `unknown`; employee quota uses 1/x with no assumption (TMC, InCred cases); shareholder is a separate draw from Retail. `tests/test_phase2.py`: blank bid figure gives `unknown`; big-NII assumption never below its 67-lot floor; API odds shape and the "so far" wording for a live issue. No test covers `accounts > 6`, the `provisional` closing-day gap (section 15), or `lots_expected` rounding.

---

## 2. Rule signal (`backend/engines/signal.py`)

### Purpose
Say which of the user's own rules a company meets, using the checklist quality score and closing demand, and print every rule that fired. It never says "buy". It does not use GMP.

### Inputs
`compute_signal(items, sub, state, cfg=None, market=None, ranks=None, peer_context=None)`
- `items`: checklist items from `get_analysis` (`id, title, colour (Green|Amber|Red|None), group`).
- `sub`: subscription rows `{key: {shares_offered, shares_bid}}` or `None`.
- `state`: `{status, last_day, partial}`. In `main._signal_for`: `status = services.status_of`, `last_day = today >= close_date`, `partial = analysis status if it is "lender" or "empty"`.
- `cfg`: `settings()` = four defaults overridden by `data/settings.json`:

| Key | Default | Allowed range | Meaning |
|---|---|---|---|
| `quality_threshold` | 60 | 0 to 100 | checklist quality percent for "meets your long-term rules" (also the Safer planner bar) |
| `quality_floor` | 40 | 0 to 100 | Balanced planner bar; must not exceed the threshold |
| `strong_retail_x` | 2.0 | 0 to 100 | retail times subscribed above this counts toward strong demand |
| `strong_qib_x` | 1.0 | 0 to 100 | QIB times subscribed above this |

- `market` = `hist.market_trend(Nifty closes)` plus `recent_n`/`recent_listing_pct` (average opening return of the last 10 listings, needs at least 5, `main._with_recent`). `ranks` = `{retail, qib}` share of past issues with lower subscription (`hist.rank`, needs 10+ issues). `peer_context` from `main._peer_context`. These three are context only.

### Calculation
1. **Gates.** `GATES` = six checklist items: `profitability`, `revenue_growth`, `auditor_remarks`, `litigation`, `wilful_defaulter`, `use_of_proceeds`. For each: colour Red = `fail` (with its plain-words meaning), any other colour = `pass`, no item or no colour = `unknown`. Only `profitability` is in `MANDATORY`: an unreadable profit check blocks the signal; other unknown gates only add a "Could not check" line.
2. **Quality.** `judged` = items with colour Green/Amber/Red (all checklist items, not only gates). `pts = 2*Green + 1*Amber + 0*Red`; `quality = round(100*pts / (2*len(judged)))`; `None` if nothing judged or `state.partial` is set.
3. **Demand.** `retail_x`, `qib_x`, `nii_x` = bid/offered or `None`. `strong = retail_x > strong_retail_x and qib_x > strong_qib_x` (strict, both must be known).
4. **Rule order** (first match wins):

| # | Condition | code | label |
|---|---|---|---|
| 1 | any gate failed | `skip` | Skip: fails your mandatory checks |
| 2 | `state.partial == "lender"` | `cannot_judge` | Cannot judge: lender |
| 3 | profit unknown or `quality is None` (includes partial `empty`) | `cannot_judge` | Cannot judge |
| 4 | status `upcoming` | `not_open` | Not open yet |
| 5 | status `open` and not `last_day` | `wait` | Wait for the last day |
| 6 | `quality >= quality_threshold` | `long_term` | Meets your long-term rules |
| 7 | `strong` | `listing_only` | Meets your listing-gain rules only |
| 8 | otherwise | `skip` | Skip: weak demand and quality below your bar |

Note that rules 1 to 3 come before the status checks, so a failed gate shows Skip even before bidding opens, and a profit that cannot be read shows Cannot judge even for an upcoming issue.

5. **`fired` lines**, in this order: failed gates ("Mandatory check failed: ..."), unknown gates ("Could not check: ..."), "Checklist quality N% (your long-term bar is X%).", retail and institutions subscription, whether demand is strong, the market line ("Shown for context; it does not change the answer."), rank lines ("... higher than N% of past mainboard issues at the close."), the peer line.
6. `not_checked`: "Market trend: needs Nifty history" when `market` is missing; "Valuation against peers: {reason}" when there is no peer line.

**Worked example (illustrative).** Ten checklist items: six gates Green, `roe` Green, `roce` Amber, `dso` Amber, `cfo_pat` Red. Points = 7*2 + 2*1 + 0 = 16 of 20, quality 80%. Retail 20x, QIB 3x, closed. Rule 6: 80 >= 60, so `long_term`. Lines: "Checklist quality 80% (your long-term bar is 60.0%).", "Retail subscribed 20.00x, institutions 3.00x", "Demand counts as strong (retail above 2x and institutions above 1x)." Both `not_checked` lines appear because no market or peer context was passed. With quality 50 and retail 1.2x/QIB 0.5x: rule 8, `skip`.

### Output fields
`code, label, why, gates[{id,title,result,meaning}], failed_gates[ids], quality, demand{qib_x,nii_x,retail_x}, strong_demand, fired[], settings, market, not_checked[]`. The route (`GET /api/ipos/{symbol}/signal`) wraps it with `symbol, available, disclaimer`; when there is no finished analysis it returns `{available: False, reason}`.

### Settings API (`GET/PUT /api/settings`)
- `validate()`: only the four known keys; each must convert to float and sit inside `LIMITS`; floor must not exceed threshold (checked against `{**DEFAULTS, **new}`, see oddities). `PUT` is refused unless the client IP is `127.0.0.1`, `::1` or `testclient` (403). Saved with `save_settings` as pretty JSON.
- `settings()` re-reads the file on every call, so a change applies at once with no restart. Keys other than the four are ignored by `settings()`.

### Logs and review (written by the scheduler)
- `log_signal` runs from `subscription_tick` for issues whose subscription was just polled. It writes a `signal_log` row only when `(code, quality, round(retail_x,1), round(qib_x,1))` differs from the last row. `closed = 1` when `bidding_state == "final"` or status is closed/listed.
- `GET /api/review`: for the latest N listed issues (1 to 100, default 20) shows what the signal said (the last logged `closed=1` row, otherwise rebuilt from closing demand alone: "Strong demand by your rule" or not) and returns `listing_pct, day1_pct, week1_pct, month1_pct`; `went_with` = (listing return > 0) equals (strong demand, or logged code in `long_term`/`listing_only`).
- `GET /api/history/backtest` (engine `engines/backtest.py`, outside this guide) uses `signal.settings()` for its groups.

### Display
- `Detail.jsx` `SignalBlock` (in the sidebar "Health check" card): box "Your own rules (settings): health check and demand", label, why, an explanation when it differs from the verdict, a "Rules that fired" disclosure with the `not_checked` line and the disclaimer. It is **hidden when `report.verdict.own_rules` exists** (personal mode), because the verdict card already shows the comparison (section 5). In public mode, or while the report is still loading, the box shows.
- `Settings.jsx` (`#/settings`): four number inputs with min/max from the API, defaults printed, Save and Reset to defaults buttons; server error text is shown.

### Guard rails
Label wording is "meets your rules", never "buy"; the route disclaimer says it is not a recommendation and a gain is never guaranteed; market, rank and peer lines are explicitly context ("does not change the answer"); GMP is never an input; anything unreadable is listed ("Could not check", `not_checked`) and an unreadable profit gives no signal at all; lenders are refused rather than judged with manufacturer checks.

### Tests
`test_planner.py` (signal part): failed mandatory check always skips (even while open); wait before the last day whatever the demand; long_term / listing_only / skip cases with the quality and demand lines; unreadable profit and lender give `cannot_judge`; `not_checked` has two entries and no GMP wording; peer context replaces the not-checked line (and `gap` text goes into `not_checked`); settings validation and save/load (floor above bar rejected, unknown key, out of range, non-number). `test_history.py::test_signal_shows_market_and_rank_without_changing_the_answer`. Not tested: `put_settings` route, `log_signal`, `/api/review`, the partial `empty` status.

---

## 3. Flags: the one status format (`backend/engines/flags.py`)

### Purpose
Every report section produces items in one shape, and every cut-off lives here so the page, the verdict and the tests read the same numbers.

### Calculation
- Statuses: `Good`, `Watch`, `Concern`, `Critical`, `Not readable`, `Not applicable`. `ORDER = Good 0, Watch 1, Concern 2, Critical 3`. "Not readable" and "Not applicable" are not in `ORDER`.
- `item(name, value, rule, status=UNREAD, source, note)` creates `{name, value, rule, status, source, note}`; `rule` is the cut-off in words shown beside the result.
- `from_colour`: Green to Good, Amber to Watch, Red to Concern, anything else to Not readable.
- `summarize(items)`: drops `Not applicable` items, counts each status, `readable` = items with a status in `ORDER`, `expected` = items left, `status` = the **worst** readable status (never an average; `None` if nothing readable), `coverage = round(100*readable/expected)` (0 if no items).
- `line(counts)`: "2 Concern, 6 Watch, 31 Good, 2 not readable" in the order Critical, Concern, Watch, Good, not readable; "nothing checked" if empty.
- `thresholds()`: the dict below, overridden by `data/settings.json` key `"thresholds"` (unknown keys ignored, values cast to float, any read error leaves defaults).

Cut-offs (all are our own rules of thumb, not standards). "Used" says where each is read:

| Key | Default | Used by |
|---|---|---|
| `ebitda_drop_pp` | 2.0 | `engines/financials.py` (performance flags) |
| `pat_margin_min` | 3.0 | `report.financials`: net profit margin below = Concern |
| `ronw_min` | 10.0 | **not read anywhere** (see oddities) |
| `debt_to_networth_watch` / `_concern` | 1.0 / 1.5 | `report.financials`: above (strict) |
| `qib_close_min_x` / `retail_close_min_x` | 5.0 / 2.0 | `report.demand`: below = Concern |
| `ofs_share_watch` | 70 | `report.valuation`: offer-for-sale share above = Watch |
| `waca_floor_ratio` | 0.5 | `report.valuation`: pre-IPO buy price below this share of the top of the band = Watch |
| `peer_pe_premium_watch` / `_concern` | 10 / 25 | `report.valuation`, `report.peers`: P/E premium over peers, `>=` |
| `pe_no_peers_concern` | 50 | `report.valuation`: P/E above this with no peers = Concern |
| `contingent_watch` / `_concern` | 10 / 25 | `report.risks`: % of net worth, `>=` |
| `customer_top_watch` / `_concern` | 25 / 60 | `report.risks`, `>=` |
| `supplier_top1/top5/top10_watch` | 25 / 50 / 60 | `report._supplier_status`, `>=` |
| `supplier_top1/top5/top10_concern` | 40 / 75 / 85 | same |
| `litigation_watch` / `_concern` | 10 / 25 | `report.risk_extra_items`: largest single party, % of net worth |
| `board_indep_concern` / `_watch` | 33.3 / 50 | `report.board_item`: independent directors %, strictly below (with 1e-9 tolerance) |
| `esop_watch` | 5 | `report.risks`: unexercised options % of shares, strictly above |
| `price_concern_pct` | -20 | `report.technicals`: listed price against issue price below = Concern, below 0 = Watch |
| `lender_*` (growth, roe, gnpa, nnpa, crar, lev; watch and concern) | see file | `engines/lender_checks.py` |
| `min_coverage` | 70 | `report._long_view`, `_listing_view`, `verdict` confidence, `not_applicable` |
| `watch_for_wait` | 4 | `report._long_view`: this many Watch with no Concern = Wait |

### Tests
`test_report.py`: `summarize`/`line` (worst-of, "Not readable" is not a flag and lowers coverage 75%), thresholds read from one place and overridable with unknown keys dropped.

### Guard rails
"Not readable" is its own status: never Good, never a flag, it only lowers coverage and therefore confidence. "Not applicable" (a lender has no suppliers) is excluded from both counts.

---

## 4. Report cards (`backend/engines/report.py`, section builders)

### Purpose
Eight sections, each a list of flag items with a source page, so the page can say what looks right, what needs a look and what looks wrong, and so the verdict can be computed.

### Inputs
`build(analysis, fin, risk, tech, price, news, state, T=None)`; the route (`_report_for`) calls `get_analysis`, `get_financials`, `get_risks`, `get_technicals`, `get_news` (and `get_price` only when status is `listed`). Each is wrapped so one failing reader gives `None` for that part and an exception is logged instead of blanking the whole report (an `HTTPException` such as 404 still propagates). `state = {status, last_day}` with `last_day = today >= close_date`.

### Calculation: items per section
`F.SECTIONS` order: Financials, Valuation, Peers, Risks, Governance, Demand, Technicals, News. `LONG_SECTIONS` = the first six except Demand/Technicals (Financials, Valuation, Peers, Risks, Governance, News); `LISTING_SECTIONS` = Demand, Technicals. Item statuses use `_tiered(v, watch, concern)` = Concern if `>= concern`, Watch if `>= watch`, else Good, unless noted.

- **Financials.** Lender: the items from `engines/lender_checks.py` replace everything. Otherwise: each checklist item in `CHECK_SECTION` for Financials (profitability, revenue_growth, ebitda_trend, margin_gap, other_income, net_debt_ebitda, interest_cover, roe, roce, dso, receivables_share, cfo_pat, free_cash_flow, cash_tax), excluding kinds `read`/`info`, mapped by colour; plus "Borrowings against net worth" from `debt_equity` (Concern above 1.5x, Watch above 1.0x), "Net profit margin" (latest year, Concern below 3%), and each performance flag as Watch. If statements are unavailable and nothing was produced, one Not readable item.
- **Valuation.** "P/E against the prospectus' peers" (premium tiered 10/25) when the peer status is ok; "P/E with no peers to compare" (Concern above 50x); "What insiders paid recently" (lowest ratio of pre-IPO buy price to the top of the band, Watch under 50%); "Share of the issue that is an offer for sale" (from the `offer_split` checklist text: "All sold" = 100, "All new" = 0, else first percentage; Watch above 70%). A peer branch with an unexpected status produces no item (silent).
- **Peers.** Needs the prospectus peer table. "Listed peers named" (Watch when fewer than 3), "P/E against the peer median" (tiered 10/25), "Return on net worth against peers" (Watch when rank is in the lower half: `rank > (of+1)/2`).
- **Risks.** Customer concentration (first percentage in the text, tiered 25/60), Contingent liabilities (% of net worth, tiered 10/25; none stated = Good), Promoter pledge (none = Good, present = Concern, qualified = Not readable), unexercised options (Watch above 5%), "Risk factors section" read status, then `risk_extra_items`: related-party statement (Concern if over 10% exists), loans between company and related parties (any = Watch), supplier concentration (worst of the groups), money at stake in cases against one party (largest party, % of net worth, tiered 10/25), approvals pending or expired (any = Watch). Plus a permanent Not readable "Industry outlook" item (`NOT_BUILT`).
- **Governance.** Checklist items in Governance (litigation, sebi_actions, wilful_defaulter, auditor_remarks, promoter_holding, use_of_proceeds); a Red on `CRITICAL_IF_RED` (litigation, sebi_actions, wilful_defaulter, auditor_remarks, use_of_proceeds) becomes **Critical** instead of Concern; plus "Independent directors on the board" (Concern below 33.3%, Watch below 50%).
- **Demand.** Judged only on final figures: "closed" means status closed/listed **or `last_day`** (see oddities). Before that each of QIB and Retail reads "so far", Not readable. After: QIB below 5x = Concern, retail below 2x = Concern. Plus "Retail demand against past issues" (Watch when it beat under 25% of past issues; needs a rank).
- **Technicals.** "Nifty trend" (Watch when `label == "falling"`; Not readable without 21 closes), "Recent listings" (Watch when the last-10 average open is below 0), and for listed issues "Price against the issue price" (Concern below -20%, Watch below 0) and "Price against the 50-day average" (Watch below it).
- **News.** One item per matched warning term (severity `concern` = Concern else Watch); if none, one Good item; if not collected, Not readable.

`not_applicable(raw, fin, analysis)` converts **unread** items to Not applicable: for a lender, Customer concentration and Supplier concentration; for a company whose pledge/holding reason says "no named promoter", "Promoter shares pledged" and "How much will the promoters still own?" (the latter is a checklist title, no section item in `report.py` currently carries it; the lender test uses it). A figure that was read is never changed.

`lists(sections, limit=5)` splits items into `right` (Good, first 5; `right_total` is the full count), `look` (Watch, all) and `wrong` (Concern and Critical, Critical first).

### Output (`GET /api/ipos/{symbol}/report`)
`{symbol, state, sections[{name, view (long|listing), status, counts, readable, expected, coverage, line, items[]}], lists, mode ("public"|"personal"), thresholds, risk_summary, note, verdict, verdict_note}`.

### Display (`components/Report.jsx`)
`ReportBlock` (Overview tab, "Report card" card, refetch 120 s): the `VerdictBlock` first, then a chip per section (status, `line`, "N% readable") linking to the matching tab (`TAB` map: Financials and Valuation go to financials, Peers to peers, Risks to risks, Governance to health, Demand and Technicals to technicals, News to news), then three columns: "What looks wrong" (all Concern and Critical), "What needs a look" (first 6, toggle to all), "What looks right" (first 5, total shown). Each line shows name, value, section, source, the rule text and a note. Tones: Good green, Watch amber, Concern and Critical red, Not readable and Not applicable grey.

### Guard rails
Not readable never counts as Good; every flag carries its cut-off and source page; the footer says "Flags come from rules we wrote, not from a standard."; unread items are surfaced with a reason rather than dropped; industry outlook is an explicit "not read yet" item.

### Tests
`test_report.py`: `test_skill_checks_4_5_6_7_become_flags` (borrowings Concern at 1.8x, net margin Concern at 2%, OFS 85% Watch, WACA 40% Watch, peer premium 30% Concern); `test_demand_is_judged_only_on_final_figures` (3x QIB Concern, 3x retail Good, rank Good); `test_lists_split_right_look_wrong`. `test_lender_checks.py`: lender replaces manufacturer checks; Not applicable handling. `test_risk_extra.py`: `risk_extra_items`, `board_item` levels (exactly one third is not below the floor), the supplier and approvals readers, `risk_summary`. Not tested: the Valuation/Peers/Technicals/News builders directly, `closed`-on-last-day behaviour.

---

## 5. Verdict (`backend/engines/report.py`: `verdict`, `_long_view`, `_listing_view`, `headline`, `compare_signal`)

### Purpose
One rule-based headline built from every section, with its reasons, confidence and what would change it. Personal mode only.

### Inputs
The sections from `build` and `state`. Env `IPO_PUBLIC_MODE=1` switches public mode on: `/report` then returns `verdict: null` with `verdict_note`, `log_verdict` writes nothing, and both verdict back-test routes return `hidden`.

### Calculation
**Long-term view** (`_long_view`, items of the six long sections, Not applicable already removed):
1. coverage below `min_coverage` (70%): `Cannot judge`.
2. any Critical: `Avoid`, `capped = True` ("A critical flag caps the long-term view at Avoid whatever else is true.").
3. 2 or more Concern: `Avoid`.
4. exactly 1 Concern, or Watch count `>= watch_for_wait` (4): `Wait`.
5. otherwise `Apply` (no Concern, at most 3 Watch).

**Listing view** (`_listing_view`, items of Demand and Technicals):
1. not closed (status not closed/listed and not `last_day`): `Cannot judge`.
2. coverage below 70%: `Cannot judge`.
3. any Concern or Critical: `Weak`.
4. 2 or more Watch: `Mixed`.
5. otherwise `Supportive`.
Coverage reality: Demand gives QIB and Retail (plus the rank item when 10+ past issues exist); Technicals gives Nifty trend (plus Recent listings). With no Nifty history and no rank, 2 of 3 readable = 67%, so `Cannot judge`.

**Headline** (`headline(long, listing)`):
1. long `Cannot judge`: `Cannot judge`.
2. long `Apply`: `Apply (long term)`.
3. long `capped`: `Avoid`.
4. listing `Supportive`: `Apply (listing only)` (this also applies when the long view is Avoid because of two Concerns, but not when it is capped).
5. long `Wait`: `Wait`; else `Avoid`.
Before the last day the listing view is always Cannot judge, so the headline is Apply (long term), Wait or Avoid (or Cannot judge). There is no "Wait for the last day" headline.

**Drivers:** every Concern and Critical item of the long sections; when the long view is Wait because of Watch counts, the Watch items are added too.
**Confidence:** long-term coverage >= 90 High, >= 70 Medium, else Low.
**What would change it** (up to 8 lines): for each flagged item (Watch, Concern, Critical) it re-runs the whole verdict with only that item set to Good and reports the headline move; if no single flag moves it, it clears flagged items worst first, cumulatively, until the headline moves ("It takes all of these being Good ..."). For Cannot judge it lists up to 8 unreadable long-term items. Items are matched by (section name, index).
**`table`** (printed on the page): four fixed sentences (Critical = Avoid; long-term counts; coverage; headline mapping). The counts "up to 3 Watch" and "4+ Watch" in `why` and `table` are hard-coded text, so they would be stale if `watch_for_wait` were overridden.

**`compare_signal(sig, v)`** (personal mode, adds `verdict.own_rules`): maps the signal code to a family (`long_term` long, `listing_only` listing, `skip`/`wait` hold, `cannot_judge` cannot) and the headline likewise (Apply long term long, Apply listing only listing, Wait/Avoid hold). Same family: `agrees = True`, "Your own thresholds (Settings) point the same way." Different: a note naming up to three drivers (hold), "too little of the evidence could be read" (cannot), or, for any other mismatch, a fixed sentence that "no flag in its sections reached Concern" followed by the signal's own reason.

**Verdict log.** `log_verdict` (from `subscription_tick`, after `log_signal`) writes `verdict_log(symbol, logged_at, headline, long_view, listing_view, coverage, fired_json)` only when `(headline, long view, listing view)` changed; `fired_json` is the driver list ("Section: item = status"). `GET /api/ipos/{symbol}/verdict-log` returns the last 50, newest first (not gated by public mode).

**Worked example (illustrative).** Long sections: Financials 8 Good + 2 Watch; Valuation Good, Concern, Good; Peers 2 Good; Risks 5 Good + 1 Watch + 1 Not readable; Governance 4 Good; News 1 Good. Totals: 22 Good, 3 Watch, 1 Concern, 1 Not readable; coverage 26/27 = 96%. Long view: 1 Concern so `Wait` ("1 Concern flag."). Demand and Technicals all Good, closed: `Supportive`. Headline `Apply (listing only)`, confidence High. What would change it: the Valuation Concern made Good gives 0 Concern and 3 Watch, so the headline would move to `Apply (long term)`.

### Display
`VerdictBlock` (top of the report card): "Rule-based verdict", headline coloured (Apply long term green, listing only and Wait amber, Avoid red, Cannot judge grey), long-term view, listing view, confidence, the two `why` sentences, "The flags that drove it" (open by default), "What would change it", the "Your own thresholds (Settings): agree/differ" box with the signal label, note and "Rules that fired", "The rules" table, and the label line. In public mode it shows `verdict_note` instead.

### Guard rails
Label "Rule-based verdict from the app's rules, not investment advice."; shown only in personal mode (the source says telling the public to apply or avoid generally needs SEBI registration); Critical cap; coverage gate; Not readable never helps; "worse inputs never improve the verdict" is tested over 300 random cases.
**Tension with `CLAUDE.md`:** the project rule says the pages never say buy or avoid and that the Verdict (Phase 11) is what reads them. The verdict does use the words Apply and Avoid; this is allowed only because of the personal-mode gate.

### Tests
`test_report.py`: `test_golden_verdicts` (all Good = Apply long term, High confidence; 6 Watch = Wait; one Concern = Wait but headline Apply listing only, with a Financials "what would change" line); Critical in Governance gives Avoid even with strong demand; low coverage gives Cannot judge and Low confidence; before the close the listing view is Cannot judge but the long-term headline stands; the monotonic property test (seed 7, 300 cases). Not tested: `compare_signal`, `log_verdict`, `/report` route, the cumulative branch of "what would change it", public mode.

---

## 6. Risk summary (`report.risk_summary`, `components/Risks.jsx` `RiskSummary`)

### Purpose
Group the Risks and Governance items into six blocks and name the most serious ones in plain words. No new reading, no new cut-off.

### Calculation
Only items of the sections named Risks and Governance. A block is chosen by the first block whose keyword list matches the lower-cased item name, in this order: Concentration (customer concentration, supplier concentration); Legal and regulatory (money at stake, court cases, litigation, sebi, wilful, approvals, regulat); Related parties and promoters (related-party, loans between, promoter, pledge); Money and proceeds (contingent, use of proceeds, proceeds, new money, employee options, offer for sale, insider); Governance and audit (board, independent, auditor, audit); Industry (industry); else Other. Each block is summarised with `F.summarize` (status, counts, coverage, line). `most_serious` = the top 3 flagged items (Watch, Concern, Critical) sorted by `ORDER`, each as the sentence "{name} ({value}): {status}, {source}." Output also has an overall `status/counts/coverage/line` and a fixed note that risk factors are printed in the company's order, not by size.

### Display
Risks tab, card "Risk summary" (`/report`, refetch 300 s): the overall line, a chip per block (status, line), "Most serious first" ordered list, or "No Watch, Concern or Critical flags among the risk checks that could be read." The card below it, `RisksBlock`, is the separate `/risks` view of the printed risk factors and says the number of risks tells nothing about how risky the company is.

### Tests
`test_risk_extra.py::test_risk_summary_groups_and_orders_by_severity`.

---

## 7. Verdict back-test (`backend/engines/verdict_backtest.py`)

### Purpose
Check whether the verdict's labels sorted past issues the right way round, using only what was known at the close of bidding. Nothing is tuned to outcomes.

### Listing view back-test (`GET /api/history/verdict-backtest`)
- **Inputs:** `issues {(symbol, open_date): {issue_price, close_date, listing_date, times{retail, qib}}}`, `listings` (first-day open and day 1, 5, 21, 63 closes from Yahoo), Nifty closes. Routes read `hist_sub`, `hist_ipo`, `hist_listing`, `index_daily`.
- **Calculation** (`build_rows`): issues with a close and listing date, oldest close first; issues with neither retail nor QIB times are skipped. For each issue: `prior_retail` = retail multiples of issues that **closed earlier** (never itself or the same day); `prior_open` = opening returns of earlier listings (`(list_open/issue_price - 1)*100` for issues whose listing date is on or before this close). `_market`: Nifty trend as of the close date (`hist.market_trend`, needs 21 closes) plus the average of the last 10 prior opening returns when at least 5 exist. `classify` builds the same Demand and Technicals items as the live report (`R.demand`, `R.technicals`) in a "closed" state and runs `R._listing_view`; the rank (`better_than`) is used only with 10 or more prior issues. Outcomes: for each horizon in `backtest.HORIZONS` (listing, day 1, week 1, month 1, month 3) the return `(price/issue_price - 1)*100` and its excess over the Nifty move.
- **`summarise`:** per label (Supportive, Mixed, Weak, Cannot judge, plus "All issues" as the base rate): `n`, `n_with_result`; and only when at least `MIN_N = 5` issues have a result: `share_up` (opened above issue price), `median_open_return`, and per horizon (day 1, week 1, month 1, month 3) `median_vs_nifty` when 5 or more have a Nifty comparison.
- **`verdict_on_result`:** one sentence. If Supportive or Weak lacks a median: "Too few issues ... to say". If Supportive's median is above Weak's and its `share_up` is higher: "The labels sorted them the right way round." Otherwise: "The labels did not separate the results ... should not be relied on until the rules are reviewed."
- Not tested by design: the long-term view, post-listing price checks, and issues closed before the Nifty history begins (Dec 2023) which are judged on demand alone (the route lists these in `not_tested`).

**Worked example (illustrative).** With thresholds as shipped and a rising market (average last-10 opening +8%), retail 20x and QIB 40x give `Supportive`; QIB 3x is below the 5x bar so `Weak`; retail 3x against ten earlier issues all at 5x ranks below the 25th percentile (a Watch) but one Watch alone still leaves `Supportive`; with no Nifty history and no prior issues, 2 of 3 items are readable (67%) so `Cannot judge`.

### Long-term view back-test (`GET /api/history/verdict-backtest-longterm`)
Only issues with a stored prospectus analysis and a listing date. `long_view_from_prospectus` uses only the sections Financials, Valuation, Risks, Governance (Peers and News are excluded because they read today's prices and headlines, which would leak the outcome). Labels `Apply`, `Wait`, `Avoid`, `Cannot judge`. `long_row` adds month 1 and month 3 returns and excess vs Nifty. `summarise_long(rows, horizon)` gives per label `n`, `n_with_result`, and with 5+ results `share_up`, `median_return`, `median_vs_nifty`. The route reports counts and, below 20 issues with a month-3 result, says too few analysed issues have listed long enough ago (about 40 older prospectuses need analysing, plan 24.4).

### Display
`History.jsx`: card "Would the verdict's listing view have helped?" (table of label, issues, share opened above issue price or "too few", median opening return, median vs Nifty for month 1, the "Reading" sentence, the long-term count line, `not_tested` bullets, disclaimer). Hidden in public mode (`hidden` response means no `issues`, so the card does not render).

### Tests
`tests/test_verdict_backtest.py` (10): weak vs strong demand with the real rules; falling market plus cold listings gives Mixed; too little to read gives Cannot judge; rank uses only earlier issues; rows scored against outcomes and groups summarised; small groups give counts only; non-separating labels reported; no ranking against own future; long-term label ignores Peers and News; long-term rows carry outcomes and small groups give counts only.

---

## 8. Plan my money (`backend/engines/planner.py`, `POST /api/plan`, `pages/Plan.jsx`)

### Purpose
Given a budget and the user's own demat accounts, suggest which applications to make, or say "Skip this week". Code only, no AI, and nothing about the budget or accounts is stored on the server.

### Inputs
Request model `PlanRequest`: `budget` (> 0, <= 1e9), `accounts[]` (max 20; each `name` 1 to 40 chars, `funds` 0 to 1e9, `shareholder_of[]`, `employee_of[]` up to 20 symbols each, upper-cased by the route), `style` (default `safer`; an unknown string falls back to `safer` inside `build_plan`), `reserve_pct` (0 to 90, default 25), `cap_pct` (10 to 100, default 40).
The route builds one dict per `board='mainboard'` IPO whose status is `open` or `upcoming` and that has a lot size and price cap: `{symbol, name, status, days_to_open, close_date, signal, lot_amount, categories, timetable}`. `signal` comes from `_signal_for`; if there is no analysis it falls back to `compute_signal([], None, ...)`, which yields Cannot judge. `categories` = `odds.compute_odds(sub, lot, price, 1)` with 1 account, each given `provisional`.

### Calculation
1. **Early exits** (verdict `skip`): no accounts ("Add at least one demat account to plan."); no open IPO, or budget below the cheapest open lot amount, or the largest account's funds below it ("Skip this week: ...").
2. **Money rules:** `soon` = upcoming IPOs with 0 to 7 days to open (`COMING_SOON_DAYS`). `reserve = budget*reserve_pct/100` **only if `soon` is not empty**, else 0. `spendable = budget - reserve`. `cap = budget*cap_pct/100`; for each IPO `cap_i = max(cap, lot_amount)` so a cap never rules out one lot.
3. **Eligibility** (`eligibility`) for open IPOs: any failed gate: out ("Fails your mandatory checks: ..."); `cannot_judge` or no quality: out with the signal's reason; else quality must be at least the style bar: Safer `quality_threshold` (60), Balanced `quality_floor` (40), Hunter 0. Demand is **not** considered here, and the `skip` signal code (weak demand) does not exclude an issue whose quality clears the bar. `wait` and open-but-before-last-day are eligible.
4. **Order:** Safer and Balanced by quality descending (ties keep input order); Hunter by (not strong demand, then retail x descending).
5. **Options per account** (`options_for(ipo, account, funds_left)`): *default options* (these form the plan): Retail 1 lot; if Retail is `full` and not provisional, `lots = max(1, min(floor(200000/lot_amount), floor(funds_left/lot_amount)))` with a note that extra lots are allotted too (provisional `full`: 1 lot, "this can change by the close"); Shareholder 1 lot only if the symbol is in the account's `shareholder_of` and odds exist (note: separate draw from Retail); Employee 1 lot only if in `employee_of`. *Alternatives* (not in the plan): small NII at `lots_applied` and big NII at its smallest bid, each only if `amount_blocked <= funds_left` at that moment (big NII note: net banking only, over Rs 10 lakh blocked, a win pays only the minimum NII allotment).
   Each option carries `p_low, p_high, p_mid = (p_low+p_high)/2`, `per_lakh = p_mid / (amount/100000)`, `lots_if_win` (the NII minimum lots for NII options, else lots), `provisional`, `subscription_x`.
6. **Greedy pick:** for each eligible IPO, for each account in the given order, take the default options sorted by `per_lakh` descending. An option is taken if `amount <= account funds`, `used_total + amount <= spendable` and `used_ipo + amount <= cap_i`. If a multi-lot Retail line does not fit, it falls back to 1 lot and is retried; anything else that does not fit is dropped. Funds, `used_total`, `used_ipo` are reduced as lines are taken. Each line gets a `why` ("Retail subscribed 20.0x: about 1 in 15 per account (6-8%). Quality 80%." plus any note); `_chance_words`: >= 99.5% "almost certain", < 0.5% "under 1 in 100", else "about 1 in {round(1/p)}". An IPO with no taken line goes to `skipped` ("passes your rules, but the budget, the per-IPO cap or the accounts' free funds left no room").
7. **Alternatives** are collected for every eligible IPO and account, then any (symbol, account, category) already taken as a line is removed. Alternatives are not checked against reserve, cap or budget.
8. If no lines: `skip` ("no IPO passes your rules with room in the budget").
9. **Summary** (`summarise`): lines that are "unsure" (`provisional` and `p_low >= 0.995`, i.e. look undersubscribed only because bidding is open) are left out of the chance. `chance_any_low/high/mid = 1 - product(1 - p_i)` over the sure lines (`None` if none are sure). Also `blocked`, `blocked_pct = round(100*blocked/budget)`, `wins_worst/typical/best` = sums of p_low/p_mid/p_high, `expected_lots = round(sum(p_mid*lots_if_win), 2)`, `pay_if_all_win = sum(lots_if_win * amount/lots)`, `unsure_lines, lines, accounts, ipos`.
10. **Timeline:** per IPO with a line: `blocked`, `apply_by` (close date), `allotment`, `refund`, `listing` from the timetable, `estimate: True`, sorted by `apply_by`.
11. **Notes:** a "still taking bids, re-check on the last day" note when any chosen IPO has signal `wait`; a note that undersubscribed-looking lines are left out of the overall chance.
12. The route adds `how_to_apply` (six steps, ending with "Each person applies only from their own demat account"), `disclaimer`, `as_of`, and echoes `settings`.

**Worked example (illustrative).** Budget Rs 60,000; accounts Me (Rs 40,000) and Mom (Rs 20,000); lot amount Rs 15,000; open: AAA (retail 20x, quality 80%) and BBB (retail 5x, quality 60%); SOON opens in 3 days; Safer style. Reserve = 25% = Rs 15,000, spendable Rs 45,000, cap 40% = Rs 24,000 per IPO. AAA is first (quality 80): Me takes 1 retail lot (Rs 15,000, 5.5% to 8%, mid 6.75%, per lakh 0.45); Mom's lot would take AAA to Rs 30,000 and break the Rs 24,000 cap, so it is dropped. BBB: Me takes 1 lot (22% to 32%, mid 27%, per lakh 1.8). Summary: blocked Rs 30,000 (50%); chance of at least one allotment = 1 - (1-0.0675)(1-0.27) = 31.9%, range 26.3% to 37.4%; expected lots 0.34. Mom's funds stay unused because of the cap.

### Output fields
`style, budget, lines[{symbol, account, category, lots, amount, p_low, p_high, p_mid, per_lakh, note, lots_if_win, provisional, subscription_x, why, name}], skipped[{symbol, name, reason}], alternatives[], coming_soon[{symbol, name, days_to_open, quality}], reserve, spendable, cap_per_ipo, verdict ("plan"|"skip"), message (skip only), summary, timeline, notes, how_to_apply, disclaimer, as_of, settings`.

### Display (`Plan.jsx`, route `#/plan`)
- Form: budget, three style radios ("Safer", "Balanced", "Listing hunter" with help text), up to 10 accounts (name, free funds, shareholder-of and employee-of symbol lists split on commas and spaces), "Make my plan".
- Result: if `skip`, the message. Else the sentence "Rs X blocked of your Rs Y (n%), across n IPOs and n accounts. Chance of at least one allotment: about N% (range lo to hi). If every line won you would pay Rs Z.", or "Chance of a win is not clear yet: bidding is still open." when `chance_any_mid` is null. A table of lines (IPO name linking to `#/ipo/SYMBOL` with the `why` text, account, category, lots, amount, chance range, an "I applied" button), notes, a "When" list, "Left out, and why", "Other options (not in the plan)", "Opening within a week" with the reserve, a "How to apply" disclosure and the disclaimer. Percentages are `Math.round(p*100)%`, null shows "unclear".
- Storage: `mine.js` keeps the form (budget, style, accounts) in browser `localStorage` under **`ipoai.profile`** (default budget 50,000, style `safer`, one account "Me" with funds 50,000). The server stores nothing; the whole form (budget, account names, funds and symbol lists) is sent in the POST body.

### Guard rails
`DISCLAIMER` is shown on every plan ("not a recommendation to invest, and a listing gain is never guaranteed ... Spare money only"); "Skip this week" is a first-class outcome; no countdown or "hot IPO" wording; every skipped IPO shows its reason; each account is the person's own (how-to step); no listing gain is forecast; big NII is only ever an alternative with its warning; provisional undersubscription is never counted as a sure win; unreadable profit or lender excludes an IPO.

### Tests
`tests/test_planner.py` (planner part, 8 tests): small budget never exceeds itself; four accounts with two shareholders give a separate second draw and the exact combined chance; big NII only as an alternative with the net banking note; final undersubscribed Retail switches to 13 extra lots under Rs 2 lakh while a provisional one stays at 1 lot and is excluded from the chance; budget below one lot, a failed gate, and no accounts give skip; styles set the quality bar; cap per IPO and reserve for IPOs opening soon; the chance of any win equals `1 - product(1 - p_mid)`. No test for the `/api/plan` route, `reserve_pct` 0, hunter ordering, or the employee line.

---

## 9. My applications (`pages/Applications.jsx`, `lib/mine.js`)

### Purpose
A private log of the applications the user made, so blocked money and results can be tracked. Entirely in the browser; there is no backend route.

### Storage
`localStorage` key **`ipoai.apps`**, a JSON array. `mine.js` `box(key, initial)` loads on start (bad JSON gives the default), writes on every change (failures in private mode are ignored) and notifies subscribers through `useSyncExternalStore`.
Line shape: `{id: Date.now()+Math.random(), status: "applied", symbol, name, account, category, lots, amount, allotted?}`. `addApp` is called by Plan.jsx "I applied" with `symbol, name, account, category, lots, amount` and shows a toast. There is no check for duplicates: tapping twice adds two lines.

### Calculation
Only one: "Money currently blocked in applications still awaiting allotment" = sum of `amount` over lines with status `applied`. Statuses: `applied`, `allotted`, `not_allotted`, `listed` (label "Listed / sold"). The "Lots allotted" number input appears for `allotted` and `listed` and is stored as typed (a string); nothing reads it.

### Display
Route `#/applications` (footer link "My applications"). Empty state links to Plan my money; otherwise a table with IPO link, account, category, lots, amount, a status select, lots allotted and Remove.

### Guard rails
Private by design ("kept only in this browser"); no PAN, bank or broker data is requested.

### Tests
None (frontend). Odds and plan values reach it only through Plan.jsx.

---

## 10. Watchlist (`pages/Watchlist.jsx`, `lib/store.js`, `components/IpoCard.jsx`)

- **Storage:** `localStorage` key **`ipoai.watch`**, a JSON array of upper-case symbols. `toggleWatch(symbol)` returns `added` or `removed`. The star (`WatchButton`) is on each IPO card; the Detail empty state for an upcoming IPO's Chances tab also adds to the watchlist. The nav shows a count badge.
- **Display:** route `#/watchlist`. Fetches `/api/ipos?tab=all` every 60 s and shows the `IpoCard` for each IPO whose symbol is saved. Empty state links to `#/browse/open`. Text: "Saved on this device only."
- **Calculation / guard rails:** none; nothing is sent to the server. Symbols of IPOs no longer in the list simply do not render (they stay in storage and in the count).
- **Tests:** none.
- Other keys in `store.js`: `ipoai.theme`; `Home.jsx` stores the card/table choice in `ipoai.view`.

---

## 11. Home (`pages/Home.jsx`)

Not a calculation: the landing page (hero, four status tiles, Discover list with tabs Open now / Upcoming / Closed / Listed, sort, name filter, "Why" cards, "Plan my money" band). Its link to this layer is `Featured`: for the open IPO with the earliest close it fetches `/subscription` and `/odds?accounts=1` every 60 s and shows the Retail chance (section 1). The hero and band link to `#/plan`. Copy says "Know your odds before you apply" and "your real allotment chances"; the odds are uncalibrated estimates, labelled as such inside the pages (see oddities).

---

## 12. Telegram alerts (`backend/alerts/rules.py`, `alerts/telegram.py`)

### Purpose
Two plain messages to the owner's Telegram, each sent at most once per IPO.

### Calculation
- `alert_candidates(conn, now)`: for mainboard IPOs whose open date or close date is today (IST):
  - `opens_today`: open date is today and IST time >= 09:00: "{company} opens for bidding today ({price text or "price band awaited"}). Open the dashboard to see the analysis."
  - `last_day`: close date is today and `10:00 <= IST time < BID_END (17:00)`: "LAST DAY: {company} closes at 5 pm today. Times the shares on offer were bid for so far: Retail Nx, small NII Nx, big NII Nx. Estimates only, not advice." ("no figure yet" for missing data).
- `due_alerts` removes pairs already in `alert_sent(symbol, kind)` (primary key). `send_due` sends via `telegram.send`; **only a successful send is recorded**, so when Telegram is not configured nothing is recorded and the alert fires once it is switched on (still subject to the time windows above).
- `telegram.send` posts to the Bot API with env `IPO_TELEGRAM_TOKEN` and `IPO_TELEGRAM_CHAT_ID`, returns False if either is missing or the call fails or is not HTTP 200, and never raises.
- Scheduler: `subscription_tick` runs every minute and calls `send_due` at the end of each run, whether or not a subscription poll was due.

### Guard rails
No recommendation wording; "Estimates only, not advice."; sent once; off by default.

### Tests
`test_phase2.py`: not recorded when Telegram is off; sent once with "LAST DAY" and "Retail 1.70x"; no last-day alert after the close.

---

## 13. Where things are stored and which routes exist

| Data | Where | Written by |
|---|---|---|
| Signal thresholds (4) and optional verdict threshold overrides | `data/settings.json` (`thresholds` sub-key is read by `flags.thresholds()`) | `PUT /api/settings` (localhost only) |
| Signal history | table `signal_log` | `log_signal` |
| Verdict history | table `verdict_log` | `log_verdict` |
| Alerts sent | table `alert_sent` | `alerts.rules.send_due` |
| Plan form | browser `localStorage` `ipoai.profile` | `Plan.jsx` |
| Applications | browser `localStorage` `ipoai.apps` | `Plan.jsx`, `Applications.jsx` |
| Watchlist | browser `localStorage` `ipoai.watch` | star buttons |

Routes in scope: `GET /api/ipos/{symbol}/odds?accounts=n`, `GET /api/ipos/{symbol}/signal`, `GET /api/ipos/{symbol}/report`, `GET /api/ipos/{symbol}/verdict-log`, `GET/PUT /api/settings`, `POST /api/plan`, `GET /api/review`, `GET /api/history/verdict-backtest`, `GET /api/history/verdict-backtest-longterm` (also `GET /api/history/backtest` which uses the signal settings).

---

## 14. Where `plan.md` and the code differ

| Topic | `plan.md` says | Code does |
|---|---|---|
| Settings file | 7: `settings.yaml` | `data/settings.json` (plan's own build note also says JSON) |
| Quota source | 6: engine reads the quota split from the RHP, never a constant | Odds use NSE's "shares offered" per category row; the RHP is not read for odds |
| Applications count | 6.3: use exchange application counts if shown; learn lots per application from basis-of-allotment; "odds now" and "projected odds at close" | Always the placeholder ranges `ASSUME`; no projection to the close; no after-allotment correction |
| `p = 1` case | 6.2: everyone gets the minimum and the rest is shared pro rata; "engine computes that case too" | `kind="full"` returns 100% and `lots_expected = lots applied`; no pro-rata computation (the planner's extra-lots rule is separate) |
| Expected lots | 6.2: `E = k*p*m` | `lots_expected` is the win size (`min_lots`); the expectation exists only in the planner summary (`expected_lots`) |
| Chance per Rs 1 lakh, "best category" | 6.4 / 6.5: odds table has chance per lakh and picks the best category; table has "Eligible?", quota, "Odds at close", evidence columns | Per-lakh is computed only in the planner; the odds page has no chance-per-lakh, best-category pick, eligibility column or evidence column |
| Signal labels and valuation band | 7: "Apply - long term" requires valuation within your band; "Wait for last day" before day-3 evening | Labels differ (section 2). Valuation and market are context lines only and never change the answer. "Wait" is shown while the issue is `open` and today is before the closing date |
| Gates | 7: profitable, growth over 3 years, no Red on auditor, promoter fraud or regulatory case, related-party debt repayment | Six checklist gates (adds wilful defaulter; "litigation" stands for the case check); only profitability is mandatory-to-read |
| Planner table | 17.2: "Verdict from your rules" column, bar for blocked vs budget, best/typical/worst case, "history" of the signal's past listings beside a line, per-lakh score | Table has no verdict column; blocked shown as text; `wins_worst/typical/best` are computed but not shown; no history beside lines; `per_lakh` is only a sort key |
| Planner step 1 | 17.1: the user confirms the money is spare | No confirmation control; the "Spare money only" sentence is in the disclaimer |
| Planner Hunter | 17.3: mandatory gates only | Also requires the signal not to be `cannot_judge` and quality to be readable |
| UPI cap | 17.3: Rs 5 lakh UPI cap enforced | Not enforced in the planner (retail extra lots are capped at Rs 2 lakh) |
| Planner re-run and alert | 17.3 step 7: Telegram sends the final plan on the last day | Not built; the last-day alert is a subscription summary only |
| Odds for undersubscribed | 17.3: extra lots when Retail is under-subscribed | Implemented, but never reachable from `/api/plan` in live use (section 15, item 1) |
| Modes | 24: `IPO_MODE=personal/public`, `IPO_PUBLIC_VERDICT`, `IPO_PUBLIC_GMP`, one `feature_on()` | A single env `IPO_PUBLIC_MODE=1`; no `feature_on()`; the signal and planner are not gated |
| Verdict files and routes | 24.5: `engines/verdict.py`, `GET /api/ipos/{symbol}/verdict` | Verdict lives in `engines/report.py` and is served inside `/report`; `/verdict-log` exists, no `/verdict` |
| Listing labels | 24.2: Strong / Moderate / Weak / Cannot judge | Supportive / Mixed / Weak / Cannot judge |
| Headline "Wait for the last day" | 24.2: a headline before day-3 evening | No such headline; the listing view reads Cannot judge until the close and the headline comes from the long-term view |
| Scoring | 24.3: points per input, labels via a table in `settings.json` | Counts of Watch/Concern/Critical (`_long_view`), no points; the table is code. Thresholds can be overridden in settings; the label table cannot |
| GMP | 24.1 to 24.5: GMP panel, `gmp_obs`, `use_gmp_in_verdict` | Built 21 Dec 2026 as an unofficial, information-only panel with manual entry and no scraper; never an input (see section 9 of this file) |
| Verdict log | 24.4: settings hash saved; Telegram alert on change | `verdict_log` has no settings hash; no verdict-change alert |
| Confidence | 24.2: High/Medium/Low from readable share | Same idea: >= 90 High, >= 70 Medium, else Low |
| Long-term labels | 24.2: Apply / Avoid / Wait for listing and price history / Cannot judge | Apply / Wait / Avoid / Cannot judge (no price-history wait) |

---

## 15. Code oddities noticed (not changed)

1. **Planner's extra-lots path is unreachable live.** `make_plan` sets `provisional = status == "open" and bidding_state != "final"`. For an issue whose status is `open`, `bidding_state` is never `final` (final requires closing day after 17:00, when `status_of` already says `closed` and the planner drops the IPO). So every open issue is provisional, Retail `full` always gets one lot, and its line counts as "unsure". Tests only reach the extra-lots path by passing `provisional=False` by hand.
2. **Closing-day figures are treated as final before they are.** Signal `last_day = today >= close_date` and report `closed = ... or last_day`, so from midnight of the closing day the signal applies its rules and the Demand section judges "at the close" using partial figures (QIB usually bids late). The text "once the last day's figures are in" does not match.
3. **Odds `provisional` is False between 17:00 and the final fetch.** After 5 pm on the closing day `status_of` is `closed`, so `provisional` is False even if the stored figures are still the last pre-close poll (final figures arrive from about 17:05, with retries until 19:00).
4. **Saving settings can erase verdict threshold overrides.** `save_settings` writes only the dict it is given (the four signal keys), replacing the whole file, so a `thresholds` key (read by `flags.thresholds()`) would be lost on the next Settings save. The current file has only the four keys.
5. **`validate` checks the floor against defaults, not the saved values.** A partial PUT (for example only `quality_floor`) is compared with `DEFAULTS` for the missing key. The Settings page sends all four, so this only affects direct API use.
6. **`ronw_min` is defined and never used** (the skill's check 4 return-on-net-worth cut-off). Return on net worth is judged through the checklist item `roe` instead.
7. **Hard-coded counts in verdict text.** "up to 3 Watch" and "4 or more = Wait" are literal strings; they go stale if `watch_for_wait` is overridden. `HEADLINE_RANK` in `report.py` is unused (the test defines its own rank).
8. **`compare_signal` fallback wording.** For a mismatch where the headline is "Apply (listing only)" but the signal is something else, the fixed sentence says "no flag in its sections reached Concern" even when a Concern exists (seen in the worked example in section 5).
9. **Valuation builder gaps.** If peers are `ok` but `premium_pct` is missing, or the peer status is anything other than ok/none/unread, no peer item is produced (it is neither unread nor counted).
10. **Verdict log is not gated in public mode.** `/verdict-log` has no public-mode check (the table stays empty in public mode only because `log_verdict` skips writing).
11. **Skip-path coming-soon text.** In early `skip` plans `coming_soon` is filled but `reserve` is not set, so `Plan.jsx` prints "A reserve of - is kept back" for those rows.
12. **Comment in `mine.js` understates what is sent.** It says only the budget and account names are sent; the POST also sends funds and the shareholder/employee symbols (nothing is stored server side).
13. **`verdict_backtest.build_rows` takes "the last 10" prior opening returns in close-date order**, not listing-date order, and requires at least 5.
14. **Tracker details.** "I applied" can add duplicates; `allotted` is stored as a string; the Chances stepper offers 1 to 6 accounts while the API allows 20 and the Plan page 10.
15. **Test scope note.** `tests/test_phase7.py` exercises the prospectus readers and `engines/financials.py` (peer view, WACA, contingent, ESOP) that feed the Valuation, Peers and Risks sections; it does not test any engine in this guide. There are no route-level tests for `/api/plan`, `/signal`, `/report`, `/api/settings` PUT, `/api/review` or the log writers. The tests that cover this layer (odds, planner, report, verdict back-test, history, lender checks, phase 2) pass: 77 passed on 11 Dec 2026.

---

## 16. How to extend

**Add or change an odds category or assumption**
1. New quota: add its smallest-bid and winner-lot tuple to `specs` in `compute_odds`, a range to `ASSUME`, the category to the `for cat in (...)` order and, in `main.get_odds` and `make_plan`, to the key tuple that builds `sub`. Add it to `CATEGORIES` in `Detail.jsx` and `CAT` in `Plan.jsx`, `Applications.jsx` and `planner.SQUARE`. Write the test beside `test_odds.py` first (a lottery, a full and an unknown case).
2. Calibrated applications: replace `ASSUME` with real lots-per-application per issue-size band in one place; keep the `estimated` flag and the printed assumptions until the calibration is documented.
3. Keep `kind` values stable; `Detail.jsx` and `planner.options_for` branch on them.

**Add a signal rule or setting**
1. Add the key and its default to `DEFAULTS` and `LIMITS` in `signal.py`, and a row to `FIELDS` in `Settings.jsx`. Remember `save_settings` replaces the file (oddity 4): merge in any other keys you want to keep.
2. New rule: add it to the order in `compute_signal`, add a `fired` line, and a test in `test_planner.py`. Context-only lines must say "it does not change the answer". Never feed GMP.
3. If the planner should react, read it in `planner.eligibility` or the sort key.

**Add or change a flag item**
1. Put the cut-off in `flags.THRESHOLDS` (watch and concern as a pair), then read it as `T["key"]` in the section builder, and show it in `rule`. Unknown or unreadable data must be `UNREAD` with a reason, never Good.
2. Add the item to the right section function in `report.py`. If it belongs on a new tab, add the section name to `F.SECTIONS`, `LONG_SECTIONS` or `LISTING_SECTIONS`, the `TAB` map in `Report.jsx` and the keyword blocks in `RISK_BLOCKS` if it is a risk.
3. For checklist-based items add the id to `CHECK_SECTION` (and `CRITICAL_IF_RED` if a Red should cap the verdict). Add a test in `test_report.py` (golden headline plus a case where the item is unread).
4. If parsing or label rules change anywhere below this layer, bump `CODE_VERSION` in `analysis/pipeline.py` so documents are re-read.

**Change the verdict rules**
Edit `_long_view`, `_listing_view`, `headline` and the four `table` sentences together (the counts in text are literal). Re-run `test_worse_inputs_never_improve_the_verdict`; it must still pass. Run `/api/history/verdict-backtest` to see how the listing labels sort past issues before trusting a change. Keep the label line and the public-mode gate.

**Add an alert kind**
Add a candidate to `alert_candidates` with a new `kind` string (the `alert_sent` primary key is `(symbol, kind)`, so one per IPO per kind), keep text free of recommendation wording, and test with `send_due` and a fake `post` as in `test_phase2.py`.

**Change the planner**
Options come from `options_for`, the choice from the loop in `build_plan`, and the exact chance from `summarise`. Any new field the page shows must be added to `Plan.jsx`; keep nothing server side. Add a case to `test_planner.py` using the `ipo()` helper. If you fix oddity 1, pass the real `provisional` meaning (open issue, figures not final) deliberately, and decide whether the extra-lots rule should apply after 17:00 on the last day, when the issue is already `closed` and not planned.

**Add a tracker field**
Edit `mine.js` (`addApp` shape) and `Applications.jsx`; localStorage values saved earlier will lack the new key, so read it with a default.

**Before reporting done:** `cd backend; .venv/Scripts/python.exe -m pytest -q` (all must pass), rebuild or let the dev server hot-reload the frontend, and check the page. Nothing is committed until the owner asks.

## 9. Grey-market premium (GMP), unofficial and information only (added 21 Dec 2026)

**Purpose.** Show the owner's own typed-in GMP readings beside an issue, clearly marked unofficial. **It is never an input** to the signal, planner, report card or verdict (`signal.py` and `test_planner.py` still hold that).

**Source (manual).** Typed in by the owner (figure in rupees, where it was seen, optional time). No scraper exists: on 21 Dec 2026 the one tracker checked (fnoscan.com, robots.txt allowed its pages, its terms bar scraping or redistributing data in breach of rights) said on its own page that GMP is hidden in line with SEBI guidelines, so there was nothing to read. Re-check sources before building any collector, and hand check it.

**Automatic source: IPO Master (added 21 Dec 2026).** `collectors/gmp_ipomaster.py`, job `gmp_tick` every hour (first run 120 s after start) and once at the end of every manual refresh (the Refresh button, `refresh_now`), logged as `gmp_ipomaster`. One request per run, to `https://ipomaster.net/ipo-gmp` through the shared polite client (the site updates daily, so most runs store an unchanged figure with a new time; its robots.txt allows all). The site's owner is a relative of the project owner, who arranged use of the page for this personal dashboard; its terms of use ask for written consent for public use, so keep that in mind if the app is shared widely. `parse` reads the GMP table (header cells `GMP` and `Price`; the company name is a row-header `th`, text before ` IPO`); a row whose GMP or price is not a rupee figure (for example a dash) is left out. `refresh` stores a reading only when the company name equals ours after dropping Limited/Ltd/Pvt/Private and punctuation (exact, no fuzzy match) **and** the page's price equals our `price_cap` within Rs 0.5, **and** `gmp.check_entry` accepts it; otherwise it is skipped and named in the run message. Readings are stored in `gmp_obs` with source `IPO Master` and `observed_at` = fetch time (the page gives a date, not a time). If the table cannot be found the run fails and is recorded (never a partial write). Hand check 21 Dec 2026 against the printed page: Krishna Buildspace +Rs 7 on Rs 136, Supreet Chemicals +Rs 12 on Rs 142, Anjali Labtech +Rs 250 on Rs 539, Carlsberg India +Rs 96 on Rs 425; 20 rows parsed, 10 matched our issues, all 10 stored.

**Table.** `gmp_obs(id, symbol, gmp_rs, source, observed_at UTC, entered_at UTC)`.

**Calculation (`engines/gmp.view`).** Keep the newest reading per source (names compared lower-case, trimmed). Age = now minus `observed_at`, in hours. Older than 24 h: `older_than_a_day` is true. Older than 72 h: left out. `pct_of_cap` = `gmp_rs / price_cap * 100`, 1 decimal; `implied_price` = `price_cap + gmp_rs`, 2 decimals; both null when the band is not announced. Readings are never averaged, merged or forecast from. `check_entry` refuses a figure whose size is above 3 times the top of the band (a typing mistake guard; 3 is our constant) or that is not a number.

**Access.** Anyone who can reach the app may read it. Writing (POST, DELETE) is allowed only from the machine running the app, like `/api/refresh`.

**Where it shows (redesigned 21 Dec 2026, `components/Gmp.jsx`).** The API adds a `gmp` field to every issue in `GET /api/ipos` and `GET /api/ipos/{symbol}` (`engines/gmp.headlines`: the newest current reading, with `gmp_rs`, `pct_of_cap`, `implied_price`, `source`, `age_hours`, `older_than_a_day` and `sources` = how many sources have a current figure; `null` when none, same 72 h rule as `view`). Four places: (1) a "Grey market, unofficial" cell in the key bar at the top of the issue page (percentage first and large, `+46.4%`, with `+Rs 250` small beside it; a fifth cell, so the bar has five columns, two on small screens); (2) a `GmpTag` pill on each Discover card; (3) the same pill under the company name in the table view; (4) the card on the Overview tab. The card shows, per reading, the percentage of the top of the band in large type (green above the band, red below) with the rupee figure beneath; the rupee figure leads only when the band is not announced. The tags put the percentage first too, a price ladder (centre line = top of the band, the bar and dot run to the implied price; scale +/-100% of the band, clamped), then source and age. A one-line warning is always visible; the full warning and the "how" text open under "What this number is, and is not". The owner's entry form sits under "Add a figure you saw" (open when no figure exists). Nothing is shown when no current figure exists, except the owner's empty form.

**Tests.** `tests/test_gmp.py::test_headlines_give_the_newest_current_reading_per_issue` (newest reading per issue, nothing older than 72 h, source count); `tests/test_gmp_ipomaster.py` (parse of the real table layout incl. a dash row left out and a non-GMP table ignored, name key, only exact name and price matches stored, layout change fails loudly); `tests/test_gmp.py` (latest per source, percent, hiding after 72 h, no percent without a band, negative figures, typing-mistake guard, enter-read-delete, bad input, other machines refused).
