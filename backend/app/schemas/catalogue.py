from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, model_validator

from app.schemas.common import In, Out, Paise, Pincode
from app.schemas.search import OfferResult


class CategoryOut(Out):
    id: UUID
    slug: str
    parent_slug: str | None
    name: str
    attribute_schema: dict


class VariantIn(In):
    sku: str = Field(min_length=2, max_length=80, pattern=r"^[A-Za-z0-9._-]+$")
    name: str = Field(min_length=1, max_length=120)
    gtin: str | None = Field(None, max_length=14)
    attributes: dict[str, str | float] = Field(default_factory=dict, max_length=30)


class FactOut(BaseModel):
    """One product fact and where it came from."""
    name: str
    value: str | int | float
    source: str
    status: str


class VariantOut(BaseModel):
    id: UUID
    sku: str
    name: str
    gtin: str | None
    facts: list[FactOut]
    attributes: dict


class ProductCreate(In):
    category_slug: str
    name: str = Field(min_length=3, max_length=200)
    brand: str = Field(min_length=1, max_length=60)
    model: str = Field("", max_length=60)
    country_of_origin: str = Field("India", max_length=60)
    description: str = Field("", max_length=4000)
    variants: list[VariantIn] = Field(min_length=1, max_length=20)


class ProductUpdate(In):
    name: str | None = Field(None, min_length=3, max_length=200)
    brand: str | None = Field(None, min_length=1, max_length=60)
    model: str | None = Field(None, max_length=60)
    description: str | None = Field(None, max_length=4000)
    status: Literal["active", "archived"] | None = None
    version: int = Field(description="The version you loaded. A mismatch means somebody else changed the product")


class ProductOut(BaseModel):
    id: UUID
    name: str
    brand: str
    model: str
    description: str
    country_of_origin: str
    image_file_id: UUID | None
    category: str
    category_name: str
    status: str
    quality_score: int
    quality_issues: list[str]
    is_demo: bool
    version: int
    can_edit: bool
    offer_count: int
    from_price_paise: int | None
    variants: list[VariantOut]


class ProductDetail(ProductOut):
    offers: list[OfferResult]


class ImageIn(In):
    file_id: UUID


class CorrectionIn(In):
    field: str = Field(max_length=60, examples=["power_w"])
    new_value: str = Field(min_length=1, max_length=4000)
    reason: str = Field(min_length=5, max_length=500)


class CorrectionOut(BaseModel):
    id: UUID
    product_id: UUID
    product_name: str
    merchant_name: str
    field: str
    old_value: str
    new_value: str
    reason: str
    status: str
    created_at: datetime


class JoinSide(BaseModel):
    title: str
    brand: str
    model: str
    variant: str
    attributes: dict


class JoinOut(BaseModel):
    """Two rows side by side for the operator."""
    id: UUID
    merchant_name: str
    product_id: UUID
    points: int
    parts: dict[str, int]
    status: str
    row: JoinSide
    known: JoinSide
    created_at: datetime


class JoinDecision(In):
    decision: Literal["join", "separate"]
    note: str = Field("", max_length=300)


class NoteIn(In):
    note: str = Field(min_length=3, max_length=300)


class PriceStepIn(In):
    min_qty: int = Field(ge=2, le=1_000_000)
    unit_price_paise: Paise = Field(gt=0)


class OfferFields(In):
    price_paise: Paise = Field(gt=0)
    mrp_paise: Paise | None = Field(None, gt=0)
    stock_qty: int = Field(ge=0, le=10_000_000)
    moq: int = Field(1, ge=1, le=1_000_000)
    gst_rate_bp: int = Field(1800, ge=0, le=4000)
    price_includes_gst: bool = True
    status: Literal["active", "paused"] = "active"
    price_steps: list[PriceStepIn] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def check(self):
        if self.mrp_paise and self.price_paise > self.mrp_paise:
            raise ValueError("The price must not be above the MRP")
        self.price_steps.sort(key=lambda s: s.min_qty)
        price = self.price_paise
        for step in self.price_steps:
            if step.unit_price_paise >= price:
                raise ValueError("Each bulk step must be cheaper than the one before")
            price = step.unit_price_paise
        if len({s.min_qty for s in self.price_steps}) != len(self.price_steps):
            raise ValueError("Two bulk steps have the same quantity")
        return self


class OfferCreate(OfferFields):
    variant_id: UUID
    merchant_sku: str = Field(min_length=1, max_length=80)


