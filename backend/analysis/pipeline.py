"""Download a prospectus, run the worker process on it, store the facts and results.

Everything that touches the network, the disk layout and the database lives here; reading the PDF does not.
Re-runs are idempotent: a document (by hash) is analysed once per CODE_VERSION.
"""
import hashlib
import io
import json
import os
import subprocess
import sys
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from analysis import progress
from app.db import DATA
from collectors.http import FetchError
from collectors.nse import REFERER, now_iso

CODE_VERSION = "8-6"                 # bump when parsing or label rules change: documents are then re-analysed
MAX_ZIP_BYTES = 120 * 1024 * 1024
MAX_PDF_BYTES = 400 * 1024 * 1024     # guards against a zip bomb
WORKER_TIMEOUT_S = 1800
MAX_ATTEMPTS = 3
DOWNLOAD_PAUSE_HOURS = 6         # after MAX_ATTEMPTS failed downloads, wait this long before trying the link again
BACKEND = Path(__file__).resolve().parents[1]


def issue_dir(symbol):
    return DATA / "ipos" / symbol.lower()


# ---------------------------------------------------------------- download
def extract_rhp_pdf(zip_bytes, dest: Path):
    """Write the prospectus PDF from NSE's zip to `dest`. NSE zips hold the RHP and sometimes a GID: take the largest
    PDF. Member names are never used as paths (no zip-slip) and the size is capped."""
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        pdfs = [i for i in z.infolist() if i.filename.lower().endswith(".pdf") and not i.is_dir()]
        if not pdfs:
            raise ValueError("the zip holds no PDF")
        info = max(pdfs, key=lambda i: i.file_size)
        if info.file_size > MAX_PDF_BYTES:
            raise ValueError("the PDF inside the zip is too large")
        part = dest.with_suffix(".part")
        h, n = hashlib.sha256(), 0
        try:
            with z.open(info) as src, open(part, "wb") as out:
                head = src.read(5)
                if not head.startswith(b"%PDF"):
                    raise ValueError("the largest file in the zip is not a PDF")
                out.write(head)
                h.update(head)
                n = len(head)
                while chunk := src.read(1 << 20):
                    n += len(chunk)
                    if n > MAX_PDF_BYTES:
                        raise ValueError("the PDF inside the zip is too large")
                    h.update(chunk)
                    out.write(chunk)
        except BaseException:
            part.unlink(missing_ok=True)             # after the file is closed: Windows cannot delete an open file
            raise
        os.replace(part, dest)
    return h.hexdigest(), n


def ensure_document(conn, client, symbol):
    """The stored RHP for this issue's current link, downloading it if it is new. Returns the document row."""
    row = conn.execute("SELECT rhp_url FROM ipo WHERE symbol=?", (symbol,)).fetchone()
    if not row or not row["rhp_url"]:
        raise FetchError(f"{symbol}: no prospectus link yet")
    url = row["rhp_url"]
    doc = conn.execute("SELECT * FROM document WHERE symbol=? AND kind='rhp' AND url=? ORDER BY id DESC LIMIT 1",
                       (symbol, url)).fetchone()
    if doc and Path(doc["path"]).exists():
        return doc
    try:
        body = client.get(url, referer=REFERER, accept="*/*")
        if len(body) > MAX_ZIP_BYTES:
            raise FetchError(f"{symbol}: prospectus download too large ({len(body)} bytes)")
        d = issue_dir(symbol) / "rhp"
        d.mkdir(parents=True, exist_ok=True)
        dest = d / "rhp.pdf"
        sha, size = extract_rhp_pdf(body, dest)
    except Exception as e:                                      # noqa: BLE001 - counted, then re-raised
        conn.execute("INSERT INTO download_failure(symbol, url, attempts, last_at, message) VALUES (?,?,1,?,?) "
                     "ON CONFLICT(symbol, url) DO UPDATE SET attempts=attempts+1, last_at=excluded.last_at, message=excluded.message",
                     (symbol, url, now_iso(), str(e)[:300]))
        conn.commit()
        raise
    conn.execute("DELETE FROM download_failure WHERE symbol=? AND url=?", (symbol, url))
    # a changed document (an updated RHP at the same address) gets its own row, so older runs keep their evidence
    final = d / f"rhp_{sha[:10]}.pdf"
    os.replace(dest, final)
    conn.execute("INSERT OR IGNORE INTO document(symbol, kind, url, sha256, path, size_bytes, fetched_at) VALUES (?,?,?,?,?,?,?)",
                 (symbol, "rhp", url, sha, str(final), size, now_iso()))
    # the same file re-posted at a new address: point the stored document at it, so it is not analysed again
    conn.execute("UPDATE document SET url=? WHERE symbol=? AND kind='rhp' AND sha256=?", (url, symbol, sha))
    conn.commit()
    return conn.execute("SELECT * FROM document WHERE symbol=? AND kind='rhp' AND sha256=?", (symbol, sha)).fetchone()


