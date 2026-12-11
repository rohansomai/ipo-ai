from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from app import services

IST = ZoneInfo("Asia/Kolkata")
ROW = {"open_date": "2026-12-09", "close_date": "2026-12-11", "listing_date": "2026-12-16"}


def at(day, hh, mm):
    return datetime(2026, 12, day, hh, mm, tzinfo=IST).astimezone(timezone.utc)


def test_the_issue_is_open_until_five_pm_on_the_closing_day_and_closed_from_then():
    d = date(2026, 12, 11)
    assert services.status_of(ROW, d, now=at(11, 9, 0)) == "open"
    assert services.status_of(ROW, d, now=at(11, 16, 59)) == "open"
    assert services.status_of(ROW, d, now=at(11, 17, 0)) == "closed"
    assert services.status_of(ROW, d, now=at(11, 23, 59)) == "closed"


def test_days_before_the_close_and_dates_for_other_days_are_judged_by_date_only():
    assert services.status_of(ROW, date(2026, 12, 10), now=at(10, 18, 0)) == "open"            # a day before: still open after 5 pm
    assert services.status_of(ROW, date(2026, 12, 11), now=at(12, 1, 0)) == "open"             # asked about the 11th from the 12th: by date, as before
    assert services.status_of(ROW, date(2026, 12, 12), now=at(12, 1, 0)) == "closed"
    assert services.status_of(ROW, date(2026, 12, 16), now=at(16, 10, 0)) == "listed"


def test_the_close_time_follows_india_time_not_the_servers_clock():
    d = date(2026, 12, 11)
    utc_1130 = datetime(2026, 12, 11, 11, 30, tzinfo=timezone.utc)      # 5:00 pm IST
    assert services.status_of(ROW, d, now=utc_1130) == "closed"
    assert services.status_of(ROW, d, now=datetime(2026, 12, 11, 11, 29, tzinfo=timezone.utc)) == "open"
