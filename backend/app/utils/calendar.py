"""Delivery dates skip Sundays and holidays. The time to accept an order counts working hours only."""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.core.config import get_settings


def is_working_day(day: date) -> bool:
    return day.weekday() != 6 and day.isoformat() not in get_settings().holidays.split(",")


def add_working_days(start: date, days: int) -> date:
    """Tuesday + 2 = Thursday. Tuesday + 5 = Monday, because Sunday is skipped."""
    day = start
    while days > 0:
        day += timedelta(days=1)
        if is_working_day(day):
            days -= 1
    return day


def add_working_hours(start: datetime, hours: float) -> datetime:
    """Working time is Monday to Saturday, 9:00 to 18:00 in India by default."""
    s = get_settings()
    zone = ZoneInfo(s.business_timezone)
    now, left = start.astimezone(zone), timedelta(hours=hours)
    while True:
        opens = datetime.combine(now.date(), time(s.work_day_start), zone)
        closes = datetime.combine(now.date(), time(s.work_day_end), zone)
        now = max(now, opens)
        if is_working_day(now.date()) and now < closes:
            if now + left <= closes:
                return now + left
            left -= closes - now
        now = datetime.combine(now.date() + timedelta(days=1), time(s.work_day_start), zone)
