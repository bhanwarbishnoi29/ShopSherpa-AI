"""Quotes hold an exact price and the stock for 15 minutes. Functions flush; endpoints commit."""
import hashlib
from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import conflict, invalid, not_found
from app.core.permissions import SYSTEM, Actor
from app.db.session import system_scope
from app.models import AppUser, Coupon, Offer, Quote, QuoteLine, StockReservation
from app.repositories import catalogue
from app.repositories import orders as repo
from app.schemas.checkout import Change, QuoteItem
from app.services import agent_spend_service, audit_service, reservation_service
from app.services import pricing_service as pricing
from app.services import stock_service as stock
from app.utils.money import format_inr
from app.utils.numbers import next_number
from app.utils.time import utcnow

MAX_OPEN_QUOTES_PER_BUYER = 10
CLOSABLE = ("open", "approved")


def create_quote(db: Session, buyer: AppUser, items: list[QuoteItem], deliver_to: str, actor: Actor,
                 agent_profile_id: UUID | None = None, refreshed_from: Quote | None = None,
                 coupon_code: str | None = None) -> Quote:
    quantities = {i.offer_id: i.quantity for i in items}
    if len(quantities) != len(items):
        raise invalid("DUPLICATE_ITEM", "Each offer may appear only once in a quote", "items")
    if not agent_profile_id and repo.open_quote_count(db, user_id=buyer.id) >= MAX_OPEN_QUOTES_PER_BUYER:
        raise conflict("TOO_MANY_OPEN_QUOTES", "You have too many open quotes. Finish or reject one first")

    offers = reservation_service.lock_offers(db, list(quantities))
    _release_expired_for(db, list(quantities))
    _check_offers(offers, quantities)
    first = next(iter(offers.values()))
    merchant, rules = first.merchant, catalogue.delivery_rules(db, {first.merchant_id})[first.merchant_id]
    found = [pricing.find_delivery_rule(rules, deliver_to, o) for o in offers.values()]
    if None in found:
        raise invalid("AREA_NOT_SERVED", f"{merchant.display_name} does not deliver to {deliver_to}", "deliver_to")
    rule = found[0]

    units = {oid: pricing.unit_price_for(offers[oid], qty) for oid, qty in quantities.items()}
    goods = sum(units[oid] * qty for oid, qty in quantities.items())
    discount = _coupon_amount(db, merchant.id, coupon_code, goods) if coupon_code else 0
    price = _price_lines(offers, units, quantities, pricing.delivery_charge(rule, goods), discount)
    expires_at = utcnow() + timedelta(minutes=get_settings().quote_minutes)
    quote = Quote(quote_no=next_number(db, "Q"), buyer_user_id=buyer.id, org_id=buyer.org_id, merchant_id=merchant.id,
                  agent_profile_id=agent_profile_id, refreshed_from_id=refreshed_from.id if refreshed_from else None,
                  coupon_code=coupon_code, deliver_to=deliver_to, promised_date=pricing.arrival(first, rule),
                  goods_paise=price.goods_paise, discount_paise=price.discount_paise, delivery_paise=price.delivery_paise,
                  gst_added_paise=price.gst_added_paise, gst_included_paise=price.gst_included_paise,
                  total_paise=price.total_paise, expires_at=expires_at)
    quote.content_hash = fingerprint(merchant.id, [(oid, quantities[oid], units[oid]) for oid in quantities], deliver_to,
                                     price.delivery_paise, discount, price.total_paise)
    db.add(quote)
    db.flush()
    for oid, qty in quantities.items():
        product = offers[oid].variant.product
        quote.lines.append(QuoteLine(offer_id=oid, quantity=qty, unit_price_paise=units[oid],
                                     line_total_paise=units[oid] * qty,
                                     title=f"{product.title} ({offers[oid].variant.name})"))
        reservation_service.reserve(db, quote, offers[oid], qty, expires_at)
    db.flush()
    audit_service.record(db, actor, "quote.created", "quote", quote.id,
                         {"quote_no": quote.quote_no, "total_paise": quote.total_paise}, org_id=buyer.org_id)
    return quote


