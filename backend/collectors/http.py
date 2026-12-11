"""Polite HTTP client: one request at a time per host, a minimum gap between requests, retries with back-off.

The exchanges block clients that hit them too often, and a blocked collector means no data on the last
bidding day. So the gap is a hard floor, not a suggestion.
"""
import hashlib
import threading
import time
from datetime import datetime, timezone

import httpx

from app.db import SNAPSHOT_DIR

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/130.0 Safari/537.36")


class FetchError(Exception):
    pass


class PoliteClient:
    def __init__(self, min_gap_seconds=2.5, timeout=25.0, retries=3, sleep=time.sleep, clock=time.monotonic):
        self.min_gap = min_gap_seconds
        self.retries = retries
        self._sleep, self._clock = sleep, clock
        self._last = {}
        self._lock = threading.Lock()     # one request at a time, across every thread
        self._http = httpx.Client(timeout=timeout, follow_redirects=True, headers={"User-Agent": UA})

    def get(self, url, referer=None, accept="application/json"):
        with self._lock:
            return self._get(url, referer, accept)

    def _get(self, url, referer, accept):
        host = httpx.URL(url).host
        last_err = None
        for attempt in range(self.retries):
            wait = self.min_gap - (self._clock() - self._last.get(host, -1e9))
            if wait > 0:
                self._sleep(wait)
            self._last[host] = self._clock()
            headers = {"Accept": accept}
            if referer:
                headers["Referer"] = referer
            try:
                r = self._http.get(url, headers=headers)
                if r.status_code == 200:
                    return r.content
                last_err = f"HTTP {r.status_code}"
                if r.status_code in (403, 404):      # blocked or missing: retrying will not help
                    break
            except httpx.HTTPError as e:
                last_err = f"{type(e).__name__}: {e}"
            self._sleep(2 ** (attempt + 1))
        raise FetchError(f"{url}: {last_err}")


def save_snapshot(conn, source, url, body: bytes, now=None):
    """Record every fetch; keep the raw file only when the content changed since the last fetch of this URL."""
    now = now or datetime.now(timezone.utc).isoformat(timespec="seconds")
    sha = hashlib.sha256(body).hexdigest()
    prev = conn.execute("SELECT sha256 FROM snapshot WHERE url=? ORDER BY id DESC LIMIT 1", (url,)).fetchone()
    changed = prev is None or prev["sha256"] != sha
    raw_path = None
    if changed:
        d = SNAPSHOT_DIR / source
        d.mkdir(parents=True, exist_ok=True)
        stamp = now.replace(":", "").replace("-", "")[:15]
        p = d / f"{stamp}_{sha[:8]}.json"
        p.write_bytes(body)
        raw_path = str(p)
    cur = conn.execute(
        "INSERT INTO snapshot(source,url,fetched_at,sha256,raw_path,changed) VALUES (?,?,?,?,?,?)",
        (source, url, now, sha, raw_path, int(changed)))
    conn.commit()
    return cur.lastrowid, changed


_shared = None
_shared_guard = threading.Lock()


def shared_client() -> PoliteClient:
    """The one client the whole app uses, so the minimum gap to NSE holds even when two jobs overlap."""
    global _shared
    with _shared_guard:
        if _shared is None:
            _shared = PoliteClient()
        return _shared
