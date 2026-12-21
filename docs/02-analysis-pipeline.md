# 02 - The analysis pipeline (prospectus in, checked facts and checklist out)

Audience: a developer who is new to the project. Every statement below was read from the code in `backend/analysis/`,
`backend/skills/scripts/` and `backend/tests/` (and, where noted, `backend/app/main.py` and `backend/engines/` for the parts
that consume the output). Where something looked odd or unclear it is marked **[flag]**.

Contents

1. Pipeline end to end
2. The readers, one by one
3. The checklist (45 tracker metrics, 30 rows)
4. Text checks, flags and severity
5. Anchor investor reading (OCR)
6. The skills scripts: `find_pages`, `verify`, `calc`
7. Hand check process, and how to add a reader with tests
8. How to extend
9. Code oddities noticed

The house rules that shape all of this (from `CLAUDE.md`):

- **Never show a guess.** A reader that cannot line its source up says so ("not readable", `status: "unread"`, colour `None`,
  or an empty result) and points at the page. It does not fill a figure in.
- **Plain words.** Pages compare and explain; they never say buy or avoid (the Verdict reads them later).
- **Hand check every new reader** against the printed page for several issues, record it in `phase3/handcheck.md`, and add a
  test per layout, including one that must stay unread.
- **Nothing is committed until the owner asks.**

---

## 1. Pipeline end to end

### 1.1 The picture

```
NSE issue detail ──> ipo.rhp_url ──> pipeline.ensure_document  (download zip, take largest PDF, hash, store row in `document`)
                                          │
                  analysis_tick (every 10 min, up to 5 issues per tick, one at a time)
                                          │
                              pipeline.analyze ──> subprocess: python -m analysis.worker <pdf> <work_dir> <company>
                                                              │
        find_pages.load_pages  ──> work/doc<id>/.pages_cache.json   (page text, cached)
        statements.locate / detect_sector / read_statement        (facts)
        textchecks.run_all + risks + risk_extra + fin_extra        (text_checks)
        verify.py  (checks every fact against its page)  ──> verified / verify_msg
        calc.py    (ratios + flags from the verified facts only)  ──> figures.results.json
                                                              │
                                                      work/doc<id>/result.json
                                          │
                          pipeline.ingest ──> SQLite: fact, text_check, metric_result, analysis_run
                                          │
              API /api/ipos/<sym>/analysis  (checklist.evaluate + offer.price_items)  ──> frontend
```

### 1.2 Where the prospectus comes from

- `collectors/nse_parse.py` reads the NSE issue-detail page. The row labelled "Red Herring Prospectus" becomes `ipo.rhp_url`
  (and "Anchor Allocation Report" becomes `ipo.anchor_url`), only when the value starts with `http`.
- `pipeline.ensure_document(conn, client, symbol)`:
  1. Reads `ipo.rhp_url`. No link raises `FetchError("... no prospectus link yet")`.
  2. If a `document` row already exists for that symbol, kind `rhp` and the same url, and its file still exists, it returns that row (no download).
  3. Otherwise it downloads through the polite client (`collectors/http.py`, 2.5 s gap, referer set to NSE). The download is a **zip**.
     Over `MAX_ZIP_BYTES` (120 MB) it fails.
  4. `extract_rhp_pdf` opens the zip, picks the **largest** `.pdf` (NSE zips hold the RHP and sometimes a GID), never uses member names
     as paths (no zip-slip), checks the first 5 bytes are `%PDF`, streams it to `rhp.part` while hashing (SHA-256) and capping at
     `MAX_PDF_BYTES` (400 MB, a zip-bomb guard), then renames to `data/ipos/<symbol lower>/rhp/rhp.pdf`.
  5. On any failure it upserts `download_failure(symbol, url, attempts+1, last_at, message[:300])` and re-raises.
  6. On success it clears the failure row and renames the file to `rhp_<first 10 hex of sha>.pdf`, so an updated RHP at the same address
     gets its own `document` row (older runs keep their evidence). `INSERT OR IGNORE INTO document` (unique on symbol, kind, sha256).
     If the same file is re-posted at a new URL, the stored row's `url` is updated so it is not analysed twice.

### 1.3 The queue (who runs the analysis, and when)

There is no job table. The queue is "ask the database which issues need work", run by an APScheduler job in `app/main.py`:

- `analysis_tick` runs every **10 minutes** (first run 45 s after start, `max_instances=1`, `coalesce=True`), guarded by a lock. It is skipped
  entirely if `IPO_NO_SCHEDULER=1` or `IPO_NO_ANALYSIS=1`.
- Each tick: (a) if OCR is installed and an anchor letter is waiting, it reads **one** anchor letter first (section 5);
  (b) then picks the **first** issue from `analysis_candidates` and analyses it. So at most one prospectus per 10 minutes.
- `analysis_candidates`: board `mainboard`, `rhp_url` not null, `close_date` not older than 14 days (a missing close date counts as
  open), ordered by `open_date` (missing last), keeping only those where `pipeline.needs_analysis` is true.
- `pipeline.needs_analysis(conn, symbol)` is true when the issue has a prospectus link and:
  - there is no `document` row for the current link, **and** the download is not paused (3 failures = `MAX_ATTEMPTS`; paused for
    `DOWNLOAD_PAUSE_HOURS` = 6 after the last one); or
  - there are documents for the link, none has a run at the **current `CODE_VERSION`** with status `done` or `empty`, and fewer than 3 runs at
    this version have status `failed`.
- At server start (`lifespan`) `pipeline.mark_stale_runs` turns every run left in `running` into `failed` with message "interrupted by a restart",
  so it is retried (counts toward the 3 attempts).
- `backend/scripts/reanalyse.py` runs the same `needs_analysis` / `analyze` loop for every issue by hand (about a minute per prospectus,
  memory heavy; run in the background).

### 1.4 One analysis run (`pipeline.analyze`)

1. `ensure_document` (above).
2. If a finished run (`done` or `empty`) already exists for this document at this `CODE_VERSION`, return its id (idempotent; also covers the
   same file at a new address).
3. Insert `analysis_run(status='running', code_version=CODE_VERSION)`.
4. `run_worker` starts a **separate process**: `python -X utf8 -m analysis.worker <pdf> <work> <company>` with `cwd=backend/`, timeout
   `WORKER_TIMEOUT_S` = 1800 s, `PYTHONUTF8=1`. Reason (module docstring): a 700-page PDF must never compete with the web server. The
   worker makes no network calls and reads nothing but the PDF.
5. `work = data/ipos/<symbol>/work/doc<document id>/` (one page-text cache per document). It reads `result.json` from there.
6. `ingest` stores the result in **one transaction**, replacing anything that run already held (so re-ingesting does not duplicate):
   - `fact` rows (every fact, including unverified ones), `text_check` rows, and `metric_result` rows;
   - run status `done` if there is at least one fact, otherwise **`empty`** ("finished, not retried until the code changes, nothing to show");
   - run columns: basis, unit, periods, warnings, pages (where each statement was found), page_count, message (`"<n> facts"`), sector.
7. Any exception marks the run `failed` (message = type and text, 500 chars) and is re-raised (the scheduler logs it).

### 1.4a Stage timings and the pipeline page (added 18 Dec 2026)

- The worker wraps each reader in `worker._timed(timings, name)` and adds `timings` (seconds, 2 decimals) to `result.json`:
  `pages` (page text, slowest when the cache is empty: about 150 s for a 700-page prospectus measured on 18 Dec), `locate`, `text_checks`,
  `risks` (reads fonts, about 70 s), `risk_extra`, `fin_extra`, `statements`, `verify`, `calc`. `ingest` stores them as JSON in `analysis_run.stages_json`
  (column added by `db._add_columns`; runs made before this date have none, and the page then shows no per-step time for them).
- `engines/pipeline_view.build` turns stored data into 17 stages in 4 groups (Find the issue, Read the prospectus, Check and score, Follow the market).
  Every stage is derived, never guessed: calendar (`ipo.first_seen`), details (`detail_fetched_at` plus lot size), prospectus link (`rhp_url`), download
  (`document` or `download_failure`, with attempts of 3), pages (`analysis_run.page_count`), statements (fact count, periods, page numbers from `pages_json`,
  partial for a lender or an `empty` run), rule checks (text checks with a colour), risks (how many of 3 readers wrote a row), anchors (`anchor_file`, `anchor_read`,
  `anchor_investor`), verify (facts found on their page against all facts; unfound figures are listed as a problem and not used), calc (`metric_result` rows),
  report (latest `verdict_log`), subscription (`subscription_obs`), odds (needs observations, lot size and price band), signal (latest `signal_log`),
  news (`news_fetch`, `news_item`) and listing (`hist_listing` first-day open against the top of the price band). Stage seconds = the sum of the matching timings
  (statements = locate + statements; risks = risks + risk_extra + fin_extra). Queue place and ETA come from `analysis/queue.py`.
- Tests: `tests/test_pipeline_view.py` (waiting with a reason, queued place and ETA, failed download, counts and pages and timings, unverified figures, lender and empty runs, overview focus, the timer).

### 1.5 Statuses

`analysis_run.status`: `running`, `done`, `empty` (no figures read), `failed`. `_latest_run` in the API prefers `done`/`empty` runs over others,
newest first.

### 1.6 `.pages_cache.json` (the page-text cache)

Written by `find_pages.load_pages` into the work folder: `{"key": "<pdf basename>|<size>|<mtime>", "pages": [text per page], "layout": {}}`.
Index 0 is PDF page 1. A cache is reused only if `key` matches. Everything downstream (every reader in `analysis/`, `verify.py`, and the
backfill helpers) works on `pages` (list of strings), never on the PDF - except `risks.read_risk_factors` which re-opens the PDF with
pdfplumber to read fonts (section 2.9).

How pages are extracted (`load_pages`):

1. `pypdf` for every page; if that gives nothing, `pdfplumber`; if that gives nothing, the `pdftotext -layout` command split on form feeds.
2. Any page whose text is under 200 characters (tables often come out near empty) is re-extracted with a second engine (`alt_pages`:
   pdfplumber layout mode, then `pdftotext`), and the longer text wins. **[flag]** `alt_pages` has `cap=40`: only the first 40 such short
   pages are re-extracted in `load_pages`.
3. The cache is written; failures to write are ignored.

### 1.7 `CODE_VERSION` and re-analysis

`pipeline.CODE_VERSION` (currently `"8-6"`; the string follows the phase numbering used in `phase3/handcheck.md`, for example `3a-5`, `8-3`, `8-5`).
Bump it whenever **parsing or label rules change**. Effect: `needs_analysis` finds no run at the new version, so every issue is queued again
(one per 10-minute tick) and gets a fresh run with a fresh set of 3 attempts. Old runs stay in the database (the API shows the latest
`done`/`empty`). Wording-only changes to `catalog.json` need no re-run (the catalog is read when the checklist is shown).

Two other re-read mechanisms, both separate from `CODE_VERSION`: `ANCHOR_VERSION` for anchor letters (section 5) and the `backfill(conn, data_dir)`
helpers in `risk_extra.py` and `fin_extra.py`, which add that reader's output to the latest `done` run of each issue that has a cached page file,
without re-running the statements. New documents get these readers from the worker anyway.

### 1.8 What the worker does (`analysis/worker.py`)

In this order:

1. `find_pages.load_pages(pdf, cache_dir=work)` -> `pages`.
2. `statements.locate(pages)` -> `loc` (page numbers per statement) and `basis` (`consolidated` or `standalone`, per statement).
3. `statements.detect_sector(pages)` -> `general` or `bank_nbfc`.
4. `textchecks.run_all(pages)` -> the checklist text items plus the offer reader output (section 2.7 to 2.8).
5. Three extra readers, each wrapped in try/except so a crash never stops the statements:
   `risks.read_risk_factors(pdf, pages)` stored as text_check id `risk_factors`; `risk_extra.read_all(pages)` as `risk_extra`;
   `fin_extra.read_all(pages)` as `fin_extra`. On an exception the entry carries the error text in `reason` and `data` of
   `{"status": "unread"}` (risk_factors) or `{}` (the others).
