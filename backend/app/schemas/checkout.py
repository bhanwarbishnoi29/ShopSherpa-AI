from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field

from app.schemas.common import In, Out, Paise, Pincode, Quantity

ReasonCode = Literal["damaged", "wrong_item", "not_as_described", "changed_mind", "other"]


class QuoteItem(In):
    offer_id: UUID
    quantity: Quantity = 1


class QuoteCreate(In):
    items: list[QuoteItem] = Field(min_length=1, max_length=20)
    deliver_to: Pincode
    coupon: str | None = Field(None, max_length=30)
    search_id: UUID | None = Field(None, description="The search that showed this offer. Stored without a name")


class QuoteLineOut(Out):
    offer_id: UUID
    title: str
    quantity: int
    unit_price_paise: int
    line_total_paise: int


class OrderLineOut(QuoteLineOut):
    id: UUID


class Change(BaseModel):
    """One difference between the old quote and the current price or stock."""
    field: str
    label: str
    old: str
    new: str


class AgentUse(BaseModel):
    profile_id: UUID
    name: str
    note: str | None
    used_paise: int
    monthly_limit_paise: int


class QuoteOut(Out):
    id: UUID
    quote_no: str
    status: str
    merchant_id: UUID
    merchant_name: str
    merchant_city: str | None
    product_id: UUID
    agent: AgentUse | None = None
    deliver_to: str
    promised_date: date
    goods_paise: int
    discount_paise: int
    coupon_code: str | None
    delivery_paise: int
    gst_added_paise: int
    gst_included_paise: int
    total_paise: int
    returns: str
    stock_age_hours: float
    expires_at: datetime
    created_at: datetime
    lines: list[QuoteLineOut]
    changes: list[Change] = []
    previous_total_paise: int | None = None
    previous_at: datetime | None = None
    payment_id: UUID | None = None
    payment_failed: str | None = None
    order_id: UUID | None = None


class ApproveRequest(In):
    approved_total_paise: Paise = Field(description="The total the buyer saw. It must equal the quote total")
    address_id: UUID
    payment_method: Literal["upi", "card", "netbanking"] = "upi"


class PaymentOut(BaseModel):
    id: UUID
    quote_id: UUID
    status: str
    amount_paise: int
    provider: str
    redirect_url: str
    failure_reason: str | None
    message: str | None
    order_id: UUID | None = None
    order_no: str | None = None


class PartnerSimulation(In):
    """What the pretend payment partner should do. It then sends signed messages like a real one."""
    outcome: Literal["paid", "failed", "wrong_amount"] = "paid"
    send_twice: bool = False


class PaymentMessage(BaseModel):
    event_id: str = Field(min_length=3, max_length=80)
    payment_id: str = Field(max_length=80)
    status: Literal["paid", "failed"]
    amount: str = Field(max_length=20)


class DeliveryMessage(In):
    event_id: str = Field(min_length=3, max_length=80)
    tracking_no: str = Field(max_length=60)
    status: str = Field(max_length=40)
    place: str = Field("", max_length=100)
    at: AwareDatetime


class CartItemIn(In):
    offer_id: UUID
    quantity: Quantity = 1


class CartGroup(BaseModel):
    """One seller. Checkout makes one quote and later one order for each seller."""
    merchant_id: UUID
    merchant_name: str
    items: list[dict]
    goods_paise: int
    delivery_paise: int | None
    total_paise: int


class CartCheckout(In):
    deliver_to: Pincode


class ShipmentEventOut(Out):
    status: str
    note: str
    tracking_ref: str | None
    event_at: datetime


class ShipmentOut(Out):
    carrier: str
    tracking_no: str
    status: str


class RefundOut(Out):
    amount_paise: int
    status: str
    reason: str
    created_at: datetime


class ReturnOut(BaseModel):
    id: UUID
    order_id: UUID
    order_no: str
    reason_code: str
    solution: str
    reason: str
    photo_file_id: UUID | None
    refund_paise: int
    refund_status: str | None
    status: str
    merchant_note: str | None
    items: list[str]
    created_at: datetime


class OrderOut(Out):
    id: UUID
    order_no: str
    status: str
    merchant_id: UUID
    merchant_name: str
    buyer_name: str
    placed_by_agent: bool
    deliver_to: str
    address: str | None
    promised_date: date
    goods_paise: int
    discount_paise: int
    delivery_paise: int
    gst_added_paise: int
    total_paise: int
    payment_status: str
    created_at: datetime
    delivered_at: datetime | None
    accept_by: datetime | None
    lines: list[OrderLineOut]
    events: list[ShipmentEventOut]
    shipments: list[ShipmentOut]
    refunds: list[RefundOut]
    returns: list[ReturnOut]
    can_cancel: bool
    return_until: date | None
    return_rule: str
    upi_fee_paise: int | None = Field(None, description="Only for the merchant: their cost, never added to the price")


class ShipRequest(In):
    carrier: str = Field(min_length=2, max_length=60)
    tracking_no: str = Field(min_length=3, max_length=60, pattern=r"^[A-Za-z0-9-]+$")
    last_parcel: bool = Field(True, description="False if more parcels follow")


class CancelRequest(In):
    reason: str = Field(min_length=3, max_length=300)


class HelpRequest(In):
    kind: Literal["not_received", "refund", "other"]
    text: str = Field(min_length=5, max_length=500)


class ReturnItem(In):
    order_line_id: UUID
    quantity: Quantity


class ReturnCreate(In):
    items: list[ReturnItem] = Field(default_factory=list, max_length=20, description="Empty means everything")
    reason_code: ReasonCode
    solution: Literal["replace", "refund", "repair"]
    reason: str = Field(min_length=5, max_length=500)
    photo_file_id: UUID | None = None


class ReturnDecision(In):
    decision: Literal["approve", "reject", "complete"]
    note: str = Field("", max_length=500)


class ReturnReport(BaseModel):
    reason_code: str
    count: int
