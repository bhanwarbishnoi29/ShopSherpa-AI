"""Hold stock for a quote, then either consume it (order) or release it (expiry, rejection).

Lock order: offer rows are always locked in id order. That prevents two buyers from
reserving the last unit, and prevents deadlocks between them.
"""
from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, conflict
from app.models import Offer, Quote, StockReservation


def lock_offers(db: Session, offer_ids: list[UUID]) -> dict[UUID, Offer]:
    """Another transaction that wants to change these rows must wait for us.

    key_share=True means FOR NO KEY UPDATE: searches may still save which offers they showed.
    """
    rows = db.scalars(select(Offer).where(Offer.id.in_(offer_ids)).order_by(Offer.id)
                      .with_for_update(of=Offer, key_share=True).execution_options(populate_existing=True))
    return {o.id: o for o in rows}


def reserve(db: Session, quote: Quote, offer: Offer, quantity: int, expires_at: datetime) -> None:
    if offer.available_qty < quantity:
        raise _not_available(db, offer, quantity)
    offer.reserved_qty += quantity
    db.add(StockReservation(quote_id=quote.id, offer_id=offer.id, quantity=quantity, expires_at=expires_at))


def _not_available(db: Session, offer: Offer, quantity: int) -> AppError:
    """RESERVED means: the pieces exist, but another buyer holds them for a few minutes."""
    details = {"available": offer.available_qty}
    if offer.stock_qty < quantity:
        return conflict("OUT_OF_STOCK", "This product is sold out" if offer.available_qty == 0
                        else f"Only {offer.available_qty} left", details)
    until = db.scalar(select(func.min(StockReservation.expires_at)).where(
        StockReservation.offer_id == offer.id, StockReservation.status == "held", StockReservation.expires_at > func.now()))
    if until is None:
        return conflict("RESERVED", "Another buyer is paying for the last pieces right now", details)
    local = until.astimezone(ZoneInfo(get_settings().business_timezone))
    return conflict("RESERVED", f"Reserved by another buyer until {local:%H:%M}", {**details, "until": until})


def _held(db: Session, quote_id: UUID) -> list[StockReservation]:
    return list(db.scalars(select(StockReservation)
                           .where(StockReservation.quote_id == quote_id, StockReservation.status == "held")
                           .with_for_update().execution_options(populate_existing=True)))


def release(db: Session, quote_id: UUID) -> None:
    held = _held(db, quote_id)
    offers = lock_offers(db, [r.offer_id for r in held])
    for reservation in held:
        offers[reservation.offer_id].reserved_qty -= reservation.quantity
        reservation.status = "released"
    db.flush()


def consume(db: Session, quote_id: UUID) -> None:
    """The units are sold: they leave both the reserved number and the stock number."""
    held = _held(db, quote_id)
    offers = lock_offers(db, [r.offer_id for r in held])
    for reservation in held:
        offer = offers[reservation.offer_id]
        offer.reserved_qty -= reservation.quantity
        offer.stock_qty -= reservation.quantity
        reservation.status = "consumed"
    db.flush()
