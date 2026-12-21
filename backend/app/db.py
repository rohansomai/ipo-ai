"""SQLite store. Plain sqlite3 (standard library): no extra dependency, one file you can open with any viewer."""
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
DB_PATH = DATA / "ipo.db"
SNAPSHOT_DIR = DATA / "snapshots"

SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshot (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source TEXT NOT NULL, url TEXT NOT NULL, fetched_at TEXT NOT NULL,
  sha256 TEXT NOT NULL, raw_path TEXT, changed INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_snapshot_url ON snapshot(url, id);

CREATE TABLE IF NOT EXISTS ipo (
  symbol TEXT PRIMARY KEY, company TEXT NOT NULL, board TEXT NOT NULL,
  open_date TEXT, close_date TEXT, listing_date TEXT,
  price_floor REAL, price_cap REAL, price_text TEXT,
  issue_type TEXT, issue_shares INTEGER, lot_size INTEGER,
  registrar TEXT, lead_managers TEXT, upi_cutoff TEXT, issue_size_text TEXT,
  rhp_url TEXT, anchor_url TEXT, nse_status TEXT,
  first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
  detail_fetched_at TEXT, source_snapshot_id INTEGER, detail_snapshot_id INTEGER
);

CREATE TABLE IF NOT EXISTS collector_run (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL, started_at TEXT NOT NULL, finished_at TEXT,
  ok INTEGER, rows INTEGER, message TEXT
);
CREATE INDEX IF NOT EXISTS ix_run_name ON collector_run(name, id);

CREATE TABLE IF NOT EXISTS subscription_obs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  symbol TEXT NOT NULL,
  observed_at TEXT NOT NULL,          -- when NSE says the figures were produced (UTC ISO)
  source_text TEXT,                   -- NSE's own words, e.g. 'Updated as on 08-Dec-2026 16:09:00'
  fetched_at TEXT NOT NULL,           -- when we fetched it (UTC ISO)
  snapshot_id INTEGER,
  UNIQUE(symbol, observed_at)
);
CREATE INDEX IF NOT EXISTS ix_obs_symbol ON subscription_obs(symbol, observed_at);

CREATE TABLE IF NOT EXISTS subscription_row (
  obs_id INTEGER NOT NULL REFERENCES subscription_obs(id),
  sr_no TEXT NOT NULL,                -- NSE row id: '1', '2.1', '3(a)', 'total'
  key TEXT NOT NULL,                  -- our name: qib, snii, bnii, retail, total, ...
  category_text TEXT,
  shares_offered INTEGER,
  shares_bid INTEGER,
  PRIMARY KEY (obs_id, sr_no)
);

CREATE TABLE IF NOT EXISTS anchor_file (
  symbol TEXT PRIMARY KEY, url TEXT NOT NULL, fetched_at TEXT NOT NULL,
  sha256 TEXT NOT NULL, path TEXT NOT NULL, size_bytes INTEGER NOT NULL, note TEXT
);