def fingerprint(merchant_id: UUID, items: list[tuple], deliver_to: str, delivery: int, discount: int, total: int) -> str:
    """Seller, items, prices, place and total. If anything changes, the fingerprint changes."""
    text = "|".join([str(merchant_id), *(f"{o}:{q}:{u}" for o, q, u in sorted(items, key=str)), deliver_to, str(delivery),
                     str(discount), str(total)])
    return hashlib.sha256(text.encode()).hexdigest()


def _coupon_amount(db: Session, merchant_id: UUID, code: str, goods: int) -> int:
    coupon = db.scalar(select(Coupon).where(Coupon.merchant_id == merchant_id, Coupon.code == code.upper()))
    if coupon is None or coupon.valid_until <= utcnow():
        raise invalid("INVALID_COUPON", "This discount code is not valid with this seller", "coupon")
    if goods < coupon.minimum_paise:
        raise invalid("INVALID_COUPON", f"This code needs an order of {format_inr(coupon.minimum_paise)}", "coupon")
    return min(coupon.amount_paise, goods)


def _price_lines(offers: dict[UUID, Offer], units, quantities, delivery: int, discount: int) -> pricing.Price:
    """Add up the lines. Delivery is charged once and the discount is given once, both on the first line."""
    total = pricing.Price(0, 0, 0, 0)
    for index, (oid, qty) in enumerate(quantities.items()):
        first = index == 0
        total += pricing.calculate(units[oid], qty, delivery if first else 0, offers[oid].gst_rate_bp,
                                   offers[oid].price_includes_gst, discount if first else 0)
    return total


def _check_offers(offers: dict[UUID, Offer], quantities: dict[UUID, int]) -> None:
    if len(offers) != len(quantities):
        raise not_found("Offer")
    if len({o.merchant_id for o in offers.values()}) > 1:
        raise invalid("ONE_MERCHANT_PER_QUOTE", "All items in a quote must come from one merchant", "items")
    for offer in offers.values():
        quantity = quantities[offer.id]
        if offer.status != "active" or offer.merchant.status != "active" or offer.variant.product.status != "active":
            raise conflict("OFFER_UNAVAILABLE", "This offer is no longer available")
        if quantity < offer.moq:
            raise invalid("BELOW_MOQ", f"The minimum order quantity is {offer.moq}", "quantity", {"moq": offer.moq})
        if stock.freshness(offer.stock_updated_at) == "too_old":
            raise conflict("STOCK_TOO_OLD", "The seller has not confirmed this stock for 72 hours, so it cannot be quoted",
                           {"stock_age_hours": stock.age_hours(offer.stock_updated_at)})


def close_quote(db: Session, quote: Quote, status: str) -> None:
    """End a quote: free the stock, close a pending approval, give back the agent's monthly limit."""
    if quote.status not in (*CLOSABLE, "payment_pending"):
        return
    quote.status = status
    reservation_service.release(db, quote.id)
    approval = repo.approval_for_quote(db, quote.id)
    if approval and approval.status == "pending":
        approval.status = "rejected" if status == "rejected" else "expired"
    agent_spend_service.release(db, quote.id)
    audit_service.record(db, SYSTEM, f"quote.{status}", "quote", quote.id, org_id=quote.org_id)
    db.flush()


def _release_expired_for(db: Session, offer_ids: list[UUID]) -> None:
    """Free stock held by quotes that have run out, so a waiting buyer can have it now."""
    with system_scope(db):  # these quotes belong to other buyers
        due = db.scalars(select(Quote).join(StockReservation, StockReservation.quote_id == Quote.id)
                         .where(StockReservation.offer_id.in_(offer_ids), StockReservation.status == "held",
                                Quote.status.in_(CLOSABLE), Quote.expires_at <= func.now())
                         .with_for_update(of=Quote, skip_locked=True))
        for quote in list(due.unique()):
            close_quote(db, quote, "expired")


