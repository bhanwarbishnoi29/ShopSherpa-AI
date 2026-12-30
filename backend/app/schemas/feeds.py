from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.common import In, Out


class FieldInfo(BaseModel):
    name: str
    label: str
    required: bool


class FeedOut(BaseModel):
    id: UUID
    name: str
    state: str
    kind: str
    file_name: str
    file_format: str
    columns: list[str]
    examples: dict[str, str]
    data_as_of: datetime
    mapping: dict[str, str]
    mapping_version: int
    mapping_saved: bool
    already_published: bool
    source_url: str | None
    every_hours: int | None
    next_run_at: datetime | None
    last_message: str
    created_at: datetime


class MappingIn(In):
    mapping: dict[str, str] = Field(description="Our field name -> column in the file. Attributes use 'attr:power_w'",
                                    max_length=60)


class RunRequest(In):
    confirm_fewer_rows: bool = Field(False, description="The merchant checked that the file is really shorter")


class ScheduleIn(In):
    source_url: str = Field(max_length=500, pattern=r"^https://", description="A public https address of the file")
    every_hours: int = Field(4, ge=1, le=168)


class RowErrorOut(Out):
    row_number: int
    field: str
    reason: str
    sku: str = ""


class FeedRunOut(Out):
    id: UUID
    feed_id: UUID
    mode: str
    status: str
    file_name: str
    total_rows: int
    accepted_rows: int
    rejected_rows: int
    changed_offers: int
    held_rows: int
    waiting_rows: int
    missing_offers: int
    stale_stock_rows: int
    message: str
    created_at: datetime


class FeedRunDetail(FeedRunOut):
    errors: list[RowErrorOut]


class HeldPrice(BaseModel):
    offer_id: UUID
    title: str
    merchant_sku: str
    price_paise: int
    held_price_paise: int


class HeldDecision(In):
    decision: Literal["accept", "reject"]


class ApiFeedPush(In):
    """Rows sent by a merchant's own system. Keys are our field names, for example sku and price."""
    kind: Literal["full", "changes"] = "changes"
    rows: list[dict[str, Any]] = Field(min_length=1, max_length=5000)


class StockItem(In):
    sku: str = Field(max_length=64)
    stock: int = Field(ge=0, le=10_000_000)
    updated_at: datetime


class StockPatch(In):
    items: list[StockItem] = Field(min_length=1, max_length=500)


class StockPatchResult(BaseModel):
    updated: int
    ignored_older: int
    unknown_sku: list[str]


class JobOut(Out):
    """A large file is handled in the background. Ask again until the status is done or failed."""
    id: UUID
    status: str
    error: str | None
    result: dict | None = None