# ---------------------------------------------------------------- analysis
def mark_stale_runs(conn):
    """A restart can leave a run marked 'running'. Mark it failed so it is retried."""
    conn.execute("UPDATE analysis_run SET status='failed', message='interrupted by a restart', finished_at=? WHERE status='running'",
                 (now_iso(),))
    conn.commit()


def download_paused(conn, symbol, url):
    """True after MAX_ATTEMPTS failed downloads of this link, for DOWNLOAD_PAUSE_HOURS since the last one."""
    f = conn.execute("SELECT attempts, last_at FROM download_failure WHERE symbol=? AND url=?", (symbol, url)).fetchone()
    if not f or f["attempts"] < MAX_ATTEMPTS:
        return False
    return datetime.now(timezone.utc) - datetime.fromisoformat(f["last_at"]) < timedelta(hours=DOWNLOAD_PAUSE_HOURS)


def needs_analysis(conn, symbol):
    """True when this issue has a prospectus link but no finished run at this code version, and fewer than
    MAX_ATTEMPTS failures at it."""
    ipo = conn.execute("SELECT rhp_url FROM ipo WHERE symbol=?", (symbol,)).fetchone()
    if not ipo or not ipo["rhp_url"]:
        return False
    docs = [r["id"] for r in conn.execute("SELECT id FROM document WHERE symbol=? AND kind='rhp' AND url=?", (symbol, ipo["rhp_url"]))]
    if not docs:
        return not download_paused(conn, symbol, ipo["rhp_url"])
    q = ",".join("?" * len(docs))
    done = conn.execute(f"SELECT 1 FROM analysis_run WHERE document_id IN ({q}) AND code_version=? AND status IN ('done','empty')",
                        (*docs, CODE_VERSION)).fetchone()
    if done:
        return False
    failed = conn.execute(f"SELECT COUNT(*) FROM analysis_run WHERE document_id IN ({q}) AND code_version=? AND status='failed'",
                          (*docs, CODE_VERSION)).fetchone()[0]
    return failed < MAX_ATTEMPTS


def run_worker(pdf, work, company, runner=None):
    """Run the worker process and return its result.json as a dict."""
    runner = runner or subprocess.run
    env = dict(os.environ, PYTHONUTF8="1")
    p = runner([sys.executable, "-X", "utf8", "-m", "analysis.worker", str(pdf), str(work), company], cwd=str(BACKEND),
               capture_output=True, text=True, encoding="utf-8", env=env, timeout=WORKER_TIMEOUT_S)
    if p.returncode != 0:
        raise RuntimeError("worker failed: " + (p.stderr or p.stdout)[-400:])
    return json.loads((Path(work) / "result.json").read_text(encoding="utf-8"))


