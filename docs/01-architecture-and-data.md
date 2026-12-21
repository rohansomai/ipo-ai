# 01 - Architecture and data layer

Scope of this page: the database, the API routes, the collectors, the scheduler, derived fields in `services.py` and `main.py`, alerts, and the start/stop scripts. Everything here was read from the source (files named in each section). Where something is unclear the text says so. Prospectus readers (`backend/analysis/`) and the signal/verdict engines (`backend/engines/`) are only named where `main.py` calls them; they have their own docs.

## 1. System overview

IPO-AI is one Python process (FastAPI app in `backend/app/main.py`, served by uvicorn) plus a React/Vite frontend. There is no separate database service: the store is the SQLite file `data/ipo.db`, opened with plain `sqlite3` by every request and every background job. The same process runs an APScheduler `BackgroundScheduler` that calls the collectors on a timer. If `frontend/dist` exists, the API also serves it at `/`.

```
                    +-----------------------------+
   NSE JSON APIs -->|  collectors/nse.py          |--> ipo, snapshot, subscription_obs/_row,
   (nseindia.com)   |  (via PoliteClient)         |    anchor_file, collector_run
                    +-----------------------------+
   Yahoo Finance -->|  collectors/peer_prices.py  |--> peer_ticker, peer_price, peer_trend
   (query1.*)       |  collectors/listed_price.py |--> price_daily, price_fetch
                    |  collectors/history.py      |--> hist_*, index_daily   (see oddity 1)
   Google News  --->|  collectors/news.py         |--> news_item, news_fetch
   RSS              +-----------------------------+
   SEBI site ------>  scripts/fetch_sebi_rhp.py (manual) --> ipo(board='backtest'), document
                              |
   Prospectus PDFs ->  analysis/pipeline.py (separate worker process) --> document, analysis_run,
   (from ipo.rhp_url)         |                                          fact, text_check, metric_result
   Anchor letters -->  analysis/anchor_job.py (OCR) --> anchor_read, anchor_investor
                              v
                       data/ipo.db (SQLite, WAL)
                              |
        app/services.py  (status, timetable, bidding window, latest subscription)
        engines/*        (signal, verdict, odds, financials, planner, back-tests ...)
                              |
        app/main.py  --  /api/*  JSON  -->  React frontend (frontend/src, hash routes)
                              |
        alerts/rules.py --> alerts/telegram.py --> Telegram Bot API (optional)

   Scheduler (APScheduler, tz Asia/Kolkata, started in the FastAPI lifespan):
     tick (5 min) -> nse.refresh_all          subscription_tick (1 min) -> subscription + anchors + logs + alerts
     analysis_tick (10 min) -> OCR + prospectus   peer_price_tick (30 min) -> peer prices
```

Key design points visible in the code:
- All HTTP to NSE/Yahoo/Google/SEBI goes through one shared `PoliteClient` (section 4.1).
- Every NSE response that parsed as JSON is saved as a snapshot (evidence); the raw file is kept only when the content changed.
- Collectors never crash the scheduler: `nse.run_logged` records success or failure in `collector_run`.
- `db.connect()` is called per request/job and creates the schema if missing (`CREATE TABLE IF NOT EXISTS`), so there is no migration tool. Columns added later are handled by `_add_columns` (currently `analysis_run.sector` and `text_check.data_json`).

## 2. Database (`backend/app/db.py`)

Path: `ROOT/data/ipo.db` (`ROOT` = repo root, two levels above `app/`). Snapshot files: `data/snapshots/<source>/`. Connection: `sqlite3.connect(timeout=30)`, `row_factory=sqlite3.Row`, `PRAGMA journal_mode=WAL`.

Dates are ISO text (`YYYY-MM-DD`); timestamps are UTC ISO text with seconds (for example `2026-12-08T10:39:00+00:00`), except where noted.

"Writer" below means the code that inserts/updates the table, as found by reading the source.

### 2.1 Issue calendar and evidence

| Table | Columns and meaning | Writer |
|---|---|---|
| `snapshot` | `id`, `source` (e.g. `nse_current`), `url`, `fetched_at`, `sha256` of body, `raw_path` (file path, NULL when unchanged since the previous fetch of that URL), `changed` (0/1). Index on `(url, id)`. | `collectors/http.save_snapshot`, called by `nse._fetch_json` and `history.load_nifty` |
| `ipo` | One row per issue. `symbol` (PK), `company`, `board` (`mainboard`, or `backtest` for rows created by `fetch_sebi_rhp.py`), `open_date`, `close_date`, `listing_date`, `price_floor`, `price_cap`, `price_text`, `issue_type`, `issue_shares`, `lot_size`, `registrar`, `lead_managers`, `upi_cutoff` (text `YYYY-MM-DD <time>`), `issue_size_text`, `rhp_url` (prospectus), `anchor_url`, `nse_status`, `first_seen`, `last_seen`, `detail_fetched_at`, `source_snapshot_id`, `detail_snapshot_id`. | `nse.upsert_ipo` (calendar, past, details); `fetch_sebi_rhp.register` (backtest rows). Merge rule: a non-empty new value wins, an empty one never wipes an old one (`COALESCE(?, col)`); `company` and `last_seen` are always overwritten. |
| `collector_run` | `id`, `name` (calendar, past, details, subscription, anchors, anchors_read, analysis, peer_prices), `started_at`, `finished_at`, `ok` (1/0, NULL while running), `rows`, `message` (error text cut to 500 chars). | `nse.run_logged` |

### 2.2 Live subscription and anchors

