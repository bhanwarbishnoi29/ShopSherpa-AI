"""Stock freshness: how long ago the merchant's number was true.

fresh: up to 4 hours. aging: 4 to 24 hours, "stock to be confirmed". old: 24 to 72 hours, ranked lower.
too_old: over 72 hours, hidden until the next update.
"""
from datetime import datetime, timedelta

from app.core.config import get_settings
from app.utils.time import utcnow


def age_hours(stock_updated_at: datetime) -> float:
    return round((utcnow() - stock_updated_at).total_seconds() / 3600, 2)


def freshness(stock_updated_at: datetime) -> str:
    hours, s = age_hours(stock_updated_at), get_settings()
    if hours <= s.stock_fresh_hours:
        return "fresh"
    if hours <= s.stock_aging_hours:
        return "aging"
    return "old" if hours <= s.stock_max_age_hours else "too_old"


def oldest_visible() -> datetime:
    return utcnow() - timedelta(hours=get_settings().stock_max_age_hours)
