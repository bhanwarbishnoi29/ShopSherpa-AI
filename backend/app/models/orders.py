import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Index, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedMixin, IdMixin, fk
from app.models.identity import Merchant
from app.models.pricing import Quote

# The eight states of an order. Partner words are mapped to these.
ORDER_STATUSES = ("ordered", "accepted", "packed", "part_shipped", "shipped", "delivered", "cancelled", "returned")


class Approval(IdMixin, CreatedMixin, Base):
    """Proof that a human said yes to one exact amount, with a copy of what the page showed."""
    __tablename__ = "approval"
    __table_args__ = (CheckConstraint("status in ('pending','approved','rejected','expired')", name="status"),)
    quote_id: Mapped[uuid.UUID] = fk("quote.id", unique=True)
    requested_by_profile_id: Mapped[uuid.UUID | None] = fk("agent_profile.id")
    status: Mapped[str] = mapped_column(String(10), default="pending")
    amount_paise: Mapped[int]
    decided_by_user_id: Mapped[uuid.UUID | None] = fk("app_user.id")
    decided_at: Mapped[datetime | None]
    address_id: Mapped[uuid.UUID | None] = fk("address.id", ondelete="SET NULL")
    payment_method: Mapped[str | None] = mapped_column(String(20))
    agent_note: Mapped[str | None] = mapped_column(String(500))
    snapshot: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    quote: Mapped[Quote] = relationship(lazy="joined")


class PaymentIntent(IdMixin, CreatedMixin, Base):
    __tablename__ = "payment_intent"
    __table_args__ = (
        CheckConstraint("status in ('pending','succeeded','failed','refunded','mismatch')", name="status"),
        # The database refuses to give back more than was paid.
        CheckConstraint("refunded_paise between 0 and amount_paise", name="refund_within_payment"),
        Index("uq_payment_intent_one_success", "quote_id", unique=True, postgresql_where="status = 'succeeded'"),
        Index("uq_payment_intent_one_pending", "quote_id", unique=True, postgresql_where="status = 'pending'"),
    )
    quote_id: Mapped[uuid.UUID] = fk("quote.id")
    user_id: Mapped[uuid.UUID] = fk("app_user.id")
    amount_paise: Mapped[int]
    refunded_paise: Mapped[int] = mapped_column(default=0, server_default="0")
    status: Mapped[str] = mapped_column(String(10), default="pending")
    provider: Mapped[str] = mapped_column(String(30))
    provider_ref: Mapped[str] = mapped_column(String(80), unique=True)
    failure_reason: Mapped[str | None] = mapped_column(String(200))


class PaymentEvent(IdMixin, CreatedMixin, Base):
    """provider_event_id is unique, so a repeated message is processed only once."""
    __tablename__ = "payment_event"
    provider_event_id: Mapped[str] = mapped_column(String(80), unique=True)
    intent_id: Mapped[uuid.UUID] = fk("payment_intent.id")
    event_type: Mapped[str] = mapped_column(String(30))
    payload: Mapped[dict] = mapped_column(JSONB, default=dict)


class CustomerOrder(IdMixin, CreatedMixin, Base):
    __tablename__ = "customer_order"
    __table_args__ = (
        CheckConstraint(f"status in {ORDER_STATUSES}", name="status"),
        CheckConstraint("total_paise = goods_paise - discount_paise + delivery_paise + gst_added_paise", name="total"))
    order_no: Mapped[str] = mapped_column(String(20), unique=True)
    quote_id: Mapped[uuid.UUID] = fk("quote.id", unique=True)  # one accepted quote = one order
    payment_intent_id: Mapped[uuid.UUID] = fk("payment_intent.id", unique=True)
    buyer_user_id: Mapped[uuid.UUID] = fk("app_user.id")
    org_id: Mapped[uuid.UUID] = fk("organization.id")
    merchant_id: Mapped[uuid.UUID] = fk("merchant.id")
    agent_profile_id: Mapped[uuid.UUID | None] = fk("agent_profile.id")
    status: Mapped[str] = mapped_column(String(20), default="ordered")
    deliver_to: Mapped[str] = mapped_column(String(6))
    # A copy, because the buyer may change or delete the saved address later.
    address_encrypted: Mapped[str | None] = mapped_column(String(1500))
    promised_date: Mapped[date]
    accept_by: Mapped[datetime | None]
    goods_paise: Mapped[int]
    discount_paise: Mapped[int] = mapped_column(default=0, server_default="0")
    delivery_paise: Mapped[int]
    gst_added_paise: Mapped[int] = mapped_column(default=0, server_default="0")
    total_paise: Mapped[int]
    snapshot: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")  # facts and rules of that day
    delivered_at: Mapped[datetime | None]
    cancelled_by: Mapped[str | None] = mapped_column(String(10))  # buyer | merchant | system
    lines: Mapped[list["OrderLine"]] = relationship(lazy="selectin", order_by="OrderLine.title")
    events: Mapped[list["ShipmentEvent"]] = relationship(lazy="selectin", order_by="ShipmentEvent.event_at")
    shipments: Mapped[list["Shipment"]] = relationship(lazy="selectin", order_by="Shipment.created_at")
    merchant: Mapped[Merchant] = relationship(lazy="joined")


