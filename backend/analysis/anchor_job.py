"""Read stored anchor letters with OCR and keep the investor table. One letter per call; the OCR runs in a worker
process (analysis.anchors) with the project's Python, so a crash or a missing OCR package never takes the server down.
A letter is read once per file hash and ANCHOR_VERSION, with up to MAX_ATTEMPTS tries."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from collectors.nse import now_iso

ANCHOR_VERSION = "1"                  # bump when the table parser changes: letters are then read again
MAX_ATTEMPTS = 3
TIMEOUT_S = 600
BACKEND = Path(__file__).resolve().parents[1]


def pending(conn):
    """Symbols whose stored anchor file has not been read at this version (and has not failed too often)."""
    rows = conn.execute(
        "SELECT f.symbol FROM anchor_file f LEFT JOIN anchor_read r ON r.symbol=f.symbol "
        "WHERE r.symbol IS NULL OR r.sha256<>f.sha256 OR r.version<>? "
        "   OR (r.status='failed' AND r.attempts<?) ORDER BY f.fetched_at DESC", (ANCHOR_VERSION, MAX_ATTEMPTS)).fetchall()
    return [r["symbol"] for r in rows]


def run_ocr(path, runner=None):
    runner = runner or subprocess.run
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "anchor.json")
        p = runner([sys.executable, "-X", "utf8", "-m", "analysis.anchors", str(path), out], cwd=str(BACKEND),
                   capture_output=True, text=True, encoding="utf-8", env=dict(os.environ, PYTHONUTF8="1"), timeout=TIMEOUT_S)
        if p.returncode != 0:
            raise RuntimeError((p.stderr or p.stdout or "the OCR worker failed")[-400:])
        with open(out, encoding="utf-8") as f:
            return json.load(f)


def store(conn, symbol, sha, result):
    """Replace this issue's investor table with a parsed letter, in one transaction."""
    rows = result["rows"]
    msg = (f"{len(rows)} investors; their shares add up to the {result['total_shares']:,} the letter states"
           if result["ok"] else
           f"{len(rows)} investors read, but their shares ({result['sum_shares']:,}) do not match the total the letter "
           f"states ({result['total_shares']:,})" if result["total_shares"] else
           f"{len(rows)} investors read, but the letter's total could not be read to check them")
    with conn:
        conn.execute("DELETE FROM anchor_investor WHERE symbol=?", (symbol,))
        conn.executemany("INSERT INTO anchor_investor(symbol, position, serial, name, shares, pct_of_anchor, price, amount) "
                         "VALUES (?,?,?,?,?,?,?,?)",
                         [(symbol, i + 1, r["serial"], r["name"], r["shares"], r["pct_of_anchor"], r["price"], r["amount"])
                          for i, r in enumerate(rows)])
        conn.execute("INSERT OR REPLACE INTO anchor_read(symbol, sha256, version, status, attempts, ok, total_shares, sum_shares, "
                     "price, message, read_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                     (symbol, sha, ANCHOR_VERSION, "done", _attempts(conn, symbol, sha) + 1, int(bool(result["ok"])),
                      result["total_shares"], result["sum_shares"], result["price"], msg, now_iso()))
    return msg


def _attempts(conn, symbol, sha):
    r = conn.execute("SELECT attempts FROM anchor_read WHERE symbol=? AND sha256=? AND version=?",
                     (symbol, sha, ANCHOR_VERSION)).fetchone()
    return r["attempts"] if r else 0


def read_one(conn, symbol, runner=None):
    f = conn.execute("SELECT sha256, path FROM anchor_file WHERE symbol=?", (symbol,)).fetchone()
    try:
        return store(conn, symbol, f["sha256"], run_ocr(f["path"], runner))
    except Exception as e:
        with conn:
            conn.execute("INSERT OR REPLACE INTO anchor_read(symbol, sha256, version, status, attempts, message, read_at) "
                         "VALUES (?,?,?,?,?,?,?)", (symbol, f["sha256"], ANCHOR_VERSION, "failed",
                                                    _attempts(conn, symbol, f["sha256"]) + 1, str(e)[:400], now_iso()))
        raise
