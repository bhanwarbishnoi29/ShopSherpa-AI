import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Index, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedMixin, IdMixin, fk
from app.models.identity import Merchant


class Category(IdMixin, Base):
    __tablename__ = "category"
    slug: Mapped[str] = mapped_column(String(60), unique=True)
    # "kitchen" for "mixer_grinder". Top-level categories have none. Agents are limited by top-level category.
    parent_slug: Mapped[str | None] = mapped_column(String(60), index=True)
    name: Mapped[str] = mapped_column(String(120))
    # Words that mean this category, English and Hindi. The rule parser reads them.
    synonyms: Mapped[list] = mapped_column(JSONB, default=list)
    # {"power_w": {"label": "Power", "unit": "W", "type": "number", "required": true}, ...}
    attribute_schema: Mapped[dict] = mapped_column(JSONB, default=dict)


class Product(IdMixin, CreatedMixin, Base):
    """Shared catalogue record. Everyone can see it; only the creating organization or an operator edits it."""
    __tablename__ = "product"
    __table_args__ = (Index("ix_product_match", "category_id", "model"),
                      CheckConstraint("status in ('active','archived')", name="status"))
    category_id: Mapped[uuid.UUID] = fk("category.id")
    created_by_org_id: Mapped[uuid.UUID] = fk("organization.id")
    name: Mapped[str] = mapped_column(String(200))
    brand: Mapped[str] = mapped_column(String(100))
    model: Mapped[str] = mapped_column(String(60), default="", server_default="")
    country_of_origin: Mapped[str] = mapped_column(String(60), default="India", server_default="India")
    image_file_id: Mapped[uuid.UUID | None] = fk("stored_file.id")
    image_reported: Mapped[bool] = mapped_column(default=False, server_default="false")  # hidden during the check
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="active")
    quality_score: Mapped[int] = mapped_column(default=0)
    is_demo: Mapped[bool] = mapped_column(default=False)
    version: Mapped[int] = mapped_column(default=1)
    category: Mapped[Category] = relationship(lazy="joined")
    variants: Mapped[list["Variant"]] = relationship(back_populates="product", order_by="Variant.sku")
    __mapper_args__ = {"version_id_col": version}

    @property
    def shown_image_id(self) -> uuid.UUID | None:
        return None if self.image_reported else self.image_file_id

    @property
    def title(self) -> str:
        """Brand and name. Titles from feeds usually start with the brand already."""
        return self.name if self.name.lower().startswith(self.brand.lower()) else f"{self.brand} {self.name}"


