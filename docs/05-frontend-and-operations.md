# 05. Frontend and operations

Written 11 Dec 2026 from the source as it stands (frontend/src, vite.config.js, package.json, netlify.toml, render.yaml, .claude/launch.json, scripts/start.ps1 and stop.ps1, backend/app/main.py, backend/tests). Every statement below was read from those files. Where the doc and the code disagree, the code wins; fix the doc in the same edit.

Contents: 1 Frontend architecture, 2 Pages, tabs and components (how every shown number is formatted or derived), 3 Build and deploy, 4 Running, testing, logs, 5 Test suite map, 6 Process rules, 7 Oddities noticed, 8 Definition of done for a new feature.

---

## 1. Frontend architecture

### 1.1 Stack and file layout

- React 18 (`react`, `react-dom`) built with Vite 5 and `@vitejs/plugin-react`. Nothing else is installed: no router library, no state library, no chart library, no CSS framework, no TypeScript, and no frontend tests. `package.json` scripts: `dev` (vite), `build` (vite build), `preview` (vite preview).
- Plain JSX files. All charts are hand-written inline SVG. All icons are inline SVG paths in `components/ui.jsx`.
- `frontend/index.html` loads Google Fonts (Geist, Instrument Serif), sets the page title "IPO-AI", and runs a tiny script before first paint that reads `localStorage['ipoai.theme']` and sets `data-theme` on `<html>` so there is no light/dark flash.
- `src/main.jsx`: calls `initTheme()`, imports `styles.css` and `accounts.css`, renders `<App/>` inside `React.StrictMode`.
- `src/styles.css` (design tokens as CSS variables, light and `[data-theme='dark']`, layout, components, media queries) and `src/accounts.css` (more component styles; see Oddities).

```
frontend/src
  main.jsx  App.jsx  glossary.js  styles.css  accounts.css
  lib/        router.js  api.js  store.js  mine.js  util.js
  pages/      Home  Detail  Watchlist  Plan  Applications  History  Settings
  components/ Shell  ui  IpoCard  Report  Financials  Peers  Risks
```

### 1.2 Hash router (`lib/router.js`)

There is no server-side routing. The route is `location.hash`. `parse()` splits the hash (after `#/`) on `/` and returns an object; `useRoute()` keeps it in state and updates on the `hashchange` event. `App.jsx` picks the page from `route.page`.

| Hash | route object | Page |
|---|---|---|
| `#/` or empty or anything unknown | `{page:'home', tab:null}` | Home (Discover) |
| `#/browse/<tab>` (`open`, `upcoming`, `closed`, `listed`; default `open`) | `{page:'home', tab}` | Home, scrolled to the list with that tab selected |
| `#/ipo/<SYMBOL>` | `{page:'ipo', symbol, tab:'overview'}` | IPO detail |
| `#/ipo/<SYMBOL>/<tab>` | `{page:'ipo', symbol, tab}` | IPO detail on that tab |
| `#/watchlist` | `{page:'watchlist'}` | Watchlist |
| `#/plan` | `{page:'plan'}` | Plan my money |
| `#/applications` | `{page:'applications'}` | My applications |
| `#/history` | `{page:'history'}` | Past IPOs (back-tests) |
| `#/settings` | `{page:'settings'}` | Signal settings |

Details:
- The symbol is URL-decoded and upper-cased, so `#/ipo/milegears` works.
- Detail tab ids: `overview, financials, peers, risks, technicals, news, chances, health, anchors, documents`. An unknown tab id falls back to `overview` (Detail.jsx: `TABS.some(...) ? tab : 'overview'`). A bare `#/ipo/X` is the overview.
- `go(path)` sets `location.hash = '#' + path`. `hrefIpo(symbol, tab)` builds `#/ipo/SYMBOL[/tab]` and leaves out `/overview`.
- `App.jsx` scrolls to the top when the page or symbol changes, but not when only the tab changes (key = `route.page + route.symbol`). `Detail` is rendered with `key={route.symbol}` so its local state resets when you open a different IPO.
- Settings is in the More menu (since 18 Dec 2026), and also linked from the footer ("Signal settings"), from the History page and from the Settings text itself.

### 1.3 Data layer (`lib/api.js`): a small stale-while-revalidate cache

One module-level cache keyed by URL: `cache: Map(url -> {data, t})`, plus `inflight` (so two components asking for the same URL share one request) and `listeners`.

- `fetchJson(url, {force=false, maxAge=30000})`: returns cached data if younger than `maxAge` ms and not forced; otherwise fetches, stores, notifies listeners. A non-2xx response rejects with `Server said <status>`.
- `useApi(url, {interval=0, enabled=true})` returns `{data, loading, error, retry}`.
  - Subscribes to cache updates for the URL so every component on that URL re-renders when data changes.
  - Loads on mount; with `interval` it polls (`setInterval`) and uses `maxAge = interval/2`, so a poll within half an interval reuses the cache.
  - Old data stays on screen while a refresh runs ("stale-while-revalidate"). `error` is only reported when there is no cached data at all, so a failed background refresh never blanks a page.
  - `loading` is true only when there is no cached data and no error. Components show a `Skeleton` while `!data`.
  - `enabled:false` (or an empty url) does nothing; used by the search palette (loads the list only when open) and IpoCard (subscription only when open or closed).
  - `retry()` forces a refetch.
- `prefetch(url)` warms the cache (IpoCard and table rows call it on mouse enter / focus for `/api/ipos/<SYMBOL>` and the subscription). `peek(url)` reads the cache without fetching (exported, not used by the pages read here).
- `postJson(url, body)`: JSON POST; on error throws an Error whose message is the API's `detail` text when present (used by the planner).
- Settings and the manual refresh button call `fetch` directly (PUT `/api/settings`, POST `/api/refresh`).

