# IPO-AI

**An analysis-first dashboard for Indian mainboard IPOs.** Most IPO sites show you the price band and the subscription number. IPO-AI reads the prospectus (the RHP) and shows you everything an issue is made of: the money going in and out, the financials, the valuation against the company's own peers, the risks, who the anchor investors are, and your real chance of allotment, in plain words.

> **Not investment advice.** IPO-AI is a research and education tool. It is not a SEBI-registered investment adviser or research analyst. Nothing it shows is a recommendation to buy, sell, apply for or avoid any security. Figures are read automatically from public documents and public market data and can be wrong, late or incomplete; check them against the prospectus page the app points to before you act. IPOs are risky and you can lose money. Past issues say nothing certain about future ones. You alone are responsible for your decisions; consult a registered adviser if you need advice.

## What it does

| You want to know | What IPO-AI shows |
|---|---|
| What is open, coming, closed or listed? | An IPO calendar with price band, lot size, dates and live subscription by category (retail, non-institutional, QIB). |
| Is this a good business? | Revenue, profit and margin history, growth and CAGR, return ratios, cost shares, cash cycle and a plain-words health check, each figure tied to its prospectus page. |
| Is it expensive? | P/E, P/B and P/S at the top of the price band, checked against the profit per share the prospectus prints, then compared with the listed peers the company names (with delayed live peer prices). |
| Where is the money going? | Fresh issue versus offer for sale, use of proceeds, what insiders paid recently, share pledges, contingent liabilities and employee share options. |
| What could go wrong? | Risk factors sorted by weight, red flags from the text, and a lender-specific check for banks and NBFCs. |
| Who is backing it? | Anchor investors and their lock-ins, read from the exchange letter (OCR optional). |
| Will I get shares? | Allotment chances per category, using lot sizes, quotas and the applications seen so far. |
| How did similar issues do? | Demand and listing results of past issues in the same industry, price indicators, and lock-in dates. |
| What do I do with my money? | "Plan my money": enter a budget and your demat accounts, get a plan of lots per issue. A tracker for the applications you made. |

Every issue page has tabs: Overview, Financials, Peers, Risks, Technicals, News, Your chances, Health check, Anchors, Documents.

## Principles

- **Never show a guess.** If a number cannot be read from the prospectus it says "not readable" and names the page, or shows nothing. A hidden figure is better than a wrong one.
- **Plain words for retail investors.** Pages compare and explain; they do not tell you what to do. The optional rule-based Verdict is switched off in public deployments (`IPO_PUBLIC_MODE=1`).
- **Every number is checkable.** Each figure points back to the prospectus page it came from.
- **Polite to the exchanges.** One request every 2.5 seconds with retries, and no attempt to get around blocking.
- **No AI model needed to calculate.** The readers, checks and scores are plain code with tests; nothing is invented by a language model.

## Quick start (Windows, PowerShell)

```powershell
# one time
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt pytest
# optional: free OCR for the scanned anchor-investor letters (about 100 MB)
backend/.venv/Scripts/python.exe -m pip install rapidocr-onnxruntime pypdfium2
cd frontend; npm install; npm run build; cd ..

# every day
backend/.venv/Scripts/python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. The server refreshes the IPO list by itself (hourly when an issue is open or opens within 7 days, otherwise every 6 hours) while it is running.

**Development:** `powershell -File scripts\start.ps1` starts the API on :8000 (auto-reload) and the dashboard on :5173 (hot reload); `scripts\stop.ps1` stops both. Logs are in `data/logs/`. Run tests with `cd backend; .venv/Scripts/python.exe -m pytest -q`.

## Configuration

| Variable | Effect |
|---|---|
| `IPO_PUBLIC_MODE=1` | Hides the Verdict, its log and its back-tests. Use this for any public deployment. |
| `IPO_NO_ANALYSIS=1` | Skips the heavy prospectus analysis job (for small cloud hosts). |
| `IPO_NO_SCHEDULER=1` | Disables all background collectors (useful while testing). |
| `IPO_TELEGRAM_TOKEN`, `IPO_TELEGRAM_CHAT_ID` | Turn on Telegram alerts ("opens today", "last day" with latest subscription), once per IPO. Off unless both are set. |

## How it is built

FastAPI and SQLite on the backend (collectors, prospectus readers, calculation engines), React and Vite on the frontend, no external database. Data comes from NSE, SEBI and exchange filings, and delayed quotes from Yahoo Finance for peer prices.

| Path | What |
|---|---|
| `backend/collectors` | NSE and market-data fetching and parsing |
| `backend/analysis` | Prospectus readers, checklist, text checks, anchor reader |
| `backend/engines` | Financials, valuation, peers, odds, signal, planner, report cards |
| `backend/app` | API routes, database, scheduler |
| `frontend/src` | The dashboard |
| `docs/` | How everything is built, calculated and works |
| `phase3/handcheck.md` | Readers hand-checked against printed prospectus pages |

## Documentation

Start at [docs/README.md](docs/README.md). The five guides cover architecture and data, the analysis pipeline, financials and valuation, odds, signal and planner, and the frontend and operations, each with formulas, constants and tests. [plan.md](plan.md) holds the roadmap and decisions.

## Data sources and limits

Prospectus data is read from public SEBI and exchange documents. Peer prices are delayed Yahoo Finance quotes. Grey-market premium, when you type one in, is shown as an unofficial figure for information only and is never used in any check, signal, plan or verdict. Parsing prospectuses is hard, so each reader is hand-checked against printed pages and hides what it cannot read. Respect the terms of the sites the collectors use, and keep the request pace polite.

## Status

Under active development by one person. Built so far: calendar and subscription, prospectus readers, financials, valuation and peers, risk checks, anchors, allotment odds, planner, history and back-tests. See [plan.md](plan.md) for what is next.

## License

No licence has been chosen yet, so all rights are reserved for now.