class OrderLine(IdMixin, Base):
    __tablename__ = "order_line"
    order_id: Mapped[uuid.UUID] = fk("customer_order.id", ondelete="CASCADE")
    offer_id: Mapped[uuid.UUID] = fk("offer.id")
    title: Mapped[str] = mapped_column(String(300))
    quantity: Mapped[int]
    unit_price_paise: Mapped[int]
    line_total_paise: Mapped[int]


class Shipment(IdMixin, CreatedMixin, Base):
    """One parcel. An order can have several; it is complete when all have arrived."""
    __tablename__ = "shipment"
    __table_args__ = (CheckConstraint("status in ('shipped','delivered')", name="status"),)
    order_id: Mapped[uuid.UUID] = fk("customer_order.id", ondelete="CASCADE")
    carrier: Mapped[str] = mapped_column(String(60))
    tracking_no: Mapped[str] = mapped_column(String(60), unique=True)
    status: Mapped[str] = mapped_column(String(12), default="shipped")


class ShipmentEvent(IdMixin, CreatedMixin, Base):
    """event_at is when it happened, created_at is when we heard about it. History is sorted by event_at."""
    __tablename__ = "shipment_event"
    order_id: Mapped[uuid.UUID] = fk("customer_order.id", ondelete="CASCADE")
    shipment_id: Mapped[uuid.UUID | None] = fk("shipment.id", ondelete="CASCADE")
    provider_event_id: Mapped[str | None] = mapped_column(String(80), unique=True)
    event_at: Mapped[datetime]
    status: Mapped[str] = mapped_column(String(20))
    note: Mapped[str] = mapped_column(String(300), default="")
    tracking_ref: Mapped[str | None] = mapped_column(String(60))


class ReturnRequest(IdMixin, CreatedMixin, Base):
    __tablename__ = "return_request"
    __table_args__ = (
        CheckConstraint("status in ('requested','approved','rejected','completed')", name="status"),
        CheckConstraint("solution in ('refund','replace','repair')", name="solution"))
    order_id: Mapped[uuid.UUID] = fk("customer_order.id")
    reason_code: Mapped[str] = mapped_column(String(30))
    solution: Mapped[str] = mapped_column(String(10))
    reason: Mapped[str] = mapped_column(String(500))
    photo_file_id: Mapped[uuid.UUID | None] = fk("stored_file.id")
    refund_paise: Mapped[int] = mapped_column(default=0, server_default="0")
    status: Mapped[str] = mapped_column(String(20), default="requested")
    merchant_note: Mapped[str | None] = mapped_column(String(500))
    order: Mapped[CustomerOrder] = relationship(lazy="joined")
    lines: Mapped[list["ReturnLine"]] = relationship(lazy="selectin")


class ReturnLine(IdMixin, Base):
    __tablename__ = "return_line"
    __table_args__ = (CheckConstraint("quantity > 0", name="quantity"),)
    return_id: Mapped[uuid.UUID] = fk("return_request.id", ondelete="CASCADE")
    order_line_id: Mapped[uuid.UUID] = fk("order_line.id")
    quantity: Mapped[int]


class Refund(IdMixin, CreatedMixin, Base):
    """'approved' does not mean the money has arrived: requested -> approved -> sent_to_partner -> completed."""
    __tablename__ = "refund"
    __table_args__ = (CheckConstraint("status in ('requested','approved','sent_to_partner','completed','failed')",
                                      name="status"), CheckConstraint("amount_paise > 0", name="amount"))
    payment_intent_id: Mapped[uuid.UUID] = fk("payment_intent.id")
    return_request_id: Mapped[uuid.UUID | None] = fk("return_request.id")
    amount_paise: Mapped[int]
    status: Mapped[str] = mapped_column(String(20), default="approved", server_default="completed")
    attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    provider_ref: Mapped[str | None] = mapped_column(String(80))
    reason: Mapped[str] = mapped_column(String(300))
