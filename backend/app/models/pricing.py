import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Index, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedMixin, IdMixin, fk
from app.models.catalogue import Offer
from app.models.identity import Merchant


class SearchSession(IdMixin, CreatedMixin, Base):
    """What was asked and shown. It never says who asked. Rows without an agent are deleted after 90 days."""
    __tablename__ = "search_session"
    agent_profile_id: Mapped[uuid.UUID | None] = fk("agent_profile.id")
    query_text: Mapped[str | None] = mapped_column(Text)
    filters: Mapped[dict] = mapped_column(JSONB)
    mode: Mapped[str] = mapped_column(String(12), default="filters", server_default="filters")
    ranking_version: Mapped[str] = mapped_column(String(20), default="", server_default="")
    result_count: Mapped[int] = mapped_column(default=0)
    chosen_offer_id: Mapped[uuid.UUID | None] = fk("offer.id", ondelete="SET NULL")


class SearchResult(IdMixin, Base):
    __tablename__ = "search_result"
    session_id: Mapped[uuid.UUID] = fk("search_session.id", ondelete="CASCADE")
    offer_id: Mapped[uuid.UUID] = fk("offer.id", ondelete="CASCADE")
    rank: Mapped[int]
    score: Mapped[float]
    parts: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    landed_cost_paise: Mapped[int]


class Quote(IdMixin, CreatedMixin, Base):
    """A price held for 15 minutes.

    open -> approved -> payment_pending -> ordered, or rejected/expired/cancelled/replaced.
    A failed payment goes back to open: the quote stays valid for the rest of its time.
    """
    __tablename__ = "quote"
    __table_args__ = (
        CheckConstraint("status in ('open','approved','payment_pending','ordered','rejected','expired','cancelled',"
                        "'replaced')",
                        name="status"),
        CheckConstraint("total_paise = goods_paise - discount_paise + delivery_paise + gst_added_paise", name="total_adds_up"),
    )
    buyer_user_id: Mapped[uuid.UUID] = fk("app_user.id")
    org_id: Mapped[uuid.UUID] = fk("organization.id")
    merchant_id: Mapped[uuid.UUID] = fk("merchant.id")
    agent_profile_id: Mapped[uuid.UUID | None] = fk("agent_profile.id")
    refreshed_from_id: Mapped[uuid.UUID | None] = fk("quote.id")
    quote_no: Mapped[str] = mapped_column(String(20), unique=True)
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)
    coupon_code: Mapped[str | None] = mapped_column(String(30))
    # A fingerprint of seller, items, prices and place. Any change gives a different value.
    content_hash: Mapped[str] = mapped_column(String(64), default="", server_default="")
    deliver_to: Mapped[str] = mapped_column(String(6))
    promised_date: Mapped[date]
    goods_paise: Mapped[int]
    discount_paise: Mapped[int] = mapped_column(default=0, server_default="0")
    delivery_paise: Mapped[int]
    gst_added_paise: Mapped[int]     # added on top (business prices)
    gst_included_paise: Mapped[int]  # already inside the price (consumer prices)
    total_paise: Mapped[int]
    expires_at: Mapped[datetime]
    lines: Mapped[list["QuoteLine"]] = relationship(lazy="selectin")
    merchant: Mapped[Merchant] = relationship(lazy="joined")


class QuoteLine(IdMixin, Base):
    __tablename__ = "quote_line"
    __table_args__ = (CheckConstraint("quantity > 0", name="quantity"),
                      CheckConstraint("line_total_paise = quantity * unit_price_paise", name="total"))
    quote_id: Mapped[uuid.UUID] = fk("quote.id", ondelete="CASCADE")
    offer_id: Mapped[uuid.UUID] = fk("offer.id")
    title: Mapped[str] = mapped_column(String(300))
    quantity: Mapped[int]
    unit_price_paise: Mapped[int]
    line_total_paise: Mapped[int]
    offer: Mapped[Offer] = relationship(lazy="joined")


class CartItem(IdMixin, CreatedMixin, Base):
    __tablename__ = "cart_item"
    __table_args__ = (UniqueConstraint("user_id", "offer_id"), CheckConstraint("quantity > 0", name="quantity"))
    org_id: Mapped[uuid.UUID] = fk("organization.id")
    user_id: Mapped[uuid.UUID] = fk("app_user.id", ondelete="CASCADE")
    offer_id: Mapped[uuid.UUID] = fk("offer.id", ondelete="CASCADE")
    quantity: Mapped[int]
    offer: Mapped[Offer] = relationship(lazy="joined")


class StockReservation(IdMixin, CreatedMixin, Base):
    __tablename__ = "stock_reservation"
    __table_args__ = (CheckConstraint("status in ('held','consumed','released')", name="status"),
                      Index("ix_reservation_offer_expiry", "offer_id", "expires_at"))
    quote_id: Mapped[uuid.UUID] = fk("quote.id", ondelete="CASCADE")
    offer_id: Mapped[uuid.UUID] = fk("offer.id")
    quantity: Mapped[int]
    status: Mapped[str] = mapped_column(String(10), default="held")
    expires_at: Mapped[datetime]
