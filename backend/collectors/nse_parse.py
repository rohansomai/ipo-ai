"""Pure parsing of NSE IPO JSON into our fields. No network here, so it is easy to test with saved responses.

Board filter (checked on real responses on 8 Dec 2026):
  current issues : series == "EQ" is mainboard, "SME" is SME
  upcoming issues: series == "Equity" is mainboard; "SME" and "Debt" are not
  past issues    : securityType == "Equity" is mainboard; "SME", "DEBT", "InvIT", "REIT" are not
"""
import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

NUM = re.compile(r"\d[\d,]*\.?\d*")


def parse_date(s):
    """'08-Dec-2026' / '08-DEC-2026' -> '2026-12-08'. Returns None for '-', empty or unparseable text."""
    if not s or not str(s).strip() or str(s).strip() == "-":
        return None
    try:
        return datetime.strptime(str(s).strip()[:11], "%d-%b-%Y").date().isoformat()
    except ValueError:
        return None


def parse_price(s):
    """'Rs 450 to Rs.473' -> (450.0, 473.0); 'Rs.114' -> (114.0, 114.0); unknown -> (None, None)."""
    nums = [float(n.replace(",", "")) for n in NUM.findall(s or "")]
    nums = [n for n in nums if n > 0]
    if not nums:
        return None, None
    return min(nums), max(nums)


def _int(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def _row(company, symbol, board, open_d, close_d, price_text, issue_type, shares, status, listing=None):
    lo, hi = parse_price(price_text)
    return {"symbol": symbol, "company": company, "board": board,
            "open_date": parse_date(open_d), "close_date": parse_date(close_d), "listing_date": parse_date(listing),
            "price_floor": lo, "price_cap": hi, "price_text": price_text,
            "issue_type": issue_type, "issue_shares": _int(shares), "nse_status": status}


def _parse_issues(rows, series):
    return [_row(r["companyName"], r["symbol"], "mainboard", r.get("issueStartDate"), r.get("issueEndDate"),
                 r.get("issuePrice"), r.get("issueType"), r.get("issueSize"), r.get("status"))
            for r in rows if r.get("series") == series and r.get("symbol")]


def parse_current(rows):
    return _parse_issues(rows, "EQ")


def parse_upcoming(rows):
    return _parse_issues(rows, "Equity")


def parse_past(rows):
    out = []
    for r in rows:
        if r.get("securityType") != "Equity" or not r.get("symbol"):
            continue
        out.append(_row(r["company"], r["symbol"], "mainboard", r.get("ipoStartDate"), r.get("ipoEndDate"),
                        r.get("priceRange"), r.get("issueType"), None, "Closed", listing=r.get("listingDate")))
    return out


def _first_number(text):
    m = re.search(r"\d[\d,]*", text or "")
    return int(m.group(0).replace(",", "")) if m else None


def parse_detail(d):
    """Fields from /api/ipo-detail 'issueInfo'. Missing fields are simply absent."""
    info = {}
    for it in (d.get("issueInfo") or {}).get("dataList", []):
        t, v = (it.get("title") or "").strip(), (it.get("value") or "")
        if t:
            info[t] = str(v).strip().strip('"')
    out = {}
    lot = _first_number(info.get("Bid Lot")) or _first_number(info.get("Minimum Order Quantity"))
    if lot:
        out["lot_size"] = lot
    if info.get("Name of the Registrar"):
        out["registrar"] = info["Name of the Registrar"]
    if info.get("Book Running Lead Managers"):
        out["lead_managers"] = info["Book Running Lead Managers"]
    m = re.match(r"(\d{2}-\w{3}-\d{4}) \(upto ([^)]+)\)", info.get("Cut-off time for UPI Mandate Confirmation", ""))
    if m:
        out["upi_cutoff"] = f"{parse_date(m.group(1))} {m.group(2)}"
    if info.get("Issue Size"):
        out["issue_size_text"] = info["Issue Size"]
    for key, field in (("Red Herring Prospectus", "rhp_url"), ("Anchor Allocation Report", "anchor_url")):
        if info.get(key, "").startswith("http"):
            out[field] = info[key]
    return out


# ---------------------------------------------------------------- subscription (NSE + BSE combined feed)
SUB_KEYS = {"1": "qib", "2": "nii", "2.1": "bnii", "2.2": "snii", "3": "retail", "3(a)": "retail_cutoff",
            "3(b)": "retail_price_bids"}
UPDATE_RE = re.compile(r"(\d{1,2}-[A-Za-z]{3}-\d{4})\s+(\d{1,2}:\d{2}(?::\d{2})?)")


def _share_count(v):
    """'7001924', '1.3044572E7' -> int; '' / None -> None."""
    if v is None or str(v).strip() == "":
        return None
    try:
        return int(round(float(v)))
    except ValueError:
        return None


def parse_update_time(text):
    """'Updated as on 08-Dec-2026 16:09:00' (IST, no zone given) -> UTC ISO string, or None."""
    m = UPDATE_RE.search(text or "")
    if not m:
        return None
    fmt = "%d-%b-%Y %H:%M:%S" if m.group(2).count(":") == 2 else "%d-%b-%Y %H:%M"
    try:
        ist = datetime.strptime(f"{m.group(1)} {m.group(2)}", fmt).replace(tzinfo=ZoneInfo("Asia/Kolkata"))
    except ValueError:
        return None
    return ist.astimezone(timezone.utc).isoformat(timespec="seconds")


def _reserved_key(category):
    """'Employees' -> employee, 'Shareholders' / 'Shareholder Reservation' -> shareholder, 'Policy Holders' -> policyholder."""
    c = (category or "").lower()
    if "employee" in c:
        return "employee"
    if re.search(r"share\s*holder", c):
        return "shareholder"
    if re.search(r"policy\s*holder", c):
        return "policyholder"
    return None


def parse_subscription(data):
    """The 'ipo-active-category' response -> {'observed_at', 'source_text', 'rows': [...]} or None if empty.

    Row ids in the feed: 1 QIB (1(a)-(d) are splits), 2 all NII, 2.1 big NII (> Rs 10 lakh),
    2.2 small NII (Rs 2-10 lakh), 3 Retail, 3(a) cut-off bids, 3(b) price bids, no id = Total.
    Reserved quotas (employees, shareholders, policyholders) follow as 4, 5, ...: their number varies, so they are
    found by name.
    Blank numbers mean 'not applicable', so they become None, never 0.
    """
    data = data if isinstance(data, dict) else {}
    rows = []
    for r in data.get("dataList") or []:
        sr = r.get("srNo")
        key = SUB_KEYS.get(sr) or ("total" if sr is None and (r.get("category") or "").strip().lower() == "total" else None)
        if key is None and sr and re.fullmatch(r"\d+", sr):      # reserved quotas: their row number varies by issue
            key = _reserved_key(r.get("category"))
        if key is None:                              # header row, or a split such as 1(a) that we do not store
            continue
        rows.append({"sr_no": sr or "total", "key": key, "category_text": r.get("category"),
                     "shares_offered": _share_count(r.get("noOfShareOffered")),
                     "shares_bid": _share_count(r.get("noOfSharesBid"))})
    observed = parse_update_time(data.get("updateTime"))
    if not rows or not observed:
        return None
    return {"observed_at": observed, "source_text": data.get("updateTime"), "rows": rows}
