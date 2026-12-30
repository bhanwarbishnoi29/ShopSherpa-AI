"""Readable numbers such as ORD-2026-0007. They are for people; the real key is always the UUID."""
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.utils.time import business_today

_SEQUENCES = {"ORD": "order_no_seq", "PO": "po_no_seq", "RFQ": "rfq_no_seq", "Q": "quote_no_seq"}


def next_number(db: Session, prefix: str) -> str:
    value = db.scalar(text(f"SELECT nextval('{_SEQUENCES[prefix]}')"))
    return f"Q-{value}" if prefix == "Q" else f"{prefix}-{business_today():%Y}-{value:04d}"