-- the anchor letter read with OCR: one row per issue, for the file with this hash at this parser version
CREATE TABLE IF NOT EXISTS anchor_read (
  symbol TEXT PRIMARY KEY, sha256 TEXT NOT NULL, version TEXT NOT NULL,
  status TEXT NOT NULL,                -- done | failed
  attempts INTEGER NOT NULL DEFAULT 0,
  ok INTEGER,                          -- 1 when the rows add up exactly to the total the letter states
  total_shares INTEGER, sum_shares INTEGER, price REAL, message TEXT, read_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS anchor_investor (
  symbol TEXT NOT NULL, position INTEGER NOT NULL, serial TEXT, name TEXT,
  shares INTEGER NOT NULL, pct_of_anchor REAL, price REAL, amount INTEGER,
  PRIMARY KEY (symbol, position)
);

CREATE TABLE IF NOT EXISTS alert_sent (
  symbol TEXT NOT NULL, kind TEXT NOT NULL, sent_at TEXT NOT NULL,
  PRIMARY KEY (symbol, kind)
);

CREATE TABLE IF NOT EXISTS download_failure (       -- prospectus downloads that failed, so one bad link cannot block the queue
  symbol TEXT NOT NULL, url TEXT NOT NULL, attempts INTEGER NOT NULL, last_at TEXT NOT NULL, message TEXT,
  PRIMARY KEY (symbol, url)
);

CREATE TABLE IF NOT EXISTS document (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  symbol TEXT NOT NULL, kind TEXT NOT NULL,            -- kind: rhp
  url TEXT NOT NULL, sha256 TEXT NOT NULL, path TEXT NOT NULL, size_bytes INTEGER NOT NULL,
  fetched_at TEXT NOT NULL,
  UNIQUE(symbol, kind, sha256)
);

CREATE TABLE IF NOT EXISTS analysis_run (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  symbol TEXT NOT NULL, document_id INTEGER NOT NULL REFERENCES document(id),
  code_version TEXT NOT NULL,                          -- bump in analysis/pipeline.py to re-run old documents
  status TEXT NOT NULL,                                -- running | done | empty (read nothing) | failed
  message TEXT, basis TEXT, unit TEXT, periods_json TEXT, warnings_json TEXT, pages_json TEXT, page_count INTEGER,
  sector TEXT,                                         -- general | bank_nbfc
  started_at TEXT NOT NULL, finished_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_run_symbol ON analysis_run(symbol, id);

CREATE TABLE IF NOT EXISTS fact (
  run_id INTEGER NOT NULL REFERENCES analysis_run(id),
  metric TEXT NOT NULL, period TEXT NOT NULL, value REAL, unit TEXT,
  page INTEGER NOT NULL, quote TEXT NOT NULL, col INTEGER,
  verified INTEGER NOT NULL, verify_msg TEXT
);
CREATE INDEX IF NOT EXISTS ix_fact_run ON fact(run_id, metric, period);

CREATE TABLE IF NOT EXISTS text_check (             -- checklist items read from the prospectus text by rules (analysis/textchecks.py)
  run_id INTEGER NOT NULL REFERENCES analysis_run(id),
  id TEXT NOT NULL, colour TEXT, value_text TEXT, reason TEXT, evidence_json TEXT NOT NULL, data_json TEXT,
  PRIMARY KEY (run_id, id)
);

CREATE TABLE IF NOT EXISTS hist_ipo (                -- every mainboard issue NSE lists (collectors/history.py)
  symbol TEXT NOT NULL, open_date TEXT NOT NULL, company TEXT, close_date TEXT, listing_date TEXT, issue_price REAL, issue_type TEXT,
  PRIMARY KEY (symbol, open_date)
);
CREATE TABLE IF NOT EXISTS hist_sub (                -- final subscription by category for past issues
  symbol TEXT NOT NULL, open_date TEXT NOT NULL, key TEXT NOT NULL, shares_offered REAL, shares_bid REAL,
  PRIMARY KEY (symbol, open_date, key)
);
CREATE TABLE IF NOT EXISTS hist_sub_miss (           -- past issues whose subscription could not be read, so they are not retried every run
  symbol TEXT NOT NULL, open_date TEXT NOT NULL, reason TEXT, PRIMARY KEY (symbol, open_date)
);
CREATE TABLE IF NOT EXISTS hist_listing (            -- first-day open and later closes (Yahoo), as trading-day closes after listing
  symbol TEXT NOT NULL, open_date TEXT NOT NULL, list_open REAL, d1_close REAL, d5_close REAL, d21_close REAL, d63_close REAL,
  days_seen INTEGER, PRIMARY KEY (symbol, open_date)
);
CREATE TABLE IF NOT EXISTS hist_listing_miss (symbol TEXT NOT NULL, open_date TEXT NOT NULL, reason TEXT, PRIMARY KEY (symbol, open_date));
CREATE TABLE IF NOT EXISTS signal_log (              -- the signal as it stood, written whenever it changes, so it can be reviewed after listing
  id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT NOT NULL, logged_at TEXT NOT NULL, code TEXT NOT NULL, label TEXT NOT NULL,
  quality INTEGER, retail_x REAL, qib_x REAL, closed INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_signal_log ON signal_log(symbol, id);
CREATE TABLE IF NOT EXISTS index_daily (index_name TEXT NOT NULL, day TEXT NOT NULL, close REAL NOT NULL, PRIMARY KEY (index_name, day));

CREATE TABLE IF NOT EXISTS peer_ticker (            -- peer company name (normalised) -> exchange symbol, found once by search (collectors/peer_prices.py)
  name_norm TEXT PRIMARY KEY, name TEXT, symbol TEXT, shortname TEXT, resolved_at TEXT NOT NULL, status TEXT NOT NULL   -- ok | none
);
CREATE TABLE IF NOT EXISTS peer_price (               -- latest delayed price of a peer, refreshed by the scheduler
  symbol TEXT PRIMARY KEY, price REAL, prev_close REAL, market_time TEXT, fetched_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS peer_trend (               -- 3-month price and volume trend of a peer, from the same fetch as peer_price
  symbol TEXT PRIMARY KEY, ret_1m REAL, ret_3m REAL, vol_ratio REAL, days INTEGER, fetched_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS price_daily (            -- daily candles of an issue after it lists (collectors/listed_price.py, Yahoo, delayed)
  symbol TEXT NOT NULL, day TEXT NOT NULL, open REAL, high REAL, low REAL, close REAL NOT NULL, volume REAL,
  PRIMARY KEY (symbol, day)
);
CREATE TABLE IF NOT EXISTS price_fetch (symbol TEXT PRIMARY KEY, fetched_at TEXT NOT NULL, ok INTEGER NOT NULL, message TEXT);

CREATE TABLE IF NOT EXISTS news_item (               -- headlines only, with source, date and link (collectors/news.py)
  symbol TEXT NOT NULL, url TEXT NOT NULL, title TEXT NOT NULL, source TEXT, published TEXT, fetched_at TEXT NOT NULL,
  PRIMARY KEY (symbol, url)
);
CREATE TABLE IF NOT EXISTS news_fetch (symbol TEXT PRIMARY KEY, fetched_at TEXT NOT NULL, ok INTEGER NOT NULL, message TEXT, feed TEXT);

CREATE TABLE IF NOT EXISTS gmp_obs (                  -- unofficial grey-market premium readings typed in by the owner (engines/gmp.py); information only
  id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT NOT NULL, gmp_rs REAL NOT NULL, source TEXT NOT NULL,
  observed_at TEXT NOT NULL, entered_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_gmp_obs ON gmp_obs(symbol, observed_at);

CREATE TABLE IF NOT EXISTS verdict_log (             -- the verdict as it stood, written when it changes, with the flags that fired
  id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT NOT NULL, logged_at TEXT NOT NULL, headline TEXT NOT NULL,
  long_view TEXT, listing_view TEXT, coverage INTEGER, fired_json TEXT
);
CREATE INDEX IF NOT EXISTS ix_verdict_log ON verdict_log(symbol, id);

CREATE TABLE IF NOT EXISTS metric_result (
  run_id INTEGER NOT NULL REFERENCES analysis_run(id),
  name TEXT NOT NULL,                                  -- calc.py's metric name
  period TEXT NOT NULL,                                -- a period label, or '' for the flag on the latest full year
  value_text TEXT, flag TEXT,
  PRIMARY KEY (run_id, name, period)
);
"""


def _add_columns(conn):
    """Columns added after a table was first created (CREATE TABLE IF NOT EXISTS does not add them)."""
    have = {r[1] for r in conn.execute("PRAGMA table_info(analysis_run)")}
    if "sector" not in have:
        conn.execute("ALTER TABLE analysis_run ADD COLUMN sector TEXT")
    if "stages_json" not in have:
        conn.execute("ALTER TABLE analysis_run ADD COLUMN stages_json TEXT")
    if "data_json" not in {r[1] for r in conn.execute("PRAGMA table_info(text_check)")}:
        conn.execute("ALTER TABLE text_check ADD COLUMN data_json TEXT")


def connect(path=None):
    p = Path(path) if path else DB_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    _add_columns(conn)
    return conn
