from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints, model_validator

from app.schemas.common import In, Out, Paise, Pincode, Quantity

Fact = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]


class DeliveryPlace(In):
    label: str = Field(min_length=2, max_length=80, examples=["Warehouse Nashik 1"])
    pincode: Pincode
    quantity: Quantity


class RfqFields(In):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=3, max_length=300, description="What to buy", examples=["LED batten 20 W"])
    specifications: list[Fact] = Field(min_length=3, max_length=20, description="At least 3 facts",
                                       examples=[["20 W", "4 ft", "6500 K"]])
    quantity: Quantity
    deliveries: list[DeliveryPlace] = Field(min_length=1, max_length=20)
    required_by: date
    deadline_at: AwareDatetime = Field(description="Suppliers may quote until this time")
    min_warranty_months: int = Field(0, ge=0, le=120, description="A must-have condition. 0 = none")
    budget_category: str | None = Field(None, max_length=60)
    weight_price: int = Field(50, ge=0, le=100)
    weight_delivery: int = Field(25, ge=0, le=100)
    weight_reliability: int = Field(25, ge=0, le=100)

    @model_validator(mode="after")
    def check(self):
        if self.weight_price + self.weight_delivery + self.weight_reliability != 100:
            raise ValueError("The three weights must add up to 100")
        if sum(d.quantity for d in self.deliveries) != self.quantity:
            raise ValueError("The quantities of the delivery places must add up to the total quantity")
        return self


class RfqCreate(RfqFields):
    supplier_ids: list[UUID] = Field(default_factory=list, max_length=20)
    send_now: bool = False


class RfqUpdate(RfqFields):
    supplier_ids: list[UUID] = Field(default_factory=list, max_length=20)


class SentenceIn(In):
    text: str = Field(min_length=5, max_length=500, examples=["500 LED battens 20W for our warehouses"])


class RfqDraftText(BaseModel):
    """What the RFQ helper read from one sentence. A person completes and sends it."""
    title: str = Field(max_length=200)
    description: str = Field(max_length=300)
    specifications: list[str] = Field(max_length=20)
    quantity: int | None = None
    open_questions: list[str] = Field(default_factory=list, max_length=10)


class ReopenRequest(In):
    """Ask all suppliers for one revised offer, or give them more time."""
    deadline_at: AwareDatetime


class SupplierOut(BaseModel):
    id: UUID
    display_name: str
    city: str | None
    description: str
    on_time_pct: float
    is_new: bool


class RfqSupplierOut(BaseModel):
    merchant_id: UUID
    name: str
    status: str
    is_late: bool = False
    late_accepted: bool = False


class SupplierQuestionOut(BaseModel):
    id: UUID
    question: str
    answer: str | None
    created_at: datetime


class QuestionIn(In):
    text: str = Field(min_length=5, max_length=500)


class CheckOut(BaseModel):
    """One line of the approver's checklist."""
    ok: bool
    title: str
    text: str


class AwardOut(BaseModel):
    merchant_id: UUID
    supplier_name: str
    score: float
    reason: str
    comparison: str
    status: str
    landed_paise: int
    gst_paise: int
    total_paise: int
    delivery_days: int
    valid_until: date
    recommended_by: str
    decided_by: str | None
    decision_note: str | None
    decided_at: datetime | None
    question: str | None
    question_answer: str | None
    checks: list[CheckOut]


class RfqOut(BaseModel):
    id: UUID
    rfq_no: str
    title: str
    status: str
    description: str
    specifications: list[str]
    quantity: int
    deliveries: list[DeliveryPlace]
    required_by: date
    required_days: int
    deadline_at: datetime
    round_no: int
    min_warranty_months: int
    budget_category: str | None
    weights: dict[str, int]
    created_by: str
    drafted_by_agent: bool
    is_demo: bool
    created_at: datetime
    suppliers: list[RfqSupplierOut]
    questions: list[SupplierQuestionOut]
    quotes_received: int
    sealed: bool
    award: AwardOut | None = None
    purchase_order_id: UUID | None = None


class SupplierRfqOut(BaseModel):
    """What a supplier sees. It never says who else was invited, who asked, or what others quoted."""
    id: UUID
    rfq_no: str
    title: str
    buyer_company: str
    status: str
    description: str
    specifications: list[str]
    quantity: int
    deliveries: list[DeliveryPlace]
    required_by: date
    required_days: int
    deadline_at: datetime
    round_no: int
    min_warranty_months: int
    my_status: str
    accepts_quotes: bool
    late_only: bool
    questions: list[SupplierQuestionOut]
    result: str | None = None


