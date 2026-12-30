"""A cart for several sellers. Checkout makes one quote for each seller, and later one order for each."""
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.errors import conflict, not_found
from app.core.permissions import Actor
from app.models import AppUser, CartItem, Offer, Quote
from app.repositories import catalogue
from app.schemas.checkout import CartGroup, QuoteItem
from app.services import pricing_service as pricing
from app.services import quote_service

MAX_ITEMS = 20


def items(db: Session, user: AppUser) -> list[CartItem]:
    return list(db.scalars(select(CartItem).where(CartItem.user_id == user.id).order_by(CartItem.created_at)))


def put(db: Session, user: AppUser, offer_id: UUID, quantity: int) -> None:
    offer = db.get(Offer, offer_id)
    if offer is None or offer.status != "active" or offer.merchant.status != "active":
        raise not_found("Offer")
    row = db.scalar(select(CartItem).where(CartItem.user_id == user.id, CartItem.offer_id == offer_id))
    if row:
        row.quantity = quantity
        return
    if len(items(db, user)) >= MAX_ITEMS:
        raise conflict("CART_FULL", f"A cart holds at most {MAX_ITEMS} different items")
    db.add(CartItem(org_id=user.org_id, user_id=user.id, offer_id=offer_id, quantity=quantity))
    db.flush()


def remove(db: Session, user: AppUser, offer_id: UUID) -> None:
    db.execute(delete(CartItem).where(CartItem.user_id == user.id, CartItem.offer_id == offer_id))


def groups(db: Session, user: AppUser, pincode: str | None) -> list[CartGroup]:
    by_seller: dict[UUID, list[CartItem]] = {}
    for row in items(db, user):
        by_seller.setdefault(row.offer.merchant_id, []).append(row)
    rules = catalogue.delivery_rules(db, set(by_seller))
    out = []
    for merchant_id, rows in by_seller.items():
        lines = []
        for row in rows:
            unit, product = pricing.unit_price_for(row.offer, row.quantity), row.offer.variant.product
            lines.append({"offer_id": row.offer_id, "product_id": product.id, "quantity": row.quantity,
                          "title": f"{product.title} ({row.offer.variant.name})", "unit_price_paise": unit,
                          "line_total_paise": unit * row.quantity, "available_qty": row.offer.available_qty})
        goods = sum(line["line_total_paise"] for line in lines)
        rule = pricing.find_delivery_rule(rules[merchant_id], pincode, rows[0].offer) if pincode else None
        delivery = pricing.delivery_charge(rule, goods) if rule else None
        out.append(CartGroup(merchant_id=merchant_id, merchant_name=rows[0].offer.merchant.display_name, items=lines,
                             goods_paise=goods, delivery_paise=delivery, total_paise=goods + (delivery or 0)))
    return out


def checkout(db: Session, user: AppUser, pincode: str) -> list[Quote]:
    """All quotes or none: if one item is sold out, nothing is reserved."""
    by_seller: dict[UUID, list[QuoteItem]] = {}
    for row in items(db, user):
        by_seller.setdefault(row.offer.merchant_id, []).append(QuoteItem(offer_id=row.offer_id, quantity=row.quantity))
    if not by_seller:
        raise conflict("CART_EMPTY", "Your cart is empty")
    quotes = [quote_service.create_quote(db, user, group, pincode, Actor.user(user))
              for _, group in sorted(by_seller.items())]
    db.execute(delete(CartItem).where(CartItem.user_id == user.id))
    return quotes
