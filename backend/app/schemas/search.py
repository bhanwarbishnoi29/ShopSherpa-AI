from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.schemas.common import In, Pincode, Quantity

Word = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


class AttributeFilter(In):
    name: Word
    op: Literal["=", ">=", "<="] = "="
    value: float | Word


class SearchFilters(In):
    """The only thing the assistant may produce. It never contains SQL, prices to charge, or rankings."""
    category: Word | None = Field(None, examples=["mixer_grinder"])
    keywords: list[Word] = Field(default_factory=list, max_length=8)
    attributes: list[AttributeFilter] = Field(default_factory=list, max_length=10)
    max_landed_cost: float | None = Field(None, gt=0, le=10**9, description="Budget in rupees, delivery included")
    quantity: Quantity = 1
    sellers: list[UUID] = Field(default_factory=list, max_length=20)
    deliver_to: Pincode | None = None
    deliver_by: date | None = None
    unclear: list[Annotated[str, StringConstraints(max_length=200)]] = Field(default_factory=list, max_length=10)


class ParseRequest(In):
    text: str = Field(min_length=2, max_length=300,
                      examples=["Find a 750W mixer grinder under ₹4,000 delivered to 411038 by Saturday"])


class Question(BaseModel):
    text: str
    field: str
    choices: list[dict[str, str]]


class ParseResponse(BaseModel):
    filters: SearchFilters
    mode: Literal["patterns", "assistant", "words"]
    note: str | None = None
    question: Question | None = None


class SearchRequest(In):
    """Send a sentence or filters. With both, the filters are used and the sentence is only stored."""
    query: str | None = Field(None, min_length=2, max_length=300)
    filters: SearchFilters | None = None
    deliver_to: Pincode | None = None

    @model_validator(mode="after")
    def something(self):
        if self.query is None and self.filters is None:
            raise ValueError("Send query or filters")
        return self


class OfferResult(BaseModel):
    offer_id: UUID
    product_id: UUID
    variant_id: UUID
    title: str
    brand: str
    variant_name: str
    category: str
    attributes: dict
    merchant_id: UUID
    merchant_name: str
    reliability: float | None = Field(description="None for a new seller with fewer than 20 orders")
    is_demo: bool
    image_file_id: UUID | None
    returns: str
    unconfirmed: list[str] = Field(description="Facts that the seller has not confirmed yet")
    unit_price_paise: int
    list_price_paise: int
    mrp_paise: int | None
    quantity: int
    goods_paise: int
    delivery_paise: int | None
    gst_added_paise: int
    landed_cost_paise: int
    delivery_known: bool
    promised_date: date | None
    delivery_days: int | None
    available_qty: int
    moq: int
    stock_age_hours: float
    stock_freshness: Literal["fresh", "aging", "old", "too_old"]
    can_quote: bool
    score: float
    parts: dict[str, float]
    why_for: str
    why_against: str


class LeftOut(BaseModel):
    """An offer that matches the product but breaks a strict filter. It is never mixed into the results."""
    offer_id: UUID
    product_id: UUID
    title: str
    merchant_name: str
    landed_cost_paise: int | None
    promised_date: date | None
    reasons: list[str]


class SearchResponse(BaseModel):
    session_id: UUID
    filters: SearchFilters
    mode: str
    ranking_version: str
    note: str | None = None
    question: Question | None = None
    results: list[OfferResult]
    left_out: list[LeftOut]
    left_out_count: int
    lowest_price_paise: int | None = Field(description="The lowest real price without any limits")
    message: str