def ingest(conn, run_id, result):
    """Store a worker result for a run in one transaction, replacing anything the run already held."""
    with conn:
        conn.execute("DELETE FROM fact WHERE run_id=?", (run_id,))
        conn.execute("DELETE FROM text_check WHERE run_id=?", (run_id,))
        conn.executemany("INSERT INTO text_check(run_id, id, colour, value_text, reason, evidence_json, data_json) VALUES (?,?,?,?,?,?,?)",
                         [(run_id, t["id"], t.get("colour"), t.get("value_text"), t.get("reason"), json.dumps(t.get("evidence") or []),
                           json.dumps(t["data"]) if t.get("data") is not None else None)
                          for t in result.get("text_checks") or []])
        conn.execute("DELETE FROM metric_result WHERE run_id=?", (run_id,))
        conn.executemany(
            "INSERT INTO fact(run_id, metric, period, value, unit, page, quote, col, verified, verify_msg) VALUES (?,?,?,?,?,?,?,?,?,?)",
            [(run_id, f["metric"], f["period"], f["value"], f.get("unit"), f["page"], f["quote"], f.get("col"),
              f["verified"], f.get("verify_msg")) for f in result["facts"]])
        res = result.get("results") or {}
        rows = []
        for name, by_period in (res.get("ratios") or {}).items():
            for period, text in by_period.items():
                rows.append((run_id, name, period, text, None))
        for name, flag in (res.get("flags") or {}).items():
            rows.append((run_id, name, "", None, flag))
        conn.executemany("INSERT OR REPLACE INTO metric_result(run_id, name, period, value_text, flag) VALUES (?,?,?,?,?)", rows)
        # a run that read no figures is 'empty': finished (not retried until the code changes) but nothing to show
        status = "done" if result["facts"] else "empty"
        conn.execute("UPDATE analysis_run SET status=?, finished_at=?, basis=?, unit=?, periods_json=?, warnings_json=?, "
                     "pages_json=?, page_count=?, message=?, sector=?, stages_json=? WHERE id=?",
                     (status, now_iso(), json.dumps(result.get("basis")), result.get("unit"), json.dumps(result.get("periods")),
                      json.dumps(result.get("warnings")), json.dumps(result.get("pages")), result.get("page_count"),
                      f"{len(result['facts'])} facts", result.get("sector") or "general", json.dumps(result.get("timings") or {}), run_id))


def analyze(conn, client, symbol, runner=None):
    """Download if needed, analyse, store. Returns the run id. Raises on failure after recording it."""
    progress.set_stage(symbol, "downloading")
    doc = ensure_document(conn, client, symbol)
    finished = conn.execute("SELECT id FROM analysis_run WHERE document_id=? AND code_version=? AND status IN ('done','empty') "
                            "ORDER BY id DESC LIMIT 1", (doc["id"], CODE_VERSION)).fetchone()
    if finished:                                                # the same file seen before (e.g. re-posted at a new address)
        return finished["id"]
    company = conn.execute("SELECT company FROM ipo WHERE symbol=?", (symbol,)).fetchone()["company"]
    cur = conn.execute("INSERT INTO analysis_run(symbol, document_id, code_version, status, started_at) VALUES (?,?,?,?,?)",
                       (symbol, doc["id"], CODE_VERSION, "running", now_iso()))
    run_id = cur.lastrowid
    conn.commit()
    try:
        work = issue_dir(symbol) / "work" / f"doc{doc['id']}"        # one page-text cache per document
        progress.set_stage(symbol, "reading")
        result = run_worker(doc["path"], work, company, runner)
        progress.set_stage(symbol, "saving")
        ingest(conn, run_id, result)
    except Exception as e:                                      # noqa: BLE001 - recorded, shown on the dashboard
        conn.execute("UPDATE analysis_run SET status='failed', message=?, finished_at=? WHERE id=?",
                     (f"{type(e).__name__}: {e}"[:500], now_iso(), run_id))
        conn.commit()
        raise
    return run_id