class MyOfferOut(BaseModel):
    id: UUID
    variant_id: UUID
    product_id: UUID
    title: str
    merchant_sku: str
    price_paise: int
    mrp_paise: int | None
    held_price_paise: int | None
    stock_qty: int
    reserved_qty: int
    moq: int
    gst_rate_bp: int
    price_includes_gst: bool
    status: str
    price_steps: list[PriceStepIn]
    stock_updated_at: datetime
    stock_freshness: str


class PricePoint(Out):
    price_paise: int
    created_at: datetime


class PriceCheckOut(BaseModel):
    unit_price_paise: int
    quantity: int
    goods_paise: int
    delivery_paise: int
    before_gst_paise: int
    gst_added_paise: int
    gst_included_paise: int
    total_paise: int
    cheaper_quantity: int | None = Field(None, description="A larger quantity that costs less in total")
    cheaper_goods_paise: int | None = None


class DeliveryRuleIn(In):
    pin_from: int = Field(ge=100_000, le=999_999, examples=[411001])
    pin_to: int = Field(ge=100_000, le=999_999, examples=[411062])
    charge_paise: Paise
    free_above_paise: Paise | None = None
    days: int = Field(ge=0, le=90)


class MerchantUpdate(In):
    display_name: str = Field(min_length=2, max_length=150)
    description: str = Field("", max_length=1000)
    support_email: EmailStr
    support_phone: str = Field(pattern=r"^\+?[0-9 ]{10,15}$")
    packing_days: int = Field(0, ge=0, le=10)
    return_window_days: int = Field(7, ge=0, le=90)
    return_cost_paise: Paise = 0
    return_notes: str = Field("", max_length=500)
    delivery_rules: list[DeliveryRuleIn] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def areas(self):
        if any(r.pin_from > r.pin_to for r in self.delivery_rules):
            raise ValueError("An area must start with the smaller PIN code")
        if len({(r.pin_from, r.pin_to) for r in self.delivery_rules}) != len(self.delivery_rules):
            raise ValueError("Each delivery area may appear only once")
        return self


class MerchantDetails(In):
    """What a new merchant must give before the review."""
    legal_name: str = Field(min_length=2, max_length=150)
    trade_name: str = Field(min_length=2, max_length=150)
    gstin: str | None = Field(None, max_length=15, examples=["00AAAAA0000A1ZI"])
    address: str = Field(min_length=5, max_length=500)
    city: str = Field(min_length=2, max_length=80)
    pincode: Pincode
    support_phone: str = Field(pattern=r"^\+?[0-9 ]{10,15}$")


class ReliabilityOut(BaseModel):
    """How the score was calculated: 100 - 3 x cancelled% - 2 x late%."""
    score: float | None
    is_new: bool
    orders: int
    cancelled_pct: float
    late_pct: float
    cancelled_effect: float
    late_effect: float


class DocumentOut(BaseModel):
    title: str
    file_id: UUID


class MerchantOut(BaseModel):
    id: UUID
    status: str
    review_note: str | None
    supplies_b2b: bool
    display_name: str
    legal_name: str
    description: str
    support_email: str | None
    support_phone: str | None
    address: str | None
    city: str | None
    pincode: str | None
    gstin: str | None
    packing_days: int
    return_window_days: int
    return_cost_paise: int
    return_notes: str
    delivery_rules: list[DeliveryRuleIn]
    documents: list[DocumentOut]
    reliability: ReliabilityOut


class BankAccountIn(In):
    """The number goes to the (simulated) payment partner. ShopSherpa keeps only a token and the last digits."""
    account_number: str = Field(pattern=r"^\d{9,18}$")
    ifsc: str = Field(pattern=r"^[A-Z]{4}0[A-Z0-9]{6}$")
    code: str = Field(min_length=6, max_length=6, description="One-time code")


class BankAccountOut(BaseModel):
    last_digits: str
    usable_from: datetime
    in_use: bool


class CouponIn(In):
    code: str = Field(pattern=r"^[A-Z0-9]{3,30}$")
    amount_paise: Paise = Field(gt=0)
    minimum_paise: Paise = 0
    valid_until: datetime


class CouponOut(Out):
    id: UUID
    code: str
    amount_paise: int
    minimum_paise: int
    valid_until: datetime


class TaskOut(BaseModel):
    title: str
    link: str
    urgent: bool = False


class MerchantDashboard(BaseModel):
    merchant_status: str
    tasks: list[TaskOut]
    reliability: ReliabilityOut
    active_offers: int
    hidden_offers: int
    average_quality: int
    sales_30_days_paise: int
    orders_30_days: int
