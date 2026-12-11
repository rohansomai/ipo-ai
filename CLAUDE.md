# IPO-AI

Dashboard for Indian mainboard IPOs, built analysis-first: users see every detail of an issue, not only subscription. Backend FastAPI + SQLite (`backend/`, venv at `backend/.venv`), frontend React/Vite (`frontend/`, hash routes such as `#/ipo/MILEGEARS/peers`). Plan and decisions: `plan.md`. Hand checks against printed prospectus pages: `phase3/handcheck.md`. Run and test commands: `README.md`.

## Rules that matter

- **Never show a guess.** A number that cannot be read shows "not readable" with the page, or nothing. Hide a figure rather than risk a wrong one (valuation, peer prices, industry tags all follow this).
- **Plain words for retail investors.** The pages compare and explain; they never say buy or avoid (the Verdict, Phase 11, reads them).
- **Hand check every new reader** against the printed page for several issues and record it in `phase3/handcheck.md`; add a test for each layout seen, including one that must stay unread.
- **Do not get around exchange blocking.** NSE `quote-equity` returns 403 without browser cookies; we do not work around it. Use the polite client (`collectors/http.py`, 2.5 s gap).
- **Nothing is committed until the owner asks.**
- **Document every feature in `docs/` in the same change that builds it.** A feature is not done until its doc says how it is built, how every figure is calculated (formula, constants, units, when it is hidden) and how it works end to end. See "Documentation" below.

## Documentation (`docs/`)

Start at [docs/README.md](docs/README.md) (index and feature-to-file map). One file per area:

| File | Covers |
|---|---|
| `docs/01-architecture-and-data.md` | system overview, DB tables, API routes, collectors, scheduler, alerts, start/stop |
| `docs/02-analysis-pipeline.md` | prospectus pipeline, every reader, checklist, text checks, anchors, skills scripts |
| `docs/03-financials-valuation-peers.md` | financials, valuation, peers, industry demand, lender checks, technicals, history |
| `docs/04-signal-odds-planner-report.md` | signal, allotment odds, planner, flags, report card, verdict backtest, alerts rules |
| `docs/05-frontend-and-operations.md` | frontend pages/tabs, formatting, build/deploy, tests map, process rules |
| `docs/dashboard-review.md` | earlier review and proposal (history, not current spec) |

**Rule for every new feature or changed calculation:** update the matching file above (or add `docs/NN-<area>.md` and list it in `docs/README.md` and the table here). Each feature entry must state: purpose; inputs and where they come from; the calculation (exact formula, constants, rounding, units); output fields (API shape); how it is displayed; when it is hidden or "not readable"; the tests that cover it; and the date. Change a formula or threshold in code and the doc in the same edit, never later. `plan.md` holds decisions and status; `docs/` holds how it actually works today (checked against the code).

## How the pieces fit

- Prospectus text comes from `data/ipos/<slug>/work/doc*/.pages_cache.json`. Readers live in `backend/analysis/` (`offer.py`: offer details, contingent liabilities, ESOP, peer table; `industry.py`: industry tags). Bump `CODE_VERSION` in `analysis/pipeline.py` whenever parsing or label rules change, so every document is re-analysed.
- Derived views for the API are in `backend/engines/` (`financials.py`: valuation and peer view, `industry_demand.py`, `signal.py`); routes are in `backend/app/main.py`.
- Peer prices: `collectors/peer_prices.py` (Yahoo Finance delayed quotes, refreshed every 30 min by the scheduler for issues not yet listed; tables `peer_ticker`, `peer_price`, `peer_trend`).
- Past-issue industry labels: `backend/analysis/industry_seed.csv`, hand-kept; add rows to widen the same-industry demand view.
- Frontend: `frontend/src/pages/Detail.jsx` holds the IPO page tabs; components in `frontend/src/components/`.

## Working notes

- Tests: `cd backend; .venv/Scripts/python.exe -m pytest -q` (all must pass before reporting done, and the matching `docs/` file must be updated).
- Rebuild the frontend with `npm run build` in `frontend/`; the server serves `frontend/dist`, and a hash-only navigation keeps the old bundle, so reload the page.
- Dev preview: `IPO_NO_SCHEDULER=1` with uvicorn on port 8011 so background jobs do not run while testing.
- Two sessions may edit `plan.md` and `Financials.jsx` at the same time: edit narrowly, never rewrite whole files.

## Start, stop and live changes

- **Start everything:** `powershell -File scripts\start.ps1` starts the API on http://127.0.0.1:8000 (auto-reloads when a file in `backend\` is saved) and the React dev server on http://127.0.0.1:5173 (hot reload; this is the address to open while developing). The database is the SQLite file `data\ipo.db`, opened by the API, so there is no separate database service. Options: `-NoScheduler` (no background collectors), `-NoFrontendDev` (API only, serves `frontend\dist`), `-BackendPort`, `-FrontendPort`.
- **Stop everything:** `powershell -File scripts\stop.ps1` (safe when nothing is running). `start.ps1` also stops any earlier copy first, so running it again is a restart. Logs are in `data\logs\`.
- **After every change, make sure the running app shows it, so the developer never has to stop and start the project by hand.** With the start script running, backend and frontend edits appear by themselves (give the API a few seconds to reload). If the app is not running, run `scripts\start.ps1`. Restart it (run `start.ps1` again) when a change is not picked up by reload: a new dependency, a new database table or setting read at startup, a changed `vite.config.js`, a changed scheduler job, or an environment variable. Then check the page in the browser and say what you saw.
- Reload is by file watch: a change to parsing or label rules still needs `CODE_VERSION` bumped to re-analyse documents (see above).