def expire_due_quotes(db: Session, limit: int = 200) -> int:
    """Called by the background job. A quote with a payment on its way is left alone."""
    due = list(db.scalars(select(Quote).where(Quote.status.in_(CLOSABLE), Quote.expires_at <= func.now())
                          .limit(limit).with_for_update(of=Quote, skip_locked=True)))
    for quote in due:
        close_quote(db, quote, "expired")
    return len(due)


def load_for_buyer(db: Session, quote_id: UUID, user: AppUser) -> Quote:
    """Load and lock the buyer's own quote. A quote past its time is expired and saved before anything else happens."""
    quote = repo.quote_for_buyer(db, quote_id, user.id, lock=True)
    if quote is None:
        raise not_found("Quote")
    if quote.status in CLOSABLE and quote.expires_at <= utcnow():
        close_quote(db, quote, "expired")
        db.commit()
        quote = repo.quote_for_buyer(db, quote_id, user.id, lock=True)
    return quote


def differences(db: Session, quote: Quote) -> list[Change]:
    """Compare the quote with the seller's price and delivery charge right now, by fingerprint first."""
    items, changes, goods = [], [], 0
    rules = catalogue.delivery_rules(db, {quote.merchant_id})[quote.merchant_id]
    offers = [db.scalar(select(Offer).where(Offer.id == line.offer_id).execution_options(populate_existing=True))
              for line in quote.lines]
    for line, offer in zip(quote.lines, offers):
        unit = pricing.unit_price_for(offer, line.quantity)
        goods += unit * line.quantity
        items.append((offer.id, line.quantity, unit))
        if offer.status != "active" or offer.merchant.status != "active":
            changes.append(Change(field="availability", label=line.title, old="on sale", new="not on sale"))
        if unit != line.unit_price_paise:
            changes.append(Change(field="unit_price", label="Price", old=format_inr(line.unit_price_paise),
                                  new=format_inr(unit)))
    rule = pricing.find_delivery_rule(rules, quote.deliver_to)
    delivery = pricing.delivery_charge(rule, goods) if rule else None
    if delivery != quote.delivery_paise:
        changes.append(Change(field="delivery", label="Delivery", old=format_inr(quote.delivery_paise),
                              new=format_inr(delivery) if delivery is not None else "not delivered to this PIN code"))
    same = quote.content_hash == fingerprint(quote.merchant_id, items, quote.deliver_to, delivery or 0,
                                             quote.discount_paise, quote.total_paise)
    if not same and not changes:
        changes.append(Change(field="content", label="Quote", old="as shown", new="changed"))
    return changes


def refresh_quote(db: Session, quote: Quote, buyer: AppUser) -> tuple[Quote, list[Change]]:
    """Replace a quote with a new one at current prices. The buyer has to approve the new one."""
    if quote.status not in ("open", "approved", "expired", "cancelled"):
        raise conflict("QUOTE_CLOSED", f"This quote is {quote.status.replace('_', ' ')} and cannot be refreshed")
    close_quote(db, quote, "replaced")
    items = [QuoteItem(offer_id=line.offer_id, quantity=line.quantity) for line in quote.lines]
    new = create_quote(db, buyer, items, quote.deliver_to, Actor.user(buyer), _still_allowed(db, quote), quote)
    return new, changes_between(quote, new)


def _still_allowed(db: Session, quote: Quote) -> UUID | None:
    """If the agent was stopped, the buyer can still buy, but as themselves."""
    from app.models import AgentProfile
    profile = db.get(AgentProfile, quote.agent_profile_id) if quote.agent_profile_id else None
    active = profile and profile.status == "active" and profile.expires_at > utcnow()
    return profile.id if active else None


def changes_between(old: Quote, new: Quote) -> list[Change]:
    fields = (("goods_paise", "Price", format_inr), ("delivery_paise", "Delivery", format_inr),
              ("total_paise", "Total", format_inr), ("promised_date", "Arrives", lambda d: d.strftime("%a %d %b")))
    return [Change(field=f, label=label, old=show(getattr(old, f)), new=show(getattr(new, f)))
            for f, label, show in fields if getattr(old, f) != getattr(new, f)]
