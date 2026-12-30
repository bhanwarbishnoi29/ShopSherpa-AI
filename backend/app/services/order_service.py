"""Orders: created once from a paid quote, then moved forward by the merchant and the delivery partner."""
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.crypto import decrypt
from app.core.errors import conflict, invalid, not_found
from app.core.permissions import SYSTEM, Actor
from app.db.session import system_scope
from app.integrations.delivery import get_delivery_provider
from app.models import (Address, AppUser, CustomerOrder, Merchant, OrderLine, PaymentIntent, Quote, Refund, ReturnRequest,
                        ReturnRule, Shipment, ShipmentEvent)
from app.repositories import orders as repo
from app.schemas.checkout import DeliveryMessage, OrderOut, RefundOut, ReturnOut, ShipmentOut
from app.services import (agent_spend_service, audit_service, notification_service, pricing_service, refund_service,
                          reliability_service, reservation_service)
from app.utils.calendar import add_working_hours
from app.utils.numbers import next_number
from app.utils.time import business_today, utcnow

CANCELLABLE = ("ordered", "accepted", "packed")
QUIET_DAYS = 3


def create_from_quote(db: Session, quote: Quote, intent: PaymentIntent) -> CustomerOrder:
    """The caller holds a lock on the quote. The unique quote_id is the final guard against a second order."""
    approval = repo.approval_for_quote(db, quote.id)
    address = db.get(Address, approval.address_id) if approval.address_id else None
    reservation_service.consume(db, quote.id)
    order = CustomerOrder(
        order_no=next_number(db, "ORD"), quote_id=quote.id, payment_intent_id=intent.id, buyer_user_id=quote.buyer_user_id,
        org_id=quote.org_id, merchant_id=quote.merchant_id, agent_profile_id=quote.agent_profile_id,
        deliver_to=quote.deliver_to, address_encrypted=address.text_encrypted if address else None,
        promised_date=quote.promised_date, goods_paise=quote.goods_paise, discount_paise=quote.discount_paise,
        delivery_paise=quote.delivery_paise, gst_added_paise=quote.gst_added_paise, total_paise=quote.total_paise,
        snapshot=approval.snapshot, accept_by=add_working_hours(utcnow(), get_settings().accept_working_hours))
    db.add(order)
    db.flush()
    db.add_all(OrderLine(order_id=order.id, offer_id=line.offer_id, title=line.title, quantity=line.quantity,
                         unit_price_paise=line.unit_price_paise, line_total_paise=line.line_total_paise)
               for line in quote.lines)
    db.add(ShipmentEvent(order_id=order.id, status="ordered", event_at=utcnow(), note="Paid and ordered"))
    quote.status = "ordered"
    agent_spend_service.mark_spent(db, quote)
    audit_service.record(db, Actor("user", quote.buyer_user_id, quote.org_id), "order.created", "customer_order",
                         order.id, {"order_no": order.order_no, "total_paise": order.total_paise})
    notification_service.notify(db, quote.org_id, "order", f"Paid. Order {order.order_no}. Arrives {order.promised_date:%a %d %b}",
                                link=f"/orders/{order.id}")
    merchant = db.get(Merchant, order.merchant_id)
    notification_service.notify(db, merchant.org_id, "order", f"New order {order.order_no}. Please accept it",
                                link="/merchant/orders")
    return order


def load(db: Session, order_id: UUID, *, buyer_id: UUID | None = None, merchant_id: UUID | None = None,
         lock: bool = False) -> CustomerOrder:
    query = repo.orders_query(buyer_id=buyer_id, merchant_id=merchant_id).where(CustomerOrder.id == order_id)
    if lock:
        query = query.with_for_update(of=CustomerOrder).execution_options(populate_existing=True)
    order = db.scalar(query)
    if order is None:
        raise not_found("Order")  # the same answer for "missing" and "someone else's"
    return order


# ---- Steps by the merchant ----
def accept(db: Session, order: CustomerOrder, actor: Actor) -> None:
    _need(order, "ordered", "accepted")
    order.status = "accepted"
    _event(db, order, "accepted", actor)


def pack(db: Session, order: CustomerOrder, actor: Actor) -> None:
    _need(order, "accepted", "packed")
    order.status = "packed"
    _event(db, order, "packed", actor)


