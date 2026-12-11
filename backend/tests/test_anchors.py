"""Anchor allocation tables, parsed from stored OCR boxes of two real NSE letters (no OCR needed to run)."""
import json
from pathlib import Path

from analysis.anchors import parse_boxes

FIX = Path(__file__).parent / "fixtures"


def boxes(name):
    return json.loads((FIX / f"anchor_{name}_boxes.json").read_text(encoding="utf-8"))


def test_gujarat_victory_rows_add_up_to_the_stated_total():
    r = parse_boxes(boxes("gujvictory"))
    assert r["ok"] and r["total_shares"] == 5550000 and r["price"] == 152
    assert len(r["rows"]) == 7 and [x["serial"] for x in r["rows"]] == [str(i) for i in range(1, 8)]
    first = r["rows"][0]
    assert first["shares"] == 986860 and first["amount"] == 150002720 and first["pct_of_anchor"] == 17.78
    # names wrap downward over two or three lines; a lone "7" inside a name is not a serial
    assert first["name"] == "Nippon India Equity Opportunities AIF - Scheme 7"
    assert r["rows"][3]["name"] == "Ashika Global Finance Private Limited"


def test_rows_split_over_two_lines_are_still_found():
    # Mehta: "3. ASHIKA GLOBAL FINANCE 208,620 11.08 240" / "PRIVATELIMITED 50,068,800" -- the amount is on the
    # next line, which reading line by line missed (2 of 8 rows lost)
    r = parse_boxes(boxes("mehtahitec"))
    assert r["ok"] and len(r["rows"]) == 8 and r["missing_shares"] == 0
    assert r["rows"][2]["shares"] == 208620 and r["rows"][2]["amount"] == 50068800
    assert all(x["shares"] * x["price"] == x["amount"] for x in r["rows"])


def _box(page, y, x, text):
    return {"page": page, "x0": x, "x1": x + 10 * len(text), "y0": y, "y1": y + 20, "text": text}


def test_repeated_scheme_table_is_not_counted_twice_and_no_total_is_never_ok():
    letter = [_box(1, 10, 10, "finalized allocation of 10,000 Equity Shares in the following manner"),
              _box(1, 100, 10, "1."), _box(1, 100, 60, "A Fund"), _box(1, 100, 400, "6,000"), _box(1, 100, 500, "10"), _box(1, 100, 600, "60,000"),
              _box(1, 130, 10, "2."), _box(1, 130, 60, "B Fund"), _box(1, 130, 400, "4,000"), _box(1, 130, 500, "10"), _box(1, 130, 600, "40,000"),
              _box(1, 300, 10, "1."), _box(1, 300, 60, "A Fund"), _box(1, 300, 400, "6,000"), _box(1, 300, 500, "10"), _box(1, 300, 600, "60,000")]
    r = parse_boxes(letter)
    assert r["ok"] and [x["name"] for x in r["rows"]] == ["A Fund", "B Fund"]
    assert parse_boxes(letter[1:])["ok"] is False                 # without the stated total nothing is trusted
