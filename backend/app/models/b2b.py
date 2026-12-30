import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedMixin, IdMixin, fk
from app.models.identity import Merchant

RFQ_STATUSES = ("draft", "open", "closed", "awaiting_approval", "approved", "rejected", "ordered")


class Rfq(IdMixin, CreatedMixin, Base):
    """Request for quotation, owned by the buying company."""
    __tablename__ = "rfq"
    __table_args__ = (
        CheckConstraint(f"status in {RFQ_STATUSES}", name="status"),
        CheckConstraint("weight_price + weight_delivery + weight_reliability = 100", name="weights"),
        CheckConstraint("required_days > 0", name="days"),
    )
    rfq_no: Mapped[str] = mapped_column(String(20), unique=True)
    org_id: Mapped[uuid.UUID] = fk("organization.id")
    created_by_user_id: Mapped[uuid.UUID] = fk("app_user.id")
    created_by_profile_id: Mapped[uuid.UUID | None] = fk("agent_profile.id")
    title: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="draft")
    deliver_to: Mapped[str] = mapped_column(String(6))
    required_days: Mapped[int]
    required_by: Mapped[date]
    deadline_at: Mapped[datetime]
    round_no: Mapped[int] = mapped_column(default=1, server_default="1")  # 2 after "ask for revised offers"
    min_warranty_months: Mapped[int] = mapped_column(default=0, server_default="0")
    budget_category: Mapped[str | None] = mapped_column(String(60))
    weight_price: Mapped[int] = mapped_column(default=50)
    weight_delivery: Mapped[int] = mapped_column(default=25)
    weight_reliability: Mapped[int] = mapped_column(default=25)
    is_demo: Mapped[bool] = mapped_column(default=False)
    line: Mapped["RfqLine"] = relationship(lazy="selectin", uselist=False)
    suppliers: Mapped[list["RfqSupplier"]] = relationship(lazy="selectin")
    deliveries: Mapped[list["RfqDelivery"]] = relationship(lazy="selectin", cascade="all, delete-orphan",
                                                           order_by="RfqDelivery.label")
    questions: Mapped[list["RfqQuestion"]] = relationship(lazy="selectin", order_by="RfqQuestion.created_at")


class RfqLine(IdMixin, Base):
    """Version 1 supports one item per RFQ (the unique rfq_id enforces it)."""
    __tablename__ = "rfq_line"
    __table_args__ = (CheckConstraint("quantity > 0", name="quantity"),)
    rfq_id: Mapped[uuid.UUID] = fk("rfq.id", ondelete="CASCADE", unique=True)
    description: Mapped[str] = mapped_column(String(300))
    specifications: Mapped[str] = mapped_column(Text, default="")
    quantity: Mapped[int]


class RfqDelivery(IdMixin, Base):
    """One warehouse and its share. The shares add up to the quantity."""
    __tablename__ = "rfq_delivery"
    __table_args__ = (CheckConstraint("quantity > 0", name="quantity"),)
    rfq_id: Mapped[uuid.UUID] = fk("rfq.id", ondelete="CASCADE")
    label: Mapped[str] = mapped_column(String(80))
    pincode: Mapped[str] = mapped_column(String(6))
    quantity: Mapped[int]


class RfqQuestion(IdMixin, CreatedMixin, Base):
    """All invited suppliers see the question and the answer, never who asked."""
    __tablename__ = "rfq_question"
    rfq_id: Mapped[uuid.UUID] = fk("rfq.id", ondelete="CASCADE")
    merchant_id: Mapped[uuid.UUID] = fk("merchant.id")
    question: Mapped[str] = mapped_column(String(500))
    answer: Mapped[str | None] = mapped_column(String(1000))
    answered_at: Mapped[datetime | None]


class OrgBudget(IdMixin, CreatedMixin, Base):
    """What a company may spend on a category this year. The approver sees what is left."""
    __tablename__ = "org_budget"
    __table_args__ = (UniqueConstraint("org_id", "category"), CheckConstraint("amount_paise > 0", name="amount"))
    org_id: Mapped[uuid.UUID] = fk("organization.id")
    category: Mapped[str] = mapped_column(String(60))
    amount_paise: Mapped[int]


class RfqSupplier(IdMixin, CreatedMixin, Base):
    __tablename__ = "rfq_supplier"
    __table_args__ = (UniqueConstraint("rfq_id", "merchant_id"),
                      CheckConstraint("status in ('invited','quoted','declined')", name="status"))
    rfq_id: Mapped[uuid.UUID] = fk("rfq.id", ondelete="CASCADE")
    merchant_id: Mapped[uuid.UUID] = fk("merchant.id")
    status: Mapped[str] = mapped_column(String(10), default="invited")
    merchant: Mapped[Merchant] = relationship(lazy="joined")


class SupplierQuote(IdMixin, CreatedMixin, Base):
    __tablename__ = "supplier_quote"
    __table_args__ = (UniqueConstraint("rfq_id", "merchant_id"),)
    rfq_id: Mapped[uuid.UUID] = fk("rfq.id", ondelete="CASCADE")
    merchant_id: Mapped[uuid.UUID] = fk("merchant.id")
    current_version: Mapped[int] = mapped_column(default=0)
    late_accepted: Mapped[bool] = mapped_column(default=False, server_default="false")  # an approver let it in
    merchant: Mapped[Merchant] = relationship(lazy="joined")
    versions: Mapped[list["SupplierQuoteVersion"]] = relationship(
        lazy="selectin", order_by="SupplierQuoteVersion.version")

    @property
    def current(self) -> "SupplierQuoteVersion":
        return self.versions[-1]