Polling intervals used on screen (ms): subscription 60 000 while open or on the closing-day "final" window (`ipo.bidding === 'final'`), otherwise none; odds 60 000; signal 120 000; report 120 000 (report card) and 300 000 (risk summary, signal's verdict check); technicals 120 000 while open/final else none; the IPO list 60 000; `/api/health` 60 000. Everything else loads once (cached 30 s).

### 1.4 Client state (`lib/store.js`, `lib/mine.js`)

Both use the same idea: a tiny external store read with React's `useSyncExternalStore`. No library.

`store.js` (`memory()` = in-memory box; `persisted(key, initial)` = box that also writes JSON to localStorage and swallows errors in private mode):
- `ipoai.watch` (array of symbols): `useWatchlist()`, `toggleWatch(symbol)` returns `'added'` or `'removed'`.
- `ipoai.theme` (`'system' | 'light' | 'dark'`): `initTheme()` applies it; `cycleTheme()` flips between light and dark from the current `data-theme` and stores the result. `applyTheme` sets `document.documentElement.dataset.theme`; `'system'` follows `prefers-color-scheme`.
- Toast (memory only, one message, cleared after 2600 ms): `toast(message)`, `useToast()`, rendered by `<Toaster/>` (`aria-live="polite"`).
- Search palette open flag (memory only): `setPalette(bool)`, `usePalette()`.

`mine.js` (your own money data, stored only in this browser; the code comment says it is never sent anywhere except the budget and account names you press "Make my plan" with):
- `ipoai.profile`: `{budget:50000, style:'safer', accounts:[{name:'Me', funds:50000, shareholder_of:'', employee_of:''}]}`. `useProfile()`, `setProfile()`.
- `ipoai.apps` (array): `useApps()`, `addApp(a)` (adds `id = Date.now()+random`, `status:'applied'`), `updateApp(id, patch)`, `removeApp(id)`.

Other localStorage key: `ipoai.view` (`'cards' | 'table'`, the Home list layout), read and written directly in `Home.jsx`.

All localStorage keys: `ipoai.watch`, `ipoai.theme`, `ipoai.profile`, `ipoai.apps`, `ipoai.view`. There is no login and no server-side user data.

Local component state (not persisted): Detail `accounts` (1 to 6, number of demat accounts for the odds tab), Health check colour filter, Anchors "show all", Risks category and "show N", Home tab/search/sort/shown count.

### 1.5 How the app talks to the API

All calls use relative URLs starting `/api/...`, so the same bundle works anywhere a server answers `/api`:

- **Development:** `npm run dev` serves the app on :5173. `vite.config.js` sets `server.proxy['/api']` to `http://127.0.0.1:${VITE_API_PORT || 8000}`. `scripts/start.ps1` sets `VITE_API_PORT` from `-BackendPort`.
- **Served by FastAPI:** `backend/app/main.py` ends with `app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True))` when `frontend/dist` exists. One origin serves both UI and API, so relative URLs just work. API routes are registered before the mount, so `/api/*` wins.
- **Netlify + Render:** Netlify serves `dist`; `netlify.toml` rewrites `/api/*` to the Render URL (status 200 rewrite, `force = true`). See section 3.

API routes the frontend calls (all in `backend/app/main.py`): `GET /api/health`, `GET /api/ipos?tab=all`, `GET /api/ipos/{symbol}`, `.../subscription`, `.../odds?accounts=N`, `.../anchor`, `.../analysis`, `.../evidence`, `.../financials`, `.../technicals`, `.../price`, `.../news`, `.../report`, `.../risks`, `.../signal`, `GET /api/history/summary`, `/api/history/backtest`, `/api/history/verdict-backtest`, `/api/history/verdict-backtest-longterm`, `GET /api/review`, `GET/PUT /api/settings`, `POST /api/plan`, `POST /api/refresh`. Exists in the backend but is not called by the UI: `.../verdict-log`, `POST .../analyze`.

Two routes are local-only on the server: `POST /api/refresh` and `POST /api/ipos/{symbol}/analyze` return 403 unless the client is 127.0.0.1 / ::1. That is why the top-bar status button only acts as a button when the page itself is opened on `localhost`, `127.0.0.1` or `[::1]`.

### 1.6 Page shell and global behaviour (`App.jsx`, `components/Shell.jsx`)

Order rendered: skip-link ("Skip to content" focuses `<main id="main" tabIndex=-1>`), `TopBar`, `<main>` with the page, `Footer`, `BottomNav` (mobile), `CommandPalette`, `Toaster`.

- **TopBar** (reworked 18 Dec 2026 to be quieter): brand link; four text links Discover / Watchlist (with a count badge = watchlist length) / Plan my money / My applications, marked by a 2 px underline instead of a pill; a **More** menu (`MoreMenu`) holding Past IPOs, Pipeline and Signal settings (it is underlined when one of those pages is open; closes on outside click, Escape or a page change); on the right one `StatusChip`, a `RefreshButton`, an icon-only Search button (Ctrl K is in its tooltip) and the theme toggle. Gets a `scrolled` class after 8 px of scroll. Below 900 px the text links and the chip are hidden (the bottom bar takes over) and only the three icon buttons remain.
- **Pipeline pages** (added 18 Dec 2026; `pages/Pipeline.jsx`, `pages/PipelineDetail.jsx`, `components/PipelineBits.jsx`, `pipeline.css`; routes `#/pipeline` and `#/pipeline/SYMBOL`; nav link "Pipeline"). The list reads `/api/pipeline` every 10 s: a queue summary (working on, waiting, usual time), a colour key, then one row per IPO with its status pill, a **rail** (one dot per stage in four groups: filled green done, pulsing green running, amber ring queued, half amber done with gaps, dashed grey waiting, red failed), a progress bar (`done / 17`) and the stage in focus. The detail page reads `/api/pipeline/SYMBOL` every 8 s: a header with the count and the same rail (click a dot to jump and open that stage), then four numbered sections of expandable stage cards (the stage in focus opens by default). A card shows the status chip, the plain one-line result, the time (seconds taken, else how long ago), and when opened: What we do, Data from, count chips, prospectus pages used, a warning box for anything that failed or could not be read, and Next. Mobile: rail scrolls, cards stack.
- **StatusChip** (replaces the separate LiveStatus and AnalysisPill, 18 Dec 2026): one chip that links to `#/pipeline`. It reads `/api/health` every 60 s and `/api/queue` every 10 s. Text, in priority order: while analysis runs or waits (`scheduler_on` and a running, anchor-reading or queued issue) `Analysing <company>` / `Reading anchors: <company>` / `Analysis queued` plus ` · N waiting` (dot in the brand colour); else, when `calendar_stale` is true, `Data may be stale · updated <ago>` (amber); else `Live · updated <ago>`. Under 1280 px only the dot shows (the full text is its tooltip).
- **AnalysisWait** (`components/AnalysisWait.jsx`, added 18 Dec 2026): replaces the "not available yet" line in the Financials, Valuation, Risks and Health blocks, and sits above the Report card. It reads `/api/queue` every 5 s. When the issue is running it shows the four steps (waiting, downloading, reading, saving) with ticks, the elapsed seconds and the typical time; when queued it shows the place and `Ready in about N minutes`; when it is in neither, it shows the original reason (or nothing, in the Report card). When an issue leaves the queue it re-reads every cached `/api/ipos/<symbol>/...` answer (`refreshPrefix` in `lib/api.js`) so the page fills in at once.
- **Age and staleness**: the age is `h.collectors.calendar.age_minutes` formatted by `ago()`. The backend sets `calendar_stale` when the calendar has never been collected or is older than 8 hours.
- **RefreshButton** (a circular-arrow icon, now in the top bar on every screen size including phones, 18 Dec 2026): `useRefresh` in `Shell.jsx`. On the computer that runs the app (`localhost`, `127.0.0.1`, `[::1]`) it first POSTs `/api/refresh` (the server answers 403 to any other address, by design) and waits a fixed 15 s for NSE to be fetched. On any other device (a phone on the network) it skips that step. Then it calls `refreshPrefix('/api/')`, which force-refetches every cached API answer the open page uses, pauses 0.6 s, and shows the toast `Showing the latest data`. While running the icon spins (a dimmed icon with reduced motion) and the button is disabled.
- **BottomNav**: Discover, Watchlist, Plan, Applied and **More** as icons, visible below 900 px; "Discover" is also highlighted on an IPO page. More opens the same `MoreMenu` as a small sheet above the bar (Past IPOs, Pipeline, Signal settings), so those pages are reachable on a phone. (Before 18 Dec 2026 the fifth tab was Past IPOs and Pipeline had no phone link.)
- **Footer**: the standing disclaimers: information only, not a SEBI-registered adviser, allotment chances are estimates, "Grey-market premium: unofficial, information only" (changed 21 Dec 2026), past listings do not predict future ones.
- **GmpCard and GmpTag** (`components/Gmp.jsx`, 21 Dec 2026; card redesigned the same day with a price ladder, a collapsible warning and a collapsible entry form). `GmpTag` is the small pill on Discover cards and table rows; the issue page also has a "Grey market, unofficial" cell in its key bar. GmpCard is the unofficial grey-market premium card on the Overview tab; see doc 04 section 9 for the figures and rules.
- **CommandPalette**: opens with Ctrl/Cmd+K, or `/` when not typing in an input. Loads `/api/ipos?tab=all` only when open. Matches company name or symbol (case-insensitive substring), orders results by status (open, upcoming, closed, listed) and shows at most 8. Arrow keys move, Enter opens `#/ipo/<symbol>`, Esc closes. Each result shows the price band and the `timing()` text.
- Accessibility basics present in the code: skip link, `aria-current` on nav, `role="tablist"` on tabs, `aria-pressed` on toggles, `role="img"` with an `aria-label` on every SVG chart and bar, `Tip` tooltips open on focus as well as hover, reduced-motion respected for smooth scrolling.

---

## 2. Pages, tabs and components

### 2.1 The "not readable" display rule (applies to every page)

Project rule: never show a guess. In the frontend this is implemented in four ways, and a new component must use one of them:

1. **A null or missing value renders as an em dash `—`** (`inr`, `money`, `pct`, `range`, `cr`, `x1`, `pc`, `n()` helpers all return `—` for `null`/`undefined`; table cells show `—`).
2. **A reader that could not read an item returns a status and a reason; the UI shows the reason instead of a number.** Examples: valuation unavailable shows the API's `reason` in a warning box; the KPI table shows `k.why || 'The KPI table was not read.'`; "Promoter pledge" with no status shows "Not read from this prospectus. Check the capital structure section."; the risk extras show "Not read." or the API's `why`.
3. **A flag with no readable input is shown as "Not readable"** (report chips use `s.status || 'Not readable'`) and has a neutral grey tone. It is not counted as good or bad; it lowers the section's "% readable" coverage (the API text says so).
4. **Where a source page exists the UI prints it**: `p.<page>` beside tables, "page N" in sentences, "Page N" plus a quote under flags. Quotes shown in the Health check come from the audit trail, and unmatched facts are announced ("N figures could not be matched to their page and are not used").

Also: anchor names that could not be read show `(name not readable)`; a table or series that does not check out is simply not rendered (revenue splits, gross profit, per share, peer rows) and a `Fold` or card says why or disappears.

### 2.2 Shared helpers (`lib/util.js`)

All formatting uses the `en-IN` locale (lakh/crore digit grouping).

| Helper | Output | Null handling |
|---|---|---|
| `inr(n)` | `₹` + `toLocaleString('en-IN')`, e.g. `₹14,820` | `—` |
| `crore(rupees)` | rupees / 1e7, up to 2 decimals, suffix ` cr` | not guarded (callers pass numbers) |
| `money(n)` | number, up to 2 decimals, no symbol | `—` |
| `plural(n, word)` | `1 lot`, `2 lots` | |
| `day / shortDay / longDay(iso)` | `Mon, 8 Dec` / `8 Dec` / `Monday, 8 December` from a `YYYY-MM-DD`, parsed as local midnight | `—` |
| `istTime(iso)` | date + time in Asia/Kolkata (`8 Dec, 03:30 pm` style) | |
| `upi(s)` | NSE's UPI cut-off string split at the first space: `day(date), rest` | `—` |
| `ago(min)` | `never`, `just now`, `N min ago` (under 90 min), `N h ago` | `never` |
| `priceBand(i)` | `To be announced` when no `price_floor`; one price when floor equals cap; else `₹floor – ₹cap` | |
| `timing(i)` | one line plus an `urgent` flag; see below | |
| `pct(p)` (a 0 to 1 probability) | `~100%` when p is 0.995 or more, `<1%` when under 0.01, else rounded whole percent | `—` |
| `range(lo, hi)` | `pct(lo)`, or `pct(lo) – pct(hi)` when the two differ by 0.005 or more | `—` |
| `initials`, `hue` | avatar letters (drops words like limited, ltd, private, pvt, india, industries, holdings, company) and a 0 to 359 hue from a string hash | |
| `SORTS`, `DEFAULT_SORT` | closing soonest, opening soonest, most recent, A to Z; defaults per tab: open->closing, upcoming->opening, closed->recent, listed->recent | missing dates sort last/first via `'9'`/`''` |
| `downloadCalendar(i)` | builds an `.ics` file in the browser (all-day event on `close_date`, 15-hour-before alarm, text with price band and UPI cut-off) and downloads it | |

`timing(i)` text rules: open and `days_to_close` 0 -> "Closes today" (urgent); 1 -> "Closes tomorrow" (urgent); else "Closes in N days". Upcoming: "Opens tomorrow" / "Opens in N days". Closed: "Lists <short date>" plus " (est.)" when `timetable.listing_is_estimate`. Listed: "Listed <short date>". `days_to_open`, `days_to_close`, `status`, `timetable` all come from the server (`services.view`).

Server-derived fields the pages use as given (not recomputed on the client): `status` (upcoming / open / closed / listed; an issue counts as open until 5 pm IST on its closing day and closed after), `min_application_amount = round(lot_size * price_cap)`, `retail_max_lots = floor(200000 / (lot_size * price_cap))` (limit is `RETAIL_LIMIT = 200_000`), `retail_max_amount`, `price_band_announced`, `timetable` (allotment T+1, refund T+2, listing T+3 in working days when NSE has not given a listing date), `bidding` (`live`, `paused`, `final`, `no`).

### 2.3 Glossary (`glossary.js`)

One exported object `GLOSSARY` holding every plain-language explanation (ipo, priceBand, lot, retail, upi, rhp, registrar, leadManagers, timetable, anchor, subscription, shareholder, employee, snii, bnii, qib, odds, accounts, proportional, fullAllotment, checklist, marketCap, pe, pb, ps, verified, lottery, and `status.{open,upcoming,closed,listed}`). Components show them through `<Tip text={GLOSSARY.x}>` (a `?` tooltip). Keep wording here, not inline, so the same term reads the same everywhere. Note: `GLOSSARY.verified` and `GLOSSARY.status` are defined but are not referenced in the files read.

### 2.4 Shared components

`components/ui.jsx`:
- `Icon({name,size,fill})`: one inline SVG path per name (star, search, sun, moon, calendar, share, arrow, back, check, x, bell, shield, chart, users, file, chevron, bolt, lock, external, target, eye). `Logo`.
- `Tip({text, plain})`: tooltip span, focusable, `role="tooltip"` linked by `aria-describedby`; returns children unchanged when `text` is empty. `plain` hides the `?` mark.
- `Avatar({name,size})`: initials on a hue-tinted circle. `StatusPill({ipo, withTiming})`: label and tone from `STATUS` (Open now, Upcoming, Bidding closed, Listed), with a pulsing dot when open.
- `Segmented` (tab-style toggle with optional count), `Skeleton` (grey placeholder), `Modal` (Escape closes, locks page scroll, restores focus; defined but not used by the pages read), `Empty` (title, body, action), `ErrorBox({message,onRetry})` (always "We couldn't load this." plus a Try again button).

`components/IpoCard.jsx`:
- `IpoCard`: card with avatar, name, symbol, issue type, watch star, `StatusPill`, `timing` text, facts (price band, 1 lot = `inr(min_application_amount)`, bidding window `shortDay – shortDay`), then by status: open/closed shows `CardSub` (a `SubBars` of retail, snii, bnii from `/api/ipos/<s>/subscription`; empty state "Bidding numbers appear here once bidding starts."); upcoming shows "Bidding opens <day>." or "Price band not announced yet."; listed shows "Started trading <day>.". Hovering warms the cache.
- `IpoTable` / `Row`: the table view (Company, When, Price band, 1 lot, Retail, Small NII, Big NII, Institutions); `Cell` prints `x.toFixed(2)x` (0 decimals at 100x or more), class `over` when 1x or more else `under`; a dash when no figure.
- `SubBars({rows, keys, big})`: horizontal bars of times subscribed. Bar width is on a **square-root scale capped at 50x**: `width% = max(2, sqrt(min(x,50)/50) * 100)`, so that 1x stays visible next to a 40x category. A thin mark sits at `sqrt(1/50)*100` percent (the 1x line). The number at the right is `x.toFixed(2)` + `x` (0 decimals from 100x). Bars with `times == null` are skipped. Bar is coloured `over` when x is 1 or more.
- `WatchButton`: star toggling the watchlist, toast "Added to your watchlist" / "Removed from watchlist"; stops the click reaching the card link.

### 2.5 Home (`#/`, `#/browse/<tab>`)

Feeds: `GET /api/ipos?tab=all` (polled every 60 s). Sections in order: Hero, Stats, Discover, Why, Band.

- **Hero / Featured card**: the open IPO with the earliest `close_date` (`SORTS.closing`). It reads its own `/api/ipos/<s>/subscription` and `/api/ipos/<s>/odds?accounts=1` (60 s) and shows `SubBars` (retail, snii, bnii, qib) plus "Retail allotment chance": `Full allotment so far` when the retail row's `kind` is `full`, else `range(p_accounts_low, p_accounts_high)`. With no open IPO it says "No IPO is open right now."
- **Stats tiles**: counts computed on the client from the list: Open now (status open), Closing today (open and `days_to_close === 0`), Opening soon (upcoming), Awaiting listing (closed). Click goes to `#/browse/<tab>`. Shows `–` until data loads.
- **Discover**: tabs Open now / Upcoming / Closed / Listed with counts; the starting tab is the route tab, else the first non-empty of open, upcoming, closed. Filter box (company or symbol), layout toggle Cards/Table (saved in `ipoai.view`), sort select (open: closing/name; upcoming: opening/name; others: recent/name). 18 cards per page with a "Show N more" button. Search and tab changes reset the page size and the sort.
- Why and Band are static text blocks. The Band says "Nothing is stored on our server" about the planner.

### 2.6 IPO detail (`#/ipo/<SYMBOL>[/<tab>]`, `pages/Detail.jsx`)

Always loads `GET /api/ipos/<SYMBOL>` (404 shows "We don't know an IPO called ..."). Sets `document.title` to `<company> IPO · IPO-AI`. Header: avatar, status pill, name, `symbol · issue_type` (default "Mainboard IPO"), actions: watch star, "Remind me" (only while open; downloads the `.ics` and toasts), Share (Web Share API, else copies the link and toasts "Link copied").

Key bar (always shown): Price band (`priceBand`); "1 lot (N shares)" = `inr(min_application_amount)`; Max retail bid = `retail_max_lots` lots; and a status-dependent last cell (Opens / Closes / Lists / Listed) whose value is `timing(i).text` with the leading word removed (urgent styling when closing today or tomorrow).

Layout: a main column with the active tab and a sticky side column. Side column (hidden on the matching tab): when open or closed and not on Your chances, "Your chance (Retail)" (`OddsBlock` in summary mode, accounts=1); when not on Health check, a "Health check" card with the summary ring and `SignalBlock`. Footer line: "Information only, not investment advice."

The ten tabs:

| Tab id | Label | Cards on the tab | API routes |
|---|---|---|---|
| `overview` | Overview | Report card, Timeline, How bidding is going (when open or closed) or Subscription at close (when listed), The deal in plain terms, What you are paying for | `/report`, `/subscription`, `/financials` (valuation part) |
| `financials` | Financials | What you are paying for, Company financials | `/financials` |
| `peers` | Peers | How it compares with its peers | `/financials` (`valuation.peer_table`) |
| `risks` | Risks | Risk summary, Risk factors in the prospectus | `/report` (`risk_summary`), `/risks` |
| `technicals` | Technicals | Demand during bidding, Compared with past IPOs, Market mood, Price and lock-ins | `/subscription`, `/technicals`, `/price` |
| `news` | News | News about the company | `/news` |
| `chances` | Your chances | Your chance of getting shares | `/odds?accounts=N` |
| `health` | Health check | Prospectus health check | `/analysis`, `/evidence` |
| `anchors` | Anchors | Anchor investors | `/anchor` |
| `documents` | Documents | Official documents | the IPO record only |

#### Overview

- **Report card** (`Report.jsx: ReportBlock`, `GET /report`, 120 s). Contents: the verdict block, a chip per section, and three lists.
  - `VerdictBlock`: headline (e.g. "Apply (long term)", "Apply (listing only)", "Wait", "Avoid", "Cannot judge"), long-term view, listing view, confidence, a sentence from each view's `why`, "The flags that drove it", "What would change it", the user's own thresholds comparison (`own_rules.agrees`), "The rules" table. Tone: Apply (long term) good; Apply (listing only) and Wait warn; Avoid bad; Cannot judge grey. The wording and rules are decided by the backend (`engines/report.py`, see doc 04); the client only prints them. In public mode (`IPO_PUBLIC_MODE=1`) the server returns `verdict: null` and a `verdict_note`, and the client shows the note only.
  - `Chips`: one chip per section (name, status, one-line text, "N% readable"), each a link to a tab through the map `Financials, Valuation -> financials; Peers -> peers; Risks -> risks; Governance -> health; Demand, Technicals -> technicals; News -> news`. Status tones: Good good, Watch warn, Concern and Critical bad, Not readable and Not applicable grey.
  - Three lists: "What looks wrong" (Concern or Critical), "What needs a look" (Watch; first 6 with Show all), "What looks right" (shows `right.length` items and the count `right_total`). Each item line shows a coloured dot, the flag name linked to its tab, the value, then small text: section, source, rule, note. The rule text (our cut-off) is always printed beside the result.
- **Timeline** (client logic in `Detail.jsx`): steps Bidding opens, Bidding closes (sub-text shows the UPI cut-off when present), Allotment decided, Money released, Listing day, from `open_date`, `close_date`, `timetable.allotment|refund|listing`. Steps without a date are dropped. `current` = first step whose date is on or after today's date; if none, the last. Earlier steps get a tick. Allotment and refund are always labelled "estimate"; listing is labelled "estimate" when `timetable.listing_is_estimate`. The server's `timetable.note` is printed under it. "Today" here is `new Date().toISOString().slice(0,10)`, which is the UTC date (see Oddities).
- **How bidding is going** (`SubscriptionBlock`, `GET /subscription`): `s.available` false shows "No bidding figures yet...". Otherwise `SubBars` (big) for the categories present, in the order qib, bnii, snii, retail, shareholder, employee, policyholder, total. Notes: the thin line is 1x; figures are combined NSE+BSE as published by NSE ("`source_text`"); last checked time `istTime(fetched_at)`; "Totals are provisional and often jump on the last day." A "Live" chip shows while open. Polls every 60 s when open or in the closing-day final window.
- **The deal in plain terms**: a definition list from the IPO record: price band, lot size (`N shares`), most a retail investor can bid (`N lots (₹amount)`), open day, close day, UPI cut-off (`upi()`), registrar, lead managers; `issue_size_text` (NSE's own wording) in a collapsible. Missing values show `—`.
- **What you are paying for** (`ValuationBlock`): see Financials below.

#### Financials (`components/Financials.jsx`, `GET /financials`)

Number helpers: `cr(n)` = `en-IN` with 0 decimals when |n| is 100 or more, else 1 decimal, `—` for null (all amounts are ₹ crore); `sgn(g)` = signed percent like `+12.4%` (blank for null); `x1(n)` = one decimal plus `x`; `periodLabel` turns `6M Sep-25` into `6 months to Sep-25`; `isYear(p)` = period starts with `FY`. Columns that are not a full year get a muted style and the page says they are not comparable with full years.

- **What you are paying for** (`Valuation`; hidden behind `v.reason` when `v.available` is false): four tiles: P/E "prospectus basis" (`v.pe`, shows "Loss-making" when null), P/E "with new shares" (`v.pe_post`), P/B (`v.pb`), and P/S (`v.ps`) or, when P/S is null, Market value at top of band (`₹cr(market_cap_cr) cr`). Then a list: earnings per share (`v.year`, before IPO), "Check against the prospectus" (see below), book value per share after IPO, shares after the IPO, new shares being issued; the industry label ("our label, set from the prospectus"); the `SplitBar`; the `PeerBar`; the `PeerTable`; `IndustryDemand`; `FinePrint`; and the API's note with the share-count page. All of these numbers are computed in the backend (`engines/financials.py`, doc 03); the client only formats them.
  - P/E "prospectus basis": share price divided by the EPS the prospectus prints, so it is comparable with the peers' printed P/E. P/E "with new shares": market value after the issue over last year's profit; the tooltip says not to compare it directly with peers' P/E.
  - "Check against the prospectus" text from `v.check`: `ok` -> "Matches ₹X printed on page P" (green); `differs` -> "Differs N% from ₹X on page P" (red); printed value but not compared -> "...not compared"; otherwise "Not cross-checked".
  - `SplitBar`: "Of every ₹100 you put in, ₹C reaches the company and ₹(100-C) goes to shareholders who sell", bar widths C% and (100-C)%, small text "New shares ₹X crore · offer for sale ₹Y crore" with "at the top of the price band" and the page when given. `C = split.company_per_100` from the server.
  - `PeerBar` (P/E against peers named in the prospectus): shows the note instead when `peers.status !== 'ok'`. Scale: `lo = max(0, min(peers.low, peers.high, pe) * 0.8)`, `hi = max(...) * 1.12`; marker positions = `(x-lo)/(hi-lo)` clamped to 0 to 100%. Shows the peer low-high range, the middle marker (`mid`, named `average`/`composite`/the API's `mid_kind`) and "This IPO <pe>x". A chip gives `position` and `premium_pct` ("N% above/below <kind>") only when this IPO's P/E is present.
  - `PeerTable`: shown only when `peer_table.status === 'ok'`. Columns Revenue ₹ cr, P/E, P/B, RoNW %, EPS ₹, Price ₹ (as printed in the prospectus); when `live_count > 0` also Live price (with day change coloured), Live P/E, 1 month, 3 months, Volume vs usual (`x`). First row is this IPO at the top of the band; last row is the peer median; the ranking chips (size, return on net worth, P/E) read `rank X of Y`, 1 = highest. Text says how many peers the company named and how many are shown (closest in size), the price date, the page, and that live prices are delayed Yahoo Finance quotes (volume = last 10 days against the prior 50; delivery percentage is not in the feed). A peer with no quote shows a dash.
  - `IndustryDemand`: hidden when status is `none` or there are no issues. When status is `ok`: "N recent issues: opened X% from the issue price on average (K of M opened higher), subscribed Yx on average"; otherwise "Only N recent issue(s) ... too few to call a pattern". A table of past issues: subscribed, retail, institutions, opened, after 1 month. Notes that labels come from a hand-kept list (`industry_seed.csv`) and are rough.
  - `FinePrint` ("Read before you apply"): rows built on the client from the valuation object. Tone green/amber/red/grey as below, with a page tag:
    - Earlier buyers' price (WACA): lists each row's value and "(top of band is Nx that)".
    - Promoter pledge: `none` -> good "None of the promoters' shares are pledged"; `present` -> bad with the quote; `qualified` -> warn "None pledged, with an exception"; anything else -> grey "Not read from this prospectus".
    - Claims not on the balance sheet (contingent liabilities): `ok` -> amount in ₹ crore (`toLocaleString`, 2 decimals) and "% of last year's net worth"; marked warn when that percentage is **above 25** (client constant); adds "(our sum; the prospectus prints no total)" when `total_printed` is false; lists up to 4 items. `none` -> good; else grey "Not read".
    - Employee stock options: `ok` -> count and "% of shares before the IPO", warn when above **5%** (client constant); `none` -> good; `multiple` -> "Several schemes, so no single total"; else "Not read".
    - Capacity use: only when `read`; values per label, latest period first.
- **Company financials** (`FinancialsBlock`): not available -> API's reason. Header KPIs: Revenue, EBITDA and Profit after tax for the latest year with growth "x% on last year" (green/red by sign); "Revenue has grown about N% a year from <first year> to <latest>" when `revenue_cagr` is present. `YearBars` (inline SVG; needs at least 2 years of revenue; the bars share one scale including loss years and a zero line; labels use `cr()`). A jump bar scrolls to and opens collapsible sections: Lender checks (only for lenders), Performance, Statements, Ratios, Revenue and per share, Company's own view. Footer states the statement basis and pages and the EBITDA definition used by the server: profit before tax (before the one-off line, where the statement prints one) + interest + depreciation - other income.
  - Lender checks table (status Good/Watch/Concern/Critical, this lender's value, our rule of thumb) and the printed lender measures table (percent rows print with `%`).
  - Performance: summary sentence, `MarginLines` (EBITDA and net margin lines, needs 2 or more years), a table of margins, costs and earnings quality with tooltips per row, a stub-period comparison sentence, and "Worth a closer look" prompts with the line "Prompts to read the prospectus, not verdicts. The cut-offs are our own rules of thumb." If EBITDA is missing: "EBITDA could not be worked out for this issue because depreciation was not read from the statements."
  - Statements: grouped table of restated P&L, balance sheet, cash flow with per-period growth shown under figures; negatives styled.
  - Ratios: table; the value `'n/a'` shows as a dash.
  - Revenue split and per share (`FinMore`), shown only where printed and consistent: revenue splits (table appears only when rows add up to the total and the total equals restated revenue), gross profit as the company prints it with margin and its definition, EPS (basic, diluted) and net asset value per share. If none exist the section renders nothing.
  - The company's own numbers (`FinExtras`): KPI table as printed (null cell shows `NA`) with the page and period order; management's reasons: each line is `<item> <change> <pct>%` with the quote, or "The sentence gives no reason; the quote is: ...".
  - A link at the bottom jumps to the Health check tab.

#### Peers (`Peers.jsx`, from `/financials` -> `valuation.peer_table`)

If `peer_table.status !== 'ok'` the tab says there is nothing to compare ("We do not pick peers for the company."). Otherwise a grid: columns = This IPO (at top of band), each peer the company named, Peer median, Where this IPO stands. Row groups: Size (Revenue), Quality (RoNW, EPS), Value (P/E prospectus basis, P/B, Price printed, Live price, P/E at live price), How the stock has been trading (1 month, 3 months, volume against usual). Rows with no data for any peer are omitted. Client calculations:
- Rank: `place(mine, others) = 1 + count(others strictly greater than mine)` out of `count(others with a value) + 1`; shown as dots plus "<ordinal> of N, <word> first" where the word is biggest / highest / most expensive / best / busiest (rows with no ranking word show a dash).
- Peer median: computed in the browser per row from the peers' non-null values; for an even count the mean of the two middle values; rounded to 2 decimals.
- The summary bullets (`t.summary`) come from the server. Footer: printed figures and price date with the page, live quote count and time (or "No live quotes yet."), "All peers here were chosen by the company; we have not added our own picks. This page compares; it does not say buy or avoid."

#### Risks (`Risks.jsx`)

- Risk summary (from `/report` -> `risk_summary`): a headline line, a chip per risk block with its status ("Not readable" when none), "Most serious first" list of sentences, or "No Watch, Concern or Critical flags among the risk checks that could be read." Hidden entirely if the server sends no summary.
- Risk factors (`/risks`): if not available, the reason plus the extras. Otherwise "N risk factors, M of them about something specific to this company"; category buttons with bars (width = count / largest count); the list defaults to the "specific" risks, or the chosen category; five shown by default with "Show all N"; each risk expands to heading, body (ellipsis added when 230 characters or more), "Figures quoted" and a pointer to the page. Then `RiskExtras`.
- `RiskExtras` (all from the prospectus by fixed rules; every block falls back to its own `why` or "Not read."): court cases by party (criminal, tax, regulatory, civil counts and amount in ₹ crore; "not quantifiable" or "<amount> (unit not stated)" when it cannot be converted; unread rows are listed by name and left out; "n/a" kept as printed; note not to add the rows up), related-party statements and loan lines as quotes (quotes of 160 characters or more fold into a collapsible), supplier concentration (largest supplier or top N, % of purchases), the auditor (name, page, quote), board independence ("X of Y directors are independent"), directors list (name, role, age) if read, approvals and licences (pending quotes, "none" quote, or "starts on page N ... Read it").
- Footnote: "The number of risks says nothing about how risky the company is."

#### Technicals (`Financials.jsx: TechnicalsBlock`, `PriceBlock` in `Report.jsx`)

- **Demand during bidding** (`/subscription` history): `TrendChart` line chart per category (retail, snii, bnii, qib). Needs readings at two or more distinct times, otherwise "The line chart appears once we have a few readings during bidding." The y-axis maximum is `max(1.4, highest value) * 1.08`; ticks at 0, 1, 2, 3, 4, 5, 10, 20, 50 that fit; the 1x line is dashed and dark; x positions are linear in time; day labels (IST) appear when the readings span more than one day. Legend shows the latest value of each category.
- **Compared with past IPOs** (`/technicals` -> `demand`): per category a track on a **logarithmic scale from 0.1x to 300x** (`pos = (log10(v) - log10(0.1)) / (log10(300) - log10(0.1))`, values below 0.1 are clamped to 0.1) with the middle 80% band of past issues (p10 to p90), the median marker and this issue's current value; text "ahead of N% of M past issues" when given. Categories with no median are skipped. While open: "Institutions usually place most of their bids on the last day".
- **Market mood** (`/technicals` -> `market`): Nifty 50 label, a sparkline of the last 90 trading days (min-max scaled), Nifty level, 5-day and 20-day change (`+x%`), "Below its 1-year high" percent, and the average listing-day gain of the last N IPOs (rounded to 1 decimal) with a tooltip saying it is a mood gauge, not a forecast. If `market` is empty: "Market data is not available yet."
- **Price and lock-ins** (`/price`, only meaningful after listing): when not available the server's `reason` is shown. Otherwise tiles for latest close, % against issue price (`vs_issue_pct`), RSI (14 days; "over 70 hot, under 30 cold"), volume vs usual (last 10 days); a closing-price line chart with the issue price dashed (y-range = min*0.98 to max*1.02); 20/50/200-day averages, each shown as "not enough days" until that many trading days exist; 52-week range and distance from the high; a returns table by trading day. The lock-ins table (always attempted): who, date, rule, "passed" or "in N days", with the note that dates count from an estimated allotment date until the registrar confirms it.

#### News (`NewsBlock`, `/news`)

Not available -> reason. Otherwise: if any headline has a clear warning term, a warning box lists those headlines with the matched term and says to open each one; then the headline list (12 shown, Show all N), each with source and date; footer says when and from which feed it was collected. The server decides what is a "clear warning term" (see doc 03/04).

#### Your chances (`OddsBlock`, `/odds?accounts=N`)

Only offered while the IPO is open or closed; for upcoming it shows an empty state and an "Add to watchlist" button (which toggles the watch and toasts "We'll keep it on your watchlist" only if it was added); for listed, "Bidding is over". Account stepper 1 to 6 (local state; the URL changes with it, so each count has its own cache entry; the API accepts 1 to 20). One card per category from the server: category name and tooltip, a chip "N.NNx subscribed", the big figure (`~100%` for full allotment, else `range(p_accounts_low, p_accounts_high)` via `pct`/`range`), a `RangeBar` (filled from `round(lo*100)` to `round(hi*100)` percent, minimum 2% wide, ticks at 25/50/75%, or full width for full allotment), the kind label (Full allotment (so far), About N lots proportional, Draw in proportion to bids for employees, Lottery), and "₹blocked · N lots". "How these were worked out" lists each category's own note, the chance of at least one win when also applying in Retail (`with_retail_low/high`) and assumed lots per application and application counts when given; the price used is the top of the band. The probabilities are computed in the backend (`engines/odds.py`, doc 04); the client never computes them. The sidebar version shows Retail only.

#### Health check (`HealthBlock`, `/analysis`, plus `EvidenceList` from `/evidence`)

- Summary mode (sidebar): ring (`Ring`: SVG circle segments with stroke-dasharray, share of Green/Amber/Red among judged checks, 3 px gap per segment), counts, "N checks read from the prospectus", and "Lost money in its latest full year." when a mandatory gate failed.
- Full mode: notes and warning boxes (`a.note`; "N figures could not be matched to their page and are not used"; "Fails a mandatory check: the company lost money in its latest full year."), a centre number = `s.judged`, the line "Score P%." only when `percent` is not null, "`judged` of the `of_tracker` items on the checklist can be checked by code so far", filter chips All/Red/Amber/Green with counts, then checks grouped by `group`. Each row is collapsible: dot colour (Green good, Amber warn, Red bad, none "Not judged by code"), title, value text (or "Read this page" if there is evidence but no judgement, else a dash). The body shows the value, reason, quotes with page numbers, "What it is", "Why it matters", the Green/Amber/Red thresholds, caveats, and the period used. The page ends with the statements read (basis and page numbers), amounts unit, warnings, the audit trail and the disclaimer.
- Audit trail (collapsible): every stored fact with metric name (underscores to spaces), quote, period, value (`money()`), page and "checked" or "unverified"; unverified rows are styled differently.
- The "Signal" box in the sidebar (`SignalBlock`): shows the user's own-threshold signal (long term / listing only / skip) with the rules that fired, **only when the report's verdict has no `own_rules`** (in personal mode the comparison is merged into the verdict instead, so the box returns null). If the headline and the signal point different ways it explains why.

#### Anchors (`AnchorBlock`, `/anchor`)

No `anchor_url` -> "Anchor investors are announced the day before bidding opens". Otherwise by `state`: `none`, `pending`, `no_ocr`, `unreadable` show an explanation (`ANCHOR_WAIT`) pointing to the document link; `read` or `incomplete` show: count of institutions, total invested (`crore(sum of amount)`), price per share, an `incomplete` warning, and a table (investor, shares, share of anchor % with a mini bar scaled to the largest holder, amount in ₹ crore); 10 rows with Show all. A line states when "the shares add up exactly to the N the letter states" (only for `read`). Unreadable names print `(name not readable)`.

#### Documents

Links to the RHP (zip) and the anchor allocation report (zip) when the URLs exist, otherwise "The offer document link is not published yet." Footer names NSE as the source with the snapshot id, fetch time and the first 8 characters of its sha256 ("fingerprint") when present.

### 2.7 Other pages

- **Watchlist** (`#/watchlist`): `/api/ipos?tab=all` filtered to the symbols in `ipoai.watch`, shown as `IpoCard`s; empty state links to `#/browse/open`. A watched symbol that is not in the list simply does not show. "Saved on this device only."
- **Plan my money** (`#/plan`, `pages/Plan.jsx`): form held in `ipoai.profile`: budget (₹), style (Safer, Balanced, Listing hunter) and 1 to 10 demat accounts (name, free funds, "shareholder of" and "employee of" symbols). "Make my plan" does `POST /api/plan` with `{budget, style, accounts:[{name, funds, shareholder_of:[...], employee_of:[...]}]}` (symbols split on commas or spaces). The result is rendered as returned: if `verdict === 'skip'` only the message; otherwise blocked amount and percent of budget, chance of at least one allotment (`pct()` of `chance_any_mid`, range low to high; "Chance of a win is not clear yet: bidding is still open." when null), what you would pay if every line won, a table of lines (IPO, account, category, lots, amount, chance range) with an "I applied" button that adds the line to `ipoai.apps` (toast), notes, "When" timeline (apply by, allotment, refund, listing, all estimates), "Left out, and why", "Other options", "Opening within a week" with a reserve, and "How to apply". In this page `pct(null)` prints "unclear". The planning logic is the backend's (`engines/planner.py`, doc 04); nothing is stored on the server.
- **My applications** (`#/applications`): table of `ipoai.apps`; status select (Applied, Allotted, Not allotted, Listed / sold); a "Lots allotted" input appears for Allotted or Listed; Remove. "Money currently blocked ..." = sum of `amount` of lines whose status is Applied. Purely local.
- **Past IPOs** (`#/history`, `pages/History.jsx`): `/api/history/summary` (final subscription base rates by category: issues, share fully subscribed `round(share_over_1x*100)%`, median, 10th and 90th percentile, shown as `N.NNx`; market label and 5/20-day Nifty change), `/api/history/backtest` (does the demand rule help; per group and horizon: issues, share ended above issue price, median return, median vs Nifty), `/api/history/verdict-backtest` and `-longterm` (verdict listing view labelled as at close of bidding; "too few" when the group is too small), `/api/review` (recent listings: what the signal said against the result; "Matched" Yes/No or dash), and a "What this cannot tell you" list from the server. Each block prints the server's `not_tested` list and disclaimer. A block is hidden when its `issues` count is 0.
- **Signal settings** (`#/settings`): loads `/api/settings` (`settings`, `defaults`, `limits`), four numeric fields (long-term bar, balanced floor, strong demand Retail x, strong demand Institutions x) with min/max from the server's `limits`; Save does `PUT /api/settings`, shows the server's validation error text on failure, toasts "Settings saved" on success; "Reset to defaults" only resets the form (it does not save).

---

## 3. Build and deploy

- **Build:** `cd frontend; npm run build` writes `frontend/dist/` (`index.html` and `assets/`). `dist/` is git-ignored and is what FastAPI serves. A hash-only navigation keeps the old JavaScript bundle in the browser, so reload the page after a rebuild (project note).
- **Served by the backend:** `app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True))` runs only if the `dist` folder exists at server start. If you build after starting the server for the first time, restart it. (Not verified: whether `dist` created later is picked up; the code checks `FRONTEND_DIST.exists()` once at import.)
- **Netlify** (`netlify.toml`): `base = "frontend"`, `command = "npm run build"`, `publish = "dist"`, and one redirect `/api/*` -> `https://YOUR-RENDER-URL/api/:splat` with status 200 and `force = true`. The URL is a placeholder to replace with the Render address. `.netlify/` is git-ignored.
- **Render** (`render.yaml`): one web service `ipo-ai-api`, Python runtime, free plan, `buildCommand: pip install -r backend/requirements.txt`, `startCommand: uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT`, health check `/api/health`, env `PYTHON_VERSION=3.12.10` and `IPO_NO_ANALYSIS=1`. `IPO_NO_ANALYSIS=1` skips the heavy PDF analysis job in the scheduler (the other collectors still run); the code comment says it is for small cloud hosts. `backend/requirements.txt` lists fastapi, uvicorn[standard], apscheduler, httpx, pypdf, pdfplumber, tzdata (no pytest, no OCR packages).
- **Environment variables read by the backend** (found in `backend/app/main.py`): `IPO_NO_SCHEDULER` (`1` disables all background jobs), `IPO_NO_ANALYSIS` (`1` skips the analysis job only), `IPO_PUBLIC_MODE` (`1` hides the verdict, the verdict log and the two verdict back-tests). README also names `IPO_TELEGRAM_TOKEN` and `IPO_TELEGRAM_CHAT_ID` (alerts, off unless both set). The frontend reads one variable at dev time: `VITE_API_PORT` (vite.config.js).
- The deployed database is a SQLite file `data/ipo.db`; the data folder is mostly git-ignored (`data/ipos/`, `data/downloads/`, `data/secret.key`, the `-shm`/`-wal` files).

---

## 4. Running, testing, logs

### 4.1 Daily use (one server, built bundle)

```powershell
backend/.venv/Scripts/python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```
Open http://127.0.0.1:8000. The server refreshes the IPO list by itself while it is running and the laptop is awake. `.claude/launch.json` has one configuration, `ipo-ai`, which runs exactly this command (no `--reload`) on port 8000.

### 4.2 Development: start and stop everything

```powershell
powershell -File scripts\start.ps1      # API :8000 (auto-reload) + Vite :5173 (hot reload)
powershell -File scripts\stop.ps1
```
Open **http://127.0.0.1:5173** while developing.

What `start.ps1` does, in order: (1) calls `stop.ps1 -Quiet` so a second start is a restart; (2) first-run setup if `backend\.venv\Scripts\python.exe` is missing (creates the venv and pip-installs pypdf pdfplumber httpx pytest fastapi uvicorn[standard] apscheduler tzdata) or `frontend\node_modules` is missing (`npm install`); (3) starts uvicorn hidden from `backend\` as working directory with `--reload --reload-dir .` so saving a Python file under `backend\` restarts the API; sets `IPO_NO_SCHEDULER=1` when `-NoScheduler` is given, else removes it; (4) starts `npm run dev -- --host 127.0.0.1 --port <FrontendPort> --strictPort` with `VITE_API_PORT` set; (5) writes the process ids to `scripts\.pids.json`; (6) polls `http://127.0.0.1:<port>/api/health` and the Vite root for up to 40 s each and prints the addresses; exits with code 1 if either does not answer.
Options: `-BackendPort` (8000), `-FrontendPort` (5173), `-NoScheduler`, `-NoFrontendDev` (API only; then the dashboard is `http://127.0.0.1:<BackendPort>` from `frontend\dist`).

`stop.ps1` kills the pids in `.pids.json` with `taskkill /T /F` (takes the reload child and npm's node child along), then kills anything still listening on the two ports. It is safe to run when nothing is running; `-Quiet` suppresses output.

When changes show up by themselves: backend edits (about a few seconds for the API to reload) and frontend edits (hot reload). Restart (run `start.ps1` again) after: a new dependency, a new database table or a setting read at startup, a changed `vite.config.js`, a changed scheduler job, or an environment variable. A change to parsing or label rules also needs `CODE_VERSION` bumped (section 6).

### 4.3 Dev preview without background jobs

Project convention: run uvicorn with `IPO_NO_SCHEDULER=1` on port 8011 so collectors and analysis do not run while testing, e.g. (PowerShell) `$env:IPO_NO_SCHEDULER='1'; backend/.venv/Scripts/python.exe -m uvicorn app.main:app --app-dir backend --port 8011`. Port 8011 is a convention from CLAUDE.md, not a script option; `start.ps1 -NoScheduler -BackendPort 8011` is the scripted equivalent. The scheduler jobs, when enabled (from `lifespan` in `main.py`): analysis every 10 min (first run 45 s after start, skipped by `IPO_NO_ANALYSIS`), calendar `tick` every 5 min, peer prices every 30 min (first run 90 s after start), subscription every 1 min. On start `mark_stale_runs` clears analysis runs left "running" by a previous process.

### 4.4 Logs and data

`data\logs\backend.log`, `backend.err.log`, `frontend.log`, `frontend.err.log` (written by `start.ps1`). Database: `data\ipo.db` (SQLite, opened by the API; no database service). Every changed NSE response is kept as evidence under `data\snapshots\`.

### 4.5 Checking a change in the browser

After any change the running app must show it (project rule). With `start.ps1` running, open :5173, hard-reload if you rebuilt `dist`, look at the page, and report what you saw. For the first-time setup, see README.md (venv, pip installs, optional OCR packages `rapidocr-onnxruntime pypdfium2`, `npm install; npm run build`).

---

## 5. Test suite map

Run: `cd backend; .venv/Scripts/python.exe -m pytest -q` (293 tests collected on 11 Dec 2026). All must pass before reporting done. There are **no frontend tests**; the UI is checked by looking at it in the browser, and by the backend tests that pin every number the UI prints. Tests use real saved NSE responses and real prospectus wordings (`backend/tests/fixtures/`), per the rule below.

| Test file (tests) | What it covers |
|---|---|
| `test_phase1.py` (11) | NSE price/date parsing, mainboard-only filter, detail parsing (Integris), upsert never wipes known values, snapshot kept only when changed, status and timetable, weekend skipping, polite client gap, API `/api/ipos` tabs, detail and 404, `/api/health` stale flag |
| `test_phase2.py` (22) | subscription parsing and storage, polling windows, collectors with a fake client, alerts, subscription/odds API |
| `test_close_time.py` (3) | issue open until 5 pm IST on closing day, date-only judging for other days, India time not server clock (`services.status_of`) |
| `test_odds.py` (10) | allotment odds engine against the worked example in plan.md 6.4 (price 500, lot 30) |
| `test_planner.py` (15) | signal rules and the planner (plan.md 17.3 examples) |
| `test_history.py` (5) | past-subscription parsing, base rates, market trend labels, rank; signal shows market and rank without changing its answer |
| `test_backtest.py` (2), `test_verdict_backtest.py` (10) | demand-rule back-test; verdict back-test (labels, groups, too-few handling) |
| `test_technicals_news.py` (5) | indicators blank until enough days, RSI, lock-ins from allotment, candle acceptance, news feed matching and clear warning terms |
| `test_anchors.py` (3), `test_anchor_job.py` (4) | anchor allocation tables from stored OCR boxes; read once per file and version, retries, API table |
| `test_calc.py` (3) | the merged `skills/scripts/calc.py` regression (synthetic numbers) |
| `test_phase3_parse.py` (26) | statement parser against real Integris pages (hand-keyed expected values) |
| `test_phase3_pipeline.py` (22) | safe zip extraction, idempotent storage, failure handling, checklist scoring, `/analysis` API |
| `test_phase3_worker.py` (2) | worker trusts the page checker only when finished; calc gets only confirmed figures |
| `test_textchecks.py` (10) | rule-based text checks (wordings from real prospectuses) |
| `test_offer.py` (6), `test_board_proceeds_layouts.py` (7) | offer reader (issue details, contingent liabilities, ESOP, peer table wordings); board and proceeds layouts, including ones that must stay unread |
| `test_phase7.py` (21) | peer P/E summary, lender KPIs, statement headers that stack months over years |
| `test_valuation_7a.py` (15) | valuation must agree with printed EPS; cost of goods read whole; impossible working-capital days never shown |
| `test_performance.py` (3) | margins and summary, performance flags with the figure, lender and loss cases |
| `test_fin_extra.py` (4), `test_fin_more.py` (19) | KPI table and management's reasons (7d); per-share series, printed gross profit, revenue splits that add up, KPI layouts, wrapped rows (7e) |
| `test_lender_checks.py` (6) | lender checks and their report flags |
| `test_industry.py` (3), `test_industry_demand.py` (3) | industry tags; same-industry demand view |
| `test_peer_prices.py` (6) | Yahoo quote parsing and storage for peers |
| `test_risks.py` (5), `test_risk_extra.py` (21) | risk-factor table (8a); litigation, related parties, suppliers, approvals, board, directors, auditor readers (8b to 8e) and their flags |
| `test_report.py` (9) | flag engine, section report cards, verdict rules |

Mapping from UI area to tests: Home/Detail header and key bar -> phase1, close_time; Subscription and Your chances -> phase2, odds; Report card and verdict -> report, lender_checks, risk_extra; Health check and evidence -> phase3_*, textchecks; Financials and Valuation -> phase3_parse, phase7, valuation_7a, performance, fin_extra, fin_more, offer, board_proceeds_layouts; Peers -> phase7, offer, peer_prices; Industry demand -> industry, industry_demand; Risks -> risks, risk_extra; Technicals, Price, News -> technicals_news, history; Anchors -> anchors, anchor_job; Plan and Settings -> planner; Past IPOs -> history, backtest, verdict_backtest.

---

## 6. Process rules

1. **Never show a guess.** An unreadable number shows "not readable" with the page, or nothing. Hide a figure rather than risk a wrong one. (Section 2.1.)
2. **Plain words for retail investors.** Pages compare and explain; they never say buy or avoid. Only the Verdict (rule-based, with the rules printed) speaks in those terms, and it is off in public mode.
3. **Hand check every new reader** against the printed prospectus page for several issues, and record it in `phase3/handcheck.md` (dated sections, e.g. "Phase 7e: Financials list (10 Dec 2026)"). The first check sampled 55 facts (5 per stored prospectus, seeded random draw) and compared row label, period column and value by hand against the printed text; the plan's exit test was at least 95% correct (54 of 55 passed). Add a test for each layout seen, **including one that must stay unread**.
4. **Bump `CODE_VERSION`** in `backend/analysis/pipeline.py` (currently `"8-6"`) whenever parsing or label rules change. A document is analysed once per `(document, CODE_VERSION)`; changing the version re-analyses every document.
5. **Do not get around exchange blocking.** NSE `quote-equity` returns 403 without browser cookies; we do not work around it. Use the polite client (`collectors/http.py`, 2.5 s gap between requests, retries).
6. **Nothing is committed until the owner asks.**
7. **Documentation travels with the code.** Update the matching `docs/` file in the same change (CLAUDE.md "Documentation"). Each feature entry states: purpose; inputs and where they come from; the calculation (formula, constants, rounding, units); output fields (API shape); how it is displayed; when it is hidden or "not readable"; the tests that cover it; and the date. `plan.md` holds decisions and status; `docs/` holds how it works today. Change a formula or threshold in code and the doc in the same edit.
8. **Edit narrowly.** Two sessions may edit `plan.md` and `Financials.jsx` at the same time: never rewrite whole files.
9. **Phase 0 evidence** (`phase0/`): `sources.md` (every data source tested, what works, what is blocked or restricted), `report.md` (laptop check, rules check, Ollama benchmark), `bench_ollama.py`. Findings that still bind: BSE APIs are blocked and dropped; Chittorgarh may be used for personal cross-checks only (its terms bar public/commercial use), so the public version must not depend on it; NSE's redistribution terms must be checked before any public version.

---

## 7. Oddities noticed while reading the code

These are facts about the code as it stands, not changes made.

- `src/accounts.css` is imported in `main.jsx` and contains account/sign-in styles (`.me-btn`, `.code-in`) that no JSX file uses; only `.linkbtn` from that file is used (by Detail/Financials). Apparent leftover from a removed accounts feature.
- `Detail.jsx` Timeline takes "today" from `new Date().toISOString()`, the UTC date, while the rest of the app talks IST. Between 00:00 and 05:30 IST the highlighted current step can lag a day.
- `Modal` and `peek` (ui.jsx, api.js) and `GLOSSARY.verified` / `GLOSSARY.status` are defined but not used by the files read.
- `Detail.jsx` also keeps `const tabs = TABS` (an alias, no per-status tab hiding).
- The Settings page is not in the main navigation.
- ~~`render.yaml` did not set `IPO_PUBLIC_MODE`~~ Fixed 11 Dec 2026: `render.yaml` now sets `IPO_PUBLIC_MODE=1`, so a Render deployment hides the verdict. (Original note: set it if that is not intended (the verdict is "switched off in public mode until a legal opinion is in").)
- `netlify.toml` still contains the placeholder `YOUR-RENDER-URL`; and `/api/refresh` is local-only, so on Netlify the status pill is a non-clickable label.
- `.claude/launch.json` runs the API on port 8000 only (no frontend, no `--reload`); port 8011 for dev preview is a convention, not configured anywhere.
- `backend/requirements.txt` has no pytest and no OCR packages; README's one-time install line adds them separately.
- `docs/README.md` is referenced by CLAUDE.md but did not exist when this file was written (other docs in the series may still be in progress).
- Probabilities and money are formatted with `Math.round` in some places and `toFixed` in others (`pct` rounds a 0 to 1 value to a whole percent; subscription multiples use 2 decimals, 0 from 100x). Do not "unify" them without checking each screen.

---

## 8. Definition of done for a new feature

Tick every box before telling the owner it is finished.

- [ ] **Purpose and rule check.** The feature compares or explains in plain words, never says buy or avoid, and never shows a guess. Every figure that may be unreadable has a "not readable"/dash path with a reason (and the page when there is one).
- [ ] **Reader or calculation is in the right layer.** Parsing in `backend/analysis/`, derived views in `backend/engines/`, route in `backend/app/main.py`, display in `frontend/src` (the client only formats; it does not invent numbers). Constants that decide a colour or flag are named, printed beside the result, and written in the doc.
- [ ] **`CODE_VERSION` bumped** in `backend/analysis/pipeline.py` if parsing or label rules changed.
- [ ] **Hand check done** against the printed prospectus page for several issues, results recorded in `phase3/handcheck.md` with the date.
- [ ] **Tests added**: one per layout or wording seen, one that must stay unread, one for each calculation edge (empty, loss-making, missing page). Fixtures are real responses or real wordings. `cd backend; .venv/Scripts/python.exe -m pytest -q` passes in full.
- [ ] **Frontend wired**: new URL called through `useApi` (with a sensible `interval`), loading shown with `Skeleton`, errors with `ErrorBox`, empty state with `Empty`/muted text, numbers through the shared formatters, terms explained through `GLOSSARY`, charts with `role="img"` and an `aria-label`, works in light and dark and on a narrow screen. New route or tab added to `router.js`/`TABS` and, if it is a report section, to the `TAB` map in `Report.jsx`.
- [ ] **Running app checked.** With `scripts\start.ps1` running (restart it if the change needs one: new dependency, table, startup setting, scheduler job, `vite.config.js` or environment variable), open http://127.0.0.1:5173, look at the page, and note what you saw. Run `npm run build` in `frontend/` to confirm the production bundle builds; reload the browser to drop the old bundle.
- [ ] **Docs updated in the same change**: the matching `docs/NN-*.md` (purpose, inputs and sources, exact formula/constants/rounding/units, API output fields, how displayed, when hidden or "not readable", tests, date), plus the route/tab/test tables in this file, and `docs/README.md` / the CLAUDE.md table if a new doc file was added. `plan.md` status updated narrowly.
- [ ] **Deploy settings considered**: any new environment variable is documented in section 3 and, if the Render host needs it, added to `render.yaml`; any new `/api` path works through the Netlify rewrite.
- [ ] **Nothing committed.** Leave the changes in the working tree; commit only when the owner asks.