| Table | Columns and meaning | Writer |
|---|---|---|
| `subscription_obs` | One reading of the bidding table. `id`, `symbol`, `observed_at` (when NSE says the figures were produced, converted from IST to UTC), `source_text` (NSE's own "Updated as on ..." text), `fetched_at`, `snapshot_id`. `UNIQUE(symbol, observed_at)`. | `nse.store_subscription` (uses `INSERT OR IGNORE`, so re-served identical figures add nothing) |
| `subscription_row` | `obs_id`, `sr_no` (NSE row id: `1`, `2.1`, `3(a)`, `total` ...), `key` (our name, see 4.4), `category_text`, `shares_offered`, `shares_bid`. PK `(obs_id, sr_no)`. | `nse.store_subscription` |
| `anchor_file` | Downloaded anchor allotment letter: `symbol` (PK), `url`, `fetched_at`, `sha256`, `path`, `size_bytes`, `note`. | `nse.collect_anchors` |
| `anchor_read` | OCR result per issue: `symbol` (PK), `sha256`, `version`, `status` (`done`/`failed`), `attempts`, `ok` (1 when rows add up exactly to the stated total), `total_shares`, `sum_shares`, `price`, `message`, `read_at`. | `analysis/anchor_job.py` (not in my scope; table meaning from `db.py` comments) |
| `anchor_investor` | `symbol`, `position`, `serial`, `name`, `shares`, `pct_of_anchor`, `price`, `amount`. PK `(symbol, position)`. | `analysis/anchor_job.py` |

### 2.3 Prospectus analysis (written by `backend/analysis/`)

| Table | Columns and meaning |
|---|---|
| `document` | Downloaded prospectus: `id`, `symbol`, `kind` (`rhp`), `url`, `sha256`, `path`, `size_bytes`, `fetched_at`. `UNIQUE(symbol, kind, sha256)`. Writers: `analysis/pipeline.py` and `scripts/fetch_sebi_rhp.py`. |
| `download_failure` | Failed prospectus downloads: `symbol`, `url`, `attempts`, `last_at`, `message`. PK `(symbol, url)`. After `MAX_ATTEMPTS`=3 failures the link is paused for `DOWNLOAD_PAUSE_HOURS`=6 (`pipeline.download_paused`). |
| `analysis_run` | One analysis attempt: `id`, `symbol`, `document_id`, `code_version` (see `CODE_VERSION`, currently `"8-6"` in `analysis/pipeline.py`), `status` (`running`/`done`/`empty`/`failed`), `message`, `basis`, `unit`, `periods_json`, `warnings_json`, `pages_json`, `page_count`, `sector` (`general` or `bank_nbfc`), `started_at`, `finished_at`. |
| `fact` | Figures read from the statements: `run_id`, `metric`, `period`, `value`, `unit`, `page`, `quote`, `col`, `verified` (0/1), `verify_msg`. |
| `text_check` | Checklist items read from text: `run_id`, `id`, `colour`, `value_text`, `reason`, `evidence_json`, `data_json`. PK `(run_id, id)`. Special ids that `main.py` reads: `offer_data` (offer details, peer table, lender KPIs, business text), `fin_extra`, `risk_factors`, `risk_extra`. |
| `metric_result` | Ratios: `run_id`, `name`, `period` (`''` = the flag on the latest full year), `value_text`, `flag`. PK `(run_id, name, period)`. |

### 2.4 History and market data

| Table | Columns and meaning | Writer |
|---|---|---|
| `hist_ipo` | Every mainboard issue NSE lists: `symbol`, `open_date` (PK together), `company`, `close_date`, `listing_date`, `issue_price`, `issue_type`. | `history.load_past` |
| `hist_sub` | Final subscription by category for a past issue: `symbol`, `open_date`, `key`, `shares_offered`, `shares_bid` (PK on the first three). | `history.load_subscriptions` |
| `hist_sub_miss` | Past issues whose subscription could not be read (`reason`), so they are not retried. | `history.load_subscriptions` |
| `hist_listing` | First-day open and later closes: `list_open`, `d1_close`, `d5_close`, `d21_close`, `d63_close` (closes on trading day 1, 5, 21, 63 counting the listing day as day 1), `days_seen`. | `history.load_listings` |
| `hist_listing_miss` | Listings that could not be confirmed (`reason`). | `history.load_listings` |
| `index_daily` | `index_name` (only `NIFTY50` is written), `day`, `close`. | `history.load_nifty` |
| `signal_log` | The signal each time it changed: `id`, `symbol`, `logged_at`, `code`, `label`, `quality`, `retail_x`, `qib_x`, `closed` (0/1). | `main.log_signal` |
| `verdict_log` | The verdict each time it changed: `id`, `symbol`, `logged_at`, `headline`, `long_view`, `listing_view`, `coverage`, `fired_json`. | `main.log_verdict` |

### 2.5 Prices and news

| Table | Columns | Writer |
|---|---|---|
| `peer_ticker` | `name_norm` (PK, normalised peer name), `name`, `symbol` (e.g. `XYZ.NS`), `shortname`, `resolved_at`, `status` (`ok`/`none`). | `peer_prices.refresh` |
| `peer_price` | `symbol` (PK), `price`, `prev_close`, `market_time`, `fetched_at`. | `peer_prices.refresh` |
| `peer_trend` | `symbol` (PK), `ret_1m`, `ret_3m`, `vol_ratio`, `days`, `fetched_at`. | `peer_prices.refresh` |
| `price_daily` | Candles after listing: `symbol`, `day` (PK together), `open`, `high`, `low`, `close`, `volume`. | `listed_price.refresh` (deletes the symbol's rows, then inserts) |
| `price_fetch` | `symbol` (PK), `fetched_at`, `ok`, `message`. | `listed_price.refresh` |
| `news_item` | `symbol`, `url` (PK together), `title`, `source`, `published`, `fetched_at`. | `news.refresh` (`INSERT OR IGNORE`) |
| `news_fetch` | `symbol` (PK), `fetched_at`, `ok`, `message`, `feed` (always `"Google News RSS"`). | `news.refresh` |

### 2.6 Alerts

| Table | Columns | Writer |
|---|---|---|
| `alert_sent` | `symbol`, `kind` (`opens_today`, `last_day`), `sent_at`. PK `(symbol, kind)`: each alert goes out once per issue, ever. | `alerts.rules.send_due` |

### 2.7 Files outside the database

- `data/snapshots/<source>/<stamp>_<sha8>.json`: raw NSE/Yahoo body saved when content changed (`stamp` = timestamp with `-` and `:` removed, first 15 chars).
- `data/ipos/<symbol lower>/anchor_raw/<file>`: anchor letter; `data/ipos/<symbol>/rhp/rhp_<sha10>.pdf` (for backtest RHPs); work caches under `data/ipos/<slug>/work/`.
- `data/settings.json`: user thresholds (read by `engines/signal.settings()`, written by `PUT /api/settings`). Keys and defaults: `quality_threshold` 60, `quality_floor` 40, `strong_retail_x` 2.0, `strong_qib_x` 1.0.
- `data/logs/`: server logs from `start.ps1`.
- `data/secret.key`, `data/downloads`: present on disk; not referenced by any file in my scope, purpose not verified.

## 3. API routes (`backend/app/main.py`)

All routes are under `/api`. `{symbol}` is upper-cased before lookup; an unknown symbol returns HTTP 404 `"Unknown symbol"` for most routes (exceptions noted). "Localhost only" means the handler returns 403 unless `request.client.host` is `127.0.0.1`, `::1` or `testclient`.

| Method and path | Params | Returns | Computed by |
|---|---|---|---|
| GET `/api/ipos/{symbol}/gmp` | none | Unofficial grey-market premium readings (added 21 Dec 2026, `engines/gmp.py`): `available`, `readings` (latest per source, newest first: `id`, `gmp_rs`, `source`, `observed_at`, `age_hours`, `older_than_a_day`, `pct_of_cap`, `implied_price`), `price_cap`, `warning`, `how`, `hidden_after_hours` (72) and `can_edit` (true only from the machine running the app). 404 for an unknown symbol. |
| POST `/api/ipos/{symbol}/gmp` | body `{gmp_rs, source, seen_at?}` | Saves a reading (201). 403 from any other machine; 422 when the figure is above 3 times the top of the band or below minus 3 times, the time is unreadable or in the future; 404 unknown symbol. `seen_at` defaults to now (a time without a zone is read as IST). |
| DELETE `/api/ipos/{symbol}/gmp/{id}` | none | Removes a reading (owner's machine only). |
| GET `/api/pipeline` | none | The pipeline list (added 18 Dec 2026): every mainboard issue that is not listed, or listed within the last 10 days, ordered open, upcoming, closed, listed. Per issue: `symbol`, `company`, `status`, dates, `overview` (`done` = stages done or done-with-gaps, `total` = 17, `counts` by status, `focus` = the stage to look at: first running, else failed, else queued, else waiting or partial) and `strip` (stage id and status, in order). Also `groups`, `stage_titles`, `stage_groups` and the `queue`. Built by `engines/pipeline_view.py`; read-only. |
| GET `/api/pipeline/{symbol}` | none | One issue's full pipeline (404 for an unknown symbol): `stages` (17, each with `id`, `group`, `title`, `what` in plain words, `source`, `status` one of done/running/queued/waiting/partial/failed, `text`, `at`, `seconds`, `counts`, `pages`, `problems`, `next`), `overview`, `groups`, `queue`, and `run` (latest analysis run: id, status, code version, start, finish, `seconds`). |
| GET `/api/queue` | none | Analysis queue for waiting users (added 18 Dec 2026), from `analysis/queue.py`: `running` (`symbol`, `company`, `stage` one of downloading/reading/saving, `stage_label`, `elapsed_s`, `typical_s`) or null; `anchor_reading` (anchor-letter OCR in progress) or null; `queued` (`symbol`, `company`, `position`, `eta_minutes`); `typical_seconds`, `tick_minutes`, `scheduler_on`, `next_tick_in_s`. Stage comes from the in-memory `analysis/progress.py` (set by `pipeline.analyze` at download, worker and save; absent after a restart, when the `analysis_run` row with status `running` is used and the stage is shown as reading). `typical_seconds` = median of the last 20 finished runs that took 20 s or more (runs under 20 s were answered from the page cache), 120 s until 3 such runs exist. ETA for queue place i (1-based) = seconds to the next tick (only when nothing is running) + time left on the running job + i x typical + 10 min per full group of 5 ahead, rounded to minutes, at least 1. Tests: `tests/test_queue.py`. |
| GET `/api/health` | none | `now_ist`, `collectors` (per collector: `last_ok_at`, `age_minutes`, `last_run_ok`, `last_message`, `rows`), `calendar_stale` (true when no successful calendar run or age over 8 h = 480 min), `ipo_count` | `main.collector_status`; collectors reported: calendar, past, details, subscription, anchors, anchors_read, analysis (not `peer_prices`) |
| GET `/api/ipos` | `tab` = open / upcoming / closed / listed / all (default open); `board` (default mainboard, no validation) | `tab`, `board`, `today`, `count`, `ipos` (each a `services.view`). Sorted by `open_date`; descending for `closed` and `listed` tabs, ascending otherwise. | `services.view` |
| GET `/api/ipos/{symbol}` | | One `services.view` plus `evidence` (the `snapshot` rows named by `source_snapshot_id` and `detail_snapshot_id`) | `services.view` |
| GET `/api/ipos/{symbol}/subscription` | | `{available:false}` if no observation; else `observed_at`, `source_text`, `fetched_at`, `rows` (latest observation, each with `times`), `history` (every observation, only keys retail/snii/bnii/qib/total, each with `times`) | `services.latest_subscription`, `services.times_subscribed` |
| GET `/api/ipos/{symbol}/odds` | `accounts` 1..20 (default 1) | Allotment-odds estimate per category with `provisional` flag, `price_used` (= `price_cap`), `lot_size`, notes. Unavailable when there is no subscription, or lot size or price cap is missing. | `engines/odds.compute_odds` on rows retail, snii, bnii, shareholder, employee |
| GET `/api/ipos/{symbol}/anchor` | | `url`, `stored` file row, `state` (`none` / `read` / `incomplete` / `unreadable` / `pending` / `no_ocr`), `read` summary, `investors` (only when the read matches the stored file hash and status is done) | `anchor_file`, `anchor_read`, `anchor_investor`, `anchors.ocr_available()` |
| GET `/api/ipos/{symbol}/analysis` | | The prospectus checklist (see below) | `analysis/checklist`, `analysis/offer.price_items` |
| GET `/api/ipos/{symbol}/financials` | | Statements, performance view, ratios, valuation at the price cap, peer table with live prices, industry tag and demand, lender KPIs/checks, revenue splits, gross profit, document url | `engines/financials`, `analysis/industry`, `engines/industry_demand`, `engines/lender_checks`, `collectors/peer_prices.load_prices` |
| GET `/api/ipos/{symbol}/technicals` | | Demand vs history (retail, QIB, non-institutional: `x`, `better_than`, `median`, `p10`, `p90`, `n`) and the Nifty market block (series last 90 closes, `last`, `from_high_pct`, recent-listing average) | `engines/signal.demand`, `engines/history` |
| GET `/api/ipos/{symbol}/price` | | Lock-in dates always; after listing: summary indicators, last 250 daily closes, returns since listing | `engines/technicals`, `collectors/listed_price` |
| GET `/api/ipos/{symbol}/news` | | `summary` of headlines with flags | `collectors/news` |
| GET `/api/ipos/{symbol}/report` | | Section cards, lists, thresholds, risk summary; verdict unless public mode | `_report_for`, `engines/report` |
| GET `/api/ipos/{symbol}/verdict-log` | | Last 50 `verdict_log` rows, newest first (no 404 for unknown symbol: returns empty list) | direct SQL |
| GET `/api/ipos/{symbol}/risks` | | Risk-factor headings counted by category and by Internal/External/Other group | direct from `text_check` id `risk_factors` |
| GET `/api/ipos/{symbol}/evidence` | | All `fact` rows of the latest done run (metric, period, value, unit, page, quote, verified, verify_msg) | direct SQL |
| GET `/api/ipos/{symbol}/signal` | | The rule signal with the rules that fired | `_signal_for` -> `engines/signal.compute_signal` |
| POST `/api/ipos/{symbol}/analyze` | | 202 `{accepted:true}`; starts `analysis_tick([symbol])` in a thread. Localhost only. | |
| GET `/api/history/summary` | | Count of past issues with stored subscription, date span, base rates, Nifty trend | `engines/history` |
| GET `/api/history/backtest` | | Demand-rule back-test over past issues | `engines/backtest` |
| GET `/api/history/verdict-backtest` | | Verdict listing-view replay (hidden in public mode) | `engines/verdict_backtest` |
| GET `/api/history/verdict-backtest-longterm` | | Long-term view vs later returns for issues with a stored analysis; `reading` says too few issues when fewer than 20 have a month-3 result | `engines/verdict_backtest` |
| GET `/api/review` | `limit` 1..100 (default 20) | Recently listed issues: what the signal said and how listing went (section 6) | |
| GET `/api/settings` | | `settings`, `defaults`, `limits` | `engines/signal` |
| PUT `/api/settings` | JSON object | Validated and merged into `data/settings.json`. Localhost only; 400 on bad JSON or invalid values. | `signal.validate`, `signal.save_settings` |
| POST `/api/plan` | JSON body `PlanRequest`: `budget` (>0, <=1e9), `accounts` (max 20, each `name` 1-40 chars, `funds` 0..1e9, `shareholder_of`, `employee_of` lists max 20), `style` (default `safer`), `reserve_pct` (0..90), `cap_pct` (10..100) | Plan for open and upcoming mainboard issues that have lot size and price cap. Nothing is stored. Defaults for the two percentages come from `planner.DEFAULT_RESERVE_PCT` / `DEFAULT_CAP_PCT` (values not read). | `engines/planner.build_plan` |
| POST `/api/refresh` | | 202; runs `refresh_now()` in a thread. Localhost only. | |

Everything else (`/`) is the static frontend from `frontend/dist`, mounted last, only if that folder exists.

### 3.1 The `/analysis` route in more detail

1. `_latest_run` picks the analysis run for the symbol: runs with status `done` or `empty` first, then newest id.
2. No run: `available:false` with a reason (prospectus link not published, or analysis not run yet, "within about ten minutes").
3. Text checks are loaded from `text_check`; items that depend on today's price band (offer split, promoter stake after the IPO) are computed on the fly by `offer.price_items` from the stored `offer_data` and the current `price_floor`/`price_cap`.
4. If `run.sector == 'bank_nbfc'` the response has `status:"lender"`, or if `run.status=='empty'` `status:"empty"`; in both cases only the text-based checks are scored (`checklist.evaluate({}, [], text)` then `checklist.rescore`) with an explanatory note.
5. Status `running` or `failed` returns `available:false` with a message.
6. Otherwise: facts and `metric_result` rows (period `''` = flags, other periods = ratios) go into `checklist.evaluate`; the count of `fact` rows with `verified=0` is returned as `unverified_facts`.

### 3.2 Environment switches read by the routes

- `IPO_PUBLIC_MODE=1`: `/report` returns `verdict:null` with a note; `log_verdict` does nothing; both verdict back-test routes return a "hidden" reply. Any other value (or unset) is "personal" mode.

## 4. Collectors (`backend/collectors/`)

### 4.1 `http.py` - the polite client

- `PoliteClient(min_gap_seconds=2.5, timeout=25.0, retries=3)`.
- One request at a time across every thread (one global `threading.Lock` around `get`). Because the lock is global, a sleep inside one request blocks every other collector.
- Minimum gap: tracked per host (`httpx.URL(url).host`); before each attempt it sleeps until `min_gap` has passed since the last attempt to that host.
- Up to 3 attempts. Status 200 returns the bytes. Status 403 or 404 stops immediately (no retry, no sleep) and raises `FetchError`. Other statuses and `httpx.HTTPError` sleep `2**(attempt+1)` seconds (2, 4, 8) before the next attempt (the sleep also happens after the final attempt, before raising).
- Headers: a fixed desktop Chrome `User-Agent`, `Accept` (default `application/json`), optional `Referer`. Redirects are followed. No cookies are set or managed.
- `shared_client()` returns one process-wide instance, so the gap holds even when two scheduled jobs overlap.
- `save_snapshot(conn, source, url, body)`: hashes the body; writes the raw file only when the hash differs from the last snapshot of that URL; always inserts a `snapshot` row.

**The "never work around exchange blocking" rule.** NSE `quote-equity` needs browser cookies and returns 403; the project deliberately does not get around that (`CLAUDE.md`). In code this shows as: no cookie handling or session warm-up for NSE, no header spoofing beyond a normal User-Agent and a Referer, a hard 2.5 s floor, 403/404 treated as final, and `fetch_sebi_rhp.py` stopping the whole run on a 403 or other 4xx (except 404) with "blocked or refused: stopping rather than working around it". If a source blocks, the collector records the failure and waits for the next scheduled run.

### 4.2 `nse.py` - NSE calendar, details, subscription, anchors

Base `https://www.nseindia.com`. Referer for list calls: `/market-data/all-upcoming-issues-ipo`; for per-issue calls: `/market-data/issue-information?symbol=<SYM>&series=EQ`. `_fetch_json` fetches, then `json.loads` (a block page is an error, not evidence), then saves the snapshot.

| Collector (`collector_run.name`) | Endpoint | What it does |
|---|---|---|
| `calendar` | `/api/ipo-current-issue`, then `/api/all-upcoming-issues?category=ipo` | Parses with `parse_current` / `parse_upcoming` and upserts each row. Any fetch or JSON failure fails the whole run (recorded `ok=0`). |
| `past` | `/api/public-past-issues` | Parses mainboard rows and upserts only those with `close_date` within the last 120 days. |
| `details` | `/api/ipo-detail?symbol=<SYM>&series=EQ` | Per symbol; sets lot size, registrar, lead managers, UPI cutoff, issue size text, RHP and anchor URLs, `detail_fetched_at`. A `FetchError` for a symbol adds it to `failed` and continues; the run raises only if every symbol failed. A non-JSON body raises out of the loop (not caught per symbol). |
| `subscription` | `/api/ipo-active-category?symbol=<SYM>` | Per symbol; stores a new observation if its `observed_at` is new. `FetchError` or `ValueError` marks the symbol failed; the run raises only when all failed. |
| `anchors` | the issue's `anchor_url` | Downloads once per issue (skips if `anchor_file` row exists), max 25 MB (`MAX_ANCHOR_BYTES`), saved to `data/ipos/<sym>/anchor_raw/`. Uses `accept="*/*"`. |

`refresh_all` (called by `tick` through `main.refresh_now`):
1. Run `calendar`.
2. Run `past` only if there is no successful `past` run or the last one is older than 24 h.
3. Select issues for `details`: mainboard rows where `close_date >= today-14 days` and `open_date <= today+14 days` (`relevant`), and `stale`. `stale` = never fetched, or (issue not yet closed and `detail_fetched_at` older than 6 h, the `detail_max_age_hours` default). Closed issues are fetched only once.
4. Run `details` for those symbols.

`upsert_ipo` commits right after each row ("never hold the write lock across the next network call").

### 4.3 `nse_parse.py` - pure parsing

Board filters (checked by the author on real responses on 8 Dec 2026, per the file comment):
- current issues: `series == "EQ"` is mainboard (SME is `"SME"`)
- upcoming: `series == "Equity"` is mainboard (SME and Debt are not)
- past: `securityType == "Equity"` is mainboard (SME, DEBT, InvIT, REIT are not)

Rules:
- `parse_date`: `DD-Mon-YYYY` (first 11 characters) to ISO; `-`, empty or bad text gives `None`.
- `parse_price`: takes every positive number in the text; floor = min, cap = max (`'Rs 450 to Rs.473'` gives 450 and 473; a single price gives both the same).
- Current/upcoming fields: `companyName`, `symbol`, `issueStartDate`, `issueEndDate`, `issuePrice`, `issueType`, `issueSize`, `status`. Past: `company`, `ipoStartDate`, `ipoEndDate`, `priceRange`, `issueType`, `listingDate`, status forced to `"Closed"`.
- `parse_detail` reads `issueInfo.dataList` title/value pairs: lot size from `Bid Lot`, else `Minimum Order Quantity` (first number); `Name of the Registrar`; `Book Running Lead Managers`; UPI cutoff from `Cut-off time for UPI Mandate Confirmation` matching `DD-Mon-YYYY (upto <time>)`; `Issue Size`; `Red Herring Prospectus` and `Anchor Allocation Report` only if the value starts with `http`.
- Subscription rows (`parse_subscription`), by NSE `srNo`: `1` qib, `2` nii (all non-institutional), `2.1` bnii (big NII, over Rs 10 lakh), `2.2` snii (small NII, Rs 2-10 lakh), `3` retail, `3(a)` retail_cutoff, `3(b)` retail_price_bids, no srNo with category "Total" gives `total`. Other whole-number srNo values are looked up by category name: contains "employee" gives `employee`; "share holder"/"shareholder" gives `shareholder`; "policy holder" gives `policyholder`. Header rows and splits such as `1(a)` are skipped. Blank counts become `None`, never 0 (`1.3044572E7` style numbers are handled). The response is rejected (`None`) if there are no rows or `updateTime` cannot be parsed.
- `parse_update_time`: finds `DD-Mon-YYYY HH:MM[:SS]` in text such as `Updated as on 08-Dec-2026 16:09:00`, treats it as IST, returns UTC ISO.

### 4.4 `history.py` - past issues, Nifty, listing prices

Sources: NSE `public-past-issues` (same URL as `nse.PAST`), NSE `ipo-active-category` per past issue, Yahoo chart `^NSEI` (`range=3y&interval=1d`), Yahoo chart `<SYM>.NS` per issue. `HISTORY_FROM = "2023-12-01"`.

- `load_past`: upserts every mainboard row into `hist_ipo` (issue price from the first number in `issuePrice`).
- `load_subscriptions(limit=400, since=HISTORY_FROM)`: issues with `since <= close_date < today` not in `hist_sub` or `hist_sub_miss`, newest first. Stores all parsed rows. Failure or empty result goes to `hist_sub_miss` and is not retried.
- `load_nifty`: stores each (UTC date, close) as `NIFTY50`; days with null close skipped.
- `load_listings`: per issue with `listing_date >= since` and `< today`, fetches Yahoo candles from listing date minus 1 day for 135 days. `parse_listing` rejects a series whose first candle is not on the listing date. Stores `list_open` (first-day open) and closes on trading days 1, 5, 21, 63.
- Note: NSE's own index-history endpoint is not used because it answers 503 to a plain client (per the file docstring).

### 4.5 `listed_price.py` - candles after listing

- Endpoint: `https://query1.finance.yahoo.com/v8/finance/chart/<SYM>.NS?period1=<listing-1day>&period2=<now+1day>&interval=1d`.
- Accepted only if the first candle is on the listing day (so a renamed or reused symbol is never shown). Candles with null close are skipped.
- On success: delete the symbol's old rows, insert new, record `price_fetch` ok. On failure: nothing stored in `price_daily`, `price_fetch` records the message (cut to 200 chars).
- Stale after `STALE_MINUTES = 180`. It is refreshed lazily: `GET /api/ipos/{symbol}/price` calls `refresh` inline (inside the request) when stale and the issue is listed. No scheduler job calls it.

### 4.6 `peer_prices.py` - peer prices for the peer table

- Search: `https://query1.finance.yahoo.com/v1/finance/search?q=<words>&quotesCount=6&newsCount=0`. Price and trend: `https://query1.finance.yahoo.com/v8/finance/chart/<SYM>?range=3mo&interval=1d`.
- Name matching: `name_norm` lowercases, replaces `&` with `and`, strips punctuation. `_tokens` drops noise words (limited, ltd, private, pvt, india, indian, company, co, corporation, corp, the, and, of, industries, services) and one-letter words. `pick_symbol` accepts only symbols ending `.NS` with no `-`, where every distinctive word of the shorter name matches (equal, or one starts with the other when at least 3 characters) a word of the other name.
- The search query removes Limited/Ltd/Private/Pvt from the name first. An empty search answer counts as a failure and is retried next time (not stored as `none`). A search with no acceptable match is stored as `status='none'` and never searched again.
- Price (`parse_price`): `price` = `meta.regularMarketPrice`; `prev_close` = the second-last non-null close; `market_time` from `regularMarketTime`.
- Trend: `ret_1m` = last close over close 22 candles back minus 1, in percent (needs at least 22 closes); `ret_3m` = last over first close (needs at least 55); `vol_ratio` = average volume of last 10 days over average of the 50 days before them (needs at least 40 volume values); all rounded (percent 1 decimal, ratio 2).
- `refresh(names, max_age_minutes=30, limit=60)`: de-duplicates names, processes at most 60, skips a peer whose price is under 30 min old. Returns `(priced, failed)`; one failing peer never stops the rest.
- `load_prices` joins ticker, price and trend by normalised name for the Financials route.
- Safety rule from the file docstring: the page hides a price far from the printed one (that check lives in `engines/financials.py`, not read here).

### 4.7 `news.py` - headlines

- Feed: `https://news.google.com/rss/search?q="<company>"&hl=en-IN&gl=IN&ceid=IN:en`, fetched through the polite client with `Accept: application/rss+xml, text/xml`. Its terms of use have not been checked (file docstring), so only headline, source, date and link are kept.
- A headline is kept only if the company's first distinctive word (by position in the company name) appears in it (`about_company`).
- No sentiment score. Flags: first matching term in an ordered list; severity `concern` for: SEBI order/bar/ban/penalty, arrest, money laundering, insolvency, default; `watch` for: fraud, probe, raid, scam, show-cause, resign/resignation/quits, penalty, tax notice.
- `is_stale`: no `news_fetch` row, or older than 6 hours (`STALE_HOURS`). Refreshed lazily inside `GET /api/ipos/{symbol}/news`; no scheduler job.
- `summary` returns only items from the last 365 days (`WINDOW_DAYS`), newest first. A failed feed with no stored items gives `available:false` with the error text.

### 4.8 Failure behaviour summary

| Collector | On failure |
|---|---|
| calendar | `collector_run.ok=0` with message; old `ipo` rows stay; the next `tick` retries when the gap passes (age is measured from the last attempt, success or not) |
| details / subscription | per-symbol failures listed in the message; run fails only if all failed |
| anchors | symbol listed as failed; retried at next due subscription tick (no `anchor_file` row exists yet) |
| history loaders | failed issues are written to `*_miss` tables and skipped forever (no automatic retry) |
| listed_price, news | message stored in `price_fetch` / `news_fetch`; endpoint swallows the exception and shows "not available" with the reason |
| peer_prices | counted as failed; retried at next 30-minute tick (a stored `none` is never retried) |

## 5. Scheduler and startup (`main.py` lifespan)

`BackgroundScheduler(timezone="Asia/Kolkata")`, created at startup unless `IPO_NO_SCHEDULER=1`. Before starting it calls `pipeline.mark_stale_runs`, which marks any `analysis_run` left `running` as `failed` ("interrupted by a restart"). All jobs use `max_instances=1, coalesce=True`.

| Job | Interval | First run | What it does |
|---|---|---|---|
| `analysis_tick` | 10 min | 45 s after start | Only registered when `IPO_NO_ANALYSIS` is not `1`. Takes `_analysis_lock` (skips if busy). (1) If OCR is installed (`anchors.ocr_available()`) and there is a pending anchor letter (`anchor_job.pending`): reads the first one, logged as `anchors_read`. (2) Then the issues from `analysis_candidates` (mainboard rows with `rhp_url` and `close_date >= today-14 days` or NULL close date, ordered by open date, filtered by `pipeline.needs_analysis`), **one after another, at most `queue.MAX_PER_TICK` = 5 per tick** (changed 18 Dec 2026 from one per tick, so a queue of waiting issues drains in minutes, not one per 10 minutes); each runs `pipeline.analyze` (logged as `analysis`). Heavy work happens in a separate worker process, never two at once. The job has id `analysis` so `/api/queue` can read its next run time (`app.state.sched`). |
| `tick` | 5 min | immediately | Decides if `refresh_now()` is due. "Busy" = some mainboard issue has status `open`, or is `upcoming` and opens within 7 days: gap 3600 s (`BUSY_GAP_S`); otherwise 6 h (`QUIET_GAP_S`). Age is time since the last finished `calendar` run (ok or not). Due when never run or age >= gap. `refresh_now` skips if another refresh holds `_refresh_lock`. |
| `gmp_tick` | 1 h (also run by every manual refresh) | 120 s after start | One request for ipomaster.net's GMP page via `collectors/gmp_ipomaster.py`; stores unofficial readings in `gmp_obs` (source `IPO Master`). Logged as `gmp_ipomaster`. See docs/04 section 9. |
| `peer_price_tick` | 30 min | 90 s after start | Collects peer names from `offer_data.peer_table.peers` of every not-yet-listed mainboard issue whose latest run is `done`, then `peer_prices.refresh` through the shared client. Logged as `peer_prices` (message "N priced, M failed"). |
| `subscription_tick` | 1 min | immediately | Described below. |

`subscription_tick` details:
1. For each mainboard issue with both dates, skip if `services.bidding_state` is `no`.
2. `last_try` = later of the newest `subscription_obs.fetched_at` and the in-process `_last_try[symbol]` (so a feed that keeps returning identical figures is not hammered).
3. `have_final` = an observation exists with `observed_at >=` 17:00 IST on the closing day.
4. If `services.subscription_poll_due(...)` (section 6), the symbol is due.
5. For due symbols: set `_last_try`, `nse.collect_subscription`, `nse.collect_anchors`, then `log_signal` and `log_verdict` for each.
6. Always (due or not): `alert_rules.send_due(conn, now)`.

Manual triggers: `POST /api/refresh` (full pass), `POST /api/ipos/{symbol}/analyze` (one analysis tick), both localhost only. With the scheduler off, nothing runs until one of these is called.

## 6. Derived fields

### 6.1 `services.py`

- **Constants**: `IST = Asia/Kolkata`; `RETAIL_LIMIT = 200_000`; `BID_START = 10:00`, `BID_END = 17:00`; `FINAL_FROM = 17:05`, `FINAL_UNTIL = 19:00`; `LAST_DAY_GAP_S = 300`, `NORMAL_GAP_S = 900`.
- **`status_of(row, today)`** (IST dates):
  1. `open_date > today` gives `upcoming`.
  2. `open_date <= today <= close_date`: `closed` if today is the closing day, today is the real current day and the time is 17:00 or later; else `open`.
  3. `listing_date <= today` gives `listed`.
  4. `close_date < today`: `closed` if at most 14 days ago, otherwise `listed`.
  5. Anything else (missing dates) gives `upcoming`.
- **`add_business_days(d, n)`**: skips Saturday/Sunday only; exchange holidays are not known, so results are estimates.
- **`timetable(row)`** (needs `close_date`, T = close date): `allotment` = T+1, `refund` = T+2, `listing` = T+3 business days. If NSE gave a `listing_date` it replaces the estimate and `listing_is_estimate` is false. Includes a note that allotment/refund are estimates.
- **`view(row, today)`** adds to the `ipo` row: `status`, `days_to_open`, `days_to_close` (date differences, may be negative), and when lot size and price cap exist: `min_application_amount = round(lot * price_cap)`, `retail_max_lots = int(200000 // (lot * price_cap))`, `retail_max_amount = round(retail_max_lots * lot * price_cap)` (None if 0 lots); otherwise those three are None. Also `price_band_announced` (price_cap truthy), `timetable`, `bidding`.
- **`bidding_state(row, now)`**: `no` if dates missing or today not within open..close; `final` on the closing day from 17:00; else `live` between 10:00 and 17:00; else `paused`.
- **`subscription_poll_due(row, last_try_iso, now, have_final)`**: `live`: due if never tried or last try at least 900 s ago (300 s when today is the closing day). `final`: not due if closing figures already stored or time outside 17:05-19:00 IST; otherwise due if never tried or at least 300 s since the last try. `paused` / `no`: not due.
- **`times_subscribed(offered, bid)`** = `bid / offered`; `None` if `offered` is 0/None or `bid` is None.
- **`latest_subscription(conn, symbol)`**: newest `subscription_obs` by `observed_at`, plus its rows keyed by `key` (in insertion order).

### 6.2 `main.py`

- **Odds `provisional`**: issue status is `open` and `bidding_state != 'final'`. When provisional, a category of kind `full` ("not oversubscribed so far") gets an explanatory note. The odds themselves come from `engines/odds`.
- **`_latest_run`**: `ORDER BY (status IN ('done','empty')) DESC, id DESC LIMIT 1`.
- **`_with_recent(market)`**: over the last 10 listings (by `hist_ipo.listing_date` desc, with `issue_price>0` and `list_open` not null): if at least 5 rows, adds `recent_n` and `recent_listing_pct` = mean of `(list_open / issue_price - 1) * 100`.
- **Technicals market block**: `series` = last 90 Nifty closes; `last` = latest close; `from_high_pct` = `round((last / max(last 250 closes) - 1) * 100, 1)`. Per demand row: `x` from `signal.demand`, `better_than` = `hist.rank` (only if a base rate exists), plus `median`, `p10`, `p90`, `n` from `hist.base_rates`.
- **`_signal_for`**: builds the signal from the same checklist items the page shows (`get_analysis`), the latest subscription rows, state (`status`, `last_day` = today on/after the close date, `partial` = lender or empty), market trend, rank of retail and QIB demand against history, and `_peer_context` (context line only; "it never changes the signal"). Returns `(None, reason)` if no analysis is available.
- **`_peer_context`**: from `get_financials(...).valuation`; text of the form "at the top of the band the P/E is Nx, <position> (low to high)" plus ", X% above/below their <mid kind>" when `premium_pct` exists; otherwise a `gap` reason.
- **`log_signal`**: writes a `signal_log` row only if the tuple (code, quality, retail_x rounded to 1 decimal, qib_x rounded to 1 decimal) differs from the last row. `closed` = 1 if bidding is `final` or status is `closed`/`listed`. Never raises.
- **`log_verdict`**: skipped in public mode; writes `verdict_log` only when (headline, long-term view, listing view) changes; `fired_json` is a list of `"<section>: <name> = <status>"` for each driver. Never raises.
- **`/api/review`**: for each recent listed issue (join `hist_ipo` and `hist_listing`, issue_price>0, newest listing first): returns percentages `(price / issue_price - 1) * 100` rounded to 1 decimal for listing (`list_open`), day 1, week 1 (`d5_close`), month 1 (`d21_close`). "strong" demand = final retail times above `strong_retail_x` and QIB times above `strong_qib_x` (settings). `said` = the label of the last `signal_log` row with `closed=1`, else "Strong demand by your rule" / "Demand not strong by your rule" rebuilt from closing demand. `went_with` = (listing return > 0) equals (strong, or for a logged signal: code in `long_term`, `listing_only`); None when no listing price. Totals `went_with` / `scored`.
- **`/report` safe parts**: each of analysis, financials, risks, technicals, news is computed in a try/except; a broken part becomes `None` (logged), and `HTTPException` is re-raised. Price is added only when listed.
- **`/price`**: lock-in dates are computed from the estimated allotment date (`tech_engine.lockins`); price data only when status is `listed` and a listing date exists; at most the last 250 candles are returned.

## 7. Alerts (`backend/alerts/`)

`rules.py`:
- Candidates: mainboard issues whose `open_date` or `close_date` is today (IST).
- `opens_today`: when `open_date` is today and the IST time is 09:00 or later (`OPENS_FROM`; no upper time limit that day). Text: company name and price text ("price band awaited" if empty) plus a pointer to the dashboard.
- `last_day`: when `close_date` is today and the time is from 10:00 (`LAST_DAY_FROM`) up to but not including 17:00 (`BID_END`). Text includes the latest times-subscribed for retail, small NII, big NII (`x.xx` format, or "no figure yet"). It says "Estimates only, not advice."
- `due_alerts` removes anything already in `alert_sent`. `send_due` sends each due alert and records it in `alert_sent` only when `telegram.send` returned True. If Telegram is not configured nothing is recorded, so alerts fire once it is switched on (but only if the window for that day is still open).
- Called every minute at the end of `subscription_tick`.

`telegram.py`: reads `IPO_TELEGRAM_TOKEN` and `IPO_TELEGRAM_CHAT_ID` from the environment at call time. `send` posts JSON `{chat_id, text}` to `https://api.telegram.org/bot<token>/sendMessage` with a 15 s timeout; returns True only on HTTP 200; returns False (never raises) when not configured or on `httpx.HTTPError`. No Markdown parse mode is set.

## 8. Scripts and environment variables

### 8.1 `scripts/start.ps1`

`powershell -File scripts\start.ps1 [-BackendPort 8000] [-FrontendPort 5173] [-NoScheduler] [-NoFrontendDev]`
1. Calls `stop.ps1 -Quiet` first (so running it again is a restart).
2. First run only: creates `backend\.venv` and pip-installs `pypdf pdfplumber httpx pytest fastapi "uvicorn[standard]" apscheduler tzdata`; runs `npm install` in `frontend` if `node_modules` is missing (unless `-NoFrontendDev`). OCR packages are not installed here (README lists them as optional).
3. `-NoScheduler` sets `IPO_NO_SCHEDULER=1` for the API process; otherwise that variable is removed from the script's environment.
4. Starts `python -m uvicorn app.main:app --host 127.0.0.1 --port <BackendPort> --reload --reload-dir .` hidden, with working directory `backend\` (reload watches `backend\` only). Logs: `data\logs\backend.log`, `backend.err.log`.
5. Unless `-NoFrontendDev`: sets `VITE_API_PORT=<BackendPort>` and starts `npm run dev -- --host 127.0.0.1 --port <FrontendPort> --strictPort`. Logs: `data\logs\frontend.log`, `frontend.err.log`. (Vite forwards `/api` to the API per the script comment; `vite.config.js` was not in scope.)
6. Writes process ids to `scripts\.pids.json`, waits up to 40 s for `/api/health` (and the dashboard), prints status; exits 1 if either does not answer.

### 8.2 `scripts/stop.ps1`

`powershell -File scripts\stop.ps1 [-BackendPort 8000] [-FrontendPort 5173] [-Quiet]`. Kills the process trees recorded in `.pids.json` (`taskkill /T /F`), deletes that file, then kills whatever still listens on the two ports. Safe when nothing runs.

### 8.3 `backend/scripts/`

- `reanalyse.py`: for every `ipo` symbol (all boards) runs `pipeline.analyze(conn, None, symbol)` when `pipeline.needs_analysis` says so (analysis older than `CODE_VERSION`), printing `skip`, `done run <id>`, or `FAILED`. Slow (about a minute per prospectus) and memory-heavy per its docstring. Passes `None` as the client, so it cannot download; it relies on documents already stored (how `analyze` handles `None` was not read).
- `fetch_sebi_rhp.py`: modes `select` (print candidates), `fetch` (all) or `fetch SYMBOL ...`. Note `main` takes `argv[1:]` as the symbol filter, so with the literal `select`/`fetch` first argument the rest are symbols. Candidate rule: `hist_ipo` rows with a stored `d63_close`, listed 2024-01-01 to 2026-02-28, every 4th in listing-date order, not already in `ipo`. For each: searches SEBI "Red Herring Documents filed with ROC" (POST to `getnewslistinfo.jsp` with a window of open date minus 75 days to plus 3 days), accepts a title containing RHP/red herring that is not addendum/corrigendum/abridged/draft and whose normalised name equals the company's, opens the filing page, finds the PDF link, downloads it (must start with `%PDF`), saves under the issue folder `rhp/rhp_<sha10>.pdf`, and inserts an `ipo` row with `board='backtest'` and a `document` row. Uses `PoliteClient` (2.5 s) and takes the client's lock/gap directly for the POST. Stops on a 403 or other 4xx except 404.

### 8.4 Environment variables found in code

| Variable | Read in | Effect |
|---|---|---|
| `IPO_NO_SCHEDULER=1` | `main.lifespan`; set by `start.ps1 -NoScheduler` | No scheduler at all (no collectors, no alerts, no stale-run cleanup). CLAUDE.md uses it for the port-8011 dev preview. |
| `IPO_NO_ANALYSIS=1` | `main.lifespan` | Scheduler runs but `analysis_tick` is not registered (heavy PDF work, for small hosts). |
| `IPO_PUBLIC_MODE=1` | `main.py` | Verdict and its back-tests switched off (section 3.2). |
| `IPO_TELEGRAM_TOKEN`, `IPO_TELEGRAM_CHAT_ID` | `alerts/telegram.py` | Both needed to send alerts. |
| `VITE_API_PORT` | `start.ps1` (consumed by the frontend dev server) | Backend port for the Vite proxy. |
| `IPO_AI_PROVIDER`, `IPO_AI_MODEL`, `IPO_OLLAMA_HOST` | found by search elsewhere in the repo, outside this doc's scope | not verified here |

## 9. Oddities noticed

1. **History loaders are not scheduled.** `history.load_past/load_subscriptions/load_nifty/load_listings` are not called by `main.py`, the scheduler, or any script (only by tests, per a search of the repo). So `hist_*` and `index_daily` are filled by hand or by some process not in this repo; nothing keeps them fresh automatically. (The tech/review/back-test routes depend on them.)
2. `/api/health` does not list `peer_prices` in `collectors`, and `peer_price_tick` jobs do appear in `collector_run`.
3. `/api/ipos/{symbol}/verdict-log` returns an empty list for unknown symbols instead of 404.
4. `/api/history/verdict-backtest-longterm` loops over all rows of `ipo`, including `board='backtest'` rows (this is intended per the `fetch_sebi_rhp.py` docstring).
5. `README.md` says two alerts exist and lists only the two Telegram variables; `IPO_NO_ANALYSIS` and `IPO_PUBLIC_MODE` are not documented there. README's "Where things are" also says the polite client has retries but not the 403/404 rule.
6. In `PoliteClient._get`, after the last failed attempt it still sleeps 8 s before raising (inside the global lock).
7. `collect_details` catches only `FetchError`; a non-JSON reply raises out of the loop and fails the whole details run.
8. `fetch_sebi_rhp.py` `main(argv)`: the symbol filter uses `argv[1:]`, but the "select" check uses `argv[0]`; running with no argument also goes down the fetch path.
9. `services.status_of` refers to `BID_END`, defined further down the module; fine at run time.

## 10. How to extend (checklist)

New NSE/Yahoo-style collector:
1. Put the pure parsing in a `*_parse` function (no network) and add a test with a saved response.
2. Fetch only through `shared_client()`; never add cookie or header tricks to get past a 403.
3. Wrap the work in `nse.run_logged(conn, "<name>", fn)` returning `(rows, message)`; add `"<name>"` to the tuple in `main.collector_status` if it should show in `/api/health`.
4. Add tables to `SCHEMA` in `db.py` (`CREATE TABLE IF NOT EXISTS`); for a new column on an existing table add it to `_add_columns`.
5. Hook it into the scheduler (`lifespan`) with `max_instances=1, coalesce=True`, using a lock like `_peer_lock` so a manual call cannot overlap.
6. Decide the failure behaviour: record the reason in a `*_fetch`/`*_miss` table, never show a guess.

New API route: add it in `main.py` using `db.connect()` / `try/finally conn.close()`, upper-case the symbol, raise 404 for unknown symbols, and for write routes copy the localhost check. Put calculations in `services.py` or `engines/`, not inline.

New derived field: add to `services.view` if it depends only on the `ipo` row and the date; otherwise to `engines/`.

New alert: add a candidate to `alerts/rules.alert_candidates` with a new `kind`; `alert_sent` already enforces once per (symbol, kind).

Parsing or label rule change to prospectus readers: bump `CODE_VERSION` in `analysis/pipeline.py` (anchor letters: `ANCHOR_VERSION` in `analysis/anchor_job.py`).

New environment variable: read it where used, document it here and in README, and, if it must reach the API process from `start.ps1`, set it in the script before `Start-Process`.

After any change: run `cd backend; .venv/Scripts/python.exe -m pytest -q` (all must pass); the running API reloads on save, but a new table, scheduler change, env var, or `vite.config.js` change needs `scripts\start.ps1` again.