class Variant(IdMixin, Base):
    __tablename__ = "variant"
    product_id: Mapped[uuid.UUID] = fk("product.id", ondelete="CASCADE")
    sku: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    gtin: Mapped[str | None] = mapped_column(String(14), unique=True)  # the number under the barcode
    colour: Mapped[str] = mapped_column(String(30), default="", server_default="")
    product: Mapped[Product] = relationship(back_populates="variants", lazy="joined")
    attributes: Mapped[list["ProductAttribute"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", order_by="ProductAttribute.name")


class ProductAttribute(IdMixin, Base):
    __tablename__ = "product_attribute"
    __table_args__ = (UniqueConstraint("variant_id", "name"), Index("ix_attr_name_num", "name", "value_num"),
                      CheckConstraint("value_num is not null or value_text is not null", name="has_value"),
                      CheckConstraint("source in ('feed','merchant','operator','suggestion')", name="source"),
                      CheckConstraint("status in ('confirmed','suggested')", name="status"))
    variant_id: Mapped[uuid.UUID] = fk("variant.id", ondelete="CASCADE")
    name: Mapped[str] = mapped_column(String(60))
    value_text: Mapped[str | None] = mapped_column(String(200))
    value_num: Mapped[Decimal | None] = mapped_column(Numeric(14, 3))
    # Where the fact came from. A suggestion stays "suggested" until the merchant confirms it.
    source: Mapped[str] = mapped_column(String(12), default="merchant", server_default="merchant")
    status: Mapped[str] = mapped_column(String(10), default="confirmed", server_default="confirmed")

    @property
    def value(self):
        if self.value_num is None:
            return self.value_text
        return int(self.value_num) if self.value_num == int(self.value_num) else float(self.value_num)


class Offer(IdMixin, CreatedMixin, Base):
    """One merchant's price and stock for one variant."""
    __tablename__ = "offer"
    __table_args__ = (
        UniqueConstraint("merchant_id", "merchant_sku"),
        UniqueConstraint("merchant_id", "variant_id"),
        CheckConstraint("price_paise > 0", name="price_positive"),
        CheckConstraint("mrp_paise is null or price_paise <= mrp_paise", name="price_within_mrp"),
        CheckConstraint("stock_qty >= 0", name="stock_not_negative"),
        # The final guard against overselling: the database itself refuses it.
        CheckConstraint("reserved_qty >= 0 and reserved_qty <= stock_qty", name="reserved_within_stock"),
        CheckConstraint("moq >= 1", name="moq"),
        CheckConstraint("status in ('active','paused')", name="status"),
    )
    merchant_id: Mapped[uuid.UUID] = fk("merchant.id")
    variant_id: Mapped[uuid.UUID] = fk("variant.id")
    merchant_sku: Mapped[str] = mapped_column(String(80))
    feed_id: Mapped[uuid.UUID | None] = fk("feed.id", ondelete="SET NULL")
    title: Mapped[str] = mapped_column(String(200), default="", server_default="")  # the merchant's own wording
    area_from: Mapped[int | None]  # a smaller delivery area for this offer only
    area_to: Mapped[int | None]
    price_paise: Mapped[int]
    mrp_paise: Mapped[int | None]
    # A feed price that differs by more than 50% waits here until the merchant confirms it.
    held_price_paise: Mapped[int | None]
    missing_runs: Mapped[int] = mapped_column(default=0, server_default="0")
    gst_rate_bp: Mapped[int] = mapped_column(default=1800)
    price_includes_gst: Mapped[bool] = mapped_column(default=True)
    stock_qty: Mapped[int] = mapped_column(default=0)
    reserved_qty: Mapped[int] = mapped_column(default=0)
    moq: Mapped[int] = mapped_column(default=1)
    # When the merchant counted the stock, not when we received the file.
    stock_updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
    status: Mapped[str] = mapped_column(String(20), default="active")
    merchant: Mapped[Merchant] = relationship(lazy="joined")
    variant: Mapped[Variant] = relationship(lazy="joined")
    price_steps: Mapped[list["PriceStep"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", order_by="PriceStep.min_qty")

    @property
    def available_qty(self) -> int:
        return self.stock_qty - self.reserved_qty


class PriceStep(IdMixin, Base):
    """Bulk price: from min_qty units, each unit costs unit_price_paise."""
    __tablename__ = "price_step"
    __table_args__ = (UniqueConstraint("offer_id", "min_qty"),
                      CheckConstraint("min_qty > 1 and unit_price_paise > 0", name="valid"))
    offer_id: Mapped[uuid.UUID] = fk("offer.id", ondelete="CASCADE")
    min_qty: Mapped[int]
    unit_price_paise: Mapped[int]


class PriceHistory(IdMixin, CreatedMixin, Base):
    __tablename__ = "price_history"
    offer_id: Mapped[uuid.UUID] = fk("offer.id", ondelete="CASCADE")
    price_paise: Mapped[int]


class OfferChange(IdMixin, CreatedMixin, Base):
    """What a feed run changed: old value, new value and the run."""
    __tablename__ = "offer_change"
    offer_id: Mapped[uuid.UUID] = fk("offer.id", ondelete="CASCADE")
    run_id: Mapped[uuid.UUID | None] = fk("feed_run.id")
    field: Mapped[str] = mapped_column(String(20))
    old_value: Mapped[str | None] = mapped_column(String(60))
    new_value: Mapped[str] = mapped_column(String(60))


class MatchDecision(IdMixin, CreatedMixin, Base):
    """Are two descriptions the same product? 90 points join, 70 to 89 wait for an operator."""
    __tablename__ = "match_decision"
    __table_args__ = (CheckConstraint("status in ('auto_joined','waiting','joined','separate')", name="status"),)
    merchant_id: Mapped[uuid.UUID] = fk("merchant.id")
    product_id: Mapped[uuid.UUID] = fk("product.id")  # the existing product
    offer_id: Mapped[uuid.UUID | None] = fk("offer.id", ondelete="SET NULL")
    points: Mapped[int]
    parts: Mapped[dict] = mapped_column(JSONB)
    row: Mapped[dict] = mapped_column(JSONB)  # the checked feed row, so it can be published after the decision
    status: Mapped[str] = mapped_column(String(12))
    decided_by_user_id: Mapped[uuid.UUID | None] = fk("app_user.id")
    note: Mapped[str | None] = mapped_column(String(300))
    product: Mapped[Product] = relationship(lazy="joined")
    merchant: Mapped[Merchant] = relationship(lazy="joined")


class ProductCorrection(IdMixin, CreatedMixin, Base):
    """A merchant's proposal to change a shared product that somebody else created."""
    __tablename__ = "product_correction"
    __table_args__ = (CheckConstraint("status in ('waiting','accepted','rejected')", name="status"),)
    product_id: Mapped[uuid.UUID] = fk("product.id", ondelete="CASCADE")
    merchant_id: Mapped[uuid.UUID] = fk("merchant.id")
    field: Mapped[str] = mapped_column(String(60))
    old_value: Mapped[str] = mapped_column(String(4000), default="")
    new_value: Mapped[str] = mapped_column(String(4000))
    reason: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(10), default="waiting")
    product: Mapped[Product] = relationship(lazy="joined")
    merchant: Mapped[Merchant] = relationship(lazy="joined")


class Coupon(IdMixin, CreatedMixin, Base):
    __tablename__ = "coupon"
    __table_args__ = (UniqueConstraint("merchant_id", "code"), CheckConstraint("amount_paise > 0", name="amount"))
    merchant_id: Mapped[uuid.UUID] = fk("merchant.id", ondelete="CASCADE")
    code: Mapped[str] = mapped_column(String(30))
    amount_paise: Mapped[int]
    minimum_paise: Mapped[int] = mapped_column(default=0)
    valid_until: Mapped[datetime]


class DeliveryRule(IdMixin, Base):
    """An area from pin_from to pin_to. If several areas contain a PIN code, the smallest one is used."""
    __tablename__ = "delivery_rule"
    __table_args__ = (UniqueConstraint("merchant_id", "pin_from", "pin_to"),
                      CheckConstraint("charge_paise >= 0 and days >= 0", name="valid"),
                      CheckConstraint("pin_from between 100000 and 999999 and pin_to between pin_from and 999999",
                                      name="area"))
    merchant_id: Mapped[uuid.UUID] = fk("merchant.id", ondelete="CASCADE")
    pin_from: Mapped[int]
    pin_to: Mapped[int]
    charge_paise: Mapped[int]
    free_above_paise: Mapped[int | None]
    days: Mapped[int]


class ReturnRule(IdMixin, Base):
    __tablename__ = "return_rule"
    __table_args__ = (CheckConstraint("window_days >= 0", name="window"),)
    merchant_id: Mapped[uuid.UUID] = fk("merchant.id", ondelete="CASCADE", unique=True)
    window_days: Mapped[int] = mapped_column(default=7)
    # Kept from the refund when the buyer only changed their mind. Shown before the purchase.
    return_cost_paise: Mapped[int] = mapped_column(default=0, server_default="0")
    notes: Mapped[str] = mapped_column(String(500), default="")
