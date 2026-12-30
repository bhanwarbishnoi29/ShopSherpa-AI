"""Check digits: GSTIN (Indian tax number) and GTIN (barcode)."""
import re

_GSTIN = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def gstin_check_character(first_14: str) -> str:
    total = 0
    for position, char in enumerate(first_14):
        product = _CHARS.index(char) * (1 if position % 2 == 0 else 2)
        total += product // 36 + product % 36
    return _CHARS[(36 - total % 36) % 36]


def gstin_problem(gstin: str) -> str | None:
    if not _GSTIN.match(gstin):
        return "A GST number has 15 characters, for example 00AAAAA0000A1Z and a check character"
    return None if gstin_check_character(gstin[:14]) == gstin[14] else "The last character of the GST number is wrong"


def gtin_ok(gtin: str) -> bool:
    if not gtin.isdigit() or len(gtin) not in (8, 12, 13, 14):
        return False
    check, *rest = [int(d) for d in reversed(gtin)]
    return (check + sum(d * (3 if i % 2 == 0 else 1) for i, d in enumerate(rest))) % 10 == 0
