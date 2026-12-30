"""Timestamps are stored in UTC. Business dates ("Saturday", "tomorrow") use Asia/Kolkata."""
from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

from app.core.config import get_settings


def utcnow() -> datetime:
    return datetime.now(UTC)


def business_today() -> date:
    return datetime.now(ZoneInfo(get_settings().business_timezone)).date()


def month_key() -> str:
    """The calendar month used for agent spending limits, for example '2026-12'."""
    return business_today().strftime("%Y-%m")


def business_date(moment: datetime) -> date:
    return moment.astimezone(ZoneInfo(get_settings().business_timezone)).date()


def day_start(day: date) -> datetime:
    return datetime.combine(day, time(), ZoneInfo(get_settings().business_timezone))
