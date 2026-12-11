"""Headlines about an issue's company from a public news RSS feed: headline, source, date and link, nothing else.

No sentiment score is computed (a score from headlines would be a guess). A headline raises a flag only when it contains one of a short list of
clear terms, and the flag shows the matched phrase. The feed address is the one set in NEWS_FEED below; its terms of use have NOT been checked
(docs/dashboard-review.md section 6), so only headlines and links are kept and the page links back to the source.
"""
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote

from collectors.peer_prices import _tokens

NEWS_FEED = "https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"
STALE_HOURS = 6
WINDOW_DAYS = 365

# clear terms only. (pattern, severity): a Concern is an official action; a Watch is an allegation or event a headline may only mention
TERMS = [(r"\bsebi\s+(?:order|bars?|bans?|penalt\w+|penalis\w+)", "concern"), (r"\barrest\w*", "concern"), (r"\bmoney[- ]laundering", "concern"),
         (r"\binsolvency", "concern"), (r"\bdefaulted\b|\bloan default", "concern"),
         (r"\bfraud\w*", "watch"), (r"\bprobe\w*", "watch"), (r"\braid\w*", "watch"), (r"\bscam\b", "watch"), (r"\bshow[- ]cause", "watch"),
         (r"\bresign(?:s|ation|ed)\b|\bquits\b", "watch"), (r"\bpenalt(?:y|ies)\b", "watch"), (r"\btax notice", "watch")]


def parse_feed(body):
    """RSS bytes -> [{title, url, source, published (ISO UTC or None)}]. Malformed items are skipped."""
    out = []
    for it in ET.fromstring(body).iter("item"):
        title, link = (it.findtext("title") or "").strip(), (it.findtext("link") or "").strip()
        if not title or not link:
            continue
        pub = None
        try:
            pub = parsedate_to_datetime(it.findtext("pubDate")).astimezone(timezone.utc).isoformat(timespec="seconds")
        except (TypeError, ValueError):
            pass
        src = it.find("source")
        out.append({"title": title, "url": link, "source": (src.text if src is not None and src.text else None), "published": pub})
    return out


def about_company(title, company):
    """True when the headline names the company: its first distinctive word must appear, so a loosely matched story is dropped."""
    toks = sorted(_tokens(company), key=lambda w: company.lower().find(w))
    return bool(toks) and toks[0] in re.sub(r"[^a-z0-9 ]", "", title.lower())


def match_terms(title):
    for pat, sev in TERMS:
        m = re.search(pat, title, re.I)
        if m:
            return m.group(0).lower(), sev
    return None


def refresh(conn, client, symbol, company, now=None):
    """Fetch the feed for one company and store the headlines that name it. Returns (ok, message)."""
    now = now or datetime.now(timezone.utc)
    url = NEWS_FEED.format(q=quote(f'"{company}"'))
    try:
        items = [i for i in parse_feed(client.get(url, accept="application/rss+xml, text/xml")) if about_company(i["title"], company)]
        ok, msg = True, f"{len(items)} headlines"
    except Exception as e:                      # noqa: BLE001 - a failed feed must not break the page
        items, ok, msg = [], False, f"{type(e).__name__}: {e}"[:200]
    stamp = now.isoformat(timespec="seconds")
    for i in items:
        conn.execute("INSERT OR IGNORE INTO news_item(symbol, url, title, source, published, fetched_at) VALUES(?,?,?,?,?,?)",
                     (symbol, i["url"], i["title"], i["source"], i["published"], stamp))
    conn.execute("INSERT OR REPLACE INTO news_fetch(symbol, fetched_at, ok, message, feed) VALUES(?,?,?,?,?)", (symbol, stamp, int(ok), msg, "Google News RSS"))
    conn.commit()
    return ok, msg


def is_stale(conn, symbol, now=None):
    row = conn.execute("SELECT fetched_at FROM news_fetch WHERE symbol=?", (symbol,)).fetchone()
    if not row:
        return True
    return ((now or datetime.now(timezone.utc)) - datetime.fromisoformat(row["fetched_at"])) > timedelta(hours=STALE_HOURS)


def summary(conn, symbol, now=None):
    """What the News tab and the News section read: {available, count, items, flags, fetched_at, feed, reason}."""
    now = now or datetime.now(timezone.utc)
    f = conn.execute("SELECT fetched_at, ok, message, feed FROM news_fetch WHERE symbol=?", (symbol,)).fetchone()
    if not f:
        return {"available": False, "reason": "Headlines have not been collected for this issue yet."}
    since = (now - timedelta(days=WINDOW_DAYS)).isoformat()
    rows = conn.execute("SELECT url, title, source, published FROM news_item WHERE symbol=? AND COALESCE(published, fetched_at) >= ? "
                        "ORDER BY COALESCE(published, fetched_at) DESC", (symbol, since)).fetchall()
    if not f["ok"] and not rows:
        return {"available": False, "reason": f"The news feed could not be read ({f['message']})."}
    items, flags = [], []
    for r in rows:
        hit = match_terms(r["title"])
        d = {"title": r["title"], "url": r["url"], "source": r["source"] or "unknown", "date": (r["published"] or "")[:10] or "undated",
             "term": hit[0] if hit else None, "severity": hit[1] if hit else None}
        items.append(d)
        if hit:
            flags.append(d)
    return {"available": True, "count": len(items), "items": items, "flags": flags, "fetched_at": f["fetched_at"], "feed": f["feed"],
            "last_ok": bool(f["ok"]),
            "note": "Headlines only, from a public news feed, newest first. Flags appear only when a headline contains a clear term such as "
                    "fraud, probe, SEBI order, raid or resignation, and the matched word is shown. There is no sentiment score, and a headline "
                    "can be about something else with the same words: open it before relying on it."}