6. For each of `bs`, `pl`, `cf` in that order: if not located, add warning "`<kind>: statement not found`". Otherwise the unit is taken from the
   first located statement's first page (`detect_unit`, only once), `statements.read_statement` is run, and the balance sheet's periods are
   passed on as a fallback for the other two.
7. Periods are sorted with `period_sort_key`: full years first, oldest first (`FY24, FY25, FY26`), then stub periods oldest first
   (`3M Jun-25, 3M Jun-26`), then anything unparsable.
8. Writes `facts.json` and `figures.json` (`{company, unit, sector, years, months, items: {}}` - `items` is empty on purpose; calc fills
   it from facts).
9. Runs `verify.py <work>` as a subprocess. It counts as having finished only if the exit code is 0 or 1 **and** the output contains
   `"<n> facts checked:"` with `n` equal to the number of facts; otherwise the worker raises
   "verify.py did not finish checking the figures" (the run fails; covered by `test_a_crashed_checker_fails_the_run`).
10. Per fact: a line `FAIL #<i> ...` makes `verified = 0`; `WARN #<i> ...` or no line means `verified = 1`. `verify_msg` is the FAIL/WARN
    line or "quote found on the cited page". (So a WARN fact is still trusted and used; a FAIL fact is stored as evidence but not used.)
11. Rewrites `facts.json` with **only the verified facts**, because `calc.py` reads that file
    (`test_failed_figures_are_kept_as_evidence_but_not_given_to_calc`).
12. If there are any years, runs `calc.py figures.json` (timeout 300 s). It reads `figures.results.json`; if absent a warning "calc.py produced
    no results" is added. Stdout lines starting with `WARN` are appended to warnings.
13. Writes `result.json`: `{basis, unit, periods, pages (=loc), warnings, facts, results, page_count, sector, text_checks}`.

### 1.9 What gets stored (tables)

| Table | Content |
|---|---|
| `document` | One row per RHP file (symbol, kind `rhp`, url, sha256, path, size, fetched_at). |
| `download_failure` | symbol, url, attempts, last_at, message. Drives the 3-attempt / 6-hour pause. |
| `analysis_run` | One per attempt (status, code_version, basis, unit, periods_json, warnings_json, pages_json, page_count, message, sector, started/finished). |
| `fact` | run_id, metric, period, value, unit, page, quote, col, verified (0/1), verify_msg. |
| `text_check` | run_id, id, colour, value_text, reason, evidence_json, data_json. Ids stored by the worker: `litigation`, `sebi_actions`, `wilful_defaulter`, `customer_concentration`, `auditor_remarks`, the 7 read-only ids, `offer_data`, `use_of_proceeds`, `risk_factors`, `risk_extra`, `fin_extra`. |
| `metric_result` | run_id, name (a calc.py ratio name), period (a label, or `''` for the flag on the latest full year), value_text (already formatted, for example `22.5%`), flag. |

**[flag]** `ingest` stores only `results.ratios` and `results.flags`. calc.py's `extras` (CAGRs, Beneish, stub checks, cumulative CFO/PAT, red flags
printed under "Other metric") and `not_computed` are **not** stored; they remain only in `result.json` / `figures.results.json` on disk.

### 1.10 What the API does with a run (`GET /api/ipos/<sym>/analysis`)

- Loads all `text_check` rows into `text[id]`, then adds the two items that need today's price band from `offer.price_items(offer_data, floor, cap)`
  (`offer_split`, `promoter_holding`).
- Sector `bank_nbfc`: the general financial checklist is withheld ("lender" note). Only items that have a `kind` (text, read, info) are scored
  (`checklist.evaluate({}, [], text)` then `rescore` on those).
- Status `empty`: same treatment with the "could not read the statements" note.
- Otherwise `checklist.evaluate({"ratios", "flags"}, facts, text)`. Also returns `unverified_facts` (count of `verified=0`), basis, periods, pages, warnings.

---

## 2. The readers, one by one

All readers are pure functions over `pages` (list of page-text strings) unless said otherwise. Page numbers returned are **1-based PDF pages**.

### 2.1 Number parsing and label cleaning (`numbers.py`)

Used by the statement reader.

- `is_number(tok)` / `parse_number(tok)`: a token is a number if it is a dash (`-`, `–`, `—`, `−`) or `Nil`/`nil`/`NIL`, or matches
  `^\(?-?\d[\d,]*\.?\d*\)?$`.
  - Brackets or a leading `-` mean **negative**: `(154.88)` -> -154.88.
  - A lone dash or the word Nil means **0.0** (a nil value is zero, per the calc.py rule "a value the document states as nil is 0").
  - Commas are removed (so `7,342.31` and Indian grouping `2,71,484` both parse).
  - Anything else -> `None`.
- No unit scaling happens here. Values stay in the unit printed on the statement; the unit string travels with each fact.
- `parse_row(line, ncols)`: split on spaces; take the trailing run of numeric tokens; if the run is shorter than `ncols` the line is
  **skipped** (headings and wrapped text are never guessed at). Values = the last `ncols` numbers of the run; any extra earlier numbers
  (the note number column) are put back into the label. A line with no label (a sub-total whose label is further down) returns `None`.
  **[flag]** the second guard `if all(t in _DASH for t in run) and len(run) < ncols` can never fire (the previous line already returned).
- `clean_label(label)`: `&` -> "and"; collapse spaces; drop a leading roman numeral (`V Profit ...`); drop list markers `(i)`, `(a)`, `i)`, `1)`,
  `a.`, `-`, bullets; drop a trailing note reference (`4A`, `34`, `38(f)`, `5.3A`, `9.3.2`, roman `II.II`); drop a trailing subtotal marker
  (`(C)`, `(A+B)`, `(V+VI)`); lower-case. Tested by `test_clean_label`, `test_label_cleaning_for_other_layouts`, `test_subtotal_markers_are_stripped_from_labels`,
  `test_decimal_note_numbers_are_stripped`.

### 2.2 Row-label rules (`labels.py`)

Data, kept apart from the parser. Corporate (Ind AS) layouts only; lenders print different statements. A `Rule` has `metric`, `pattern`,
`priority` (lower wins), `accumulate`, `sign`. Per statement the **first rule** whose pattern matches the cleaned label wins. For single-value
metrics the matching line with the **lowest priority number** is kept (ties: first seen). `accumulate` rules keep every matching line; the
metric ends in `_part` and calc.py adds the parts up. `sign=-1` flips the printed sign (cash paid is printed in brackets but is stored positive).

Profit and loss (`PL`):

| metric | what it matches (intent) |
|---|---|
| `revenue` | `revenue from operations`, optionally starting `total` |
| `other_income` | exactly `other income` |
| `total_income` | starts `total income` |
| `cogs_part` (accumulate) | cost of (raw) material(s)/goods/stores/food/component(s) (singular and plural), purchases of stock/traded/goods/raw, changes in inventories, direct expenses/costs, "(Increase)/decrease ... in inventories" |
| `employee_cost` | `employee benefit(s) expense` |
| `finance_cost` | `finance/financial cost(s)/charges` |
| `depreciation` | priority 1: `depreciation and/, / amortisation|amortization`; priority 2: a bare `depreciation` or `depreciation expense(s)` |
| `other_expenses` | exactly `other expenses` |
| `total_expenses` | starts `total expenses` |
| `pbt_pre` | profit/(loss) **before exceptional items and tax** (either word order), excluding "share of" lines. Used to build EBITDA so a one-off gain or loss does not move it |
| `pbt` | priority 1: profit/loss before tax (not "exceptional"); priority 2: ... before (exceptional items and) tax |
| `tax` | priority 1: `total (income) tax expense(s)`; priority 2: `tax expense(s)` alone |
| `current_tax`, `deferred_tax` | start `current tax`; `deferred tax` (not "... on above") |
| `pat` | priority 1 "profit/(loss) for the period/year" (not "attributable"); 2 the looser (profit|loss)... for the period/year; 3 "(net) profit after tax" or "profit/(loss) after tax (v - vi)" |
| `eps_diluted` | starts `diluted` |

Balance sheet (`BS`): `receivables` (`trade receivables`), `inventory` (exactly `inventories`), `payables_part` (accumulating: "total outstanding dues ..."
and "trade payables - total"), `payables` (priority 2: exactly `trade payables`), `total_assets`, `current_assets` (`total current assets`), `net_ppe`
(`property, plant and equipment`), `cwip` (`capital work in progress`), `net_worth` (priority 1 `total equity`; priority 2 `total shareholders' funds/equity`),
`cash` (`cash and cash equivalents`), `total_debt_part` (accumulating: `[long|short-term] borrowings`), `lease_liabilities_part` (accumulating: `lease liabilities`).

Cash flow (`CF`): `cfo` (net cash ... operating activities), `capex_part` (accumulating, sign -1: purchase/payments/acquisition of property, plant, tangible, fixed
assets, capital expenditure, intangible, capital work; or "capital expenditure on"), `dividends_paid` (sign -1), `interest_paid` (sign -1; also "interest and finance
charges paid").

Fixes recorded as comments in the file: singular "Cost of material consumed" was missing (made cost of goods negative; Phase 7a); bare "Depreciation" added
(five issues missed it, Phase 7c); `pbt_pre` added for Integris (June 2025 quarter exceptional gain of 2,362.18 million).

### 2.3 Financial statements reader (`statements.py`)

**What it extracts**: the three restated statements (profit and loss `pl`, balance sheet `bs`, cash flow `cf`) into **facts**, one per (metric, period):
`{metric, period, value, unit, page, quote, col}`. `quote` is the whole text line (spaces collapsed); `col` is the 1-based index of this period's number among
the numbers in the quote (computed with `verify.numbers_in`, which skips years and counts dashes/Nil as zero columns), so `verify.py` can check
the column. A wrapped row has its label lines joined into the quote.

**Finding the statements (`locate`)**. For each kind it looks at pages whose top 700 characters match a title regex and which hold at least
`MIN_NUMBER_LINES` = 8 "number lines" (`number_lines`: lines of more than 3 tokens with at least 3 numeric tokens). Title regexes start at a **line start** (so a
glossary sentence that only mentions a statement does not match - `test_a_glossary_sentence_is_not_a_statement_title`): optional
`Annexure <numeral>`, optional `Summary of (the)`, then `Restated ... Statement(s) of` + `profit and loss` / `assets and liabilities` / `cash flow(s)`.
Candidates are sorted by `(summary-table?, consolidated-first, annexure-title-first, page)`, so the audited annexure pages beat the "Summary of ..." tables
(`test_audited_annexure_pages_beat_the_summary_table`), consolidated beats standalone, and `basis[kind]` is `consolidated` or `standalone` from the winner.
If no page carries a title (some prospectuses print it as an image) it falls back to the first page whose rows look like the statement
(`CONTENT` patterns: for example `total assets` + `property, plant` + `total equity|liabilities`) and which has dated column headers
(`test_untitled_statements_are_found_by_their_rows`). A statement may run on for up to **2 more pages**; it stops at another statement's title, an
"Annexure" heading, another statement's content, or a page with fewer than 8 number lines.

**Unit (`detect_unit`)**: regex over the first 1500 characters of the statement's first page: `₹|rs|inr|rupees` + optional `in` + million(s)/mn/lakh(s)/lac(s)/crore(s)/cr/billion/thousand.
Output strings: `₹ million`, `₹ lakh`, `₹ crore`, `₹ billion`, `₹ thousand`; `None` if absent. Values are **never converted**; they stay as printed.

**Periods (`header_periods`)**: reads the column header (the first up-to-30 lines until the first real data row; "March 31 2026 2025 2024" counts as header) and turns
the dates into period labels with `period_of`: a **31 March** date is `FYyy` with 12 months; any other month is `<m>M <Mon>-<yy>` where `m = (month - 3) mod 12`
(30 Jun -> `3M Jun-26`, 30 Sep -> `6M Sep-26`, 31 Dec -> `9M Dec-25`). So a 31 March financial year is assumed. Supported date shapes
(`test_periods_and_unit`, `test_us_style_dates_in_a_summary_header`, `test_numeric_dates_roman_notes_nil_and_merged_tax_line`, `test_one_day_many_years_and_ordinal_dates`,
`test_bare_years_after_a_stub_date_are_financial_years`):
`31 March 2026`, `30th June, 2026`, `March 31, 2026` / `March 31 2026`, `31-03-2026` / `31/03/2026`; bare years after a date
(`March 31 2026 2025 2024` = the same day in each year; `June 30, 2026 2026 2025 2024` = the stub then financial years); and the **stacked** layout
(`As at September 30, As at March 31,` over `2026 2025 2026 2025 2024` - each day-and-month owns the run of descending years before the next run starts; the run count
must equal the day count or it returns nothing). If the first page has no period columns the fallbacks are: the balance sheet's periods (warning
"column header missing ...; used the balance sheet's periods"), then the dates of the **summary of the same statement** elsewhere in the document
(`periods_from_summary`: same kind of rows, at least 8 number lines, as many dated columns as this page, or one fewer for a note-number column; warning says so).
If still none: **no facts and a warning** "could not read the period columns on page N; nothing extracted" (`test_unreadable_header_extracts_nothing_and_says_so`).