class SupplierQuoteVersion(IdMixin, CreatedMixin, Base):
    """landed_paise excludes GST; total_paise includes it. The two are never mixed."""
    __tablename__ = "supplier_quote_version"
    __table_args__ = (
        UniqueConstraint("supplier_quote_id", "version"),
        CheckConstraint("landed_paise = goods_paise + freight_paise", name="landed"),
        CheckConstraint("total_paise = landed_paise + gst_paise", name="total"),
        CheckConstraint("delivery_days > 0", name="days"),
        CheckConstraint("offered_quantity > 0 and pack_size > 0", name="quantity"),
    )
    supplier_quote_id: Mapped[uuid.UUID] = fk("supplier_quote.id", ondelete="CASCADE")
    version: Mapped[int]
    unit_price_paise: Mapped[int]
    goods_paise: Mapped[int]
    freight_paise: Mapped[int]
    landed_paise: Mapped[int]
    gst_rate_bp: Mapped[int]
    gst_paise: Mapped[int]
    total_paise: Mapped[int]
    delivery_days: Mapped[int]
    offered_quantity: Mapped[int]                         # less than asked = "partial quantity"
    pack_size: Mapped[int] = mapped_column(default=1, server_default="1")  # price given per box of n pieces
    pack_price_paise: Mapped[int]                         # the price as the supplier wrote it
    warranty_months: Mapped[int] = mapped_column(default=0, server_default="0")
    valid_until: Mapped[date]
    round_no: Mapped[int] = mapped_column(default=1, server_default="1")
    is_late: Mapped[bool] = mapped_column(default=False, server_default="false")
    notes: Mapped[str] = mapped_column(String(500), default="")


class Award(IdMixin, CreatedMixin, Base):
    """The recommended supplier and the company's decision on it."""
    __tablename__ = "award"
    __table_args__ = (CheckConstraint("status in ('pending','approved','rejected')", name="status"),)
    rfq_id: Mapped[uuid.UUID] = fk("rfq.id", unique=True)
    quote_version_id: Mapped[uuid.UUID] = fk("supplier_quote_version.id")
    merchant_id: Mapped[uuid.UUID] = fk("merchant.id")
    recommended_by_user_id: Mapped[uuid.UUID] = fk("app_user.id")
    score: Mapped[float]
    reason: Mapped[str] = mapped_column(Text)            # written by the requester
    comparison: Mapped[str] = mapped_column(Text, default="", server_default="")  # calculated sentences
    question: Mapped[str | None] = mapped_column(String(500))  # from the approver
    question_answer: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(10), default="pending")
    decided_by_user_id: Mapped[uuid.UUID | None] = fk("app_user.id")
    decided_at: Mapped[datetime | None]
    decision_note: Mapped[str | None] = mapped_column(String(500))
    quote_version: Mapped[SupplierQuoteVersion] = relationship(lazy="joined")
    merchant: Mapped[Merchant] = relationship(lazy="joined")


class PurchaseOrder(IdMixin, CreatedMixin, Base):
    __tablename__ = "purchase_order"
    __table_args__ = (CheckConstraint("status in ('issued','part_received','received')", name="status"),
                      CheckConstraint("total_paise = goods_paise + freight_paise + gst_paise", name="total"))
    po_no: Mapped[str] = mapped_column(String(20), unique=True)
    rfq_id: Mapped[uuid.UUID] = fk("rfq.id", unique=True)
    org_id: Mapped[uuid.UUID] = fk("organization.id")
    merchant_id: Mapped[uuid.UUID] = fk("merchant.id")
    issued_by_user_id: Mapped[uuid.UUID] = fk("app_user.id")
    status: Mapped[str] = mapped_column(String(20), default="issued")
    description: Mapped[str] = mapped_column(String(300))
    deliver_to: Mapped[str] = mapped_column(String(6))
    deliver_by: Mapped[date]
    quantity: Mapped[int]
    unit_price_paise: Mapped[int]
    goods_paise: Mapped[int]
    freight_paise: Mapped[int]
    gst_rate_bp: Mapped[int]
    gst_paise: Mapped[int]
    total_paise: Mapped[int]
    merchant: Mapped[Merchant] = relationship(lazy="joined")
    receipts: Mapped[list["GoodsReceipt"]] = relationship(lazy="selectin", order_by="GoodsReceipt.created_at")
    invoices: Mapped[list["SupplierInvoice"]] = relationship(lazy="selectin", order_by="SupplierInvoice.created_at")


class GoodsReceipt(IdMixin, CreatedMixin, Base):
    __tablename__ = "goods_receipt"
    __table_args__ = (CheckConstraint("quantity_accepted >= 0 and quantity_rejected >= 0 "
                                      "and quantity_accepted + quantity_rejected > 0", name="quantity"),)
    po_id: Mapped[uuid.UUID] = fk("purchase_order.id")
    received_by_user_id: Mapped[uuid.UUID] = fk("app_user.id")
    quantity_accepted: Mapped[int]
    quantity_rejected: Mapped[int] = mapped_column(default=0)
    notes: Mapped[str] = mapped_column(String(500), default="")


class SupplierInvoice(IdMixin, CreatedMixin, Base):
    """Compared with the purchase order and goods received (three-way match)."""
    __tablename__ = "supplier_invoice"
    __table_args__ = (UniqueConstraint("merchant_id", "invoice_no"),
                      CheckConstraint("quantity > 0", name="quantity"))
    po_id: Mapped[uuid.UUID] = fk("purchase_order.id")
    merchant_id: Mapped[uuid.UUID] = fk("merchant.id")
    invoice_no: Mapped[str] = mapped_column(String(60))
    quantity: Mapped[int]
    unit_price_paise: Mapped[int]
    freight_paise: Mapped[int]
    gst_paise: Mapped[int]
    total_paise: Mapped[int]