def ship(db: Session, order: CustomerOrder, carrier: str, tracking_no: str, last_parcel: bool, actor: Actor) -> None:
    """A tracking number is required. An order can leave in several parcels."""
    if order.status not in ("packed", "part_shipped"):
        raise conflict("INVALID_STATUS", f"An order that is {order.status} cannot be sent. Pack it first")
    if db.scalar(select(Shipment.id).where(Shipment.tracking_no == tracking_no)):
        raise conflict("TRACKING_USED", "This tracking number is already used")
    parcel = Shipment(order_id=order.id, carrier=carrier, tracking_no=tracking_no)
    order.shipments.append(parcel)
    db.flush()
    order.status = "shipped" if last_parcel else "part_shipped"
    _event(db, order, "shipped", actor, parcel=parcel, note=f"Sent with {carrier}")
    _tell_buyer(db, order, f"Order {order.order_no} is on the way", f"{carrier}, tracking {tracking_no}")


def _need(order: CustomerOrder, current: str, new: str) -> None:
    if order.status != current:
        raise conflict("INVALID_STATUS", f"An order that is {order.status} cannot become {new}")


def mark_delivered(db: Session, order: CustomerOrder, actor: Actor) -> None:
    """The merchant's own delivery: all parcels have arrived."""
    _need(order, "shipped", "delivered")
    for parcel in order.shipments:
        if parcel.status != "delivered":
            parcel.status = "delivered"
            _event(db, order, "delivered", actor, parcel=parcel)
    _finish(db, order, utcnow())


def _finish(db: Session, order: CustomerOrder, when: datetime) -> None:
    order.status, order.delivered_at = "delivered", when
    db.flush()
    reliability_service.refresh_score(db, order.merchant_id)
    _tell_buyer(db, order, f"Order {order.order_no} was delivered")


def receive_delivery_message(db: Session, message: DeliveryMessage) -> bool:
    """Messages may arrive in the wrong order. The history is sorted by the time when it happened."""
    parcel = db.scalar(select(Shipment).where(Shipment.tracking_no == message.tracking_no))
    state = get_delivery_provider().map_state(message.status)
    if parcel is None:
        raise not_found("Parcel")
    if state is None:
        raise invalid("UNKNOWN_STATUS", f"Unknown status '{message.status}'", "status")
    order = db.scalar(select(CustomerOrder).where(CustomerOrder.id == parcel.order_id)
                      .with_for_update(of=CustomerOrder).execution_options(populate_existing=True))
    if db.scalar(select(ShipmentEvent.id).where(ShipmentEvent.provider_event_id == message.event_id)):
        return False
    newest = db.scalar(select(func.max(ShipmentEvent.event_at)).where(ShipmentEvent.shipment_id == parcel.id,
                                                                      ShipmentEvent.provider_event_id.is_not(None)))
    _event(db, order, state, SYSTEM, parcel=parcel, note=message.place, at=message.at, provider_event_id=message.event_id)
    if newest is None or message.at > newest:
        parcel.status = state
    db.flush()
    if order.status == "shipped" and all(p.status == "delivered" for p in order.shipments):
        _finish(db, order, message.at)
    return True


def cancel(db: Session, order: CustomerOrder, reason: str, actor: Actor, by: str) -> None:
    """Allowed until a parcel has left. Money is refunded and the units go back on sale."""
    if order.status not in CANCELLABLE:
        raise conflict("CANNOT_CANCEL", "The parcel has already left. You can request a return after delivery"
                       if order.status in ("shipped", "part_shipped", "delivered") else f"This order is {order.status}",
                       {"offer": "return"})
    order.status, order.cancelled_by = "cancelled", by
    offers = reservation_service.lock_offers(db, [line.offer_id for line in order.lines])
    for line in order.lines:
        offers[line.offer_id].stock_qty += line.quantity
    intent = db.get(PaymentIntent, order.payment_intent_id)
    refund_service.create(db, intent.id, intent.amount_paise - intent.refunded_paise, f"Order cancelled: {reason}")
    _event(db, order, "cancelled", actor, note=reason)
    if by != "buyer":
        reliability_service.refresh_score(db, order.merchant_id)
        _tell_buyer(db, order, f"Order {order.order_no} was cancelled", f"{reason}. Your money is on its way back.")
    else:
        notification_service.notify(db, order.merchant.org_id, "order", f"Order {order.order_no} was cancelled by the buyer", reason)


def _event(db: Session, order: CustomerOrder, status: str, actor: Actor, parcel: Shipment | None = None, note: str = "",
           at: datetime | None = None, provider_event_id: str | None = None) -> None:
    order.events.append(ShipmentEvent(
        order_id=order.id, shipment_id=parcel.id if parcel else None, status=status, note=note[:300],
        event_at=at or utcnow(), provider_event_id=provider_event_id, tracking_ref=parcel.tracking_no if parcel else None))
    db.flush()
    audit_service.record(db, actor, f"order.{status}", "customer_order", order.id, {"note": note}, org_id=order.org_id)