**Reading rows (`read_statement`)**: per page, per line (after splitting two rows printed on one line - only "Current Tax ... Deferred Tax ..." is split,
`_split_merged`): `parse_row(line, ncols)` where `ncols` = number of periods; the cleaned label is matched against that statement's rules. Layouts supported:

- plain row: label, optional note number, one number per period;
- **wrapped label**: label text lines above a row whose first part has no rule: the last 5 label lines are buffered and the longest tail that matches a rule wins
  (for example "a. Capital expenditure on property, plant and equipment," + "including capital advances (1.0) ...", `test_wrapped_capex_label_is_found_and_made_positive`);
- **numbers on a line of their own** under a wrapped label (same buffer); a **blank line** between a wrapped label and its numbers no longer drops the label
  (`test_blank_line_between_wrapped_label_and_numbers_keeps_the_label`, the Lalbaba fix);
- the "**Attributable to**" profit block: when a line "Restated profit for the year" is followed by owners/minority lines and then an unlabelled total, the total is taken as
  `pat` only if the two shares printed above add up to it (tolerance 1.5 per column); otherwise it is not read
  (`test_total_under_attributable_to_is_read_when_the_two_shares_add_up`, `test_total_that_does_not_equal_the_two_shares_is_not_read`, `test_profit_is_the_total_not_the_owners_share`);
- merged "Current tax ... Deferred tax ..." line;
- roman-numeral and decimal note numbers, `Nil`/dash cells (zero), bracketed negatives.

For each metric: the single-value metrics keep the best line; `_part` metrics keep all matching lines. The facts are written for every period column.
A row that has fewer numbers than periods is **skipped, never guessed**.

**Output fields**: `(facts, periods, warnings)`; `periods` = list of `(label, months)`.

**"Not readable" rule here**: an unreadable statement or unreadable period header yields no facts and a plain warning; a missing statement gives
"`<kind>: statement not found`". A run with no facts at all becomes status `empty` and the page tells the user why.

**Sector (`detect_sector`)**: counts matches of `NBFC(s)`, "non-banking financial compan", "housing finance compan", "small finance bank",
"banking regulation act" over the whole document; **60 or more** -> `bank_nbfc` (a lender), else `general`. A lender's facts are still read, but the
general checklist is withheld by the API and calc.py skips the working-capital, ROCE and leverage rows (`test_lender_detection`).

Tested with real pages of Integris (fixture `integris_statement_pages.json`, PDF pages 92, 418-422) plus small synthetic pages in `test_phase3_parse.py`, `test_fin_more.py`.

### 2.4 Quotes and columns: how a fact is made checkable

