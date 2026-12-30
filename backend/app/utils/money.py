"""Money is always an integer number of paise. 100 paise = 1 rupee."""
from decimal import ROUND_HALF_UP, Decimal


def rupees_to_paise(value) -> int:
    return int((Decimal(str(value)) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def percent_of(amount_paise: int, basis_points: int) -> int:
    """18% is 1800 basis points. Rounds half up to a whole paisa."""
    return int((Decimal(amount_paise) * basis_points / 10000).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def format_inr(paise: int) -> str:
    """Indian digit grouping: 11200000 paise -> ₹1,12,000."""
    sign = "-" if paise < 0 else ""
    rupees, rest = divmod(abs(paise), 100)
    text = str(rupees)
    head, tail = text[:-3], text[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    grouped = ",".join(groups + [tail])
    return f"{sign}₹{grouped}" + (f".{rest:02d}" if rest else "")
