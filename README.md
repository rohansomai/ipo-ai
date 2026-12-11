# IPO-AI

Dashboard for Indian mainboard IPOs. Plan: [plan.md](plan.md). Phase 0 findings: [phase0/](phase0/).

## Run it (Windows, PowerShell, from this folder)

```powershell
# one time
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install pypdf pdfplumber httpx pytest fastapi "uvicorn[standard]" apscheduler tzdata
# optional, free OCR for the scanned anchor-investor letters (about 100 MB); without it the letter is only linked
backend/.venv/Scripts/python.exe -m pip install rapidocr-onnxruntime pypdfium2
cd frontend; npm install; npm run build; cd ..

# every day
backend/.venv/Scripts/python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. The server refreshes the IPO list by itself (hourly when an issue is open or opens within 7 days, otherwise every 6 hours). It only refreshes while it is running and the laptop is awake.

## Development: start and stop everything

```powershell
powershell -File scripts\start.ps1   # API on :8000 (auto-reload) + dashboard on :5173 (hot reload)
powershell -File scripts\stop.ps1
```

Open http://127.0.0.1:5173 while developing. Logs: `data/logs/`.

## Tests

```powershell
cd backend; .venv/Scripts/python.exe -m pytest -q
```

## Where things are

| Path | What |
|---|---|
| `backend/app` | API, database, derived fields |
| `backend/collectors` | NSE fetching and parsing (polite client: 2.5 s between requests, retries) |
| `backend/skills` | the five analysis skills and their shared scripts (used from Phase 3) |
| `frontend` | React dashboard |
| `data/ipo.db`, `data/snapshots/` | the database and every changed NSE response, kept as evidence |

## Telegram alerts (optional, off by default)

Alerts are sent only when both variables are set before starting the server:

```powershell
$env:IPO_TELEGRAM_TOKEN = "<token from @BotFather>"
$env:IPO_TELEGRAM_CHAT_ID = "<your chat id>"
```

Two alerts exist: "opens today" and "last day" (with the latest subscription). Each is sent once per IPO.