The quote is the exact line text, `col` points at the period's number. `verify.py` then checks the quote is on the cited page and the value sits in the quote at
that column (section 6.2). Hand check: `phase3/handcheck.md` sampled 55 facts (54 correct); the one miss (Encube profit, owners' share instead of total) was later fixed.

### 2.5 Text-check readers: shared helpers (`textchecks.py`)

- `_flat` collapses whitespace; `sentences(text)` splits on `.`, `;`, `:` followed by a capital, `(` or quote; `_quote(s, 320)` trims a sentence to a limit with " ...".
- `_is_index_page`: the first 1500 characters mention "table of contents", "definitions and abbreviations", "conventional and general terms", "company-related terms",
  "industry-related terms", "term description" or "abbreviations", or the page has more than 8 `....` leader runs. Index and glossary pages are **never evidence**.
- `find_pages(pages, patterns, n=2)`: the `n` pages that match the patterns most (ranked by number of distinct patterns hit, then total hits, then earlier page), each with one
  quoted sentence; result sorted by page. This is what "Read this page" points at.

### 2.6 Litigation, SEBI actions, customers, auditor, wilful defaulter (`textchecks.py`)

Each returns `{id, colour, value_text, reason, evidence:[{page, quote}]}`; colour `None` means "not judged by code: read the page".

**Litigation table (`litigation_table`)** - the SEBI summary of outstanding litigation. Also used by `risk_extra.litigation_by_party` and `check_sebi_actions`.
- Rows are found by the regex `By|Against (our|the)? Company|Subsidiary/ies|Promoter(s)|Director(s)|KMP(s)|Key Managerial Personnel|SMP(s)|Senior Management (Personnel)|Group Company/ies`
  (entities normalised to `company, subsidiaries, promoters, directors, kmp, smp, group companies`).
- Cells after a label: `Nil` = 0, `NA`/`N.A.`/`N/A`/`Not applicable`/a lone dash = `None` (blank), `Not quantifiable` = `None`, numbers (with commas), after stripping footnote
  marks like `#@&^$%*` and `(3)` suffixes (`68.17(5)(6)`, `Nil(3)`). A word before the values is the rest of a wrapped label; a word after them ends the row.
- **Columns are read from the header**, not assumed: the window of 2,500 characters above the first row that has at least 4 cells; the *last* hit of each column pattern
  (`criminal`, `tax`, `statutory|regulatory`, `disciplinary`, `material civil|civil litigation|other material`, `other matters`, `aggregate`) is taken and the columns sorted by
  position. It needs at least 5 columns including criminal; otherwise there is no table. A paragraph above the table that also says "criminal proceedings" does not set the order
  (`test_the_paragraph_above_the_table_does_not_set_the_column_order`).
- A row is kept **only if its cell count equals the column count**; others go to `unread`
  (`test_a_row_with_a_blank_cell_is_not_guessed`; Encube's 5 values for 6 columns stays unread). A table that runs onto the next page is read on, the next page's rows only add
  (`test_a_table_running_onto_the_next_page_is_read_on`). Wrapped labels and footnote marks: `test_litigation_reads_wrapped_labels_and_footnote_marks`;
  `N/A` as a blank: `test_na_with_a_slash_and_comma_amounts_are_read`; "Other matters" column: `test_other_matters_column_and_footnote_numbers`.

**`check_litigation`** (colour rules in section 4.1). **`check_sebi_actions`**: from the same table, the `disciplinary` column of the "against promoters" row: more than 0 = Red
"N action(s) against the promoters", 0 = Green "None in the last five years"; no table/column/row = not read.

**`check_customers`**: sentence-level reading of prose (`customer_shares`).
- A customer phrase: `top one|three|five|ten|twenty|1|3|5|10|20 customers/clients/buyers`, or `(single) largest customer`.
- A share is the first `%` figure (at most 100, up to 2 decimals) tied to the phrase: "we derive 91.37% ... from our top 5 customers" puts the share **before** the phrase (when "from" is
  in the phrase and a derive/generate/earn word sits before it); otherwise the share **after** the phrase ("our top 10 customers contributed 60.35%").
- A sentence is skipped when it holds more than 8 percentages or has no verb (contribut/deriv/generat/account/constitut/compris/represent/earn): a **flattened table** is
  never read because its rows cannot be paired with headings (handcheck: tables skipped on purpose). A share followed within 40 characters by suppliers/vendors is dropped.
- Across the document, for each group size the **first** share stated wins (the usual "latest period first" wording). Index pages are skipped. If nothing is found: not judged, with pages to read
  (`test_customer_share_wordings`, `test_customer_colours`).

**`check_auditor`**: sentence hits for `qualified|adverse opinion|disclaimer of opinion`, `emphasis of matter`, `change(s/d) in/of (the) (our) (statutory) auditor(s)`, skipping index
pages and **definitions** (`means`, `as defined`, "shall have the meaning", "a person who", ...). A sentence "denies" if `no|not|nil|none|neither|nor|without|never` is in the window
around the match unless the word `except` is there too ("Except as disclosed below, there has been no change" *states* it - `test_auditor_change_stated_with_except_counts`).
Going concern/material uncertainty counts only inside an emphasis-of-matter sentence.

**`check_defaulter`**: sentences with `wilful defaulter(s)` or `fraudulent borrower(s)` that also contain `identified|declared|categorised|classified|listed`; any negation word = denial. Glossary
definitions do not count (`test_wilful_defaulter_definitions_do_not_count`).

**`READ_ONLY` items** (`key_management`, `industry_growth`, `market_position`, `competition`, `government_policy`, `moat`, `volume_vs_price`): code does **not** judge them. `check_read_only` only
returns up to 2 pages that mention each topic's keywords most, each with a quoted sentence, reason "Code does not judge this one. Read the pages below." (`test_read_only_items_point_at_pages_and_skip_the_glossary`).
Reason for not judging: the optional AI trial (below) showed a verified quote is not proof of a right answer.

**`run_all(pages)`** returns, in order: litigation, sebi_actions, wilful_defaulter, customer_concentration, auditor_remarks, the 7 read-only items, then `offer.read_offer(pages)` (the `offer_data`
record and the `use_of_proceeds` check).

**Optional AI reader (`ai_reader.py`)**: off unless `IPO_AI_PROVIDER=ollama` (host `IPO_OLLAMA_HOST`, model `IPO_AI_MODEL`, default `llama3.2:3b`, context 6144, timeout 300 s). It asks one
narrow question about at most 2 pages and requires JSON with an answer, a page and a quote. The answer is thrown away unless the page is one that was shown and the quote (compared ignoring
spaces, quote marks and soft hyphens) is at least 40 characters and found word for word on that page. For customer shares, `customer_from_ai` lets code re-read the numbers from the verified quote and
apply the same colour rules. **It is not called by the worker or the API** (only by `test_ai_quote_must_be_on_the_page_word_for_word`); the hand check recorded it as untrustworthy (llama3.2:3b: 5 of 7 quotes
found, 1 of 5 answers supported by its quote).

### 2.7 Offer reader (`offer.py`) - `read_offer(pages)`

Output: `[offer_data, use_of_proceeds]`. `offer_data.data` is a dict with the keys below. Everything price-independent is stored; anything that needs the price band is worked out when
the page is shown (`price_items`, section 2.7.9).

**2.7.1 Offer structure (`read_structure`)** - shares in issue before the offer, fresh issue, offer for sale.
- Looks first at the "capital structure" page (a page with "authorised share capital" and "present offer/issue"), then the first 4 pages (cover) as fallback.
- Shares before: "paid-up (equity) (share) capital ... <number> (fully paid-up) Equity Shares" with the number at least 100,000.
- After the words "present offer/issue" and before "paid-up capital after" or "securities premium" (or 3,000 characters): `Fresh Issue of (up to) <shares or [●]> Equity Shares ... aggregating up to <₹ amount [unit]>`
  and `Offer for Sale of ...`. Each part is `{shares, rupees, text}`; a blank `[●]` is `None`. Units: million 1e6, lakh(s) 1e5, crore(s) 1e7 (rupees = amount x unit).
- "PRESENT ISSUE Issue of ..." is treated as all fresh. If one part is absent and the text never mentions it, it is a **zero part** (`{shares:0, rupees:0}`); otherwise it stays `None` (unreadable).
- Returns `page` where found (`test_structure_mixes_rupees_and_shares`, `test_a_pure_fresh_issue_and_lakh_numbering`).

**2.7.2 Promoter stake (`read_promoter_stake`)** - percent before the offer from row **(A) Promoter & Promoter Group** of SEBI's shareholding pattern. Returns `(percent, page, quote)`.
A cover-page sentence "does not have an identifiable promoter" gives 0. A row of `Nil`/`-` for 4 or more cells gives 0. Otherwise the first percentage (0 to 100, exclusive of 0) in the next 300 characters
up to row (B). Wrapped rows are handled (`test_promoter_stake_wrapped_row_nil_row_and_no_promoter`).

**2.7.3 Objects of the offer / use of proceeds (`objects_table`, `check_use_of_proceeds`)**
- The table is found by its last row (**general corporate purposes**, with an amount on the line or "net proceeds"/"total" on the next line) and a "Particulars" header within 80 lines above;
  a table split over two pages repeats its header, so the header under which row numbering starts at `1.` is used (`test_objects_table_split_over_two_pages`). The unit (million/lakh/crore) is taken from the 4 lines before to 2 after the header.
  Amounts end rows (`1,234.56`, `12.34`, 3+ digit integers that are not years, or `[●]`); sub-rows `a.` `(i)` are dropped.
- If the whole offer is OFS (fresh issue zero), the item is colour `None` with value "No fresh issue" - nothing to spend.
- Row kinds (first match): debt (repay/prepay/redemption), acquisition (acquisition/inorganic), capex, working capital, subsidiary, else other. The value text is the shares by kind of the **named** rows (not GCP) and, when the unit is known, "of ₹N crore named".
- **Red**: a named row mentions promoter/director/related party and repays debt, or any sentence in the next 25 pages says a loan "availed/obtained/taken/borrowed/received from" promoters, directors, related parties, group companies is to be repaid and carries no negation. **Amber**: a row or the following
  pages say "unidentified" or "inorganic" acquisitions. **Green**: otherwise ("every named object is specific"; GCP is capped at 25% by SEBI). (`test_use_of_proceeds_colours`.)
- If no table is found, `single_object` reads the lender layout: one numbered row whose amounts are still `[●]` under "Estimated deployment of the Net Proceeds in Fiscal ...". Read only when the row is not GCP, has no `2.` row after it, and the label is at least 15 characters;
  Red if the single object repays promoter/related loans, Amber if unidentified/inorganic, else Green with "amount not printed yet" (`test_board_proceeds_layouts.py`: a single object lender issue is read; one that repays insiders or buys unidentified targets is not Green; GCP or two rows stay unread).
- Anything else: colour `None` with the chapter page quoted.

**2.7.4 Printed per-share figures (`read_basis`)** - from the "Basis for Offer Price" tables, for the **latest year** only: EPS basic/diluted (`eps_*`), NAV (`nav*`), each with year, page and quote. Needs a page containing "Weighted" and `Basic` / `Diluted`
and "basic (and/&) (diluted) eps|earnings". Used only as a **cross-check** on the share count the valuation relies on (Phase 7a): if the app's EPS (profit / shares before the offer) differs from the printed diluted EPS by more than 25% the valuation is hidden; 5-25% is shown with a "differs" note (see `phase3/handcheck.md` Phase 7a).
The newer `fin_extra.per_share` reads the series per year (2.11).

**2.7.5 Peers' P/E summary (`read_peers`)** - the "Industry Peer Group P/E" box: highest, lowest and average/median/composite. Returns `{found: True, high, low, mid, mid_kind, page, quote}`, or `{found: False, none_comparable: True}` when the text says there is no
comparable listed company, else `{found: False, none_comparable: False}`. Shown only as "the prospectus' own peers", never as a sector median.

**2.7.6 Peer table (`read_peer_table`)** - "Comparison of accounting ratios with listed industry peers". Starts at page 60 or later. The **header decides the column order** from these keys: revenue, face value `fv`, `price`, `pe`, `pb`, `eps`, `ronw`, `nav`, `pat`, `mcap_rev`, `networth`
(each with loose patterns that tolerate letters split by line breaks like "Retur n on Net Worth"). It must contain at least `fv`, `pe`, `ronw` and give at least 5 columns, else it is skipped (a table of unknown columns is never guessed). If both "basic" and "diluted" appear
as separate columns, two EPS columns are made; "basic & diluted" is one. Rows are matched by regex (a name then exactly as many number tokens as columns; tokens: numbers with `x`/`%`, `N.A.`, `nil`, `-`, `[●]`), blank tokens become `None`, parentheses mean negative. The issuer's row is kept apart as `company`; rows named "our company" are dropped;
names are cleaned (`Consolidated`/`Standalone` word removed and kept as `basis`, split names like "Pharmaceutical s" repaired). Each peer gets `check` = whether `price / pe` is within 6% of diluted EPS (a column mix-up shows here; `None` if a figure is missing).
Output: `{found, page, columns, unit, price_date, company, peers}`. **Note**: `unit` here is a **divisor number** (1e5 lakh, 1e7 crore, 1e6 million) taken from the header, not a label.

**2.7.7 Lender KPIs (`read_lender_kpis`, `_lender_siblings`)** - rows printed with one value per reporting date: `gnpa` (Gross NPA / Gross Stage 3), `nnpa`, `crar`, `aum`, `nim`, `cti` (cost to income); percent metrics need at least 3 `%` signs on the line or "(in %)"; AUM must be the rupee row. The first page with a row of at least 3 values wins. If there are 5 values, positional period names are attached:
latest period, same period a year earlier, latest full year, a year before, two years before (this is an **assumption from the order seen in three prospectuses, not parsed dates**). `nii` (net interest income) and `roe` are read only on a page that also prints the company's own NIM row (same 5 values) and only with exactly 5 values; the industry chapter prints the same labels for other lenders
and must not be taken (`test_lender_nii_and_roe_are_read_beside_the_companys_own_margin_row`, `test_lender_rows_on_a_page_of_industry_peers_are_not_read`). Credit cost and return on assets are not printed for the company, so they are absent.

**2.7.8 Other readers** (each returns a small dict with `status`, page and quote where relevant):

- `read_waca`: the weighted average cost of acquisition table. Each row ends in two cells (Floor Price, Cap Price: `[●] [●]` or `N.A. N.A.`) so the value is the token just before them. Rows are classified by words into `primary`, `secondary`, `last5`, `last5_primary`, `last5_secondary`; `"na"` means the prospectus prints none, `"none"` means that row was not found; `{}` when no table. Handcheck caveat: whether the value is bonus-adjusted is not stated; read the page.
- `read_pledge`: sentences about promoter shares pledged/encumbered. `status`: `none` (a denial without "except/other than/save as/apart from"), `qualified` (denial with an exception), `present` (a sentence with a figure and no denial), else `unread`. Skips risk-style sentences (`may`, `could`, `risk`...) and "minimum promoter contribution" lines and "pledged shares are not being considered".
- `read_contingent`: the section headed by an all-capitals `CONTINGENT LIABILITIES` line followed by a table with "particulars". The unit is taken from the first 600 characters; **amounts are converted to rupees crore** (`value x unit / 1e7`). Takes each line's latest-period (first) amount and the printed total, or the sum of the lines when no total is printed (`total_printed: False`). `status: read|unread`.
- `read_esop`: the "total options outstanding" row (latest column) of the ESOP table; handles two special layouts (small first cells with total last; options followed by "resultant number of equity shares"). More than one scheme -> `multiple` (adding would be a guess); else falls back to "shares that would arise from options granted" (`kind: arising`), else "does not have any employee stock option scheme" -> `none`, else `unread`.
- `read_capacity`: capacity-utilisation rows as printed (2 to 6 percentages, each above 0 and at most 100, with a `%`), up to 6 rows, latest first in the prospectuses read so far.
- `business_sentences(pages)` (from `industry.py`): see 2.12; stored as `business_text` (first 2,500 characters).

**2.7.9 Judged with the price band (`price_items(data, floor, cap)`)** - run by the API, not stored:
- `offer_split`: converts each part to rupees using the cap price where only shares are printed; value "All new shares" / "All sold by existing owners" / "N% sold by existing owners (X of Y crore)". If either part is `None` or only one is convertible: reason says which is missing. Colour is always `None` (information).
- `promoter_holding`: `owned = pct/100 x shares_before`; new shares at cap (`new_lo`) and floor (`new_hi`), shares sold at floor. `hi = owned / (before + new_lo)` (promoters sell none), `lo = max(0, owned - sold_hi) / (before + new_hi)` (promoters sell every offered share). Value "lo to hi after the IPO (x% before)".
  **Amber** if `hi < 30%`; **Green** if `lo >= 30%`; otherwise no colour ("depends on how many shares offered for sale are the promoters'"). No promoter -> "No promoter", colour `None`. Without a price band it shows only the "before" percentage.
  (`test_promoter_stake_after_the_ipo_is_a_range_unless_it_decides`.)

### 2.8 How "not read" is shown

When a check is not judged the `reason` is plain words and the `evidence` list points at pages. The frontend shows this as "Read this page".

### 2.9 Risk factors table (`risks.py`)

**What**: the numbered list of risks the prospectus prints, with page, group (Internal/External or the "Risks related to ..." heading), category, whether it is "specific". **Facts, not judgement.**
**How**: risk headings are bold and run into the body text, so plain text cannot separate them; the reader opens only the Risk Factors pages with **pdfplumber** and uses the font (`extract_text_lines(return_chars=True)`; a line is bold if at least 85% of its non-blank characters have "bold" in the font name). So it needs the PDF, not the page cache.
- `locate(pages)`: the start page contains `SECTION II - RISK FACTORS` (dash variants) without a `........` leader (contents page) and is after page 4; the end is the next `SECTION III - ...`. No end -> 70 pages from the start.
- Heading = a run of bold lines. Group titles ("Internal Risk Factors", "Risks related to ...") set the current `group` (prefix is stripped from the heading). A block with "1." or similar is split. A bold block counts as a risk if it has at least 7 words, ends in `.` or `?`, does not start with a digit, is not all caps and has at least 3 lowercase-initial words; or if it begins with a printed number and has at least 4 words.
- Fewer than 5 risks -> `{"status": "unread"}`. If at least 70% are numbered, only the run 1,2,3 ... (each number up to 4 above the last) is kept (stray lists are dropped; `test_stray_numbered_list_is_dropped`).
- `category` (first matching rule on the heading): Issue and shares; Legal and regulatory; Promoters and governance; Financial; Business and operations; Financial (second rule); Industry and economy; default Business and operations. If the group is "External" a Business/Financial result becomes Industry and economy (`test_category_rules`).
- `specific` = not `generic` and (a figure in the heading, or 3 or more figures in the heading plus the first 1,500 characters of the body, or a named thing such as "our top/largest/key customers", "manufacturing facility", all-caps names). Figures = `₹`/`Rs` amounts and percentages. `generic` = heading mentions natural disasters, pandemic, terrorism, geopolitical, inflation, economic slowdown, Indian economy, political, global, financial markets, changes in laws/tax, force majeure, general...
- Output: `{status: read, first_page, last_page, count, printed_count (highest printed number), missing_numbers, complete (no gaps and count equals printed count), risks: [{n, printed, page, heading, group, category, in_heading_figures, figures, sample, generic, specific, body[:1200]}]}`.
- Hand check: 16 of 17 prospectuses counted exactly against their own numbering; Prismoyo 104 of 105 (no. 92 missing). The category and "specific" labels were **not** hand checked on a sample ("Not yet done" in handcheck).

### 2.10 Related parties, suppliers, litigation amounts, approvals, board, directors, auditor (`risk_extra.py`)

`read_all(pages)` returns `{related_parties, suppliers, litigation, approvals, board, directors, auditor}`, each `{status: "read"|"unread", why?...}`. Page = first page of the section.
Sections are found by `_section(pages, title_rx, max_pages)`: the first non-index page whose first 500 characters match the title, plus following pages until a page opens with a different capitalised heading.

- **related_parties** ("SUMMARY OF RELATED PARTY TRANSACTIONS"): unit from `(₹ in million|crore|lakh|thousand`; the printed 10% sentence ("more than / exceed / in excess of 10%") gives `statement: {quote, none_over_10}` (true when the sentence says none/no/not); `loans_given` and `loans_taken` are the first sentence window matching "loans/advances given/granted/advanced..." or "loans/advances taken/received..., unsecured loans from". `pct_printed` records whether a % of revenue column exists. A "largest share of revenue" figure was tried and **dropped** (picked up a footnote, a header and a subsidiary equity conversion).
- **suppliers** (`supplier_concentration`): prose sentences like customer shares (group sizes top 1/3/5/10/20, "(single) largest supplier"; rules in `supplier_shares`: not more than 8 percentages, shorter than 480 characters, has a purchase/procure/source/contribute/account/constitute/comprise/represent/supply/derive verb and no "Particulars/customers/imports/exports/industry/global/country/market" words (own purchases only)). If no prose, `supplier_tables`: rows "Top 1|3|5|10 suppliers" with 2 to 12 numbers; the header says whether each period has an amount **and** a share (paired; share = second number) or a share alone (first number); every share is at most 100; and shares must not fall from top 1 to 3 to 5 to 10 (a mis-lined row almost never rises). The first column (latest period) is taken. If the prospectus gives the ten largest suppliers against total expenses (not purchases) the result is `unread` with that reason. Output `groups: {"1": {pct, page, quote}, ...}`.
- **litigation** (`litigation_by_party`): the same table (`_table_on`) kept row by row with counts per column and the aggregate `amount`, converted to rupees crore (million x 0.1, lakh x 0.01, crore x 1); `unread` lists rows that did not line up; no `amount` column -> `unread` ("summary litigation table with amounts was not found").
- **approvals**: pending or expired approvals the company states for itself (`has/have/is/are yet to receive/obtain/apply`, `applied for ... pending / not received`, `has expired`) in the "GOVERNMENT AND OTHER/STATUTORY APPROVALS" section (up to 6 pages); counted only when the sentence has "As on date" or names the Company/Subsidiary. Skipped: sentences with `(a)`-`(d)`/`(i)`-`(iv)` lists, "we have disclosed", "see "", "may expire", "ordinary course", "unless otherwise stated", trademarks, and heading-definition sentences. A sentence "there are no ... expired/applied for/pending" (without "except") is `none_stated`. Three standard category headings (applied-not-received, expired-renewal-not-applied, required-not-obtained) are classified `none` (Nil or "there are no" after it), `listed` ("except as disclosed below": a list follows, count not read) or `unclear`; all three `none` also gives `none_stated`.
- **board**: "Board comprises six Directors ... three Independent Directors". Total between 3 and 15, the independent number stated **once in the plural**, no single "Independent Director" elsewhere in the sentence, "non-independent" and parenthetical remarks and "including one woman ..." removed. Two extra layouts in `_board_listed` are used only when the parts add up to the stated board size (numbered roles list; "our Chairman and Non-Executive Independent Director, [items], four other Non-Executive Directors including two Non-Executive Independent Directors": independent = Chairman + the "including" number). Anything else: `unread` with a reason.
- **directors**: from "OUR MANAGEMENT" pages, each director a name line followed by `Designation: ...` and `Age: NN years`; at least 3 found; shown **only if the count equals the board size stated** (else `unread` with that reason): a partial board would mislead. Reads 1 of 17 in the hand check.
- **auditor**: from one of the first 12 pages, "Statutory Auditors: ... namely <Firm>, Chartered Accountants"; names (up to 2 for joint auditors). Name only: tenure is not printed there.

### 2.11 Financial extras (`fin_extra.py`)

`read_all(pages)` returns `{kpi, reasons, per_share, gross_lines, splits}`.

- **kpi_table**: the company's own "Key Performance Indicators" table (not a peer comparison: pages with "Our Company" are skipped). Layout 1: rows that start with a serial number and end in 3 to 6 figures. Layout 2 (`kpi_table_units`): a "Particulars/KPIs Units" table with a unit column ("Revenue from Operations ₹ in million 2,198.25 5,674.99 ..."), labels that may wrap onto the line above.
  Values: `NA`/`Nil`/dash -> `None`, brackets negative, trailing `%`/footnote marks stripped. Only rows with the **most common number of columns** are kept (a wrapped number like "5,333.2 4" makes a row with an extra column and is dropped). At least 3 rows needed; layout 2 also needs the header to name exactly as many periods as figures per row.
  Output: `{status, page, periods_printed, rows:[{n, label, unit, values, as_printed}]}`. Result: 3 of 17 readable (Milegears, Foodlink, Lalbaba); the rest `unread` with the page to read.
- **management_reasons**: from "MANAGEMENT'S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION" (up to 40 pages from the best start). For 11 line items (total income, revenue, other income, materials, employee, finance, other expenses, total expenses, PBT, profit, depreciation) a sentence that says it increased/decreased/grew/declined/rose/fell/reduced; segment sentences and flattened tables (more than 900 characters or more than 6 `%`) are skipped. `pct` from "by X%"; the reason text is **what follows** `primarily/due to/on account of/owing to/attributable to/as a result of/because of`, quoted not summarised; with no reason stated `reason: None` ("no reason given").
- **per_share**: EPS (basic, diluted) per full year and NAV per share, from the Basis for Offer Price rows ("Fiscal 2026 12.34 12.30 3"). A row counts only if it is the **whole line** (year, 1 or 2 decimals, optional weight). Part-year rows are left out. At least 2 years of EPS needed. NAV needs at least 2 years (read for 2 of 17).
- **gross_profit_lines**: "Revenue from operations" and a following "Gross Profit" line (within 8 lines, same number of figures) from KPI tables, plus the printed definition. Which period each column is stays open; the **caller** (`engines.financials.gross_profit_view`) keeps a column only when its revenue equals a period's revenue in the statements.
- **revenue_splits**: tables of 2 or more rows plus a `Total` row in which every column adds up (tolerance `max(0.6, 0.2%)`), stride 2 (amount, share) also needs shares to add to about 100 (within 1.5), stride 1 amounts alone; negative values are rejected; wrapped labels are not read; at most 12 tables. Whether the total equals revenue of one period is checked by the caller.

### 2.12 Industry tag (`industry.py`, `industry_seed.csv`)

A **label for grouping**, never a judgement. A fixed list of 16 industries (`INDUSTRIES`), each with a regex. `industry_tag(company, peers, text, lender)`:
- A lender (the run's `sector == bank_nbfc`) is always "Banks and lenders" (score 99); no other issue can be. The first list entry's regex is therefore never scored.
- Else for each of the other 15 industries: `score = 3 x (hits in company name + peer names) + min(hits in the business text, 12)`. Highest wins, ties go to the earlier list entry. **A best score under 4 -> "Other"** (with the runner-up reported if its score is above 0).
- `business_sentences(pages, first=10, last=70, limit=10)`: from pages 11 to 70 (index 10 to 69), the first 10 sentences in which the company describes itself ("we are a/an", "our company is a/an", "we are engaged", "is engaged in", "engaged in the business", "we operate/manufacture/provide/offer"), 200 characters before and 300 after. Boilerplate on banks and loans elsewhere would swamp the scoring otherwise.
- Tests: `test_industry.py` (lenders only by the flag; peer names and business sentences decide; nothing clear -> Other).
- **`industry_seed.csv`** (columns `symbol, industry, source`; 40 rows): hand-kept labels for **past** issues, since NSE publishes none. `engines/industry_demand.py` uses it to show how past issues in the same industry were received. `source` is `name` (decided from the company name) or `unclear` (industry `Other`, 8 rows). Past issues not in the file are not counted, and `Other` returns no view.

---

## 3. The checklist (45 tracker metrics, 30 rows)

**Source of truth**: `backend/analysis/catalog.json` (`{_comment, items}`). Wording **and** thresholds live there. Edit it without re-running an analysis. Each item has `id, group, title, what, why, green, amber, red, caveat?, source?, rule, format?, gate?`.
`test_every_catalog_item_is_complete` checks completeness.

**The 45 vs 30 (important)**: `TOTAL_TRACKER_METRICS = 45` in `checklist.py` is only the denominator reported as `score.of_tracker`. The catalog has **30 rows**, not 45. Plan section 18.4 lists **14** tracker metrics with no row; 45 - 30 = 15. **[flag]** the numbers do not reconcile
(the plan's own table in section 4 has 46 rows by my count); plan 18.3 says "30 items" too. Several of the missing metrics are shown elsewhere (valuation, WACA, pledge, ESOP, contingent liabilities, peers) in `engines/financials.py` and `engines/report.py`, not as scored checklist rows.

`rule.kind` (from the catalog `_comment` and `checklist.evaluate`):

| kind | How the colour comes out |
|---|---|
| `higher_better` | value >= `green` -> Green; >= `amber` -> Amber; else Red |
| `lower_better` | value <= `green` -> Green; <= `amber` -> Amber; else Red |
| `calc_flag` | the first word of calc.py's flag for the ratio (`flags[name].split(" / ")[0]`) if it is Green/Amber/Red; else colour `None` with the flag text as reason (for example "Not applicable", "No colour (net worth is negative ...)") |
| `special` | computed in `checklist.py` (below) |
| `text`, `read`, `info` | read from `text_check` rows stored for the run; `text` and `read` carry colour from the reader; `read` and `info` items never get a colour from code |

Values come from the **latest full financial year** (`FYyy` labels only; `_latest_value` walks back from the latest to the first parseable value). `parse_value` turns calc.py's strings back to numbers: `22.5%` -> 0.225, `1.20x` -> 1.2, `45 days` -> 45, `+3.0 pp` -> 0.03, anything else `None`.
The text is formatted with one decimal, so the colour is judged on the **rounded** string value.

Score: Green 2, Amber 1, Red 0; items with no colour (missing data, not applicable, read-only) are excluded from both sides. `score = {earned, possible = 2 x judged, percent (rounded, None if nothing judged), counts, judged, of_tracker: 45, failed_gates}`. A **gate** item (only `profitability` has `gate: true`) that is Red appears in `failed_gates`.
`rescore(items)` scores any subset (used for lenders and `empty` runs: only items with a `kind`, that is text, read and info).

The 30 rows and who fills each:

| id | Group | Filled by | Rule |
|---|---|---|---|
| `profitability` | Mandatory (gate) | **special**: verified `pat` facts for `FYyy` periods; last 3 years; needs at least 2 | Red if the latest year `<= 0`; Green if all of the last 3 years are `> 0`; else Amber |
| `revenue_growth` | Mandatory | calc ratio "Revenue growth (12-month periods only)" | higher_better: Green >= 25%, Amber >= 10% |
| `ebitda_trend` | Financial | **special**: change in EBITDA margin (latest minus previous full year) | Amber if rise `> 8 pp` (`amber_pp` 0.08), else Green (never Red) |
| `margin_gap` | Financial | **special**: EBITDA margin minus PAT margin, latest full year | Amber if gap `> 15 pp`, else Green |
| `other_income` | Financial | calc_flag "Other income / PBT" | calc flag: Amber > 10%, Red > 25% |
| `debt_equity` | Financial | calc_flag "Debt / equity" | Amber > 2, Red > 3 (**[flag]** `engines/report.py` lists `debt_equity` in `SKIP_CHECKS`, replaced there by "borrowings against net worth"; it is still scored in the API's checklist) |
| `net_debt_ebitda` | Financial | calc_flag "Adjusted net debt / EBITDA" | Amber > 2, Red > 3 |
| `interest_cover` | Financial | calc_flag "Interest cover (EBIT / finance cost)" | Amber < 3, Red < 2 |
| `roe` | Financial | calc ratio "ROE (year-end equity)" | higher_better: Green >= 15%, Amber >= 10% |
| `roce` | Financial | calc ratio "ROCE (EBIT / (net worth + debt), year-end)" | higher_better: Green >= 20%, Amber >= 12% |
| `dso` | Efficiency | calc ratio "DSO (days, period-adjusted)" | lower_better: Green <= 45, Amber <= 90 |
| `receivables_share` | Efficiency | calc ratio "Trade receivables / revenue" | lower_better: Green <= 15%, Amber <= 30% |
| `cfo_pat` | Forensic | calc_flag "CFO / PAT" | Amber < 0.8, Red < 0.5 |
| `free_cash_flow` | Forensic | calc_flag "Free cash flow (CFO - capex)" | Amber if negative |
| `cash_tax` | Forensic | calc_flag "Current (cash) tax / PBT" | Amber if < 5% |
| `litigation` | IPO risks | text: `check_litigation` | section 4.1 |
| `sebi_actions` | IPO risks | text: `check_sebi_actions` | Red if any disciplinary action against the promoters, else Green |
| `wilful_defaulter` | Governance | text: `check_defaulter` | Red if declared; Green if denied |
| `customer_concentration` | IPO risks | text: `check_customers` | section 4.1 |
| `auditor_remarks` | Forensic | text: `check_auditor` | section 4.1 |
| `key_management` | Governance | read only | no colour |
| `industry_growth` | Industry | read only | no colour |
| `market_position` | Industry | read only | no colour |
| `competition` | Industry | read only | no colour |
| `government_policy` | Industry | read only | no colour |
| `moat` | IPO risks | read only | no colour |
| `volume_vs_price` | Forensic | read only | no colour |
| `use_of_proceeds` | Promoter & offer | text: `offer.check_use_of_proceeds` | section 2.7.3 |
| `offer_split` | Promoter & offer | info: `offer.price_items` (needs the price band) | no colour |
| `promoter_holding` | Governance | text: `offer.price_items` | section 2.7.9 |

`checklist.evaluate` uses these other facts: if a `text` id is missing from the run, the item shows "Not read yet for this prospectus." For ratio-based items missing data: "Could not be worked out from the figures found."

Items needing figures that calc.py cannot compute for a lender (`CFO / PAT`, `Adjusted net debt / EBITDA`, `Debt / equity`, `Interest capitalised ...`, `Interest cover`, `Cash left ...`, `Free cash flow`) return the flag text "Not applicable" for sector `bank_nbfc`/`insurance`.

---

## 4. Text checks, flags and severity

### 4.1 Colour rules inside the analysis package (per check)

| Check | Red | Amber | Green | Not judged (colour `None`) |
|---|---|---|---|---|
| `litigation` | any **criminal, regulatory or disciplinary** case **against** promoters or directors | criminal or regulatory case against the company or its subsidiaries | none of those against company, promoters, directors | table not found; rows for company/promoters/directors missing and no promoter/director case already found. Tax and civil cases are **listed in `reason` but never colour** |
| `sebi_actions` | `disciplinary` > 0 for "against promoters" | - | 0 | column or row missing |
| `wilful_defaulter` | a sentence says someone was identified/declared a wilful defaulter or fraudulent borrower | - | only denying sentences found | no statement found |
| `customer_concentration` | top 2 to 5 customers > 50% | largest customer > 20%, or top 10 or more > 60% | none of those, with at least one stated share | no share stated in readable prose |
| `auditor_remarks` | qualified/adverse opinion or disclaimer sentence, or an emphasis of matter mentioning going concern/material uncertainty | change of auditor sentence (reason: read why) | denying sentences only ("no change", "no qualification") | nothing readable. An ordinary emphasis of matter is listed but does not colour |
| `use_of_proceeds` | repays loans from promoters/related parties | unidentified or inorganic acquisitions | all named objects specific | table unreadable; "No fresh issue" (all OFS) |
| `promoter_holding` | - | promoters under 30% after the IPO at best (`hi < 30%`) | promoters 30% or more at worst (`lo >= 30%`) | range straddles 30%; no promoter; price band missing |

Customer Red threshold detail: group size `n` with `1 < n <= 5` and percentage `> 50` is Red; `n == 1` with `> 20` or `n >= 10` with `> 60` is Amber (Red is kept if already Red).
Evidence lists the quoted sentence and page of every group size found.

### 4.2 The "specific vs generic" idea

Only used in `risks.py` for the risk-factor table (section 2.9). It labels each risk, it does not colour.

### 4.3 Where severity is finally applied (downstream, `engines/`, not in this package)

The analysis readers produce **facts and counts**. The words Good / Watch / Concern / Critical / Not readable and the cut-offs live in `engines/flags.py` (`THRESHOLDS`, overridable from `data/settings.json` under `thresholds`) and are applied in `engines/report.py`:

- `Concern` and `Watch` come from `_tiered(value, watch, concern)`; **"Not readable" is its own status**: never Good and never a flag, it only lowers coverage (and so confidence; `min_coverage` 70%).
- Checklist colours map: Red -> Concern (Critical for ids in `CRITICAL_IF_RED` = `litigation`, `sebi_actions`, `wilful_defaulter`, `auditor_remarks`, `use_of_proceeds`, which cap the long view at Avoid), Amber -> Watch, Green -> Good.
- Cut-offs from `THRESHOLDS` used with the readers in this package: customer top share Watch 25% / Concern 60%; supplier top 1 Watch 25 / Concern 40, top 2-5 Watch 50 / Concern 75, top 10+ Watch 60 / Concern 85; largest litigation amount against one party Watch 10% / Concern 25% of net worth; contingent liabilities Watch 10% / Concern 25% of net worth; board independence Concern below 33.3%, Watch below 50%; unexercised ESOP Watch above 5% of shares; pledge: any pledge is Concern; approvals: any stated pending/expired approval is Watch; related-party "some over 10%" is Concern, loan lines between company and related parties are Watch.
- **[flag]** The checklist colour for customers (50% / 20% / 60%) and the report's tier for customers (25% / 60%, applied to the **first percentage in the text**) use **different scales**; both are shown in different places.
- `risk_summary` groups the Risks and Governance items into blocks and lists the most serious (Critical > Concern > Watch), counting Not readable items rather than hiding them.

Verdict logic (long view: 2 or more Concern = Avoid; 1 Concern or 4+ Watch = Wait; else Apply) is documented with the engines, not here.

---

## 5. Anchor investor reading (`anchors.py`, `anchor_job.py`)

### 5.1 Where the letter comes from
`ipo.anchor_url` (NSE "Anchor Allocation Report") is downloaded once per issue by `collectors/nse.collect_anchors` into `data/ipos/<sym>/anchor_raw/<file>`, with `anchor_file(symbol, url, fetched_at, sha256, path, size_bytes, note)` (note: "scanned allotment letter; read with OCR when it is installed"). It is a **scanned image**; names cannot be read without OCR. It may be a zip or a plain PDF.

### 5.2 When it is read
`analysis_tick` reads **one anchor letter before** the prospectus analysis, only if `anchors.ocr_available()` (both `pypdfium2` and `rapidocr_onnxruntime` installed; checked with `importlib.util.find_spec`, without importing the large models). `anchor_job.pending(conn)` lists symbols whose file has no read row, or whose read has a different `sha256`, or a different `ANCHOR_VERSION` (now `"1"`), or `status='failed'` with fewer than `MAX_ATTEMPTS` (3) attempts, newest file first.

### 5.3 The OCR path
- `anchor_job.run_ocr` starts `python -X utf8 -m analysis.anchors <file> <out.json>` with `cwd=backend`, timeout 600 s. Separate process so a crash or missing OCR package never takes the server down. `anchors.main` accepts a PDF or a zip (a zip goes through `pipeline.extract_rhp_pdf`: largest PDF, no member paths), writes to `<out>.part` and renames.
- `ocr_boxes(pdf, scale=2.5)`: renders each page with `pypdfium2`, runs `RapidOCR`, and returns boxes `{page, x0, y0, x1, y1, text}` in page pixels. About 20 to 40 seconds a letter on a CPU.
- `parse_boxes(boxes)` - **rows are found by arithmetic, placed by position** (OCR breaks rows over several lines, so reading line by line lost rows):
  1. **Total**: regex `allocation of (an aggregate of) <digits> Equity Shares` over the reconstructed lines (digits may have spaces and commas).
  2. **Number tokens**: every number inside every box with an estimated x position (a box may hold several, for example `986,860 17.78%`).
  3. **Price and pairs** (`_price_and_pairs`): try each whole-number candidate `p` between 1 and 100,000; for each, pair whole numbers `shares` and `amount` on the **same page**, nearly the same height (within 4 text heights), with `amount` to the right and `shares x p = amount`, `shares x p >= 10,000`; each printed number belongs to one row. The `p` with the most pairs is the allocation price.
  4. The totals row is removed (a pair whose shares equal the stated total). Rows are sorted top to bottom and **kept only while the running sum does not exceed the total**: a second table further down (the mutual-fund schemes inside the same allocation) repeats rows and would overshoot, so it is not counted again.
  5. **Names** (`_names`): the text left of each row's numbers; handles the serial number column and wrapped multi-line names; two layouts (name starts on the numbers' line and wraps down, or numbers sit in the middle of the name); header and "Total" text are filtered; a lone "7" away from the serial column is part of a name ("Scheme 7"). A missing serial between two read serials (6, ?, 8) is filled in.
  6. `pct_of_anchor`: the first percentage (or a decimal at most 100) on the row's line to the right of the shares.
- **Result**: `{total_shares, rows:[{serial, name, shares, pct_of_anchor, price, amount}], sum_shares, price, missing_shares, ok}`. **`ok` is true only if the total was read and the rows add up to it exactly.** Otherwise `ok` is false and the result "must not be trusted".

### 5.4 Storage and the "not readable" expression
`anchor_job.store` replaces `anchor_investor` rows for the symbol and writes `anchor_read(status='done', ok, total_shares, sum_shares, price, message, attempts+1)`. Messages: "N investors; their shares add up to the T the letter states"; "N investors read, but their shares (S) do not match the total the letter states (T)"; or "... the letter's total could not be read to check them". A failure writes `status='failed'` with the error text and raises. The API (`/api/ipos/<sym>/anchor`) states: `none` (no file), `read` (ok), `incomplete` (done but not ok), `pending`, `no_ocr` (OCR not installed), `unreadable` (failed 3 times). The investor rows are returned only when the read matches the current file hash and succeeded.
Note on the API: names "may have run-together words"; share counts are checked against the total.

### 5.5 Tests
`test_anchors.py` uses stored OCR boxes from two real letters (`anchor_gujvictory_boxes.json`: 7 rows adding to 5,550,000 at price 152; `anchor_mehtahitec_boxes.json`: 8 rows, a row split over two lines, amount on the next line), and a synthetic letter where the repeated scheme table must not be counted twice and a missing total is never `ok`. `test_anchor_job.py`: read once, read again when the file hash changes, incomplete read stored but marked not ok, 3 attempts maximum, the API serving the table. No OCR needed to run them.

---

## 6. Skills scripts (`backend/skills/scripts/`)

These started as scripts for the five Claude "skills" (`backend/skills/ipo-*`) and are reused as the **deterministic engine** by the worker. They have no AI. The worker loads `find_pages` as a module (`importlib`), and calls `verify.py` and `calc.py` as subprocesses.

### 6.1 `find_pages.py` - find the pages a skill needs
Uses: `python find_pages.py <pdf> <out_dir> <skill or section ...>` (slices), `--pages 332-335` (print exact pages), `--pages 221 --layout` (re-read a scrambled table with a second engine and store it in the cache `layout` for `verify.py`), `--grep "phrase"`, `--work <dir>`.
- `load_pages`: section 1.6.
- 28 sections in `SECTIONS`, each `(heading anchors, body anchors)`: `restated_pl`, `restated_bs`, `cash_flow`, `auditor`, `restatement`, `contingent`, `accounting_policy`, `receivables_ageing`, `cwip_intangibles`, `other_income`, `related_party`, `offer_structure`, `capital_structure`, `pre_ipo_price`, `objects`, `promoters_mgmt`, `group_companies`, `shareholding`, `basis_for_price`, `kpi`, `business`, `concentration`, `industry`, `risk_factors`, `litigation`, `approvals`, `mdna`, `debt`. Skills map to sections in `SKILL_SECTIONS`: `forensic`, `promoter`, `valuation`, `business`, `risk`.
- **Scoring** (`score`): heading anchor in the first 500 characters of the page +30, anywhere else +4; each body anchor present +3 plus up to 4 more for repeated counts; statements get `min(number of decimals-numbers, 60) // 3` extra (only if already scored); contents/definitions pages divided by 5; a statement page whose top says "summary of" or "risk factor" divided by 3.
- Takes the top `TOP_N` = 3 pages per section (multi-page sections, statements, related party, litigation, capital structure, basis for price, also get the next page); each slice is written to `<out>/<section>.txt` capped at `CHAR_CAP` = 30,000 characters, headed `--- PDF PAGE n (printed p. m) ---`. Writes `page_index.json`: document type (DRHP / RHP / Prospectus), whether the price band is still `[●]`, unit (the most frequent of million / lakh / crore mentions in the first 450 pages), statement basis (counts of "restated consolidated" vs "restated standalone"), printed-page offset (most common PDF page minus the printed number in footers).
- **The worker does not use the slicing mode**; it uses only `load_pages`. `statements.py` has its own `locate`.

### 6.2 `verify.py` - check every fact against its page
Run as `python verify.py <work_dir>`; reads `<work>/.pages_cache.json` and `<work>/facts.json`. Exit code 1 if any FAIL, else 0. It does **not** judge the value is right in the real world; it checks the evidence exists.
Per fact:
1. Page must be 1 to the page count, else `FAIL page missing or out of range`. The quote must have at least 3 words, else `FAIL quote too short`.
2. **The quote must be on the cited page** (`quote_span`): comparison ignores case, spacing, thousands commas, curly quotes and dash variants (`light()`); `...` or `…` lets the quote skip words; tried against the default text and the `--layout` text, with a second pass that glues digits PDF extraction split ("7 ,823" -> "7,823"). Only the first 40 characters matching = `WARN` ("only the start matched"). Not found = `FAIL`, with "found on p.N" if on a neighbouring page.
3. **The value must be in or within 80 characters of the quote** (`WINDOW`): the value in several formats (`forms`: integer, 1 to 4 decimals with and without trailing zeros); zero matches nil/none/dash/"no ..."; small numbers may be written as words ("five"). Else `FAIL value not in or near the quote`. A null value needs `value_text` near the quote or `WARN`.
4. **Column check** (`numbers_in` of the quote, skipping 19xx/20xx years, dashes/Nil as 0): if the quote holds more than one number, `col` must be given (else `WARN`) and `quote_number[col-1]` must equal the absolute value (else `FAIL col N of the quote is X, not V; check the column order`).
5. A negative value needs a bracket or minus next to the number, or a loss/outflow/negative/"used in" word, else `WARN`.
Final line: `"<n> facts checked: <FAIL> FAIL, <WARN> WARN"` (the worker parses this).

### 6.3 `calc.py` - every ratio, in code
`python calc.py figures.json` prints markdown tables and writes `figures.results.json` (`{company, unit, years, months, ratios, flags, not_computed, extras}`). `ratios` = `{name: {period: formatted string}}`.

**Input handling** (`load_facts`): reads `facts.json` beside `figures.json` (after the worker keeps only verified ones). Fact metrics must be calc item names (`KNOWN`: revenue, other_income, total_income, cogs, employee_cost, other_expenses, total_expenses, sga, ebitda, depreciation, finance_cost, pbt, pbt_pre, tax, pat, cfo, capex, dividends_paid, dividends_to_promoters, receivables, inventory, payables, total_assets, current_assets, net_ppe, cwip, net_worth, total_debt, cash, liquid_investments, contingent_liabilities, rpt_revenue, rpt_purchases, eps_diluted, lease_liabilities, other_debt_like, interest_capitalised, interest_paid, lease_payments, current_tax, deferred_tax, deferred_tax_assets, exports, restatement_pat_effect, receivables_over_6m, receivables_provision); `note_*` metrics are ignored; an unknown metric or a period not in `years` prints a `WARN` (the worker copies `WARN` lines into the run's warnings).
`<item>_part` facts are **summed** per period (`cogs_part` -> `cogs`, `payables_part` -> `payables`, `total_debt_part` -> `total_debt`, `lease_liabilities_part`, `capex_part`); a duplicate part (same metric, period, value, page) is counted once with a warning. Two different values for the same single metric and period = `CONFLICT`, left blank. Explicit `items` in figures.json win over facts (the worker leaves `items` empty). `sga` defaults to `other_expenses`.

**Periods**: `months` per period (12 = full year). Stub periods are **never annualised**. `full(i)`, `prev_full(i)` (growth only between two consecutive full periods), `days(i) = months x 365 / 12`, `avg(k,i)` = average of this and the previous period's value.
**EBITDA**: the item `ebitda` if given, else `pbt_pre` (or `pbt` if no one-off line) + finance cost + depreciation - other income (needs all three of PBT, finance cost, depreciation).
**Formatting** (`fmt`): `%` 1 decimal, `x` 2 decimals, `d` whole days, `pp` signed 1 decimal, else 2 decimals with commas; `n/a` for `None`. A division by zero or missing input gives `None` (`div`), and any exception in a ratio is caught and gives `None`.

**Ratios** (for sector `general`; a lender gets one row "Working-capital, ROCE and leverage ratios: not applicable (financial company)" instead of the marked block):

| Ratio (kind) | Formula |
|---|---|
| Revenue growth (%) | revenue / previous full-year revenue - 1 |
| EBITDA margin (%) | EBITDA / revenue |
| PAT margin (%) | PAT / revenue |
| Other income / PBT (%) | other_income / pbt |
| Effective tax rate (%) | tax / pbt (note: statutory about 25.2% or 34.9%) |
| ROE average equity / year-end equity (%) | PAT / average (or closing) net worth; full years only |
| ROCE (%) (not lenders) | (PBT + finance cost) / (net worth + total debt), year-end, full years only; a second "excl. cash and other income" version |
| Debt / equity (x) | total debt / net worth |
| Net debt, reported / incl. leases and debt-like (n) | borrowings - cash; and + lease liabilities + other debt-like |
| Adjusted net debt / EBITDA (x), Net debt / EBITDA | adjusted (or reported) net debt / EBITDA, full years only |
| Interest cover (x) | EBIT / finance cost |
| DSO (days) | receivables / revenue x days(i) |
| DIO, DPO (days) | inventory (payables) / COGS x days; COGS must be **> 0** and days must be within 0 to 1,460 else `None` (Phase 7a sanity guards) |
| Cash conversion cycle (d) | DSO + DIO - DPO |
| Receivables growth minus revenue growth (pp) | change ratio difference between consecutive full years |
| Trade receivables / revenue (%) | full years |
| DSO on average receivables | uses average receivables |
| Interest capitalised / total interest | interest_capitalised / (finance_cost + interest_capitalised) |
| Cash left after capex and interest | CFO - capex - interest paid - lease payments |
| Exports / revenue, Asset turnover, CWIP / net PPE | as named |
| CFO / PAT (x), Cash / PAT, CFO / EBITDA | as named |
| Company EBITDA margin with other income stripped | (EBITDA - other income) / revenue (only if EBITDA given) |
| Current (cash) tax / PBT; Deferred tax credit / PAT | `current_tax / pbt`; `-deferred_tax / pat` when deferred tax is negative, else 0 |
| Free cash flow | CFO - capex |
| Accruals | (PAT - CFO) / average total assets |
| Contingent liabilities / net worth; Related-party sales / revenue; purchases / total expenses | as named (total expenses = printed, or the sum of cogs, employee, other, finance, depreciation) |
| Net worth change, Restatement effect / PAT, Receivables > 6m / receivables, Provision / receivables > 6m, Dividends paid / PAT, Dividends to promoters / PAT | as named |

A ratio whose inputs are all missing goes to `not_computed` ("needs ...") and is not printed. Most items beyond the statement facts (for example `lease_liabilities`, `interest_capitalised`, `exports`, `rpt_*`, `restatement_pat_effect`, receivables ageing) are **not produced by the worker's statement reader**; those ratios stay not computed in the app unless another source fills them (the worker fills only metrics listed in section 2.2).

**Flag rulebook (`FLAGS`)** - applied to the **latest full year**; a stub period after it adds " / stub: <colour>" (except for the two cash-left rows). `(red, amber, skip for lenders)`:

| Ratio | Red | Amber | Skipped for bank_nbfc/insurance |
|---|---|---|---|
| CFO / PAT | < 0.5 | < 0.8 | yes |
| Other income / PBT | > 25% | > 10% | no |
| Contingent liabilities / net worth | > 50% | > 15% | no |
| Related-party sales / revenue | > 25% | > 10% | no |
| Dividends paid / PAT; Dividends to promoters / PAT | - | > 100% | no |
| Interest capitalised / total interest | > 50% | > 30% | yes |
| Current (cash) tax / PBT | - | < 5% | no |
| Adjusted net debt / EBITDA | > 3 | > 2 | yes |
| Debt / equity | > 3 | > 2 | yes |
| Interest cover | < 2 | < 3 | yes |
| Cash left after capex and interest | - | < 0 | yes |
| Free cash flow | - | < 0 | yes |
| Restatement effect / restated PAT | abs > 20% | abs > 5% | no |
| Provision / receivables older than 6 months | - | < 50% | no |

Otherwise Green. A negative value for contingent/net worth or debt/equity gives "No colour (net worth is negative: ask hard questions)". Lenders get "Not applicable" on the skipped rows.

**Extras** (stored only in `figures.results.json` on disk): revenue, EBITDA and PAT CAGR (full years, positive endpoints); window-dressing test (latest full-year PAT margin vs the earlier full-year average, flag above 30% relative); stub check vs the latest full year; small-base warning (10x growth); cumulative CFO/PAT with Red under 0.7x over three full years (not for financial companies); a simplified **Beneish M-score** (general companies only; it uses (PAT - CFO)/assets and debt/assets so "treat -1.78 as a rough line, not a test"); red flags for two of three years of negative cash left, adjusted net debt more than 2x reported (or net cash turning to net debt once leases are included), closing DSO above 1.3x average DSO, dividends above PAT while free cash flow is negative; litigation as a share of net worth and PAT and the **ICDR materiality floor** (lower of 2% of turnover, 2% of net worth if positive, 5% of the average absolute PAT of the last 3 full years) when `litigation` is supplied.
**Offer calculations** (`offer_calcs`: market cap, P/E, P/B, EV/EBITDA, EV/sales at floor and cap, WACA multiples, peer medians, illustrations when the band is pending) run only when `figures.json` has an `offer` block. **The worker never writes `offer`, so the pipeline does not use this code**; valuation at the price band is computed in `engines/financials.py`.

Tests: `test_calc.py` (CFO/PAT Red when cash trails profit; interest capitalised Amber then Red; negative net worth has no colour), plus `test_fin_more.py` (`pbt_pre` and EBITDA, returns split).

---

## 7. Hand check process, and how to add a reader with tests

### 7.1 How hand checks are recorded (`phase3/handcheck.md`)
A dated section per phase. The pattern used each time:
1. State the **sample** (for example 55 facts, 5 drawn at random with a stated seed from each of 11 stored runs) and the **method**: open the page's printed text and compare the row label, the column heading for the period and the value; a fact is correct only if all three are right.
2. State the **result** with a count and percent and list every miss and its cause (for example Encube profit took the owners' share; fixed later).
3. Per reader, a table: how many of the stored prospectuses it reads, how many "not read", and which printed page was compared by hand. Record the **caveats** (what a reader deliberately does not read).
4. Record **fixes made after the check** (for example glossary definitions wrongly Red, "pledged shares are not being considered" read as a denial) and the test that now covers them.
Plan exit test for the parser (plan phase 3a): at least 95% of 50 sampled facts match with AI off. Recorded results: 54 of 55 (98.2%) at code version 3a-5.

The hand-checked set is the stored prospectuses in `data/ipos/*/work/doc*/.pages_cache.json` (17 at the time of the last entries: Atomberg, Encube, Fibe, Foodlink, Gujvictory, Incrdfin, Integris, Lalbaba, Mehta Hitec, Milegears, Matangi, Prismoyo, Swara, TMC India, Travelplus, Veritas Fin, and so on).

### 7.2 Steps to add a new reader (follow this order)
1. **Probe real pages.** Load a cached page file: `json.load(open(".../.pages_cache.json"))["pages"]`, or `find_pages.py <pdf> work --grep "<phrase>"`, and look at how **several** prospectuses print the thing. Write down each layout.
2. **Write a pure function** `read_x(pages)` in the right module (offer-type facts in `offer.py`, risk readers in `risk_extra.py`, financial readers in `fin_extra.py`, text checks in `textchecks.py`). Follow the established shape: return `{"status": "read" | "unread", "page": N, "quote": "...", ...}`, with a `why` when unread. Use `_is_index_page` to skip contents/glossary pages; use `_quote`/`_flat`; pull only what lines up (header-driven columns, exact counts of cells, sums that tie, same-number-of-columns rule); **drop** anything that does not line up.
3. **Plug it in.** Add the call to `offer.read_offer` (stored in `offer_data`), `risk_extra.read_all`, `fin_extra.read_all`, or `textchecks.run_all`. A new top-level id needs a new worker entry in `worker.run` (wrapped in try/except like the existing ones) and a reader on the API side.
4. **Bump `CODE_VERSION`** in `analysis/pipeline.py` (statement or label changes always; new text readers need it too unless you use the `backfill` helper pattern for a one-off back-fill).
5. **Tests** (`backend/tests/`): one test per layout seen, with a small synthetic page or a stored real fixture, **including at least one that must stay unread** (for example `test_a_row_with_a_blank_cell_is_not_guessed`, `test_peer_comparison_page_stays_unread`, `test_supplier_table_where_a_larger_group_has_a_smaller_share_stays_unread`, `test_total_that_does_not_equal_the_two_shares_is_not_read`, `test_a_split_that_does_not_add_up_is_not_read`). Statement readers use real pages in `backend/tests/fixtures/integris_statement_pages.json`; anchor tests use stored OCR boxes. Run `cd backend; .venv/Scripts/python.exe -m pytest -q` - all must pass.
6. **Re-run on the stored prospectuses** (`backend/scripts/reanalyse.py`, or the backfill helper) and **hand check** several against the printed page; record it in `phase3/handcheck.md` (sample, result, misses, caveats, tests).
7. Check the page that shows it in the browser (CLAUDE.md: the running app must show the change; restart `scripts\start.ps1` if a change is not picked up by reload).

### 7.3 Test files and what they pin down (this package)

| File | Pins down |
|---|---|
| `test_phase3_parse.py` | numbers, rows, labels, periods and units, header dates in many shapes, glossary not a title, untitled statements, lender detection, quotes/cols point at their value, statement arithmetic ties |
| `test_fin_more.py` | wrapped label with blank line, profit total vs owners' share, `pbt_pre`, EBITDA, returns split, EPS per year (and one-year table stays unread), gross profit lines, revenue splits, Units-column KPI table, lender NII/ROE |
| `test_phase3_pipeline.py` | zip extraction, document download once, run storage and idempotence, 3-attempt retry, restart marks runs failed, checklist scoring, profit gate, unverified facts, catalog completeness, `parse_value`, API availability cases, empty and lender runs, download failures pause, same file at a new address, health message |
| `test_phase3_worker.py` | a crashed checker fails the run; failed figures are kept as evidence but not given to calc |
| `test_textchecks.py` | litigation layouts, customer wordings and colours, auditor, defaulter, read-only items, AI quote rule |
| `test_offer.py`, `test_board_proceeds_layouts.py`, `test_lender_checks.py` | structure, promoter stake, objects table and colours, single-object lender layout, board layouts (lender checks live in `engines/lender_checks.py`, outside this doc) |
| `test_risks.py`, `test_risk_extra.py`, `test_fin_extra.py` | risk table locate and categories, related parties, suppliers (prose and tables), approvals forms, board, directors, auditor name, KPI layouts, management's reasons |
| `test_anchors.py`, `test_anchor_job.py` | anchor parsing from stored boxes, job lifecycle |
| `test_industry.py`, `test_industry_demand.py` | tags and the seed-based demand view |
| `test_calc.py` | three calc rules |

---

## 8. How to extend

| I want to... | Do this |
|---|---|
| Support a new row label in a statement | Add or adjust a `R(...)` rule in `analysis/labels.py` (choose a `priority`; use `accumulate=True` for lines that must be summed, giving the metric a `_part` name; use `sign=-1` for amounts printed in brackets). The metric name must be in `calc.py` `KNOWN` or it is ignored with a `WARN`. Add a test to `test_phase3_parse.py` or `test_fin_more.py`; **bump `CODE_VERSION`**. |
| Support a new statement layout (dates, wrapped rows) | `statements.py` (`header_periods`, `read_statement`); keep the rule that a row with fewer numbers than periods is skipped; add a real-page test and one that must stay unread; bump `CODE_VERSION`. |
| Add a new ratio or flag | `calc.py` `per_year` (`add(name, kind, fn, needs, note)`) and, for a colour, `FLAGS`. If it should be a checklist row, add an item to `catalog.json` with `source.ratio` equal to the ratio name exactly. The ratio name is the key everywhere (`metric_result.name`, catalog). |
| Add or reword a checklist row | `catalog.json` only (no re-run for wording or thresholds of `higher_better`/`lower_better`). A new `special` rule also needs code in `checklist.evaluate`. A new text id needs a reader that stores a `text_check` row of that id (or an addition to `offer.price_items`). Also add it to `CHECK_SECTION` in `engines/report.py` if it should appear under Financials or Governance. |
| Add a text check | Write `check_x(pages)` returning `{id, colour, value_text, reason, evidence}` in `textchecks.py`; add it to `run_all`; add its catalog row (`rule.kind: "text"`); tests including one unread layout; bump `CODE_VERSION`. |
| Add another extra reader | In `risk_extra.py` / `fin_extra.py`, add the function and include it in `read_all`; no new worker code is needed. Use `backfill` to add it to old runs without a full re-analysis. |
| Widen the industry views | Add rows to `analysis/industry_seed.csv` (`symbol,industry,source`) and keep industry names exactly as in `industry.INDUSTRIES`; change tag rules in `industry.py` (patterns scored 1 per hit, 3 per hit in company or peer names; minimum score 4 else "Other"). |
| Read anchors with a changed table layout | Change `anchors.parse_boxes`, bump `ANCHOR_VERSION` in `anchor_job.py` (letters are read again), add stored-box fixtures. |
| Switch the optional AI reader on | `IPO_AI_PROVIDER=ollama` (not wired to the worker; to use it, call `ai_reader.run` and `customer_from_ai` from a text check). The recorded trial found it unreliable. |
| Re-read everything after a rule change | Bump `CODE_VERSION`; the scheduler re-queues one issue per 10 minutes, or run `backend/.venv/Scripts/python.exe backend/scripts/reanalyse.py`. |

Rules to keep: never show a guess; plain words; no buy/avoid wording; hand check and test every new reader (one per layout, plus one that must stay unread); do not work around exchange blocking.

---

## 9. Code oddities noticed

1. **Shadowed `_NEG` in `offer.py`.** `offer.py` imports `_NEG` from `textchecks` (line 13) and then defines its own `_NEG` (the pledge regex) at line 570. Python uses the later one everywhere in the module, so `check_use_of_proceeds` (which filters related-loan sentences with `not _NEG.search(s)`) tests for pledge denial wording, not general negation words. A sentence such as "no loans will be repaid ..." would not be excluded.
2. **`ai_reader.py` is not wired** into the worker or API (only a test imports it); handcheck says this is deliberate.
3. **Checklist row count**: catalog has 30 items; `TOTAL_TRACKER_METRICS` is 45; plan 18.4 lists 14 missing (45 - 30 = 15).
4. **`ingest` drops calc's `extras` and `not_computed`** (they stay only in `result.json`).
5. **`alt_pages(cap=40)`**: only the first 40 near-empty pages are re-extracted with the second engine.
6. **Dead branch** in `numbers.parse_row` (`all dashes and len(run) < ncols` cannot be reached).
7. **`debt_equity` is scored in the checklist but listed in `SKIP_CHECKS`** in `engines/report.py`, and `CRITICAL_IF_RED` is assigned twice there (harmless).
8. **Two scales for customer concentration** (checklist 20/50/60 vs report 25/60 on the first percentage in the text).
9. **Peer table `unit` is a divisor number** (1e5/1e6/1e7), while the statement `unit` is a label ("₹ million") and contingent/litigation amounts are converted to crore at read time. Units are handled per reader, not in one place.
10. **Period names for lender KPIs are positional assumptions** (order seen in 3 prospectuses), not parsed from dates; the hand check says so.
11. **calc.py rows the worker cannot fill**: items such as `interest_capitalised`, `exports`, `rpt_revenue`, `rpt_purchases`, receivables ageing, `restatement_pat_effect`, `liquid_investments`, `deferred_tax_assets` have no label rule in `labels.py`, so the ratios and flags that depend on them stay "not computed" in the app. (`lease_liabilities_part`, `current_tax` and `deferred_tax` do have rules.)
12. **`period_of` assumes a 31 March financial year** for every company.
