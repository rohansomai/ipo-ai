# 03. Financials, valuation, peers, industry demand, lender checks, price indicators and history

Audience: a new developer. Everything below was checked against the source on 11 Dec 2026. Worked examples are marked **(illustrative)**: they are built from the formulas, with numbers taken from the tests where possible, not from a real live issue. Where something looks odd in the code it is listed in "Oddities noticed" (section 12) and flagged inline as **[ODD]**; nothing was changed.

Project rule behind all of it (CLAUDE.md): **never show a guess**. A figure that cannot be read or does not hang together is hidden or shown as "not readable" with its page. The pages compare and explain; they never say buy or avoid.

---

## 0. Map of the area

| Piece | Backend file | API route | Frontend |
|---|---|---|---|
| Statement table, growth, CAGR | `engines/financials.py` `build_statements` | `GET /api/ipos/{symbol}/financials` | `Financials.jsx` `FinancialsBlock`, `Statements`, `YearBars` |
| Key ratios table | `engines/financials.py` `build_ratios` (numbers come from `skills/scripts/calc.py`) | same | `Ratios` |
| Performance view (margins, return split, flags) | `performance_view` | same (`performance`) | `Performance`, `MarginLines` |
| Valuation at top of band | `valuation`, `eps_check` | same (`valuation`) | `ValuationBlock` -> `Valuation` |
| Peer P/E range (prospectus summary) | `peer_view`, reader `offer.read_peers` | same (`valuation.peers`) | `PeerBar` |
| Peer table (+live prices) | `peer_table_view`, `peer_sentences`, reader `offer.read_peer_table`, prices `collectors/peer_prices.py` | same (`valuation.peer_table`) | `PeerTable` (Valuation card) and `Peers.jsx` `PeersBlock` (Peers tab) |
| Fine print (WACA, pledge, contingent, ESOP, capacity) | `waca_view`, `contingent_view`, `esop_view`; readers in `analysis/offer.py` | same (`valuation.*`) | `FinePrint` |
| Gross profit, revenue splits, per-share, KPIs | `gross_profit_view`, `revenue_split_view`; readers in `analysis/fin_extra.py` (not in scope here) | same (`gross_profit`, `revenue_splits`, `extra`) | `FinMore`, `FinExtras` |
| Industry demand | `engines/industry_demand.py` | same (`industry`, `industry_demand`) | `IndustryDemand` |
| Lender checks and KPIs | `engines/lender_checks.py`, reader `offer.read_lender_kpis` | same (`lender_checks`, `lender_kpis`) | `LenderChecks`, `LenderKpis` |
| Demand vs history, market mood | `engines/history.py` | `GET /api/ipos/{symbol}/technicals`, `GET /api/history/summary` | `TechnicalsBlock` (`VsHistory`, `Market`) |
| Price indicators after listing, lock-ins | `engines/technicals.py` | `GET /api/ipos/{symbol}/price` | `Report.jsx` (outside this doc's files) |
| Backtest of the demand rule | `engines/backtest.py` | `GET /api/history/backtest` | `pages/History.jsx` |

How the Detail page uses them (`frontend/src/pages/Detail.jsx`): `ValuationBlock` appears twice (lines ~467 and ~474), `FinancialsBlock` in the "Company financials" card, `PeersBlock` on the `peers` tab, `TechnicalsBlock` three times (sections `trend`, `history`, `market`). All of `FinancialsBlock`, `ValuationBlock` and `PeersBlock` call the **same** endpoint `/api/ipos/{symbol}/financials` (one fetch per component; no shared cache is visible in these files, `useApi` may dedupe, not verified).

Data flow in one line: prospectus PDF text -> readers in `backend/analysis/` (store `fact`, `metric_result`, and `text_check` rows including `offer_data` and `fin_extra` JSON) -> `get_financials` in `app/main.py` reads the **latest analysis run** and calls the pure functions in `engines/` -> JSON -> React.

---

## 1. Shared inputs and conventions

### 1.1 Where the numbers come from

`get_financials` (`app/main.py` ~414-463):

1. `_latest_run(conn, symbol)`: newest `analysis_run`, preferring status `done` or `empty`. If there is no run or `status != 'done'` the route returns `{"available": false, "reason": ...}` ("The financial statements have not been read yet...").
2. `facts`: rows of table `fact` (`metric, period, value, verified`) for that run.
3. `periods`: `run.periods_json` (list such as `["FY24","FY25","FY26","3M Jun-26"]`).
4. `run.unit` (for example `"₹ million"`), `run.sector` (`bank_nbfc` => `lender = True`), `run.basis`, `run.pages_json`.
5. `ratios`: rows of `metric_result` with a non-empty period, as `{name: {period: value_text}}`. These strings are produced by `skills/scripts/calc.py` (`fmt`: `"12.3%"`, `"1.25x"`, `"39 days"`, `"n/a"`).
6. `offer_data`: `text_check` row id `offer_data` (`data_json`), written by `analysis/offer.py read_offer`. Holds `shares_before, fresh, ofs, structure_page, printed (EPS/NAV), peers, peer_table, waca, pledge, contingent, esop, capacity, lender_kpis, business_text`.
7. `fin_extra`: `text_check` row id `fin_extra` (readers in `analysis/fin_extra.py`: KPI table, management reasons, per-share EPS series, revenue split candidates, gross profit lines).
8. Price: `ipo.price_cap` (top of band). The floor is never used here.

Only **verified** facts are used (`_series` skips `verified` falsy or `value is None`). Changing any reader means bumping `CODE_VERSION` in `analysis/pipeline.py` (currently `"8-6"`) so documents are re-analysed.

### 1.2 Units

- Facts arrive in the document's unit. `TO_RUPEES = {"₹ thousand":1e3,"₹ lakh":1e5,"₹ million":1e6,"₹ crore":1e7,"₹ billion":1e9}`. `_factor(unit)` = rupees per unit divided by `CRORE = 1e7`, so everything in `statements` is **₹ crore**. If the unit string is not in that table `_factor` returns None and `build_statements` returns None (the route then answers "The statements in this prospectus could not be read into a table yet.").
- Example **(illustrative)**: 2,578.6 million = 2,578.6 x 1e6 / 1e7 = 257.86 crore.
- Share counts are plain numbers of shares; per-share figures are rupees.

### 1.3 Periods

`_is_year(p)` is true for `FY` followed by 2-4 digits (`FY26`, `FY2026`). Anything else (for example `3M Jun-26`) is a **part period**: shown, but muted in the UI (`className part`), never annualised, never used for growth, and ratios that need a full year are blank for it.

### 1.4 Rounding

Values in the statements table: 2 decimals. Growth, margins, CAGR: 1 decimal. P/E, P/B: 1 decimal; P/S: 2 decimals; market cap: whole crore; EPS and book value per share: 2 decimals; percentages in peer view: whole numbers (`premium_pct`, `pe_vs_median_pct`) or 1 decimal elsewhere.

### 1.5 Flag format

`engines/flags.py` holds one status vocabulary: `Good`, `Watch`, `Concern`, `Critical`, `Not readable` (`UNREAD`), and `Not applicable`. `item(name, value, rule, status, source, note)` builds one checked fact. Every cut-off is "our own rule of thumb". `flags.thresholds()` = `THRESHOLDS` dict overridden by `data/settings.json` key `thresholds`. In this area only `ebitda_drop_pp` (2.0) and the `lender_*` keys are read; the other `performance_view` cut-offs are literals in the code (see 3.4).

---

## 2. Statement table, growth and CAGR

**Purpose.** Show the restated profit and loss, balance sheet and cash flow in rupees crore, with year-on-year growth for revenue, EBITDA and profit, and a revenue CAGR headline.

**Inputs.** Verified `fact` rows (section 1.1). Metrics read: `SINGLE = revenue, other_income, pbt, pbt_pre, pat, finance_cost, depreciation, net_worth, total_assets, cash, cfo, employee_cost, other_expenses, tax, receivables, inventory`; plus `SUMMED = {total_debt_part -> borrowings, capex_part -> capex}`. For a single metric the **first** value stored for a period wins (`setdefault`); for part metrics all parts of a period are **added** (for example current plus non-current borrowings).

**Calculation** (`build_statements(facts, unit, periods)`):

- Hidden entirely (returns None) when the unit is unknown, or neither `revenue` nor `pat` has any value.
- `periods` is filtered to those where at least one metric has a value. `years` = those that are full years.
- **EBITDA** per period = `pbt_pre` (profit before the one-off/exceptional line) if present, else `pbt`, `+ finance_cost + depreciation - other_income` (other income treated as 0 if missing). If any of the three (profit, finance cost, depreciation) is missing, that period has **no EBITDA**. Part periods get EBITDA too.
  Worked example **(illustrative, from `test_fin_more`)**: pbt_pre 10, finance cost 2, depreciation 3, other income 1 -> EBITDA = 10 + 2 + 3 - 1 = **14** (not 64, which is what using the post-exceptional PBT of 60 would give).
- **Free cash flow** = `cfo - capex`, only for periods that have both.
- Rows shown (only rows that have data): Profit and loss: Revenue, EBITDA, Profit after tax (with growth); Balance sheet: Net worth, Total assets, Borrowings, Cash; Cash flow: Cash from operations, Capital spending, Free cash flow.
- **Growth** (`_growth`): for consecutive entries of `years`, `round((later / earlier - 1) * 100, 1)`; `None` if either value is missing or the **earlier is zero or negative**. It is keyed on the later year. Only the three P&L rows carry growth.
  Example **(illustrative)**: revenue 100 -> 130 gives +30.0%.
- **Revenue CAGR**: needs at least two years and positive first and last revenue. `n = len(years) - 1`; `cagr = ((last/first)**(1/n) - 1) * 100`, 1 decimal. Example: FY24 100 -> FY26 169 gives n = 2, CAGR = 30.0%. **[ODD]** `n` counts years in the list, so it assumes the years are consecutive (a gap in the list would understate the span).
- Output also carries `latest_year = years[-1]` and the internal `series` (popped by the route before sending, but used by `performance_view` and `valuation`).

**Output fields** (`statements`): `unit` ("₹ crore"), `periods`, `years`, `groups[{title, rows[{key,label,values{period:crore},growth{year:pct}|null}]}]`, `revenue_cagr`, `latest_year`.

**Display** (`Financials.jsx`): the headline tiles (Revenue, EBITDA, Profit after tax for `latest_year`, with "+x% on last year"), a sentence "Revenue has grown about X% a year from FY.. to FY..", `YearBars` (revenue and PAT bars, only when 2+ years), and the `Statements` table in the folded "Profit and loss, balance sheet, cash flow" block. Numbers use Indian grouping; no decimals at 100 or above, one decimal below. Growth shows green/red. Part-period columns are muted. The footer states how EBITDA is worked out.

**Edge cases and hide rules.**
- Unverified facts are never shown. A statement with no revenue and no PAT disappears altogether.
- Negative growth bases are blank, not "-" or infinity.
- **[ODD]** Statement EBITDA is always derived as above (`financials.py` does not read a company-printed EBITDA: `SINGLE` has no `ebitda`), whereas the ratio name in `calc.py` is "EBITDA margin (company EBITDA if given, else PBT + finance cost + D&A - other income)". The two tables can therefore differ when the company prints its own EBITDA.

**Tests.** `test_fin_more.py::test_ebitda_is_built_from_profit_before_the_one_off_line`. Reader-side tests in the same file (`analysis/statements.py`: wrapped labels, total profit under "Attributable to", pbt_pre kept apart) feed this table.

---

## 3. Performance view (margins, cost shares, return split, flags)

**Purpose.** Say in plain words how the business performed: margins and cost shares per period, earnings quality, a DuPont-style split of return on equity, one summary sentence and a few prompts ("Worth a closer look"). Facts and rules of thumb only; no verdict.

**Inputs.** The statements `series` and `periods/years/revenue_cagr` from section 2. Called as `performance_view(stmts, lender=lender)`. **Returns None** when there is no revenue or when the company is a lender (the UI then shows nothing for that block).

### 3.1 Rows (`rows[{key,label,hint,values{period:number}}]`)

A row is kept only if at least one period has a value; exceptions (KeyError, TypeError, ZeroDivisionError) become "no value". `_pct(a,b) = round(a/b*100, 1)` only when `a` is present and **`b > 0`**.

| key | Formula | Notes |
|---|---|---|
| `ebitda_margin` | EBITDA / revenue x 100 | all periods |
| `pbt_margin` | PBT / revenue x 100 | uses `pbt` (after one-offs) |
| `pat_margin` | PAT / revenue x 100 | |
| `employee_share` | employee cost / revenue x 100 | |
| `other_exp_share` | other expenses / revenue x 100 | |
| `other_income_share` | other income / PBT x 100 | blank when PBT <= 0 |
| `tax_rate` | tax / PBT x 100 | blank when PBT <= 0 |
| `cfo_pat` | CFO / PAT (times, 2 dp) | **full years only**, PAT must be > 0 |
| `ret_margin` | PAT / revenue x 100 (2 dp) | full years only |
| `ret_turnover` | revenue / total assets (2 dp) | year-end assets |
| `ret_leverage` | total assets / net worth (2 dp) | |
| `ret_roe` | PAT / net worth x 100 (1 dp) | same as the ratios-table ROE |

The four `ret_*` rows exist only if revenue, PAT, net worth and total assets exist at all, and for a year only if net worth, total assets and revenue are all **positive** and PAT is present. So a negative net worth hides the whole split for that year (`test_returns_split_needs_positive_net_worth`). Part periods are not annualised and never appear in `ret_*`.

Worked example **(illustrative, from the test)**: FY26 revenue 150, PAT 15, total assets 300, net worth 75. Margin 10.0%, turnover 0.5x, leverage 4.0x. Multiply: 10% x 0.5 x 4.0 = 20.0% = ROE 15/75 = 20.0%.

### 3.2 Summary sentence

Built only when there are 2+ years and a CAGR: "Sales grew about X% a year from FY.. to FY..". If PAT is positive at both ends: " Profit after tax grew about Y% a year." (same CAGR formula on PAT). If not both positive but both exist: " Profit after tax went from ₹a crore to ₹b crore." If EBITDA margin exists at both ends: " EBITDA margin rose/fell from a% to b%" (or "stayed at a%"). If a part-period pair exists and its revenue growth is known: " 3M Jun-26 sales were N% higher/lower than 3M Jun-25."

### 3.3 Part-year comparison (`stub`)

`_stub_pair(periods)`: among non-year periods, take the latest whose name ends in two digits and whose name with that number minus one (for example `3M Jun-26` -> `3M Jun-25`) is also present. Returns `{earlier, later, revenue, ebitda, pat}` growth percentages (same rule: blank if earlier value <= 0). The UI prints one line under the table when revenue or PAT growth exists.

### 3.4 Flags (`flags[{id,text}]`, all about the **latest year L versus the year before P**)

Needs at least two full years; with one year no flags can fire.

| id | Fires when | Threshold source |
|---|---|---|
| `rev_fall` | revenue growth L over P is below 0 | literal |
| `margin_drop` | EBITDA margin(P) - margin(L) > threshold | `flags.thresholds()["ebitda_drop_pp"]`, default **2.0** points, overridable in settings |
| `profit_spike` | revenue growth > 0 and PAT growth > 3 x revenue growth and PAT growth > 30 | literals (3, 30) |
| `receivables` | receivables growth minus revenue growth > 10 points | literal |
| `cash_conv` | CFO/PAT below 0.5 in **both** of the last two years | literal |
| `other_income` | other income is more than 20% of PBT in L | literal |
| `interest_cover` | cover = (PBT + finance cost) / finance cost; text "negative" when cover < 0, else flagged when cover < 2 | literal; needs finance cost > 0 |
| `leverage` | (borrowings - cash) / EBITDA > 4, only when EBITDA > 0 and borrowings > 0 | literal |

Growth for these uses `gr(m,a,b)`: blank if either value missing or the base <= 0.
**[ODD]** An inventory growth figure (`ir`) is computed and never used. The wording "Operating profit" in the `interest_cover` flags is really PBT plus finance cost (which includes other income).

**Output** (`performance`): `rows`, `summary`, `stub`, `flags`, `note` ("Margins and shares use each period's own sales... Flag thresholds are our own rules of thumb").

**Display.** `Performance` shows the bold summary, `MarginLines` (EBITDA and net margin line chart, only with 2+ years of data), the margins table (hint text in a tooltip), the stub sentence, a note if there is no EBITDA row ("depreciation was not read"), then an amber callout "Worth a closer look" listing the flags, or the muted line "None of our performance prompts fired for the latest year." The footer repeats "Prompts to read the prospectus, not verdicts."

**Tests.** `test_fin_more.py::test_returns_split_multiplies_back_to_return_on_equity`, `::test_returns_split_needs_positive_net_worth`. **There is no direct test for the flags or the summary sentence in the files reviewed** (they may be covered elsewhere, for example report tests; not checked).

---

## 4. Key ratios table

**Purpose.** A readable table of returns, debt and cash/working-capital ratios per period.

**Inputs.** `metric_result` text values from `skills/scripts/calc.py`. `build_ratios(ratios, periods)` only **selects, labels and filters**; it does no maths except the sanity check below. For a lender the route returns `[]` (ratios built for manufacturers would mislead).

**Selected rows** (`RATIO_GROUPS`, label -> calc name, matched by exact name or **prefix**):
- Profitability: EBITDA margin; Net profit margin (`PAT margin`); Return on equity (`ROE (year-end equity)`); Return on capital (`ROCE (EBIT / (net worth + debt), year-end)`).
- Debt: Debt to equity; Interest cover; Net debt to EBITDA.
- Cash and efficiency: Cash from operations vs profit (`CFO / PAT`); Days to collect from customers (`DSO (days, period-adjusted)`); Cash conversion cycle.

**Formulas in `calc.py`** (what the displayed text means; `div` returns None for a zero or missing denominator, errors become "n/a"):
- EBITDA margin = `D.ebitda / revenue` where `ebitda` is the company's printed EBITDA if given, else `pbt_pre` (else `pbt`) `+ finance_cost + depreciation - other_income`.
- PAT margin = PAT / revenue.
- ROE (year-end equity) = PAT / year-end net worth, **full 12-month periods only**.
- ROCE = EBIT / (net worth + total debt) at year end, EBIT = PBT + finance cost, full years only.
- Debt / equity = total debt / net worth. Net debt / EBITDA = (total debt - cash) / EBITDA, full years only. Interest cover = EBIT / finance cost.
- CFO / PAT = cash from operations / PAT.
- DSO = receivables / revenue x days in the period, where days = months x 365 / 12 (so a 3-month period is about 91 days).
- DIO / DPO use COGS (positive only) and are discarded if outside 0-1460 days; Cash conversion cycle = DSO + DIO - DPO, and is blank unless both DIO and DPO are sane.
- Output format: `%` rows `"12.3%"`, `x` rows `"1.25x"`, days `"39 days"`, missing `"n/a"`.

**Hide rules in `build_ratios`.**
- A row is kept only if at least one period is not `None`/`"n/a"`; missing periods show `"n/a"` (the UI prints a dash).
- **Cash conversion cycle** is dropped entirely if any value's absolute days exceeds **730** ("more than two years means the inventory or payables lines were misread"). `calc.py` itself already refuses stock or supplier credit over 1,460 days; the display adds a stricter 730 test on the final cycle.
- Prefix matching means `"Interest cover"` matches `"Interest cover (EBIT / finance cost)"`.

**Display.** `Ratios` in the folded "Key ratios" block; each label has a tooltip (the hint line). Part-period columns muted.

**Worked example (illustrative).** FY26 PAT 15, net worth 75 -> ROE 20.0%. Borrowings 60, cash 10, EBITDA 40 -> Net debt / EBITDA = 50/40 = 1.25x.

**Tests.** `test_valuation_7a.py`: `test_negative_cost_of_goods_gives_no_days`, `test_whole_cost_of_goods_gives_believable_days`, `test_days_beyond_four_years_are_not_stored`, `test_singular_and_bracketed_cost_lines_are_all_cost_of_goods` (they test `calc.py` and `labels.py`, via `tests.test_calc`). No test for the 730-day display filter was found.

---

## 5. Valuation at the top of the price band

**Purpose.** Say what the top of the price band values the company at, with P/E, P/B and P/S, and cross-check the share count against the EPS the prospectus prints. A wrong P/E is judged worse than none.

**Inputs.**
- `price` = `ipo.price_cap` (top of band).
- `stmts` from section 2 (`latest_year`, `series`: net worth, PAT, revenue).
- `offer_data`: `shares_before` (shares in issue before the offer), `fresh` and `ofs` (each `{shares, rupees, text}`, from `offer.read_structure`), `printed` (`read_basis`: printed basic and diluted EPS, year, page, quote), `structure_page`, plus the sections below.

**Calculation** (`valuation(stmts, offer_data, price, lender=False)`):

1. Hide (return `{"available": false, "reason": ...}`) when: no price ("The price band has not been announced yet."); no statements or no latest year; `shares_before` missing; fresh issue size unreadable (neither shares nor rupees).
2. `new` (new shares) = `fresh.shares` if known, else `fresh.rupees / price`. `fresh_cr` = (`fresh.rupees` if known else `new x price`) / 1e7. `after = before + new`. `mcap` (crore) = `after x price / 1e7`.
3. `nw, pat, rev` = latest-year net worth, PAT, revenue (crore).
4. **EPS cross-check** (`eps_check`): `own_eps = pat_cr x 1e7 / before`. Compare with the prospectus' printed EPS for the **same year** (`printed.eps_year == 2000 + yy` of `FYyy`; else "unchecked").
   - `gaps` = |own - x| / |x| for x in {diluted, basic} (non-zero). `best` = the smaller gap, so the closer of basic and diluted is used.
   - status `ok` if best <= **EPS_TOLERANCE 0.05**; `differs` if best <= **EPS_HIDE_ABOVE 0.25**; `failed` above that; `unchecked` when there is no printed EPS for the year, or no own EPS, or the printed EPS is 0.
   - `gap_pct` is reported against **diluted** only: `round((own/dil - 1) x 100, 1)`.
   - `failed` => the valuation is hidden, reason names both EPS figures and the page. Nothing is shown rather than risk a wrong value.
   - `unchecked` => fallback sanity test: find the face value from the fresh/OFS text ("face value of ₹ N"); if `before x fv / 1e7 > net_worth x 1.2` the valuation is hidden ("share count does not fit the company's net worth"). Skipped when the EPS agrees, because a loss-making company can have paid-up capital above net worth (Atomberg in the tests).
5. Outputs, with `eps_pre = printed diluted EPS if printed, else own_eps`:
   - `pe` = `price / eps_pre`, 1 dp, only if `eps_pre > 0` (**prospectus basis**: the same basis as the prospectus' peer table). `pe_basis` words say which of the two was used.
   - `pe_post` = `mcap / pat` (market value after the new shares over last year's profit), only if PAT > 0.
   - `pb` = `mcap / (net worth + fresh_cr)`, 1 dp, if that denominator > 0. (Net worth is topped up by the fresh issue proceeds.)
   - `ps` = `mcap / revenue`, 2 dp, if revenue > 0; **None for a lender**.
   - `eps_post` = `pat x 1e7 / after`; `book_value_ps` = `(net worth + fresh_cr) x 1e7 / after`.
   - `split` (fresh vs offer for sale): `total = fresh_cr + ofs_cr`; `company_per_100 = round(fresh_cr / total x 100)`; `at_cap` true when either part was stated in shares and valued at the cap.
   - Fields `shares_before`, `shares_new`, `shares_after` (rounded), `market_cap_cr`, `year`, `page`, `check`, `peers`, `waca`, `peer_table`, `pledge`, `contingent`, `esop`, `capacity`, `note`.
6. `note` is a plain-words paragraph (price, market value, year used, which P/E, and the check result text).

**Worked example (illustrative, numbers from `test_valuation_7a.py`).** Price 473; shares before 108,338,049; fresh issue ₹6.0e9; net worth 2,308.46 cr; PAT 291.65 cr; revenue 2,578.6 cr; printed diluted EPS 27.03.
- new shares = 6.0e9 / 473 = 12,684,989; after = 121,023,038; market cap = 121,023,038 x 473 / 1e7 = about 5,724 crore; fresh_cr = 600.
- own EPS = 291.65e7 / 108,338,049 = 26.92 vs 27.03: about 0.4% apart -> status `ok`.
- P/E (prospectus basis) = 473 / 27.03 = **17.5x**. P/E with new shares = 5,724 / 291.65 = **19.6x** (higher because of the new shares).
- P/B = 5,724 / (2,308.46 + 600) = 1.97 -> **2.0x**. P/S = 5,724 / 2,578.6 = **2.22x**.
- Test case: with `shares_before` 95,000,000, own EPS 30.70 is +13.6% from 27.03 -> `differs`, still shown; `pe` stays 17.5 because it uses the printed EPS. With 60,000,000 shares own EPS 48.6 -> `failed`, valuation hidden.

**Display** (`Valuation` in `Financials.jsx`):
- Four tiles: P/E prospectus basis, P/E with new shares, P/B, and P/S (or "Market value" in crore when P/S is None). A `None` P/E shows **"Loss-making"** only when the EPS is known and is zero or negative; if no EPS could be worked out it shows **"Not readable"** (fixed 11 Dec 2026; same rule for P/E with new shares, using `eps_post`).
- A definition list: market value, EPS (year, before IPO), "Check against the prospectus" (green "Matches ₹x printed on page n"; red "Differs x% from..."; or "printed..., not compared"/"Not cross-checked"), book value per share after IPO, shares after, new shares.
- Then the industry label, `SplitBar` (fresh vs OFS), `PeerBar`, `PeerTable`, `IndustryDemand`, `FinePrint`, and the `note`.
- If not available, an amber callout with `reason`.

**Edge cases.**
- Only top of band; before the band is announced everything here is hidden.
- Part-year net worth/PAT are never used; `latest_year` is the last full year.
- `pe` is None for two reasons: the EPS is zero or negative (the tile says "Loss-making") or no EPS could be worked out (the tile says "Not readable"). Fixed 11 Dec 2026.

**Tests.** `test_valuation_7a.py`: `test_a_matching_share_count_gives_two_named_pes`, `test_a_gap_of_five_to_twenty_five_percent_still_shows_but_says_so`, `test_a_gap_above_twenty_five_percent_hides_the_valuation`, `test_a_loss_maker_with_paid_up_capital_above_net_worth_is_not_refused`, `test_printed_eps_alone_gives_the_prospectus_pe_when_our_profit_is_missing`, `test_without_a_printed_table_the_valuation_still_shows_but_says_it_was_not_checked`, `test_tolerance_is_five_percent_of_the_closer_of_basic_and_diluted`, `test_price_to_sales_is_not_given_for_a_lender`; reader tests `test_printed_eps_is_read_for_the_latest_full_year`, `test_consolidated_tag_is_skipped_...`, `test_a_loss_is_read_with_its_sign`. **No test was found for the net-worth sanity fallback (the 1.2x rule) or for the `split` block** in the files reviewed.

---

## 6. Peers

There are three related things, all inside `valuation`: the prospectus' P/E range summary (6.1), the peer table (6.2) and its live prices (6.3). The company picks its peers; the product never adds its own ("We do not pick peers for the company").

### 6.1 Peer P/E range ("P/E against the peers the prospectus names")

**Inputs.** `offer.read_peers(pages)`: finds the heading "industry peer group P/E" (regex `industry\s+peer\s+group\*?\s*(?:p\s*/\s*e)`), looks in a 1,400-character window plus 900 characters of the next page for rows `highest`, `lowest` and `average|median|composite`. If highest and lowest are found: `{found, page, high, low, mid, mid_kind, quote}`. If the window says there are no comparable listed companies: `{found:false, none_comparable:true}`. A second pass looks for "comparison with listed industry peers" followed by such a denial. Otherwise `{found:false, none_comparable:false}`.

**Calculation** (`peer_view(peers, pe)`):
- `none_comparable` -> status `none` with the prospectus' sentence.
- not found -> status `unread` ("The prospectus' peer P/E summary could not be read.").
- else status `ok`; if our `pe` exists: `position` = "above the highest peer" if `pe > high`, "below the lowest peer" if `pe < low`, else "inside the peer range"; `premium_pct = round((pe / mid - 1) x 100)` (whole number) only when `mid` exists.
  Example **(illustrative)**: pe 17.5, peers low 12, high 30, average 20 -> "inside the peer range", premium = round((17.5/20 - 1) x 100) = **-12** (12% below the average).

**Output.** `valuation.peers`. It is also used by `app/main.py _peer_context`, which turns it into one context sentence for the rule signal ("Valuation: at the top of the band the P/E is ... inside the peer range (12x to 30x), 12% below their average. The company chooses these peers; shown for context, it does not change the answer."). When it cannot be said it gives a "gap" reason.

**Display** (`PeerBar`): a track from 0.8 x the smallest of {low, high, pe} (floor 0) to 1.12 x the largest, a shaded low-high band, a tick for the mid, a marker for this IPO. A chip shows the position and the percentage vs average/median/composite.
The chip class is `warn` when `premium_pct > 0`, `good` when it is 0 or below, and neutral when `premium_pct` is null (no mid printed, so no gap can be stated). Fixed 11 Dec 2026; before it turned green even for "above the highest peer".

### 6.2 Peer table

**Inputs.** `offer.read_peer_table(pages)`: scans pages from page 60 on for a header (`name of company/peer`, `companies`, or `particulars ... standalone/consolidated/face`), takes column order from the header words (revenue/total income/turnover/sales, face value, closing price/CMP, P/E, P/B, EPS (basic and diluted, or one), RoNW, NAV, PAT, market cap, net worth). Requires the header to contain face value, P/E and RoNW and at least 5 known columns, else the table stays **unread**. Rows are matched by regex; a row must have exactly as many numeric tokens as columns, else it is dropped. The first row labelled "our company" (or the first row when the table has a "listed peers" label) is the issuer's own row (`company`); the rest are peers. `N.A.`, `nil`, `-`, `[●]` become None. Each peer gets `check = |price/pe - eps_diluted| / eps <= 6%` (True/False, None if a figure is missing), which catches a column mix-up. Also read: `unit` (lakh 1e5, crore 1e7, million 1e6; the view defaults to 1e6 when unknown) and `price_date` (for example "March 31, 2026").

**Calculation** (`peer_table_view(tbl, pe, pb, max_peers=5, prices=None)`):
- Hidden (`status: "unread"`) when no table or no peers.
- `revenue_cr = round(value x unit / 1e7, 1)`.
- Each peer row: `name, basis, revenue_cr, price, fv, pe, pb, eps (diluted), ronw, nav, check`.
- **Live merge** (see 6.3): if a live quote exists **and** (the printed price is missing **or** `0.4 <= live/printed <= 2.5`) then add `live_price` (2 dp), `day_pct` = `(price / prev_close - 1) x 100` (1 dp), `live_pe = price / eps` (1 dp, only if EPS > 0), `since_print_pct`, `live_time`, `live_symbol`, `ret_1m`, `ret_3m`, `vol_ratio`. A ratio outside 0.4 to 2.5 means a wrong company match or a split, so the live figures are left out.
- **Peer selection:** if more than 5 are named, keep the **5 closest in revenue** to this issue (smallest |peer revenue - issue revenue|; peers with no revenue sort last); needs the issuer's own revenue, otherwise no cut. `named` keeps the original count.
- `issue` = `{revenue_cr, eps (printed diluted EPS from the issuer's row), ronw, nav, pe, pb}`; `pe`/`pb` are **our** values at the top of band, everything else is the prospectus' printed row.
- `median` over the **shown** peers for `pe, pb, ronw, revenue_cr, live_pe, ret_1m, ret_3m, vol_ratio` (`_median`: ignores None, even count -> average of the two middle values rounded to 2 dp, else None).
- `rank` for `pe, pb, ronw, revenue_cr`: `rank = 1 + (number of peers with a higher value)`, `of = peers with the figure + 1`; None when the issue has none. Rank 1 is the highest (for P/E, the most expensive).
- `closest` = the shown peer nearest in revenue; `pe_vs_median_pct = round((pe / median pe - 1) x 100)`.
- `live_at` = latest `live_time` of shown peers; `live_count` = peers with a live time.
- `summary` (`peer_sentences`) = plain sentences: size rank, return-on-net-worth rank, P/E rank ("the most expensive", "the cheapest" or "the Nth most expensive"; with "(N% above/below the peer median P/E of Xx)" or "in line with"), "The peer closest in size is X.", and "The company named N listed peers and we show the K closest in size; the company chose them, so they may flatter it."

Worked example **(illustrative, from `test_peer_prices.py`)**: peers A (rev 120, P/E 30, RoNW 10), B (900, 40, 20), C (50, 20, 5); issue revenue 100, P/E 35, RoNW 12. P/E ranks: B 40 and ... one peer above 35 -> rank 2 of 4 -> "the second most expensive of 4"; median P/E 30 -> (35/30 - 1) = +17% -> "17% above the peer median P/E of 30x"; RoNW 12 is above 10 and 5 -> rank 2 of 4; closest in size is A (|120-100| = 20). With P/E 99 -> "the most expensive of 4"; with 5 -> "the cheapest of 4".

**Where it is built.** `valuation()` builds `peer_table` once without prices; the route then **rebuilds** it with prices: `if val.available and val.peer_table.status == "ok": val["peer_table"] = peer_table_view(pt0, pe, pb, prices=load_prices(conn, names))`, where `names` are **all** named peers (not only the five shown).

**Display.**
- `PeerTable` (Valuation card): a table with This IPO, each shown peer, and a "Peer median" row. Columns: revenue, P/E, P/B, RoNW, EPS, printed price; and when any live quote exists (`live_count > 0`): live price with day change, live P/E, 1 month, 3 months, volume vs usual. Chips "size / return on net worth / P/E n of m (1 = highest)". Fine print states how many peers the company named, how many are shown, the print date, the page, and the Yahoo delay disclaimer with a time stamp; "a peer with no quote shows a dash". The "This IPO" row shows its P/E under the Live P/E column too.
- `Peers.jsx` `PeersBlock` (Peers tab): a transposed grid: columns are This IPO, each peer (with the Yahoo symbol minus `.NS`), Peer median, "Where this IPO stands". Groups: Size (revenue), Quality (RoNW, EPS), Value (P/E on prospectus basis, P/B, printed price, live price, P/E at live price), "How the stock has been trading" (1 month, 3 months, volume vs usual). A row is shown only if at least one peer has the value. Rank dots use `place(mine, others)` = same rank rule as the backend; "highest/biggest/most expensive/best/busiest first" is the direction word per row (EPS and price rows carry no ranking). The server-side summary sentences are printed at the top. The median in this table is **recomputed in the browser** from the shown peers (same rule, rounded to 2 dp).
- If `valuation.peer_table` is missing or not `ok`, `PeersBlock` shows "The prospectus names no listed peers we could read, so there is nothing to compare yet. We do not pick peers for the company."
  `peer_table` only exists inside an *available* valuation. When the valuation is hidden (no price band yet, EPS check `failed`, share count unreadable) the Peers tab now says so and gives `valuation.reason` ("The peer comparison needs our value ratios, and they are hidden: ..."); the "names no listed peers" text is shown only when the valuation is available but no peer table was read. Fixed 11 Dec 2026.

**Edge cases and hide rules.**
- Unreadable table layout -> hidden, never guessed (column set must match, row cell count must match).
- Live price far from printed price -> that peer's live fields omitted.
- When the printed price is missing there is nothing to check the live price against, so that peer's live fields are omitted (condition is `r["price"] and 0.4 <= live/printed <= 2.5`). Fixed 11 Dec 2026; test `test_live_price_is_left_out_when_the_prospectus_prints_no_price_to_check_it_against`.
- Median and rank cover the shown (up to five) peers, not all that were named.
- Rank words go up to "sixth" (`_ORD`); beyond that the digit is used. With at most 5 peers plus the issue, "of 6" is the maximum.

**Tests.** `test_peer_prices.py`: `test_peer_view_adds_live_price_pe_and_drops_a_price_that_cannot_be_the_same_company`, `test_peer_sentences_use_plain_words_and_the_right_direction`. No test for the five-closest cut or for `read_peer_table`/`read_peers` was found in the files listed in the brief (reader tests may live in other test files).

### 6.3 Live peer prices (`collectors/peer_prices.py`)

**Purpose.** Show today's delayed price, P/E, 1 and 3 month price change and volume vs usual next to the printed ones.

**Source.** Yahoo Finance, delayed and unofficial, through the polite client (`collectors/http.py`, 2.5 s gap). Two URLs: name search `https://query1.finance.yahoo.com/v1/finance/search?q=...&quotesCount=6&newsCount=0` and chart `.../v8/finance/chart/{sym}?range=3mo&interval=1d`. (NSE `quote-equity` is not used and nothing works around exchange blocking.)

**Symbol matching.**
- `name_norm`: lower-case, `&` -> "and", collapse spaces, drop punctuation. It is the key in `peer_ticker`.
- `_tokens` drops noise words (`limited ltd private pvt india indian company co corporation corp the and of industries services`) and one-letter words.
- `pick_symbol(name, quotes)`: only symbols ending `.NS` and containing no `-` (so trade-for-trade series like `HAPPYFORGE-BL.NS` are rejected). The result's short name is tokenised; the **shorter** token set must match entirely into the longer, where a word matches if equal or if one begins the other (min length 3), to allow exchange abbreviations ("ENG." for "Engineering"). Otherwise None.
- Search query is the name with Limited/Ltd/Private/Pvt removed, spaces as `%20`.

**Refresh** (`refresh(conn, client, names, max_age_minutes=30, now=None, limit=60)`):
- De-duplicates names, takes at most 60 per run.
- Unknown name: search once and store in `peer_ticker` (`status` `ok` or `none`). An **empty** quote list is treated as possible throttling: counted as failed and **not** stored, so it is retried next time. A stored `none` is permanent (never retried). Any exception counts as failed and the loop continues.
- Known ok symbol: skip if `peer_price.fetched_at` is less than 30 minutes old; else fetch the chart, store `peer_price` (price, previous close, market time) and `peer_trend` (1m, 3m, volume ratio, days). Returns `(priced, failed)`.

**Parsing.**
- `parse_price`: `price = meta.regularMarketPrice`; `prev_close` = the second-last non-null close (so "day change" = live vs the previous candle's close); `market_time` = `regularMarketTime` as ISO UTC; None if no price or no closes.
- `trend(res)`: rows with a close; `ret_1m = (last / closes[-22] - 1) x 100` needs **at least 22** closes; `ret_3m = (last / closes[0] - 1) x 100` needs **at least 55** closes (the request is 3 months, about 63 trading days); `vol_ratio = (average of last 10 volumes) / (average of the 50 volumes before them)` needs at least **40** volumes, else None. All 1 dp except the ratio (2 dp).
  Worked example **(from the test)**: closes 100..159 (60 days), volumes 50 x 1000 then 10 x 2000 -> ret_3m = 159/100 - 1 = 59.0%; ret_1m = 159/138 - 1 = 15.2%; vol_ratio = 2000/1000 = 2.0; with only 10 days all three are None.
- `load_prices(conn, names)`: joins `peer_ticker` (status ok), `peer_price`, `peer_trend`; returns `{name_norm: {symbol, price, prev_close, market_time, fetched_at, ret_1m, ret_3m, vol_ratio}}`. **[ODD]** There is no age limit on read: if fetching stops, the last stored price keeps being shown (the page does show "as of" the latest `market_time`).

**When it runs.** `app/main.py peer_price_tick`, an APScheduler job every 30 minutes (first run 90 s after start; not run when `IPO_NO_SCHEDULER=1`). It collects peer names from `offer_data.peer_table` of every **mainboard issue that has not listed** and whose latest analysis run is `done`. Issues that have already listed are skipped. The run is logged via `nse.run_logged` as "N priced, M failed". Tables: `peer_ticker`, `peer_price`, `peer_trend` (defined in `app/db.py`).

**Tests.** `test_peer_prices.py`: `test_symbol_matching_accepts_exchange_abbreviations_and_rejects_other_companies`, `test_price_is_read_from_the_chart_with_the_previous_close`, `test_refresh_resolves_once_and_respects_the_price_age`, `test_trend_reads_price_change_and_volume_against_usual_and_says_none_when_short`.

---

## 7. Fine print: WACA, pledge, contingent liabilities, ESOP, capacity

Shown in the "Read before you apply" list (`FinePrint`). Readers are in `analysis/offer.py` (regex over the prospectus text, each keeps its page and quote); the views are in `engines/financials.py`.

| Item | Reader | View | What the UI says |
|---|---|---|---|
| What earlier buyers paid (WACA) | `read_waca`: finds "...transactions (...) weighted average cost / WACA" followed by "cap price" within 500 chars; each row ends in two cells (floor, cap: `[●]` or `N.A.`), so the value is the token just before. Rows classed primary / secondary / last-five (all, primary only, secondary only). `na` means "none". | `waca_view(waca, price)`: rows for keys `primary` ("New shares issued in the last 18 months"), `secondary`, `last5`, `last5_primary`, `last5_secondary`; skips `none`; `value=None` for `na`; `times_at_cap = round(price / value, 1)` if value is a non-zero number. Status `ok` or `unread`. | "...: ₹v (top of band is Nx that)" |
| Promoter pledge | `read_pledge`: sentences naming promoter and pledge/encumbrance; skip risk-factor wording (risk, may, could, would, should, "minimum promoter"). "none" if a denial sentence has no exception words; "qualified" if the denial has `except/other than/save as/apart from`; "present" if a numeric pledge sentence has no denial. | passed through (`valuation.pledge`, default `{"status":"unread"}`) | good "None...pledged"; red "Some ... pledged" with the quote; amber "None pledged, with an exception"; otherwise "Not read" |
| Claims not on the balance sheet (contingent liabilities) | `read_contingent`: section titled in capitals, with "particulars", unit from the first 600 characters; line amounts to crore, total printed or the sum of lines | `contingent_view(cl, net_worth_cr)`: status `ok` if total > 0, `none` if 0, `unread`; `pct_net_worth = round(total / latest net worth x 100, 1)` when net worth > 0 | tone `warn` when `pct_net_worth > 25`; says "(our sum; the prospectus prints no total)" when summed by us |
| Employee stock options | `read_esop`: "options outstanding" row (latest column); several schemes -> status `multiple` (no sum, "would be a guess"); else shares that would arise; else "no scheme" sentence | `esop_view(esop, shares_before)`: `pct_of_shares = round(outstanding / shares_before x 100, 1)` | tone `warn` when over 5% |
| Capacity use | `read_capacity`: rows with "capacity utilisation" and 2-6 percentages, all within 0-100, "%" nearby; up to 6 rows | passed through (`status: read` only) | label with percentages, "latest period first" |

Worked example **(illustrative)**: WACA primary ₹80, cap price ₹473 -> 473/80 = 5.9 -> "top of band is 5.9x that". Contingent liabilities ₹120 crore, net worth ₹2,308 crore -> 5.2%. 300,000 options, 108,338,049 shares before -> 0.3%.

Hide rules: anything unreadable becomes "Not read from this prospectus" (never a number). The WACA threshold `waca_floor_ratio` (0.5) in `flags.py` is a checklist cut-off, not used here.

**Tests.** None of these readers or views is covered by the nine files in the brief (a search of those files finds no WACA, pledge, contingent or ESOP test); `test_fin_more.py` only touches the lender siblings reader. Treat them as untested here.

---

## 8. Gross profit, revenue split, per-share and KPI blocks

Readers live in `analysis/fin_extra.py` (out of scope except for how the engine uses them). The engine only **accepts a candidate when it ties to the restated statements**.

- **Gross profit** (`gross_profit_view(lines, revenue_cr)`): each printed KPI line has parallel `revenue` and `gross` columns. For each unit multiplier in order `0.1` (million), `0.01` (lakh), `1.0` (crore), `0.0001` (thousand), a column is kept only if `rev x k` equals one period's statement revenue within `max(0.5% of revenue, 0.02 crore)`; that match also names the period. First matching period wins (`setdefault`), and the first unit that matches anything is used. Output `values{period:{value (crore), page, quote, definition}}` and `margin{period: value/revenue x 100, 1 dp}`. Hidden (None) when nothing matches (peer columns and other measures are dropped). Note says the company's own definition is not restated.
  Example **(from the test)**: printed revenue 10,937.25 and gross profit 4,042.70 (million) vs statement revenue 1,093.725 crore -> k = 0.1, gross profit 404.27 crore, margin 37.0%.
- **Revenue split** (`revenue_split_view(cands, revenue_cr, top=3)`): a candidate table (rows that add up to a total, by product, geography...) is kept only if its **total** equals statement revenue in **every** column in one unit (`k` in 0.1, 0.01, 1.0; tolerance `max(0.1% , 0.02 crore)`, all periods distinct). Duplicates (same row labels) are dropped; up to 3 are shown. Each row has `values` and `share` (value / total x 100, 1 dp).
- **Per-share series and KPI table / management reasons** (`extra` in the response) are passed through unmodified from `fin_extra`. The UI prints per-share EPS (basic, diluted) per full year with NAV if read, plus the company's KPI table and MD&A reasons with page numbers.

**Display.** `FinMore` ("Where the money comes from, and per share") and `FinExtras` ("The company's own numbers, and its reasons"). Each table prints its page; the fine print says the table is shown only when its rows add up and the total equals restated revenue.

**Tests.** `test_fin_more.py`: gross profit (`test_gross_profit_line_with_a_wrapped_revenue_label_...`, `test_gross_profit_whose_revenue_matches_no_period_is_dropped`), splits (`test_a_split_that_adds_up_...`, `..._does_not_add_up_...`, `test_a_split_is_shown_only_when_its_total_is_the_statement_revenue`), per share (`test_per_share_reads_each_full_year_and_skips_the_part_year`, `test_per_share_with_one_year_only_stays_unread`), KPI Units layout. `test_fin_extra.py`: KPI rows and units, peer-comparison page stays unread, management reasons keep the reason or say none, a row with a wrong number of columns is dropped.

---

## 9. Industry demand ("how the last IPOs in this industry were received")

**Purpose.** Context about how past issues in the same industry were subscribed and how they opened and traded. Not a forecast.

**Inputs.**
- The industry tag of this IPO: `analysis/industry.py industry_tag(company, peer names, business_text, lender)`. A lender is always `Banks and lenders`. Otherwise every other tag scores `3 x (regex hits in company name + peer names) + min(hits in the business sentences, 12)`; the best score wins, ties go to the earlier tag in the list; **a best score below 4 gives `Other`**. (Written for this feature but not part of the files in the brief; stated as read.)
- The tag of past issues: `analysis/industry_seed.csv` (`symbol,industry,source`), hand-kept; 40 rows today. `load_seed` returns `{SYMBOL: {industry, source}}`, empty if the file cannot be opened.
- Tables `hist_ipo` (company, dates, issue price), `hist_sub` (shares offered/bid per category), `hist_listing` (`list_open`, `d21_close`).

**Calculation** (`industry_demand(conn, tag, exclude=None, limit=10, seed=None)`):
- `syms` = seed symbols with this tag, excluding the issue itself.
- Hidden (`status:"none"`) if the tag is empty or `Other`, or no seed symbol matches. Output then only has `industry` and `tagged_total`.
- Otherwise the **10 most recently listed** (only rows with a `listing_date`) are loaded (`LEFT JOIN` to `hist_listing`, so an issue without listing prices still appears with blanks).
- Per issue: `listing_gain_pct = (list_open / issue_price - 1) x 100` (1 dp) - the first-day open, not a close; `gain_21d_pct = (d21_close / issue_price - 1) x 100` (about one month, 21 trading days); `total_x`, `retail_x`, `qib_x` = `shares_bid / shares_offered` for the categories `total`, `retail`, `qib` (1 dp; blank if offered is 0 or missing).
- Summary: `n`, `with_listing` (issues with a listing gain), `avg_listing_gain_pct`, `positive` (gain > 0), `avg_total_x`.
- `status` = `thin` when fewer than **3** issues else `ok`.

Worked example **(from the test)**: issues A (price 100, open 130, 21-day 150, subscribed 40x), B (200 -> 190 -> 180, 2x), C (50 -> 50, no 21-day, 10x). Gains +30.0, -5.0, 0.0 -> average (30 - 5 + 0)/3 = 8.3%; positive = 1 of 3; average subscription = (40 + 2 + 10)/3 = 17.3x. Listed newest first: C, B, A.

**Output** (route): `industry` (tag) and `industry_demand` `{status, industry, issues[...], summary, tagged_total}`.

**Display** (`IndustryDemand`, inside the Valuation card): hidden when `status` is `none` or no issues. `ok`: "N recent issues: opened +x% from the issue price on average (p of w opened higher), subscribed Yx on average." `thin`: "Only N recent issue(s) in this industry so far, too few to call a pattern." A table lists each issue (listing date, subscription total/retail/institutions, opened, after 1 month). Fine print: labels come from a hand-kept list of the last N listings "set from company names, so some are rough" and "Past reception does not predict this issue." The industry label is also shown above ("our label, set from the prospectus").

**Edge cases.** Only issues present in the seed file are counted; the page states the seed size. To widen coverage add rows to the CSV (no code change; the tag names must be those in `analysis/industry.py INDUSTRIES` plus `Other`; the test enforces this).

**Tests.** `test_industry_demand.py`: `test_same_industry_issues_are_summarised_and_the_issue_itself_is_left_out`, `test_thin_none_and_other`, `test_the_seed_file_loads_and_uses_the_tag_names_the_tagger_uses`. **[ODD]** the last test hard-codes `len(seed) == 40`, so adding a row to the seed file will fail it; update the number when extending the CSV.

---

## 10. Lender checks and lender KPIs

**Purpose.** For NBFCs and banks, the manufacturer checks (margins, days to collect, borrowings vs net worth) mislead, so a separate set is used: profitability and growth, return on net worth, bad loans, capital cushion, borrowing intensity.

**Inputs.**
- `lender = run.sector == "bank_nbfc"` (decided by the analysis run).
- `stmts` (section 2) for profit, revenue, net worth, borrowings. `series_of(stmts)` flattens the group rows into `{key: {period: crore}}`.
- `lender_kpis` from `offer.read_lender_kpis(pages)`: rows for Gross NPA (`gnpa`, %), Net NPA (`nnpa`, %), Capital adequacy CRAR (`crar`, %), AUM (₹ million), NIM (%), cost to income (%), plus siblings `nii` and `roe` (read only when found on a page that also prints the company's own NIM row with identical five values, because the industry chapter prints the same labels for other lenders). A row needs 3 or more values; the first page with such a row wins. Values are ordered: latest period, same period a year earlier, latest full year, a year before, two years before (named columns only when exactly 5 values). A percentage metric must have at least three `%` signs or "(in %)" on the line.
- Thresholds from `flags.thresholds()`: `lender_growth_watch` 10, `lender_roe_watch` 10, `lender_roe_concern` 6, `lender_gnpa_watch` 3, `lender_gnpa_concern` 5, `lender_nnpa_watch` 1.5, `lender_nnpa_concern` 3, `lender_crar_watch` 20, `lender_crar_concern` 15, `lender_lev_watch` 5, `lender_lev_concern` 7.

**Calculation** (`lender_checks(stmts, kpis, T)`; always returns **7 items**, in this order). Last three full years only (`fy` = last 3 years starting with "FY").

| # | Item | Value | Concern | Watch | Good | Unread when |
|---|---|---|---|---|---|---|
| 1 | Profit after tax | "FY24 20 -> FY25 25 -> FY26 30 (₹ crore)" | latest <= 0 | previous > 0 and latest < 0.9 x previous (fell more than 10%) | else | fewer than 2 full years of PAT |
| 2 | Revenue growth a year | CAGR over the years shown, `((last/first)**(1/n) - 1) x 100`, signed, 1 dp | CAGR < 0 | CAGR < `lender_growth_watch` (10) | else | fewer than 2 revenue years or first <= 0 |
| 3 | Return on net worth (latest full year) | printed `roe` KPI, index 2 | < 6 | < 10 | else | `roe` not read |
| 4 | Gross bad loans (gross NPA) | `gnpa` index 0 (latest period) | > 5 | > 3 | else | not printed readably |
| 5 | Bad loans after provisions (net NPA) | `nnpa` index 0 | > 3 | > 1.5 | else | same |
| 6 | Capital cushion (CRAR) | `crar` index 0 | < 15 | < 20 | else | same |
| 7 | Borrowings against net worth | borrowings / net worth at the latest full year, 2 dp "x" | > 7 | > 5 | else | borrowings or net worth missing, or net worth <= 0 |

Each item carries its rule text and source ("page n" from the KPI, or "FY26 statements"). The text for CRAR says "the floor for an NBFC is 15%". A missing figure is **never** Good; it is `Not readable` with a note.

Worked examples **(illustrative, from the tests)**: PAT 20, 25, 30 with a healthy lender: ROE 12%, GNPA 2%, NNPA 1%, CRAR 25%, borrowings 600 vs net worth 300 (2.00x) -> all seven **Good**. PAT 20, 30, 25: 25 < 0.9 x 30 = 27 -> **Watch**. PAT latest -3 -> **Concern**. Borrowings 800 vs net worth 100 = 8.0x -> **Concern**. CRAR 18 -> **Watch** (below 20, not below 15).

**Output.** `lender_checks` (list of flag items) and `lender_kpis` (raw rows) in the financials response, both None for non-lenders. For a lender: `ratios` is `[]`, `performance` is None, and `valuation.ps` is None; the note "This company is a lender, so margin, debt and cash ratios built for other businesses are left out." is shown. The report engine uses the same items for a lender (`test_report_uses_the_lender_checks_for_a_lender...`).

**Display.** "How the lender is doing" fold (open by default; a jump chip "Lender checks"): table with Check, a coloured dot and status, "This lender" value (or the note when unreadable) and "Our rule of thumb". The lender KPIs print under the statements in a "Lender measures (as printed)" table with named columns when five values were read, else "Values, latest first".

**Edge cases.** **[ODD]** `get_analysis` (the checklist route) still tells the user that lender checks "are planned for later" in its `partial` note, although they now exist in `/financials`. Documents with `status == empty` are not reached here at all (the route returns "not read yet").

**Tests.** `test_lender_checks.py`: `test_a_healthy_lender_is_all_good_and_every_item_is_readable`, `test_bad_loans_capital_leverage_and_returns_are_flagged_in_the_right_direction`, `test_loss_and_falling_profit_and_shrinking_revenue`, `test_missing_figures_are_not_readable_never_good`, `test_report_uses_the_lender_checks_...`, `test_questions_that_do_not_exist_for_the_company_are_not_applicable_...`. `test_fin_more.py`: `test_lender_nii_and_roe_are_read_beside_the_companys_own_margin_row`, `test_lender_rows_on_a_page_of_industry_peers_are_not_read`.

---

## 11. History, demand vs past issues, market mood, price indicators, lock-ins and backtest

### 11.1 Demand vs past issues (`engines/history.py` + `GET /api/ipos/{symbol}/technicals`)

**Purpose.** Place this issue's bidding against the final subscription of every past mainboard issue, and show what the market has been doing.

**Inputs.** `hist_sub` (shares offered and bid per category for past issues, from NSE; keys `qib nii bnii snii retail total`), the live subscription rows of this issue (`services.latest_subscription`, via `signal.demand`: `qib_x`, `nii_x`, `retail_x` = bid / offered), and `index_daily` Nifty 50 closes. Note: this route says "technicals" but it is a demand-and-market route; the price indicators are in `/price` (11.2).

**Calculation.**
- `times_by_issue(rows)`: `{(symbol, open_date): {key: bid / offered}}` (rows with offered > 0 and bid present).
- `base_rates(issues)` for categories in `CATS` (`retail, snii, bnii, qib, total`): needs **at least 10** past issues per category; gives `n`, `share_over_1x` (share with times > 1, 3 dp), `median` (2 dp), `p10`, `p90` (`_pct`: sorted index `int(q x (n-1) + 0.5)`, 2 dp).
  Example **(from the test)**: 20 issues with retail 0.5x..10x -> n 20, share over 1x = 18/20 = 0.9, median 5.25; rank of 5.1x = 10/20 = 0.5.
- `rank(issues, key, x)` = share of past issues with times below `x` (3 dp); None if fewer than 10 or x is None.
- `market_trend(closes)`: needs at least 21 closes. `change_5d_pct = (last / closes[-6] - 1) x 100`, `change_20d_pct = (last / closes[-21] - 1) x 100` (2 dp). Label: **rising** if both >= 0, **falling** if both < 0, else **mixed**.
- Route extras: for each of Retail, Institutions (QIB), Non-institutional it returns `x`, `better_than` (the rank), `median`, `p10`, `p90`, `n`. Market block adds `series` (last 90 closes), `last`, `from_high_pct = (last / max of last 250 closes - 1) x 100`, and (`_with_recent`) the average first-day-open gain of the last 10 listings (`recent_listing_pct`, `recent_n`) when at least 5 exist.
- `GET /api/history/summary` (History page): issue count, date span, `rates` = `base_rates`, `market`.

**Display** (`TechnicalsBlock`): `section="history"` -> `VsHistory`: per category a log-scale track (0.1x to 300x) with the middle-80% band (p10-p90), the median tick and this issue's marker, plus "ahead of N% of M past issues". During bidding a note says institutions bid late. `section="market"` -> `Market`: Nifty 90-day spark line, label, level, 5 and 20 day change, % below the 1-year high, average listing-day gain. `section="trend"` -> `TrendChart` of times subscribed over the bidding window (from `/subscription`). Disclaimers: "Context only. Heavy demand and a rising market have not guaranteed a listing gain."

**Edge cases.**
- **[ODD]** The route asks for key `"nii"` (Non-institutional) but `history.CATS` has no `"nii"` (only `snii` and `bnii`), so `base.get("nii")` is always None for that row; `VsHistory` filters out rows with no median, so the Non-institutional line never appears even though a live `nii_x` exists.
- Fewer than 10 past issues, or fewer than 21 Nifty closes, hides the comparison/market.

**Tests.** `test_history.py`: `test_market_trend_labels`, `test_base_rates_and_rank`, `test_signal_shows_market_and_rank_without_changing_the_answer` (plus collector parse tests).

### 11.2 Price indicators after listing and lock-ins (`engines/technicals.py` + `GET /api/ipos/{symbol}/price`)

**Purpose.** For an issue that has listed: latest price against issue price, moving averages, RSI, 52-week range, volume vs usual, returns since listing; and for any issue with a timetable, the dates when locked-in shares become sellable.

**Inputs.** Candles `{day, open, high, low, close, volume}` oldest first, from Yahoo through `collectors/listed_price.py` (accepted only when the series **starts on the listing day**, so a reused symbol never shows another company's prices; refreshed when older than 180 minutes). Issue price = `ipo.price_cap`. Allotment date from `services.timetable` (an estimate until confirmed).

**Calculation.**
- `sma(closes, n)` = mean of the last n closes, 2 dp, None with fewer than n.
- `rsi(closes, 14)` = Wilder's RSI: first average gain/loss over the first 14 changes, then smoothed `avg = (avg x 13 + new) / 14` **across the whole series**; `100 - 100 / (1 + avg_gain / avg_loss)`, 1 dp; 100.0 when avg loss is 0; None with fewer than 15 closes. A strictly rising 60-day series gives 100.0 and a falling one 0.0 (tests).
- `summary(rows, issue_price)`: `last`, `as_of`, `days`, `first_open`, `vs_issue_pct = (last / issue price - 1) x 100`, `sma20/50/200`, `vs_sma50_pct`, `rsi14`, `hi52`/`lo52` = max high / min low over the last 250 candles (close if high/low is missing), `from_hi_pct`, `vol_ratio` = (mean of last 10 volumes) / (mean of the 50 volumes before them), needs at least 40 volume values, 2 dp; `short_history = days < 20`. Whatever cannot be computed is **None, never estimated**.
- `returns_since_listing`: close after day 1, 5, 21, 63 (day 1 = listing day) as a % of the issue price, only for days that exist.
- `lockins(allotment, today)`: from the allotment date: half of anchor shares +30 days; rest of anchor +90 days; pre-IPO non-promoter holders +6 months; promoters' holding above minimum contribution +6 months; promoters' minimum contribution +18 months. Month addition clamps the day to the month length. Each row has `date`, `rule`, `days_away`, `passed`, and the note "Usual SEBI minimum. The prospectus governs; check it for this issue." Worked example **(from the test)**: allotment 2026-12-11 -> 2027-01-10, 2027-03-11, 2027-06-11 (twice), 2028-06-11.

**Output** (`/price`): `status`, `lockins`, `lockin_note`; when listed and candles exist `available:true`, `summary`, `series` (last 250 closes and volumes), `returns`, `issue_price`, `note` ("Delayed prices from Yahoo Finance, not an official feed..." plus a line about fewer than 20 days). Otherwise `available:false` with a reason ("The share has not started trading yet..." or "No price history could be confirmed (...)").

**Display.** In `components/Report.jsx` (outside the two files named in the brief; `Lockins` and the price block use this route).

**Tests.** `test_technicals_news.py`: `test_indicators_blank_until_enough_days`, `test_rsi_of_falling_series_is_zero`, `test_lockins_from_allotment`, `test_candles_accepted_only_when_series_starts_on_listing_day`. (The rest of that file tests the news feed.)

### 11.3 Backtest of the demand rule (`engines/backtest.py` + `GET /api/history/backtest`)

**Purpose.** Show how closing demand (known before listing) went with the listing result on past issues. It cannot test the quality score (no checklist exists for old issues), so the long-term side is not backtested. Listing price is the first-day **open** from Yahoo, not the exchange's discovered price.

**Calculation.**
- `build_rows(issues, listings, nifty)`: skips issues without a listing row or issue price. For horizons `listing` (`list_open`, n=0), `day 1` (`d1_close`, n=1), `week 1` (`d5_close`, 5), `month 1` (`d21_close`, 21), `month 3` (`d63_close`, 63): `ret = (price / issue price - 1) x 100`; `excess = ret - Nifty move`, where the Nifty move is from the close on or before the **bidding close date** to the close `n - 1` trading days after the listing day (n = 1 is the listing-day close). For `listing` (n=0) there is no excess. A row is kept only if it has a `listing` result.
- `summarise(rows)`: a horizon is reported only with **at least 5** issues; gives `n`, `share_up` (share with return > 0, 3 dp), `median_return` (1 dp), `median_vs_nifty` (1 dp, only with 5+ excess values).
- `by_group(rows, cfg)`: groups `strong` = retail > `strong_retail_x` (default 2.0) **and** QIB > `strong_qib_x` (default 1.0) (from `signal.settings()`, adjustable in settings), and `not_strong` = everyone else with a retail figure; plus retail bands (under 1x, 1x to 5x, 5x to 20x, over 20x; lower bound inclusive).
- Route response: `issues`, `listing_prices_missing` (count in `hist_listing_miss`), `all`, `rule`, `bands`, `settings`, `not_tested` notes, disclaimer.

Worked example **(illustrative, from the test)**: 6 strong-demand issues at +10% on listing and 6 weak at -4%: strong median return 10.0, share up 1.0 (100%); weak -4.0, share up 0. With only 3 issues the group is `{}` (no numbers).

**Display** (`pages/History.jsx`): table per group and horizon with `n`, share up, median return, median vs Nifty. Related routes `verdict-backtest` and `verdict-backtest-longterm` belong to the verdict area, not here.

**Edge cases.** **[ODD]** `by_group` puts an issue with a retail figure but no QIB figure in `not_strong` (strong needs both). In `by_group`, `strong` also tests `and r["times"]` which is redundant.

**Tests.** `test_backtest.py`: `test_groups_split_by_the_demand_rule_and_measure_against_nifty`, `test_too_few_issues_gives_no_numbers`.

---

## 12. Oddities noticed (open ones; fixed ones are marked)

1. `engines/history.py` `CATS` lacks `nii`; the technicals route requests `nii`, so the Non-institutional comparison never appears (11.1).
2. ~~`Peers.jsx` shows "The prospectus names no listed peers..." whenever the valuation is unavailable for any reason, because `peer_table` lives inside `valuation` (6.2).~~ **Fixed 11 Dec 2026.**
3. ~~`PeerBar` chip turns green (`good`) when `premium_pct` is null, even for "above the highest peer" (6.1).~~ **Fixed 11 Dec 2026.**
4. ~~`Valuation` tile shows "Loss-making" whenever `pe` is None, even when the cause is missing EPS (5).~~ **Fixed 11 Dec 2026.**
5. ~~`peer_table_view` accepts a live price unchecked when the printed price is missing (6.2).~~ **Fixed 11 Dec 2026.**
6. Statement EBITDA (`financials.py`) is always derived; the ratios table EBITDA margin may use the company's printed EBITDA (`calc.py`) (2).
7. `performance_view` computes an unused inventory growth (`ir`) and uses hard-coded thresholds (3x, 30, 10, 0.5, 20, 2, 4) that are not in `flags.THRESHOLDS`; only `ebitda_drop_pp` is configurable (3).
8. `build_statements` CAGR assumes consecutive years (2).
9. `get_analysis` still says lender checks are "planned for later" (10).
10. `load_prices` never expires a stored peer price (6.3).
11. `test_industry_demand` hard-codes 40 seed rows (9).
12. `eps_check.gap_pct` is relative to diluted EPS while the status uses the closer of basic and diluted (5).
13. Technicals naming: `/technicals` is demand and market, `/price` is the price indicators (11).

---

## 13. How to extend

**Add a statement metric or ratio.**
1. Reader: make `analysis/statements.py` (and its label rules in `analysis/labels.py`) produce a `fact` with a new metric name; add it to `SINGLE` (or `SUMMED`) in `engines/financials.py`, and to `KNOWN` in `skills/scripts/calc.py` if a ratio needs it.
2. Row: add it to the `spec` list in `build_statements` (key, label, whether it has growth).
3. Ratio: add a `add(...)` line in `calc.py per_year`, then a line in `RATIO_GROUPS` (label, calc name, hint). Names are matched by prefix, so keep names unique at the prefix level.
4. Bump `CODE_VERSION` in `analysis/pipeline.py` so existing documents are re-analysed.
5. Add a test next to `test_fin_more.py` and hand check against the printed page (record it in `phase3/handcheck.md`, per CLAUDE.md).

**Add a performance row or flag.** Use `add(key, label, hint, fn)` inside `performance_view`; for a flag, append to `flags` inside the `if L:` block. Put new numeric cut-offs in `flags.THRESHOLDS` (so `data/settings.json` can override) instead of literals. Add the key to `Performance`'s table automatically (rows are rendered generically).

**Add a valuation field.** Compute it in `valuation()`; only return it when every input is present (return None otherwise); add a tile or `dl` row in `Valuation` in `Financials.jsx`. Keep the "available: false with reason" pattern for any new hide rule, and add a test in `test_valuation_7a.py`.

**Add a peer-table column.** Add the column to `_PT_COLS` in `analysis/offer.py` (regex for the header word), carry it through `peer_table_view` rows, add the key to `med`/`ranks` if wanted, and add a row definition in `GROUPS` of `Peers.jsx` and a `<th>/<td>` in `PeerTable`. A new column set must still be recognised only when the header matches exactly the columns known (unknown layouts stay unread).

**Cover another industry.** Add rows to `backend/analysis/industry_seed.csv` (`symbol,industry,source`) using a tag from `analysis/industry.py INDUSTRIES` (or `Other`). Update the hard-coded `len(seed) == 40` in `test_industry_demand.py`. To add a new tag, add it to `INDUSTRIES` with its regex and bump `CODE_VERSION`.

**Add or change lender checks.** Add a block in `lender_checks()` using `item(...)`; add threshold keys (with comments) to `flags.THRESHOLDS`; add a KPI row to `_LENDER` in `offer.py` if a new printed measure is needed (keep the "exactly the expected columns, on the company's own page" discipline); add a test in `test_lender_checks.py` including one case that must stay unread.

**Add a price indicator.** Add a pure function in `engines/technicals.py`, return it from `summary()` (None when there is too little history), render it in `Report.jsx`, test in `test_technicals_news.py`.

**Add a history comparison category.** Add it to `CATS` in `engines/history.py` (this would also fix oddity 1 if `nii` is added), then it appears in `base_rates`, `/api/history/summary` and, if listed in `get_technicals`, the Compared-with-past-IPOs card.

**Add a backtest horizon.** Add a tuple to `HORIZONS` in `engines/backtest.py` (column in `hist_listing`), populate the column in the listing collector, and the table in `History.jsx` will need a column.

**Rules to keep when extending.** No guessing (hide or say "not readable"); no buy/avoid words; hand check each new reader against several printed pages and add a test for each layout seen plus one that must stay unread; use the polite client for any new fetch; edit `plan.md` and `Financials.jsx` narrowly (other sessions may edit them); run `cd backend; .venv/Scripts/python.exe -m pytest -q` and rebuild/reload the frontend; do not commit unless the owner asks.
