"""How past issues in the same industry were received: subscription and what they did on listing. The industry of each past issue comes from
a hand-kept seed file (analysis/industry_seed.csv), since NSE publishes none; only issues in that file are counted, and the page says how
many. This is context about the industry's recent reception, not a forecast."""
import csv
from pathlib import Path

SEED = Path(__file__).resolve().parent.parent / "analysis" / "industry_seed.csv"


def load_seed(path=SEED):
    try:
        with open(path, encoding="utf-8", newline="") as f:
            return {r["symbol"].strip().upper(): {"industry": r["industry"].strip(), "source": (r.get("source") or "").strip()} for r in csv.DictReader(f)}
    except OSError:
        return {}


def _x(subs, key):
    r = subs.get(key)
    return round(r[1] / r[0], 1) if r and r[0] else None


def industry_demand(conn, tag, exclude=None, limit=10, seed=None):
    """Past issues tagged `tag` in the seed file, newest first, with subscription and listing results; plus a summary over those that listed."""
    seed = load_seed() if seed is None else seed
    syms = [s for s, v in seed.items() if v["industry"] == tag and s != (exclude or "").upper()]
    if not tag or tag == "Other" or not syms:
        return {"status": "none", "industry": tag, "tagged_total": len([1 for v in seed.values()])}
    q = ",".join("?" * len(syms))
    base = conn.execute(f"SELECT i.symbol, i.company, i.open_date, i.listing_date, i.issue_price, l.list_open, l.d21_close FROM hist_ipo i "
                        f"LEFT JOIN hist_listing l USING(symbol, open_date) WHERE i.symbol IN ({q}) AND i.listing_date IS NOT NULL "
                        "ORDER BY i.listing_date DESC LIMIT ?", (*syms, limit)).fetchall()
    out = []
    for r in base:
        subs = {}
        for s in conn.execute("SELECT key, shares_offered, shares_bid FROM hist_sub WHERE symbol=? AND open_date=?", (r["symbol"], r["open_date"])):
            subs[s["key"]] = (s["shares_offered"], s["shares_bid"])
        gain = round((r["list_open"] / r["issue_price"] - 1) * 100, 1) if r["list_open"] and r["issue_price"] else None
        g21 = round((r["d21_close"] / r["issue_price"] - 1) * 100, 1) if r["d21_close"] and r["issue_price"] else None
        out.append({"symbol": r["symbol"], "company": r["company"], "listed": r["listing_date"], "issue_price": r["issue_price"],
                    "listing_gain_pct": gain, "gain_21d_pct": g21, "total_x": _x(subs, "total"), "retail_x": _x(subs, "retail"), "qib_x": _x(subs, "qib")})
    gains = [o["listing_gain_pct"] for o in out if o["listing_gain_pct"] is not None]
    totals = [o["total_x"] for o in out if o["total_x"] is not None]
    summary = {"n": len(out), "with_listing": len(gains), "avg_listing_gain_pct": round(sum(gains) / len(gains), 1) if gains else None,
               "positive": sum(1 for g in gains if g > 0), "avg_total_x": round(sum(totals) / len(totals), 1) if totals else None}
    thin = len(out) < 3
    return {"status": "thin" if thin else "ok", "industry": tag, "issues": out, "summary": summary, "tagged_total": len(seed)}
