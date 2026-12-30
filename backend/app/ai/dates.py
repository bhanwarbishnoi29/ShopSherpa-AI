"""Find a delivery date in English, Hindi or mixed text."""
import re
from datetime import date, timedelta

_DAYS = {
    0: "monday|mon|somvaar|somvar|सोमवार", 1: "tuesday|tue|mangalvaar|mangalvar|मंगलवार",
    2: "wednesday|wed|budhvaar|budhvar|बुधवार", 3: "thursday|thu|guruvaar|guruvar|गुरुवार|गुरूवार",
    4: "friday|fri|shukravaar|shukravar|शुक्रवार", 5: "saturday|sat|shanivaar|shanivar|शनिवार",
    6: "sunday|sun|ravivaar|ravivar|itvaar|itvar|रविवार|इतवार",
}
_MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


def _word(pattern: str) -> str:
    # \b is unreliable next to Hindi vowel signs, so look for spaces or punctuation instead.
    return rf"(?:^|(?<=[\s,.;:]))(?:{pattern})(?=$|[\s,.;:!?])"


def find_date(text: str, today: date) -> tuple[date | None, str]:
    """Return the date and the text without the date words."""
    match = re.search(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)", text)
    if match:
        return _safe(int(match[1]), int(match[2]), int(match[3])), _cut(text, match)
    match = re.search(r"(?<!\d)(\d{1,2})(?:st|nd|rd|th)?\s+(" + "|".join(_MONTHS) + r")[a-z]*(?:\s+(\d{4}))?", text)
    if match:
        month = _MONTHS.index(match[2]) + 1
        found = _safe(int(match[3] or today.year), month, int(match[1]))
        if found and not match[3] and found < today:
            found = _safe(today.year + 1, month, int(match[1]))
        return found, _cut(text, match)
    match = re.search(r"(?:in|within)?\s*(?<!\d)(\d{1,2})\s*(?:days?|din|दिन)" + r"(?=$|[\s,.;:!?])", text)
    if match:
        return today + timedelta(days=int(match[1])), _cut(text, match)
    for pattern, days in (("day after tomorrow|parso|परसों", 2), ("tomorrow|kal|कल", 1), ("today|aaj|आज", 0)):
        match = re.search(_word(pattern), text)
        if match:
            return today + timedelta(days=days), _cut(text, match)
    for weekday, pattern in _DAYS.items():
        match = re.search(_word(pattern), text)
        if match:  # today counts if it is that day
            return today + timedelta(days=(weekday - today.weekday()) % 7), _cut(text, match)
    return None, text


def _cut(text: str, match: re.Match) -> str:
    return text[:match.start()] + " " + text[match.end():]


def _safe(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None