class SupplierQuoteCreate(In):
    pack_price_paise: Paise = Field(gt=0, description="Price of one pack, before GST")
    pack_size: int = Field(1, ge=1, le=10_000, description="Pieces in one pack. 1 = price per piece")
    offered_quantity: Quantity
    freight_paise: Paise = 0
    gst_rate_bp: int = Field(1800, ge=0, le=4000, description="18% is 1800")
    delivery_days: int = Field(ge=1, le=365)
    warranty_months: int = Field(0, ge=0, le=240)
    valid_until: date
    notes: str = Field("", max_length=500)

    @model_validator(mode="after")
    def whole_packs(self):
        if self.offered_quantity % self.pack_size:
            raise ValueError("The offered quantity must be whole packs")
        return self


class SupplierQuoteVersionOut(Out):
    version: int
    unit_price_paise: int
    pack_size: int
    pack_price_paise: int
    offered_quantity: int
    goods_paise: int
    freight_paise: int
    landed_paise: int
    gst_rate_bp: int
    gst_paise: int
    total_paise: int
    delivery_days: int
    warranty_months: int
    valid_until: date
    is_late: bool
    notes: str
    created_at: datetime


class SupplierQuoteOut(BaseModel):
    rfq_id: UUID
    rfq_no: str
    title: str
    current_version: int
    versions: list[SupplierQuoteVersionOut]


class ComparisonRow(BaseModel):
    merchant_id: UUID
    supplier_name: str
    unit_price_paise: int
    pack_size: int
    offered_quantity: int
    partial_quantity: bool
    goods_paise: int
    freight_paise: int
    landed_paise: int = Field(description="Goods and freight, before GST")
    per_unit_paise: int
    gst_paise: int
    total_paise: int = Field(description="Including GST")
    delivery_days: int
    meets_date: bool
    warranty_months: int
    valid_until: date
    on_time_pct: float
    unmet: list[str] = Field(description="Conditions that are not met, in words")
    price_points: float
    speed_points: float
    reliability_points: float
    points: float
    notes: str


class ComparisonOut(BaseModel):
    rfq_id: UUID
    rfq_no: str
    title: str
    quantity: int
    required_days: int
    required_by: date
    weights: dict[str, int]
    rows: list[ComparisonRow]
    best: dict[str, UUID | None]
    warnings: list[str]
    explanation: list[str]


class RecommendRequest(In):
    merchant_id: UUID
    reason: str = Field(min_length=10, max_length=500)
    extra_reason: str = Field("", max_length=500, description="Needed for an unmet condition or a single quotation")


class AwardDecision(In):
    decision: Literal["approve", "reject", "ask"]
    note: str = Field("", max_length=500)


class AnswerIn(In):
    answer: str = Field(min_length=2, max_length=500)


class BudgetIn(In):
    category: str = Field(min_length=2, max_length=60)
    amount_paise: Paise = Field(gt=0)


class BudgetOut(BaseModel):
    category: str
    amount_paise: int
    used_paise: int
    left_paise: int


class ReceiptCreate(In):
    quantity_accepted: int = Field(ge=0, le=1_000_000)
    quantity_rejected: int = Field(0, ge=0, le=1_000_000)
    notes: str = Field("", max_length=500)


class ReceiptOut(Out):
    id: UUID
    quantity_accepted: int
    quantity_rejected: int
    notes: str
    created_at: datetime


class InvoiceCreate(In):
    invoice_no: str = Field(min_length=1, max_length=60)
    quantity: Quantity
    unit_price_paise: Paise = Field(gt=0)
    freight_paise: Paise = 0
    gst_paise: Paise


class InvoiceOut(Out):
    id: UUID
    invoice_no: str
    quantity: int
    unit_price_paise: int
    freight_paise: int
    gst_paise: int
    total_paise: int
    created_at: datetime


class MatchRow(BaseModel):
    check: str
    purchase_order: str
    goods_received: str
    invoice: str
    ok: bool
    difference: str | None = None


class MatchOut(BaseModel):
    status: Literal["waiting", "matched", "differences"]
    message: str
    rows: list[MatchRow]
    payable_goods_paise: int | None = Field(None, description="Accepted pieces at the ordered price, before GST")
    payable_total_paise: int | None = Field(None, description="With freight and GST")


class PurchaseOrderOut(BaseModel):
    id: UUID
    po_no: str
    rfq_id: UUID
    status: str
    buyer_company: str
    supplier_name: str
    description: str
    deliveries: list[DeliveryPlace]
    deliver_by: date
    quantity: int
    unit_price_paise: int
    goods_paise: int
    freight_paise: int
    gst_rate_bp: int
    gst_paise: int
    total_paise: int
    created_at: datetime
    receipts: list[ReceiptOut]
    invoices: list[InvoiceOut]
    match: MatchOut


class SourcingReport(BaseModel):
    start: date
    end: date
    orders: int
    spend_paise: int
    average_days_to_order: float | None
    by_supplier: list[dict]
