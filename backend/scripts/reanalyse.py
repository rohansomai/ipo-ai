"""Re-read every prospectus whose analysis is older than analysis.pipeline.CODE_VERSION. Run from anywhere:
    backend/.venv/Scripts/python.exe backend/scripts/reanalyse.py
Slow (about a minute per prospectus) and memory-heavy: run it in the background, not in a short command."""
import os, sys, time
BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)
os.chdir(BACKEND)
from app import db
from analysis import pipeline

conn = db.connect()
for s in [r["symbol"] for r in conn.execute("SELECT symbol FROM ipo ORDER BY symbol")]:
    try:
        if not pipeline.needs_analysis(conn, s):
            print(s, "skip", flush=True)
            continue
        t = time.time()
        rid = pipeline.analyze(conn, None, s)
        print(s, "done run", rid, round(time.time() - t), "s", flush=True)
    except Exception as e:
        print(s, "FAILED", str(e)[:200], flush=True)
print("ALL DONE", flush=True)
