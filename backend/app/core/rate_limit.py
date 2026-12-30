"""Sliding one-minute windows, kept in memory per server process. Use Redis when several servers run."""
import time
from collections import defaultdict, deque

from app.core.errors import AppError

_calls: dict[str, deque] = defaultdict(deque)


def check(key: str, limit: int, seconds: int = 60) -> None:
    now, recent = time.monotonic(), _calls[key]
    while recent and now - recent[0] > seconds:
        recent.popleft()
    if len(recent) >= limit:
        raise AppError(429, "RATE_LIMITED", "Too many requests. Wait one minute")
    recent.append(now)
    if len(_calls) > 20_000:
        _calls.clear()


def reset() -> None:
    _calls.clear()