def _tell_buyer(db: Session, order: CustomerOrder, title: str, body: str = "", key: str | None = None) -> None:
    notification_service.notify(db, order.org_id, "order", title, body, f"/orders/{order.id}", key)


# ---- Background job (system scope) ----
def cancel_unaccepted(db: Session) -> int:
    rows = db.scalars(select(CustomerOrder).where(CustomerOrder.status == "ordered", CustomerOrder.accept_by <= func.now())
                      .with_for_update(of=CustomerOrder, skip_locked=True).limit(100)).all()
    for order in rows:
        hours = get_settings().accept_working_hours
        cancel(db, order, f"The seller did not accept the order within {hours} working hours", SYSTEM, "system")
    return len(rows)


def watch_promises(db: Session) -> None:
    """Tell the buyer before a promised date passes, and look for parcels that have gone quiet."""
    today = business_today()
    for order in db.scalars(select(CustomerOrder).where(CustomerOrder.status.in_((*CANCELLABLE, "part_shipped")),
                                                        CustomerOrder.promised_date <= today)):
        _tell_buyer(db, order, f"Order {order.order_no} may be late", "The parcel has not left yet. You can still cancel.",
                    f"late:{order.id}")
        notification_service.notify(db, order.merchant.org_id, "order", f"Order {order.order_no} is late", "",
                                    "/merchant/orders", f"late-m:{order.id}")
    quiet = utcnow() - timedelta(days=QUIET_DAYS)
    last = select(func.max(ShipmentEvent.event_at)).where(ShipmentEvent.order_id == CustomerOrder.id).scalar_subquery()
    for order in db.scalars(select(CustomerOrder).where(CustomerOrder.status == "shipped", last < quiet)):
        _tell_buyer(db, order, f"No news about order {order.order_no} for {QUIET_DAYS} days",
                    "We have asked the seller to check.", f"quiet:{order.id}")
        notification_service.notify(db, order.merchant.org_id, "order", f"Ask the courier about order {order.order_no}",
                                    "No tracking news for 3 days", "/merchant/orders", f"quiet-m:{order.id}")


# ---- Answers ----
def return_deadline(db: Session, order: CustomerOrder):
    if order.status != "delivered":
        return None
    rule = db.scalar(select(ReturnRule).where(ReturnRule.merchant_id == order.merchant_id))
    return (order.delivered_at + timedelta(days=rule.window_days if rule else 0)).date()


def return_out(db: Session, r: ReturnRequest) -> ReturnOut:
    refund = db.scalar(select(Refund).where(Refund.return_request_id == r.id).limit(1))
    titles = {line.id: line.title for line in r.order.lines}
    fields = {c: getattr(r, c) for c in ("id", "order_id", "reason_code", "solution", "reason", "photo_file_id",
                                         "refund_paise", "status", "merchant_note", "created_at")}
    return ReturnOut(**fields, order_no=r.order.order_no, refund_status=refund.status if refund else None,
                     items=[f"{x.quantity} × {titles[x.order_line_id]}" for x in r.lines])


def to_out(db: Session, order: CustomerOrder, *, for_merchant: bool = False) -> OrderOut:
    fields = {c: getattr(order, c) for c in (
        "id", "order_no", "status", "merchant_id", "deliver_to", "promised_date", "goods_paise", "discount_paise",
        "delivery_paise", "gst_added_paise", "total_paise", "created_at", "delivered_at", "accept_by", "lines", "events")}
    with system_scope(db):
        buyer, intent = db.get(AppUser, order.buyer_user_id), db.get(PaymentIntent, order.payment_intent_id)
        refunds = db.scalars(select(Refund).where(Refund.payment_intent_id == intent.id).order_by(Refund.created_at)).all()
    return OrderOut.model_validate({
        **fields, "merchant_name": order.merchant.display_name, "buyer_name": buyer.full_name,
        "address": decrypt(order.address_encrypted), "placed_by_agent": order.agent_profile_id is not None,
        "payment_status": intent.status, "refunds": [RefundOut.model_validate(r, from_attributes=True) for r in refunds],
        "shipments": [ShipmentOut.model_validate(x, from_attributes=True) for x in order.shipments],
        "returns": [return_out(db, r) for r in repo.returns_for_order(db, order.id)],
        "can_cancel": order.status in CANCELLABLE, "return_until": return_deadline(db, order),
        "return_rule": order.snapshot.get("returns", ""),
        "upi_fee_paise": pricing_service.upi_fee(order.total_paise) if for_merchant else None,
    }, from_attributes=True)
